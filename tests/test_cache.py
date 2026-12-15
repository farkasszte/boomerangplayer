import pytest
from mixins.cache_mixin import CacheMixin

class DummyPlayer(CacheMixin):
    def __init__(self):
        self.config = {}
        self.cache_window_half = 50
        self.total_frames = 1000
        self.isForward = True

def test_calculate_prefetch_bounds_divisor_1():
    player = DummyPlayer()
    player.config['prefetch_chunk_idx'] = 0  # divisor = 1
    start, end, chunk = player._calculate_prefetch_bounds(500)
    assert chunk == 100
    assert start == 450
    assert end == 550

def test_calculate_prefetch_bounds_forward():
    player = DummyPlayer()
    player.config['prefetch_chunk_idx'] = 1  # divisor = 2
    start, end, chunk = player._calculate_prefetch_bounds(500)
    assert chunk == 50
    assert start == 493
    assert end == 543

def test_calculate_prefetch_bounds_backward():
    player = DummyPlayer()
    player.config['prefetch_chunk_idx'] = 1  # divisor = 2
    player.isForward = False
    start, end, chunk = player._calculate_prefetch_bounds(500)
    assert chunk == 50
    assert start == 457
    assert end == 507


def test_select_contiguous_missing_span_avoids_cached_gaps():
    missing = [10, 11, 12, 500, 501, 502, 503]
    start, count = CacheMixin._select_contiguous_missing_span(missing, 502)
    assert (start, count) == (500, 4)


def test_prune_distant_frames_evicts_far_entries_on_long_video():
    player = DummyPlayer()
    player.total_frames = 50000
    player.cache_window_half = 100
    player.is_motion_photo = True
    player.cached_frame_dict = {0: b"mp", 5: b"old", 1000: b"keep", 1050: b"keep2", 5000: b"far"}
    player._decoded_image_cache = {5: "img", 1000: "img2", 5000: "img3"}

    player.prune_distant_frames(1000)

    assert 0 in player.cached_frame_dict
    assert 1000 in player.cached_frame_dict
    assert 1050 in player.cached_frame_dict
    assert 5 not in player.cached_frame_dict
    assert 5000 not in player.cached_frame_dict
    assert list(player._decoded_image_cache.keys()) == [1000]
