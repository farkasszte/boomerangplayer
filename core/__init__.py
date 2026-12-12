"""Core utility submodules for Boomerang Player."""

from core.paths import (
    get_base_path,
    get_resource_path,
    get_ffmpeg_path,
    get_ffprobe_path,
    check_media_tools_available,
)
from core.config_store import (
    DEFAULT_CONFIG,
    get_config_path,
    get_markers_path,
    validate_config,
    load_config,
    save_config,
    load_markers,
    save_markers,
)
from core.cache_cleanup import (
    cleanup_nvidia_dxcache,
    cleanup_old_mem_cache,
    safe_rmtree,
    mark_temp_dir_owner,
    is_temp_dir_owned_by_running_process,
)
from core.win32_utils import (
    get_system_volume_control,
    send_to_recycle_bin,
)
from core.subtitles import (
    clean_subtitle_text,
    parse_subtitle_file,
    time_to_ms,
    parse_srt,
    parse_vtt,
    parse_sub,
    parse_ass,
    get_embedded_subtitles_info,
    extract_embedded_subtitle,
)
from core.media_probe import (
    detect_best_hwaccel_async,
    get_embedded_video_offset,
    probe_media_info,
)
from core.formatting import (
    format_time,
    format_chrono_time,
    qt_message_handler,
    log_debug,
    apply_software_adjustments,
)

__all__ = [
    "get_base_path",
    "get_resource_path",
    "get_ffmpeg_path",
    "get_ffprobe_path",
    "check_media_tools_available",
    "DEFAULT_CONFIG",
    "get_config_path",
    "get_markers_path",
    "validate_config",
    "load_config",
    "save_config",
    "load_markers",
    "save_markers",
    "cleanup_nvidia_dxcache",
    "cleanup_old_mem_cache",
    "safe_rmtree",
    "mark_temp_dir_owner",
    "is_temp_dir_owned_by_running_process",
    "get_system_volume_control",
    "send_to_recycle_bin",
    "clean_subtitle_text",
    "parse_subtitle_file",
    "time_to_ms",
    "parse_srt",
    "parse_vtt",
    "parse_sub",
    "parse_ass",
    "get_embedded_subtitles_info",
    "extract_embedded_subtitle",
    "detect_best_hwaccel_async",
    "get_embedded_video_offset",
    "probe_media_info",
    "format_time",
    "format_chrono_time",
    "qt_message_handler",
    "log_debug",
    "apply_software_adjustments",
]
