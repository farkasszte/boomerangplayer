"""Configuration and per-file marker persistence helpers."""

import copy
import json
import logging
import os
from PyQt6.QtCore import Qt

from core.paths import get_base_path

logger = logging.getLogger("BoomerangPlayer")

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
        'sub_delay_plus': Qt.Key.Key_BracketRight,
        'seek_back_5s': Qt.Key.Key_Left,
        'seek_forward_5s': Qt.Key.Key_Right,
    },
    'palette': ['#000000', '#FFFFFF', '#FF0000', '#FFFF00', '#00FF00', '#0000FF'],
    'active_color_index': 2,  # Default to Red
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
    'prefetch_chunk_idx': 0,
    'seek_step_seconds': 5,
    'ipc_sync_port': 28357,
    'ipc_sync_group': '239.255.43.21',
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
        if k not in data:
            continue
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
        elif k in (
            'speed_locked', 'inverse_text', 'audio_eq_enabled', 'enable_subtitles',
            'subtitle_outline_enabled', 'advance_playlist_after_loop',
            'gpu_acceleration', 'show_filenames', 'show_thumbnails'
        ):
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
                valid_colors = [c.upper() for c in val if isinstance(c, str) and c.startswith('#')]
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
        elif k in ('subtitle_font_family', 'audio_eq_preset', 'audio_device', 'default_folder', 'detected_hwaccel', 'ipc_sync_group'):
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
        elif k == 'ipc_sync_port':
            try:
                validated[k] = max(1024, min(65535, int(val)))
            except (ValueError, TypeError):
                pass
        elif k == 'seek_step_seconds':
            try:
                validated[k] = max(1, min(10, int(val)))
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
