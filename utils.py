import os
import sys
import json
import subprocess
import logging
import copy
from PyQt6.QtCore import Qt

VERSION = "5.2"
logger = logging.getLogger("BoomerangPlayer")

def get_base_path():
    """ Get the directory where the application is located (next to .exe if bundled) """
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def get_resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

def get_ffmpeg_path():
    path = get_resource_path("ffmpeg.exe" if os.name == 'nt' else "ffmpeg")
    if os.path.exists(path):
        return os.path.normpath(path)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base_dir, "ffmpeg.exe" if os.name == 'nt' else "ffmpeg")
    if os.path.exists(path):
        return os.path.normpath(path)
    return "ffmpeg"

def get_ffprobe_path():
    path = get_resource_path("ffprobe.exe" if os.name == 'nt' else "ffprobe")
    if os.path.exists(path):
        return os.path.normpath(path)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base_dir, "ffprobe.exe" if os.name == 'nt' else "ffprobe")
    if os.path.exists(path):
        return os.path.normpath(path)
    return "ffprobe"

def get_system_volume_control():
    """
    Attempts to initialize COM and connect to Pycaw system endpoint volume control.
    Returns the volume control interface, or None if pycaw is not available or connection fails.
    """
    if sys.platform != 'win32':
        return None
    try:
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import comtypes
            from comtypes import CLSCTX_ALL, GUID
            try:
                comtypes.CoInitialize()
            except OSError:
                pass

            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
            IID_IAudioEndpointVolume = "{5CDF2C82-841E-4546-9722-0CF74078229A}"

            def try_link_flexible(device_obj):
                if not device_obj:
                    return None
                potential_targets = [device_obj]
                try:
                    for attr in dir(device_obj):
                        try:
                            val = getattr(device_obj, attr)
                            if hasattr(val, 'Activate'):
                                potential_targets.append(val)
                        except (AttributeError, comtypes.COMError):
                            continue
                except (AttributeError, comtypes.COMError):
                    pass

                for target in potential_targets:
                    try:
                        iid = getattr(IAudioEndpointVolume, '_iid_', IID_IAudioEndpointVolume)
                        try:
                            interface = target.Activate(GUID(iid), CLSCTX_ALL, None)
                            if interface:
                                return interface.QueryInterface(IAudioEndpointVolume)
                        except (AttributeError, comtypes.COMError):
                            continue
                    except (AttributeError, comtypes.COMError, OSError):
                        continue
                return None

            try:
                test_dev = AudioUtilities.GetSpeakers()
                ctrl = try_link_flexible(test_dev)
                if ctrl:
                    return ctrl
            except (comtypes.COMError, OSError, NameError, AttributeError):
                pass

            try:
                for d in AudioUtilities.GetAllDevices():
                    ctrl = try_link_flexible(d)
                    if ctrl:
                        return ctrl
            except (comtypes.COMError, OSError, NameError, AttributeError):
                pass
    except Exception as e:
        logger.debug(f"Failed to initialize Pycaw system volume control: {e}")
    return None

