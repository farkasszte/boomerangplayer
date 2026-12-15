from unittest.mock import MagicMock
import pytest
from mixins.playback_mixin import PlaybackMixin


class _DummyTimer:
    def __init__(self, elapsed_ms=0):
        self._elapsed = elapsed_ms

    def elapsed(self):
        return self._elapsed

    def start(self):
        pass

    def stop(self):
        pass


class _DummyControl:
    def __init__(self, val=0):
        self._val = val

    def value(self):
        return self._val

    def currentIndex(self):
        return self._val

    def setText(self, _t):
        pass

    def setIcon(self, _i):
        pass


class _DummyPlayer(PlaybackMixin):
    def __init__(self, total_frames=10, loop_mode=3, speed=100, fps=30.0):
        self.total_frames = total_frames
        self.fps = fps
        self.cached_frame_dict = {i: b"jpg" for i in range(total_frames)}
        self.current_cache_index = 0
        self.isForward = True
        self.is_playing = True
        self.was_playing_before_cache_miss = False
        self.frame_accumulator = 0.0
        self.last_advance_ms = 0
        self.active_loop_start = 0
        self.active_loop_end = total_frames - 1
        self.needs_range_update = False
        self.userMutedIntent = False
        self.config = {'advance_playlist_after_loop': False}

        self.elapsedTimer = _DummyTimer(0)
        self.playbackTimer = _DummyTimer(0)
        self.speedSlider = _DummyControl(speed)
        self.loopCombo = _DummyControl(loop_mode)
        self.playButton = _DummyControl()
        self.currentTimeLabel = _DummyControl()
        self.loadingOverlay = MagicMock()
        self.mediaPlayer = MagicMock()
        self.audioOutput = MagicMock()
        self.extraction_thread = None

        self.update_pixmap_from_cache = MagicMock()
        self.check_sliding_window = MagicMock()
        self.sync_progress_bar = MagicMock()
        self.update_chronometer = MagicMock()
        self.update_play_icons = MagicMock()
        self.update_loop_frames_label = MagicMock()
        self.broadcast_sync_event = MagicMock()
        self.request_frame_extraction = MagicMock()

    def get_active_loop_range(self):
        return (self.active_loop_start, self.active_loop_end)


def test_advance_frame_ping_pong_bounces_both_ends():
    p = _DummyPlayer(total_frames=5, loop_mode=3, speed=100, fps=10.0)
    p.current_cache_index = 4
    p.elapsedTimer._elapsed = 100  # 1 frame at 10 fps
    p.advance_frame()
    assert p.isForward is False
    assert p.current_cache_index == 3
    p.audioOutput.setMuted.assert_called_with(True)

    p.current_cache_index = 0
    p.elapsedTimer._elapsed = 200
    p.advance_frame()
    assert p.isForward is True
    assert p.current_cache_index == 1


def test_advance_frame_forward_loop_wraps():
    p = _DummyPlayer(total_frames=5, loop_mode=1, speed=100, fps=10.0)
    p.current_cache_index = 4
    p.elapsedTimer._elapsed = 100
    p.advance_frame()
    assert p.isForward is True
    assert p.current_cache_index == 0


def test_advance_frame_backward_loop_wraps():
    p = _DummyPlayer(total_frames=5, loop_mode=2, speed=100, fps=10.0)
    p.isForward = False
    p.current_cache_index = 0
    p.elapsedTimer._elapsed = 100
    p.advance_frame()
    assert p.isForward is False
    assert p.current_cache_index == 4


def test_advance_frame_no_loop_stops_at_end():
    p = _DummyPlayer(total_frames=5, loop_mode=0, speed=100, fps=10.0)
    p.current_cache_index = 4
    p.elapsedTimer._elapsed = 100
    p.advance_frame()
    assert p.current_cache_index == 4
    assert p.is_playing is False


def test_advance_frame_cache_miss_holds_position_and_requests_extraction():
    p = _DummyPlayer(total_frames=10, loop_mode=1, speed=100, fps=10.0)
    del p.cached_frame_dict[3]
    p.current_cache_index = 2
    p.elapsedTimer._elapsed = 100
    p.advance_frame()
    assert p.current_cache_index == 2
    assert p.was_playing_before_cache_miss is True
    assert p.is_playing is False
    p.loadingOverlay.show.assert_called_once()
    p.request_frame_extraction.assert_called_once_with(3, force=True)


def test_seek_by_seconds_cache_hit_preserves_backward_direction():
    p = _DummyPlayer(total_frames=300, loop_mode=3, speed=100, fps=30.0)
    p.currentFilePath = "movie.mp4"
    p.isForward = False
    p.current_cache_index = 200

    p.seek_by_seconds(-5)
    assert p.current_cache_index == 50
    assert p.isForward is False
    p.update_pixmap_from_cache.assert_called_once()
    p.request_frame_extraction.assert_not_called()

    # Clamp at 0
    p.seek_by_seconds(-5)
    assert p.current_cache_index == 0


def test_seek_by_seconds_debounces_rapid_cache_misses():
    import sys
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import QObject
    app = QApplication.instance() or QApplication(sys.argv)

    class _QtDummyPlayer(QObject, PlaybackMixin):
        pass

    p = _QtDummyPlayer()
    p.total_frames = 10000
    p.fps = 30.0
    p.currentFilePath = "long_movie.mp4"
    p.cached_frame_dict = {0: b"jpg"}
    p.current_cache_index = 0
    p.isForward = True
    p.is_playing = True
    p.was_playing_before_cache_miss = False
    p.elapsedTimer = _DummyTimer(0)
    p.playbackTimer = _DummyTimer(0)
    p.speedSlider = _DummyControl(100)
    p.loopCombo = _DummyControl(0)
    p.playButton = _DummyControl()
    p.currentTimeLabel = _DummyControl()
    p.loadingOverlay = MagicMock()
    p.mediaPlayer = MagicMock()
    p.audioOutput = MagicMock()
    p.extraction_thread = None
    p.update_pixmap_from_cache = MagicMock()
    p.check_sliding_window = MagicMock()
    p.sync_progress_bar = MagicMock()
    p.update_chronometer = MagicMock()
    p.update_play_icons = MagicMock()
    p.broadcast_sync_event = MagicMock()
    p.request_frame_extraction = MagicMock()
    p.prune_distant_frames = MagicMock()

    # 3 rapid +5s taps -> only 1 extraction at +15s (frame 450)
    p.seek_by_seconds(5, debounce_ms=20)
    p.seek_by_seconds(5, debounce_ms=20)
    p.seek_by_seconds(5, debounce_ms=20)
    assert p.current_cache_index == 450
    p.request_frame_extraction.assert_not_called()

    p._commit_pending_seek()
    p.prune_distant_frames.assert_called_once_with(450)
    p.request_frame_extraction.assert_called_once_with(450, force=True)
    assert p.was_playing_before_cache_miss is True
