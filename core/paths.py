"""Path resolution and FFmpeg/FFprobe availability helpers."""

import os
import shutil
import sys


_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_base_path():
    """Return the directory where the application is located (next to .exe if bundled)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return _PROJECT_ROOT


def get_resource_path(relative_path):
    """Return absolute path to a resource, working both in dev and PyInstaller bundles."""
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = _PROJECT_ROOT
    return os.path.join(base_path, relative_path)


def _resolve_binary(name):
    exe_name = f"{name}.exe" if os.name == 'nt' else name
    bundled = get_resource_path(exe_name)
    if os.path.exists(bundled):
        return os.path.normpath(bundled)
    local = os.path.join(_PROJECT_ROOT, exe_name)
    if os.path.exists(local):
        return os.path.normpath(local)
    return name


def get_ffmpeg_path():
    """Resolve the path to the ffmpeg binary."""
    return _resolve_binary("ffmpeg")


def get_ffprobe_path():
    """Resolve the path to the ffprobe binary."""
    return _resolve_binary("ffprobe")


def check_media_tools_available():
    """Check whether both ffmpeg and ffprobe executables are reachable.

    Returns a tuple ``(ffmpeg_ok, ffprobe_ok)``.
    """
    def _is_available(resolved, fallback_name):
        if os.path.isabs(resolved):
            return os.path.isfile(resolved)
        return shutil.which(resolved) is not None or shutil.which(fallback_name) is not None

    return (
        _is_available(get_ffmpeg_path(), "ffmpeg"),
        _is_available(get_ffprobe_path(), "ffprobe"),
    )