def detect_best_hwaccel_async(config):
    """
    Detects the best hardware decoding method supported by the system ffmpeg
    by generating a tiny video in the temp folder and trying to decode it.
    """
    current_accel = config.get('detected_hwaccel', 'auto')
    if current_accel and current_accel != 'auto' and current_accel in ('cuda', 'd3d11va', 'dxva2'):
        logger.debug(f"[GPU Detect] Already configured with verified hwaccel: {current_accel}. Skipping probe.")
        return

    import threading
    import tempfile
    import subprocess
    
    def worker():
        try:
            ffmpeg_path = get_ffmpeg_path()
            dummy_file = os.path.join(tempfile.gettempdir(), "boomerang_dummy.mp4")
            
            if os.path.exists(dummy_file):
                try:
                    os.remove(dummy_file)
                except OSError as err:
                    logger.warning(f"[GPU Detect] Failed to delete existing dummy file {dummy_file}: {err}")
            
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            gen_cmd = [
                ffmpeg_path, "-y", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=1",
                "-t", "1", "-pix_fmt", "yuv420p", dummy_file
            ]
            
            res = subprocess.run(gen_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags, timeout=5)
            if res.returncode != 0 or not os.path.exists(dummy_file):
                logger.warning("[GPU Detect] Failed to generate dummy video for testing.")
                return
            
            hwaccels_to_test = ['cuda', 'd3d11va', 'dxva2']
            best_accel = 'auto'
            
            for accel in hwaccels_to_test:
                test_cmd = [
                    ffmpeg_path, "-y", "-hwaccel", accel, "-i", dummy_file, "-f", "null", "-"
                ]
                try:
                    res_test = subprocess.run(test_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags, timeout=3)
                    if res_test.returncode == 0:
                        best_accel = accel
                        logger.info(f"[GPU Detect] Hardware acceleration '{accel}' is verified and working.")
                        break
                except Exception:
                    continue
            
            if os.path.exists(dummy_file):
                try:
                    os.remove(dummy_file)
                except OSError as err:
                    logger.warning(f"[GPU Detect] Failed to delete dummy file {dummy_file}: {err}")
            
            config['detected_hwaccel'] = best_accel
                
        except Exception as e:
            logger.error(f"[GPU Detect] Error during detection: {e}")
            
    threading.Thread(target=worker, daemon=True).start()

