"""Adapter around QMediaPlayer for chunk-offset seeking without monkeypatching Qt objects."""

from PyQt6 import sip
from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QMediaPlayer


class MediaPlayerAdapter(QObject):
    """Wraps QMediaPlayer and delegates chunk-offset position translation to an optional handler."""

    durationChanged = pyqtSignal(int)
    playbackStateChanged = pyqtSignal(object)
    mediaStatusChanged = pyqtSignal(object)
    metaDataChanged = pyqtSignal()
    errorOccurred = pyqtSignal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._position_handler = None
        self._player = None
        self._audio_output = None
        self._create_player()

    def set_position_handler(self, handler):
        """Attach an object providing ``custom_set_position(ms)`` and ``custom_position()``."""
        self._position_handler = handler

    @property
    def raw_player(self) -> QMediaPlayer:
        return self._player

    def _create_player(self):
        player = QMediaPlayer()
        player.setPitchCompensation(True)
        if self._audio_output is not None:
            player.setAudioOutput(self._audio_output)
        player.durationChanged.connect(self.durationChanged.emit)
        player.playbackStateChanged.connect(self.playbackStateChanged.emit)
        player.mediaStatusChanged.connect(self.mediaStatusChanged.emit)
        player.metaDataChanged.connect(self.metaDataChanged.emit)
        player.errorOccurred.connect(self.errorOccurred.emit)
        self._player = player

    def recreate_player(self, audio_output=None):
        """Destroy the underlying QMediaPlayer to release OS file locks and create a fresh one."""
        if audio_output is not None:
            self._audio_output = audio_output
        if self._player is not None:
            try:
                self._player.stop()
                self._player.setSource(QUrl())
                self._player.disconnect()
                if not sip.isdeleted(self._player):
                    sip.delete(self._player)
            except Exception:
                pass
            self._player = None
        self._create_player()

    # ---- Position methods (chunk-aware when handler is attached) ---- #

    def raw_set_position(self, pos_ms: int):
        self._player.setPosition(int(pos_ms))

    def raw_position(self) -> int:
        return self._player.position()

    def setPosition(self, pos_ms: int):
        if self._position_handler is not None and hasattr(self._position_handler, 'custom_set_position'):
            self._position_handler.custom_set_position(pos_ms)
        else:
            self._player.setPosition(int(pos_ms))

    def position(self) -> int:
        if self._position_handler is not None and hasattr(self._position_handler, 'custom_position'):
            return self._position_handler.custom_position()
        return self._player.position()

    # ---- Standard QMediaPlayer delegations ---- #

    def setAudioOutput(self, output):
        self._audio_output = output
        self._player.setAudioOutput(output)

    def setPitchCompensation(self, enabled: bool):
        self._player.setPitchCompensation(enabled)

    def setSource(self, url: QUrl):
        self._player.setSource(url)

    def source(self) -> QUrl:
        return self._player.source()

    def play(self):
        self._player.play()

    def pause(self):
        self._player.pause()

    def stop(self):
        self._player.stop()

    def setPlaybackRate(self, rate: float):
        self._player.setPlaybackRate(rate)

    def playbackRate(self) -> float:
        return self._player.playbackRate()

    def playbackState(self):
        return self._player.playbackState()

    def mediaStatus(self):
        return self._player.mediaStatus()

    def duration(self) -> int:
        return self._player.duration()

    def audioTracks(self):
        return self._player.audioTracks()

    def activeAudioTrack(self) -> int:
        return self._player.activeAudioTrack()

    def setActiveAudioTrack(self, index: int):
        self._player.setActiveAudioTrack(index)

    def error(self):
        return self._player.error()

    def errorString(self) -> str:
        return self._player.errorString()
