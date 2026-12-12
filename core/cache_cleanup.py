"""Temporary cache directory ownership and cleanup helpers."""

import json
import logging
import os
import shutil
import tempfile
import threading
import time

from core.config_store import load_config, save_config
from core.paths import get_base_path

logger = logging.getLogger("BoomerangPlayer")


def safe_rmtree(path, retries=5, delay=0.1):
    """Remove a directory tree with retries for Windows file lock conflicts."""
    for attempt in range(retries):
        try:
            shutil.rmtree(path, ignore_errors=False)
            return True
        except OSError:
            if attempt < retries - 1:
                time.sleep(delay)
            else:
                try:
                    shutil.rmtree(path, ignore_errors=True)
                except Exception:
                    pass
                return False
    return True


def mark_temp_dir_owner(temp_dir):
    """Write a PID marker file into the temp dir so other instances can skip it."""
    try:
        marker = os.path.join(temp_dir, ".owner_pid")
        with open(marker, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass


def is_temp_dir_owned_by_running_process(temp_dir):
    """Check if a temp dir's owner PID is still alive. Returns True if owned by a running process."""
    marker = os.path.join(temp_dir, ".owner_pid")
    try:
        with open(marker, "r", encoding="utf-8") as f:
            owner_pid = int(f.read().strip())
        os.kill(owner_pid, 0)
        return True
    except (OSError, ValueError, ProcessLookupError):
        return False


def cleanup_nvidia_dxcache():
    """Garbage collect Nvidia DXCache (.nvph) files created by previous sessions."""
    def worker():
        try:
            local_app_data = os.environ.get('LOCALAPPDATA')
            if not local_app_data:
                return

            dxcache_dir = os.path.join(local_app_data, 'Nvidia', 'DXCache')
            if not os.path.exists(dxcache_dir) or not os.path.isdir(dxcache_dir):
                return

            session_path = os.path.join(get_base_path(), "dxcache_session.json")
            config = load_config()
            old_files = config.get('dxcache_files', [])
            if isinstance(old_files, dict):
                old_files = list(old_files.keys())

            if os.path.exists(session_path):
                try:
                    with open(session_path, 'r', encoding='utf-8') as f:
                        migrated_files = json.load(f)
                        if isinstance(migrated_files, list):
                            old_files = list(set(old_files + migrated_files))
                    os.remove(session_path)
                except Exception:
                    pass

            deleted_count = 0
            remaining_old_files = []
            for filepath in old_files:
                if os.path.exists(filepath):
                    try:
                        os.remove(filepath)
                        deleted_count += 1
                    except (PermissionError, OSError):
                        remaining_old_files.append(filepath)

            if deleted_count > 0:
                logger.info(f"[DXCache GC] Cleaned up {deleted_count} stale cache files from previous session.")

            try:
                initial_files = set(os.listdir(dxcache_dir))
            except OSError:
                return

            time.sleep(5)

            try:
                current_files = set(os.listdir(dxcache_dir))
            except OSError:
                return

            new_files = current_files - initial_files
            session_filepaths = [
                os.path.join(dxcache_dir, filename)
                for filename in new_files
                if filename.lower().endswith('.nvph')
            ]

            combined_files = list(set(remaining_old_files + session_filepaths))
            try:
                config = load_config()
                config['dxcache_files'] = combined_files
                save_config(config)
            except Exception:
                pass
        except Exception as e:
            logger.error(f"[DXCache GC] Error during cache tracking: {e}")

    threading.Thread(target=worker, daemon=True).start()


def cleanup_old_mem_cache():
    """Scan the system temp directory for stale mem_cache_ directories and remove them."""
    def worker():
        try:
            temp_dir = tempfile.gettempdir()
            if not os.path.exists(temp_dir) or not os.path.isdir(temp_dir):
                return

            cleaned_count = 0
            skipped_count = 0
            for item in os.listdir(temp_dir):
                if item.startswith("mem_cache_") or item.startswith("boomerang_frames_"):
                    item_path = os.path.join(temp_dir, item)
                    if os.path.isdir(item_path):
                        if is_temp_dir_owned_by_running_process(item_path):
                            skipped_count += 1
                            continue
                        try:
                            if safe_rmtree(item_path, retries=3, delay=0.1):
                                cleaned_count += 1
                        except Exception:
                            pass
            if cleaned_count > 0:
                logger.info(f"[MemCache GC] Cleaned up {cleaned_count} stale cache directories from previous sessions.")
            if skipped_count > 0:
                logger.info(f"[MemCache GC] Skipped {skipped_count} directories still owned by running instances.")
        except Exception as e:
            logger.error(f"[MemCache GC] Error cleaning up stale cache directories: {e}")

    threading.Thread(target=worker, daemon=True).start()