def format_time(ms):
    if ms is None: return "0:00"
    ms = int(ms)
    seconds = (ms // 1000) % 60
    minutes = (ms // (1000 * 60)) % 60
    hours = (ms // (1000 * 60 * 60))
    if hours > 0:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def format_chrono_time(ms):
    """Format milliseconds as MM:SS.mmm for chronometer display."""
    if ms is None:
        return "00:00.000"
    ms = int(ms)
    minutes = (ms // (1000 * 60)) % 60
    seconds = (ms // 1000) % 60
    millis = ms % 1000
    return f"{minutes:02}:{seconds:02}.{millis:03d}"

def qt_message_handler(mode, context, message):
    # Suppress common but harmless Qt warnings that clutter the console
    suppressed = [
        "QFont::setPointSize: Point size <= 0",
    ]
    if any(s in message for s in suppressed):
        return
    if not message.strip():
        return
    import logging
    qt_logger = logging.getLogger("Qt")
    
    # Map PyQt message type/mode to standard logging levels
    mode_str = str(mode)
    if "Debug" in mode_str or mode == 0:
        qt_logger.debug(message)
    elif "Info" in mode_str or mode == 4:
        qt_logger.info(message)
    elif "Warning" in mode_str or mode == 1:
        qt_logger.warning(message)
    else:
        qt_logger.error(message)


DEFAULT_CONFIG = {
    'language': 'en',
    'accent_color': '#00F2FF',
    'bg_color': '#202020',
    'audio_device': '',
    'panel_opacity': 100,
    'speed_locked': False,
    'inverse_text': False,
    'shortcuts': {
        'play_pause': Qt.Key.Key_Space,
        'smart_mark': Qt.Key.Key_S,
        'toggle_loop': Qt.Key.Key_L,
        'next_frame': Qt.Key.Key_Period,
        'prev_frame': Qt.Key.Key_Comma,
        'toggle_mute': Qt.Key.Key_M,
        'act_full_screen': Qt.Key.Key_F,
        'reset_zoom': Qt.Key.Key_R,
        'sub_delay_minus': Qt.Key.Key_BracketLeft,
        'sub_delay_plus': Qt.Key.Key_BracketRight
    },
    'palette': ['#000000', '#FFFFFF', '#FF0000', '#FFFF00', '#00FF00', '#0000FF'],
    'active_color_index': 2, # Default to Red
    'audio_eq_enabled': False,
    'audio_eq_preset': 'Flat',
    'audio_eq_gains': [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    'enable_subtitles': True,
    'subtitle_font_family': 'Segoe UI',
    'subtitle_font_size': 24,
    'subtitle_text_color': '#ffffff',
    'subtitle_bg_color': '#000000',
    'subtitle_bg_opacity': 60,
    'subtitle_outline_enabled': False,
    'subtitle_outline_width': 2,
    'subtitle_outline_color': '#000000',
    'subtitle_shadow_enabled': False,
    'subtitle_shadow_blur': 5,
    'subtitle_shadow_dx': 2,
    'subtitle_shadow_dy': 2,
    'subtitle_shadow_color': '#000000',
    'subtitle_v_offset': 5,
    'subtitle_h_offset': 0,
    'subtitle_offset': 0,
    'detected_hwaccel': 'auto',
    'advance_playlist_after_loop': False,
    'advance_playlist_loop_count': 1,
    'default_folder': '',
    'cache_window': 900,
    'gpu_acceleration': True,
    'show_filenames': True,
    'show_thumbnails': True,
    'thumbnail_size_index': 1,
    'qv_value': 1,
    'dxcache_files': {},
    'prefetch_chunk_idx': 0
}

def get_config_path():
    return os.path.join(get_base_path(), "config.json")

def get_markers_path():
    return os.path.join(get_base_path(), "markers.json")

def validate_config(data):
    if not isinstance(data, dict):
        return copy.deepcopy(DEFAULT_CONFIG)
    
    validated = copy.deepcopy(DEFAULT_CONFIG)
    for k, default_val in DEFAULT_CONFIG.items():
        if k in data:
            val = data[k]
            if k == 'language':
                if isinstance(val, str):
                    validated[k] = val
            elif k in ('accent_color', 'bg_color', 'subtitle_text_color', 'subtitle_bg_color', 'subtitle_outline_color'):
                if isinstance(val, str) and val.startswith('#'):
                    validated[k] = val.upper()
            elif k in ('panel_opacity', 'subtitle_bg_opacity'):
                try:
                    ival = int(val)
                    if k == 'panel_opacity':
                        validated[k] = max(20, min(100, ival))
                    else:
                        validated[k] = max(0, min(100, ival))
                except (ValueError, TypeError):
                    pass
            elif k in ('speed_locked', 'inverse_text', 'audio_eq_enabled', 'enable_subtitles', 'subtitle_outline_enabled', 'advance_playlist_after_loop', 'gpu_acceleration', 'show_filenames', 'show_thumbnails'):
                if isinstance(val, bool):
                    validated[k] = val
            elif k == 'shortcuts':
                if isinstance(val, dict):
                    for sk, sv in val.items():
                        if sk in DEFAULT_CONFIG['shortcuts']:
                            try:
                                validated['shortcuts'][sk] = int(sv)
                            except (ValueError, TypeError):
                                pass
            elif k == 'palette':
                if isinstance(val, list):
                    valid_colors = []
                    for c in val:
                        if isinstance(c, str) and c.startswith('#'):
                            valid_colors.append(c.upper())
                    if valid_colors:
                        validated[k] = valid_colors
            elif k == 'active_color_index':
                try:
                    validated[k] = int(val)
                except (ValueError, TypeError):
                    pass
            elif k == 'audio_eq_gains':
                if isinstance(val, list) and len(val) == 10:
                    try:
                        validated[k] = [int(g) for g in val]
                    except (ValueError, TypeError):
                        pass
            elif k in ('subtitle_font_family', 'audio_eq_preset', 'audio_device', 'default_folder', 'detected_hwaccel'):
                if isinstance(val, str):
                    validated[k] = val
            elif k == 'subtitle_font_size':
                try:
                    validated[k] = max(8, min(72, int(val)))
                except (ValueError, TypeError):
                    pass
            elif k == 'subtitle_outline_width':
                try:
                    validated[k] = max(0, min(10, int(val)))
                except (ValueError, TypeError):
                    pass
            elif k in ('advance_playlist_loop_count', 'cache_window', 'thumbnail_size_index', 'qv_value', 'prefetch_chunk_idx'):
                try:
                    validated[k] = int(val)
                except (ValueError, TypeError):
                    pass
            elif k == 'dxcache_files':
                if isinstance(val, dict):
                    validated[k] = val
            else:
                if type(val) is type(default_val):
                    validated[k] = val
    return validated

def load_config():
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return validate_config(config)
        except Exception as e:
            logger.error(f"Error loading config: {e}")
    return copy.deepcopy(DEFAULT_CONFIG)

def save_config(config):
    path = get_config_path()
    try:
        config_to_save = validate_config(config)
        if 'markers_data' in config_to_save:
            del config_to_save['markers_data']
            
        temp_path = path + ".tmp"
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(config_to_save, f, indent=4)
        os.replace(temp_path, path)
    except Exception as e:
        logger.error(f"Error saving config: {e}")

def load_markers():
    path = get_markers_path()
    if os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading markers: {e}")
    return {}

def save_markers(markers_data):
    path = get_markers_path()
    try:
        temp_path = path + ".tmp"
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(markers_data, f, indent=4)
        os.replace(temp_path, path)
    except Exception as e:
        logger.error(f"Error saving markers: {e}")

def cleanup_nvidia_dxcache():
    """ Garbage collect ONLY the Nvidia DXCache (.nvph) files created by our application.
    Runs asynchronously in a background daemon thread.
    - At startup: deletes files from the previous session (now unlocked) and records current files.
    - After 5 seconds: scans again to detect which new files were created by this session.
    """
    import threading
    import time
    import json
    
    def worker():
        try:
            local_app_data = os.environ.get('LOCALAPPDATA')
            if not local_app_data:
                return
            
            dxcache_dir = os.path.join(local_app_data, 'Nvidia', 'DXCache')
            if not os.path.exists(dxcache_dir) or not os.path.isdir(dxcache_dir):
                return
            
            # Step 1: Clean up files from previous sessions
            session_path = os.path.join(get_base_path(), "dxcache_session.json")
            config = load_config()
            old_files = config.get('dxcache_files', [])
            
            # Migrate old dxcache_session.json file if it exists and delete it
            if os.path.exists(session_path):
                try:
                    with open(session_path, 'r') as f:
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
                        # Still locked, keep in the list
                        remaining_old_files.append(filepath)
            
            if deleted_count > 0:
                logger.info(f"[DXCache GC] Cleaned up {deleted_count} stale cache files from previous session.")
            
            # Step 2: Record current files to detect new ones
            try:
                initial_files = set(os.listdir(dxcache_dir))
            except OSError:
                return
                
            # Step 3: Wait for OpenGL / Shaders to compile and initialize (5 seconds)
            time.sleep(5)
            
            # Step 4: Scan again to detect our session files
            try:
                current_files = set(os.listdir(dxcache_dir))
            except OSError:
                return
                
            new_files = current_files - initial_files
            session_filepaths = []
            for filename in new_files:
                if filename.lower().endswith('.nvph'):
                    session_filepaths.append(os.path.join(dxcache_dir, filename))
            
            # Save our session files (merge with any remaining old locked files)
            combined_files = list(set(remaining_old_files + session_filepaths))
            try:
                config = load_config()
                config['dxcache_files'] = combined_files
                save_config(config)
            except Exception:
                pass
                
        except Exception as e:
            logger.error(f"[DXCache GC] Error during cache tracking: {e}")
            
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()


def cleanup_old_mem_cache():
    """ Scans the system temporary directory for any stale mem_cache_ directories
    left over from previous sessions (now unlocked) and deletes them.
    Skips directories still owned by a running instance.
    Runs asynchronously in a background daemon thread.
    """
    import threading
    import tempfile
    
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


def safe_rmtree(path, retries=5, delay=0.1):
    """Remove a directory tree with retries for Windows file lock conflicts."""
    import shutil, time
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
        with open(marker, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass


def is_temp_dir_owned_by_running_process(temp_dir):
    """Check if a temp dir's owner PID is still alive. Returns True if owned by a running process."""
    marker = os.path.join(temp_dir, ".owner_pid")
    try:
        with open(marker, "r") as f:
            owner_pid = int(f.read().strip())
        # os.kill(pid, 0) doesn't kill — it just checks if the process exists
        os.kill(owner_pid, 0)
        return True
    except (OSError, ValueError, ProcessLookupError):
        return False


def log_debug(msg):
    import sys
    if "--debug" in sys.argv:
        import logging
        logging.getLogger("BoomerangPlayer").debug(msg)

def send_to_recycle_bin(path):
    """ Moves the specified file to the Windows Recycle Bin (Lomtár) using ctypes SHFileOperationW.
    Returns True if successful, False otherwise.
    """
    log_debug(f"send_to_recycle_bin called for path: {path}")
    if os.name != 'nt':
        try:
            if os.path.exists(path):
                os.remove(path)
                log_debug("Non-Windows deletion succeeded")
                return True
        except Exception as e:
            log_debug(f"Non-Windows deletion failed: {e}")
            print(f"Error deleting file: {e}")
            return False
        return False

    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _pack_ = 1 if ctypes.sizeof(ctypes.c_void_p) == 4 else 8
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", ctypes.c_ushort),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", wintypes.LPVOID),
            ("lpszProgressTitle", wintypes.LPCWSTR)
        ]

    FO_DELETE = 3
    FOF_ALLOWUNDO = 0x0040
    FOF_NOCONFIRMATION = 0x0010

    if not os.path.exists(path):
        return False

    abs_path = os.path.abspath(path)
    import time

    # Try SHFileOperationW with a few short retries in case of transient locks
    for attempt in range(5):
        try:
            p_from = abs_path + "\0\0"

            fileop = SHFILEOPSTRUCTW()
            fileop.hwnd = None
            fileop.wFunc = FO_DELETE
            fileop.pFrom = p_from
            fileop.pTo = None
            fileop.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION
            fileop.fAnyOperationsAborted = False
            fileop.hNameMappings = None
            fileop.lpszProgressTitle = None
            shell32 = ctypes.windll.shell32
            result = shell32.SHFileOperationW(ctypes.byref(fileop))
            if result == 0 and not fileop.fAnyOperationsAborted and not os.path.exists(abs_path):
                log_debug(f"ctypes SHFileOperationW succeeded on attempt {attempt}")
                return True
            else:
                log_debug(f"ctypes SHFileOperationW failed on attempt {attempt} with code {result} (aborted: {fileop.fAnyOperationsAborted})")
        except Exception as e:
            log_debug(f"Error in send_to_recycle_bin SHFileOperationW: {e}")
        time.sleep(0.1)

    # Fallback: single attempt with PowerShell COM Shell.Application with safely escaped path
    try:
        abs_path_escaped = abs_path.replace("'", "''")
        ps_cmd = [
            "powershell", "-NoProfile", "-Command",
            f"(New-Object -ComObject Shell.Application).NameSpace(10).MoveHere('{abs_path_escaped}')"
        ]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        res = subprocess.run(ps_cmd, creationflags=creationflags, capture_output=True, text=True, timeout=5)
        if not os.path.exists(abs_path):
            log_debug("PowerShell fallback succeeded")
            return True
        else:
            log_debug(f"PowerShell fallback failed: file still exists. stdout: {res.stdout.strip()}, stderr: {res.stderr.strip()}")
    except Exception as ex:
        log_debug(f"PowerShell fallback exception: {ex}")

    log_debug("All attempts to recycle file failed")
    return False


def get_embedded_video_offset(file_path):
    """
    Checks if a JPG/JPEG file has an appended/embedded MP4 video.
    Returns the offset of the video file start if found, otherwise None.
    Uses chunked streaming to avoid loading large files entirely into RAM.
    """
    if not file_path.lower().endswith(('.jpg', '.jpeg')):
        return None
    try:
        if not os.path.exists(file_path):
            return None
        
        file_size = os.path.getsize(file_path)
        if file_size < 16:
            return None

        # Search in 1MB chunks with overlap for boundary matches
        chunk_size = 1024 * 1024
        overlap = 16
        with open(file_path, 'rb') as f:
            offset = 0
            prev_tail = b''
            while offset < file_size:
                f.seek(offset)
                chunk = prev_tail + f.read(chunk_size)
                if not chunk:
                    break

                idx = chunk.find(b'ftyp')
                while idx != -1:
                    box_start_in_chunk = idx - 4
                    if box_start_in_chunk >= 0:
                        box_size = int.from_bytes(chunk[box_start_in_chunk:idx], 'big')
                        if 8 <= box_size <= 1024:
                            actual_file_offset = (offset - len(prev_tail)) + box_start_in_chunk
                            if 0 <= actual_file_offset < file_size:
                                return actual_file_offset
                    idx = chunk.find(b'ftyp', idx + 4)

                prev_tail = chunk[-overlap:] if len(chunk) >= overlap else chunk
                offset += chunk_size
    except Exception as e:
        logger.debug(f"Error checking embedded video: {e}")
    return None


import re

def clean_subtitle_text(text):
    """
    Cleans subtitle text by removing HTML-like tags (<...>) and curly-brace style tags ({...}).
    """
    # Remove HTML-like tags
    text = re.sub(r'<[^>]+>', '', text)
    # Remove curly-brace styles (MicroDVD, ASS styles, etc.)
    text = re.sub(r'\{[^}]*\}', '', text)
    return text.strip()

def parse_subtitle_file(filepath, fps=30.0):
    """
    Parses SRT, VTT, SUB, or ASS/SSA files.
    Returns a list of dicts: [{'start': ms, 'end': ms, 'text': '...'}]
    """
    if not os.path.exists(filepath):
        return []

    ext = os.path.splitext(filepath)[1].lower()
    
    content = ""
    for enc in ['utf-8', 'utf-8-sig', 'cp1250', 'iso-8859-2', 'latin-1']:
        try:
            with open(filepath, 'r', encoding=enc) as f:
                content = f.read()
            break
        except Exception:
            continue
            
    if not content:
        return []

    if ext == '.srt':
        return parse_srt(content)
    elif ext == '.vtt':
        return parse_vtt(content)
    elif ext == '.sub':
        return parse_sub(content, fps)
    elif ext in ('.ssa', '.ass'):
        return parse_ass(content)
        
    return []

def time_to_ms(h, m, s, ms):
    return int(h) * 3600000 + int(m) * 60000 + int(s) * 1000 + int(ms)

def parse_srt(content):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    pattern = re.compile(
        r'(?:\d+\n)?(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})\n([\s\S]*?)(?=\n\n|\n*$)'
    )
    for match in pattern.finditer(content):
        sh, sm, ss, sms, eh, em, es, ems, text = match.groups()
        start = time_to_ms(sh, sm, ss, sms)
        end = time_to_ms(eh, em, es, ems)
        text_clean = clean_subtitle_text(text)
        if text_clean:
            subtitles.append({'start': start, 'end': end, 'text': text_clean})
    return subtitles

def parse_vtt(content):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    timestamp_pattern = re.compile(
        r'(\d{2}:\d{2}:\d{2}\.\d{3}|\d{2}:\d{2}\.\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}\.\d{3}|\d{2}:\d{2}\.\d{3})\n([\s\S]*?)(?=\n\n|\n*$)'
    )
    
    def parse_vtt_timestamp(ts):
        parts = ts.split(':')
        if len(parts) == 3:
            h, m, s_ms = parts
            s, ms = s_ms.split('.')
            return time_to_ms(h, m, s, ms)
        elif len(parts) == 2:
            m, s_ms = parts
            s, ms = s_ms.split('.')
            return time_to_ms(0, m, s, ms)
        return 0

    for match in timestamp_pattern.finditer(content):
        start_ts, end_ts, text = match.groups()
        start = parse_vtt_timestamp(start_ts)
        end = parse_vtt_timestamp(end_ts)
        text_clean = clean_subtitle_text(text)
        if text_clean:
            subtitles.append({'start': start, 'end': end, 'text': text_clean})
    return subtitles

def parse_sub(content, fps=30.0):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    pattern = re.compile(r'^\{(\d+)\}\{(\d+)\}(.*)$', re.MULTILINE)
    if fps <= 0:
        fps = 30.0
    for match in pattern.finditer(content):
        start_frame, end_frame, text = match.groups()
        start = int(int(start_frame) * 1000 / fps)
        end = int(int(end_frame) * 1000 / fps)
        text_clean = clean_subtitle_text(text.replace('|', '\n'))
        if text_clean:
            subtitles.append({'start': start, 'end': end, 'text': text_clean})
    return subtitles

def parse_ass(content):
    subtitles = []
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    lines = content.split('\n')
    dialogue_pattern = re.compile(r'^Dialogue:\s*[^,]*,([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([\s\S]*)$')
    
    def parse_ass_timestamp(ts):
        parts = ts.split(':')
        if len(parts) == 3:
            h, m, s_cs = parts
            s, cs = s_cs.split('.')
            return int(h) * 3600000 + int(m) * 60000 + int(s) * 1000 + int(cs) * 10
        return 0

    for line in lines:
        match = dialogue_pattern.match(line)
        if match:
            start_ts, end_ts, _, _, _, _, _, _, text = match.groups()
            start = parse_ass_timestamp(start_ts)
            end = parse_ass_timestamp(end_ts)
            clean_text = clean_subtitle_text(text.replace('\\N', '\n').replace('\\n', '\n'))
            if clean_text:
                subtitles.append({'start': start, 'end': end, 'text': clean_text})
    return subtitles


def get_embedded_subtitles_info(filepath):
    """
    Scans a file using ffprobe for subtitle streams.
    Returns a list of dicts: [{'index': int, 'codec': str, 'language': str, 'title': str}]
    """
    try:
        ffprobe_path = get_ffprobe_path()
        cmd = [
            ffprobe_path, "-v", "error",
            "-show_entries", "stream=index,codec_type,codec_name:stream_tags=language,title",
            "-of", "json", filepath
        ]

        creationflags = 0
        if os.name == 'nt':
            creationflags = subprocess.CREATE_NO_WINDOW

        result = subprocess.check_output(cmd, creationflags=creationflags).decode('utf-8', errors='ignore')
        data = json.loads(result)
        streams = data.get('streams', [])
        
        subtitle_streams = []
        for s in streams:
            if s.get('codec_type') == 'subtitle':
                tags = s.get('tags', {})
                lang = tags.get('language', 'und')
                title = tags.get('title', '')
                codec = s.get('codec_name', 'unknown')
                subtitle_streams.append({
                    'index': s.get('index'),
                    'codec': codec,
                    'language': lang,
                    'title': title
                })
        return subtitle_streams
    except Exception as e:
        print(f"Error querying embedded subtitles: {e}")
        return []

def extract_embedded_subtitle(filepath, stream_index):
    """
    Extracts subtitle stream from video to SRT format text using ffmpeg.
    """
    try:
        ffmpeg_path = get_ffmpeg_path()
        cmd = [
            ffmpeg_path, "-y", "-i", filepath,
            "-map", f"0:{stream_index}",
            "-f", "srt", "-"
        ]

        creationflags = 0
        if os.name == 'nt':
            creationflags = subprocess.CREATE_NO_WINDOW

        result = subprocess.check_output(cmd, creationflags=creationflags).decode('utf-8', errors='ignore')
        return result
    except Exception as e:
        print(f"Error extracting embedded subtitle stream {stream_index}: {e}")
        return ""


_last_lut_params = None
_cached_lut = None

def get_adjustment_lut(b, c, g):
    global _last_lut_params, _cached_lut
    params = (b, c, g)
    if _last_lut_params == params:
        return _cached_lut
    
    import numpy as np
    x = np.arange(256, dtype=np.float32)
    lut = x * c + b
    if g != 1.0:
        lut = np.clip(lut, 0, 255)
        lut = 255.0 * np.power(lut / 255.0, 1.0 / g)
    _cached_lut = np.clip(lut, 0, 255).astype(np.uint8)
    _last_lut_params = params
    return _cached_lut


def apply_software_adjustments(arr, b, c, g, s, hue_val, temp_val, exposure_mult, invert_val, sharpen_val, blur_val):
    """
    Applies software-based image adjustments to a 4-channel numpy array (height, width, 4) in-place.
    Optimized with slice-based convolutions and Rodrigues' vector rotation for hue.
    """
    import numpy as np

    # 1. Blur & Sharpen (Optimized with slice convolution)
    if blur_val > 0 or sharpen_val > 0:
        orig = arr[:, :, :3].astype(np.float32)
        top = np.empty_like(orig)
        top[:-1, :] = orig[1:, :]
        top[-1, :] = orig[-1, :]
        
        bottom = np.empty_like(orig)
        bottom[1:, :] = orig[:-1, :]
        bottom[0, :] = orig[0, :]
        
        left = np.empty_like(orig)
        left[:, :-1] = orig[:, 1:]
        left[:, -1] = orig[:, -1]
        
        right = np.empty_like(orig)
        right[:, 1:] = orig[:, :-1]
        right[:, 0] = orig[:, 0]
        
        if blur_val > 0:
            blurred = (orig * 4.0 + top + bottom + left + right) * 0.125
            orig = orig + (blur_val * 0.01) * (blurred - orig)
        if sharpen_val > 0:
            sharpened = orig * 5.0 - (top + bottom + left + right)
            orig = orig + (sharpen_val * 0.01) * (sharpened - orig)
            
        arr[:, :, :3] = np.clip(orig, 0, 255).astype(np.uint8)

    # 2. Exposure
    if exposure_mult != 1.0:
        arr[:, :, :3] = np.clip(arr[:, :, :3].astype(np.float32) * exposure_mult, 0, 255).astype(np.uint8)

    # 3. Brightness, Contrast & Gamma
    if b != 0 or c != 1.0 or g != 1.0:
        lut = get_adjustment_lut(b, c, g)
        arr[:, :, :3] = lut[arr[:, :, :3]]

    # 4. Saturation
    if s != 1.0:
        b_chan = arr[:, :, 0].astype(np.float32)
        g_chan = arr[:, :, 1].astype(np.float32)
        r_chan = arr[:, :, 2].astype(np.float32)
        gray = 0.299 * r_chan + 0.587 * g_chan + 0.114 * b_chan
        arr[:, :, 0] = np.clip(gray + s * (b_chan - gray), 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(gray + s * (g_chan - gray), 0, 255).astype(np.uint8)
        arr[:, :, 2] = np.clip(gray + s * (r_chan - gray), 0, 255).astype(np.uint8)

    # 5. Hue Rotation (Rodrigues' rotation formula)
    if hue_val != 0:
        rgb = arr[:, :, :3].astype(np.float32)
        b_ch = rgb[:, :, 0]
        g_ch = rgb[:, :, 1]
        r_ch = rgb[:, :, 2]

        rad = hue_val * np.pi / 180.0
        cos_a = np.cos(rad)
        sin_a = np.sin(rad)
        one_minus_cos = 1.0 - cos_a

        cross_b = 0.57735 * (r_ch - g_ch)
        cross_g = 0.57735 * (b_ch - r_ch)
        cross_r = 0.57735 * (g_ch - b_ch)

        dot_term = 0.333333 * (b_ch + g_ch + r_ch) * one_minus_cos

        arr[:, :, 0] = np.clip(b_ch * cos_a + cross_b * sin_a + dot_term, 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(g_ch * cos_a + cross_g * sin_a + dot_term, 0, 255).astype(np.uint8)
        arr[:, :, 2] = np.clip(r_ch * cos_a + cross_r * sin_a + dot_term, 0, 255).astype(np.uint8)

    # 6. Temperature (Warmth)
    if temp_val != 0:
        shift = temp_val * 0.15 * 2.55
        arr[:, :, 2] = np.clip(arr[:, :, 2].astype(np.float32) + shift, 0, 255).astype(np.uint8)
        arr[:, :, 0] = np.clip(arr[:, :, 0].astype(np.float32) - shift, 0, 255).astype(np.uint8)
        arr[:, :, 1] = np.clip(arr[:, :, 1].astype(np.float32) + shift * 0.33, 0, 255).astype(np.uint8)

    # 7. Invert / Negative
    if invert_val > 0.5:
        arr[:, :, :3] = 255 - arr[:, :, :3]
