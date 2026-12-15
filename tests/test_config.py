import pytest
from utils import DEFAULT_CONFIG, validate_config

def test_validate_config_empty():
    validated = validate_config({})
    assert validated == DEFAULT_CONFIG

def test_validate_config_valid():
    custom = {
        'language': 'hu',
        'accent_color': '#ff0000',
        'panel_opacity': 85,
        'speed_locked': True,
        'subtitle_outline_width': 3,
        'gpu_acceleration': False,
        'cache_window': 1200,
        'show_thumbnails': False,
        'show_filenames': True,
        'thumbnail_size_index': 2,
        'qv_value': 3
    }
    validated = validate_config(custom)
    assert validated['language'] == 'hu'
    assert validated['accent_color'] == '#FF0000'
    assert validated['panel_opacity'] == 85
    assert validated['speed_locked'] is True
    assert validated['subtitle_outline_width'] == 3
    assert validated['gpu_acceleration'] is False
    assert validated['cache_window'] == 1200
    assert validated['show_thumbnails'] is False
    assert validated['show_filenames'] is True
    assert validated['thumbnail_size_index'] == 2
    assert validated['qv_value'] == 3

def test_validate_config_invalid_types():
    custom = {
        'language': 123,
        'accent_color': 'blue',
        'panel_opacity': 150,
        'subtitle_outline_width': 'abc',
        'gpu_acceleration': 'not_bool',
        'cache_window': 'not_int'
    }
    validated = validate_config(custom)
    assert validated['language'] == DEFAULT_CONFIG['language']
    assert validated['accent_color'] == DEFAULT_CONFIG['accent_color']
    assert validated['panel_opacity'] == 100
    assert validated['subtitle_outline_width'] == DEFAULT_CONFIG['subtitle_outline_width']
    assert validated['gpu_acceleration'] == DEFAULT_CONFIG['gpu_acceleration']
    assert validated['cache_window'] == DEFAULT_CONFIG['cache_window']

def test_validate_config_deepcopy_isolation():
    initial_pause_key = DEFAULT_CONFIG['shortcuts']['play_pause']
    initial_palette_len = len(DEFAULT_CONFIG['palette'])
    
    validated = validate_config({'shortcuts': {'play_pause': 9999}})
    assert validated['shortcuts']['play_pause'] == 9999
    # Ensure global DEFAULT_CONFIG was not mutated
    assert DEFAULT_CONFIG['shortcuts']['play_pause'] == initial_pause_key

    # Mutate nested lists on validated result
    validated['palette'].append('#ABCDEF')
    assert len(DEFAULT_CONFIG['palette']) == initial_palette_len


def test_validate_config_seek_step_seconds_bounds():
    assert validate_config({})['seek_step_seconds'] == 5
    assert validate_config({'seek_step_seconds': 8})['seek_step_seconds'] == 8
    assert validate_config({'seek_step_seconds': 0})['seek_step_seconds'] == 1
    assert validate_config({'seek_step_seconds': 99})['seek_step_seconds'] == 10
    assert validate_config({'seek_step_seconds': 'bad'})['seek_step_seconds'] == 5
