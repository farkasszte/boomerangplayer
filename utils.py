"""Backward-compatible facade re-exporting core utility modules."""

import logging

VERSION = "5.4"
logger = logging.getLogger("BoomerangPlayer")

from core.paths import (  # noqa: E402, F401
    get_base_path,
    get_resource_path,
    get_ffmpeg_path,
    get_ffprobe_path,
    check_media_tools_available,
)
from core.config_store import (  # noqa: E402, F401
    DEFAULT_CONFIG,
    get_config_path,
    get_markers_path,
    validate_config,
    load_config,
    save_config,
    load_markers,
    save_markers,
)
from core.cache_cleanup import (  # noqa: E402, F401
    cleanup_nvidia_dxcache,
    cleanup_old_mem_cache,
    safe_rmtree,
    mark_temp_dir_owner,
    is_temp_dir_owned_by_running_process,
)
from core.win32_utils import (  # noqa: E402, F401
    get_system_volume_control,
    send_to_recycle_bin,
)
from core.subtitles import (  # noqa: E402, F401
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
from core.media_probe import (  # noqa: E402, F401
    detect_best_hwaccel_async,
    get_embedded_video_offset,
    probe_media_info,
)
from core.formatting import (  # noqa: E402, F401
    format_time,
    format_chrono_time,
    qt_message_handler,
    log_debug,
    apply_software_adjustments,
)
