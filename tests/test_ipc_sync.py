import json
import sys
from unittest.mock import MagicMock
from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QApplication
from mixins.ipc_sync_mixin import IPCSyncMixin

app = QApplication.instance() or QApplication(sys.argv)


class _DummySlider:
    def __init__(self):
        self.val = 100

    def setValue(self, v):
        self.val = v


class _DummyIPC(QObject, IPCSyncMixin):
    def __init__(self, port=28399):
        super().__init__()
        self.config = {'ipc_sync_port': port, 'ipc_sync_group': '239.255.43.21'}
        self.isSyncLocked = True
        self.total_frames = 100
        self.current_cache_index = 25
        self.isForward = True
        self.speedSlider = _DummySlider()
        self.set_position = MagicMock()
        self._start_playback = MagicMock()
        self.stop_playback = MagicMock()
        self.step_frame = MagicMock()
        self.init_ipc_sync()


def _feed_datagram(target: _DummyIPC, payload):
    raw = json.dumps(payload).encode('utf-8')
    fake_sock = MagicMock()
    fake_sock.hasPendingDatagrams.side_effect = [True, False]
    fake_sock.pendingDatagramSize.return_value = len(raw)
    fake_sock.readDatagram.return_value = (raw, None, 0)
    target.udp_socket = fake_sock
    target.handle_incoming_sync()


def test_ipc_sync_init_and_channel_reinit():
    node = _DummyIPC(port=28391)
    try:
        assert node.ipc_sync_ok is True
        assert node.ipc_sync_port == 28391
        assert node.reinit_ipc_sync(port=28392) is True
        assert node.ipc_sync_port == 28392
        assert node.sync_offset is None
    finally:
        if node.udp_socket:
            node.udp_socket.close()


def test_ipc_sync_ignores_own_echo_and_bad_schema():
    node = _DummyIPC(port=28393)
    try:
        _feed_datagram(node, {"sender_id": node.sync_instance_id, "action": "pause", "frame": 10})
        node.stop_playback.assert_not_called()

        _feed_datagram(node, {"sender_id": 123, "action": "pause", "frame": 10})
        node.stop_playback.assert_not_called()
    finally:
        if node.udp_socket:
            node.udp_socket.close()


def test_ipc_sync_offset_and_seek_play_force_sync():
    node = _DummyIPC(port=28394)
    try:
        # Local is at 25, remote at 10 -> offset should be +15
        _feed_datagram(node, {"sender_id": "peer-1", "action": "sync_reply", "frame": 10})
        assert node.sync_offset == 15

        # Peer seeks to 20 -> local should seek to 20 + 15 = 35
        _feed_datagram(node, {"sender_id": "peer-1", "action": "seek", "frame": 20})
        node.set_position.assert_called_with(35)

        # Peer sends play -> updates speed/direction, seeks to 30 + 15 = 45, starts playback
        _feed_datagram(node, {
            "sender_id": "peer-1",
            "action": "play",
            "frame": 30,
            "value": {"speed": 150, "isForward": False},
        })
        assert node.speedSlider.val == 150
        assert node.isForward is False
        node.set_position.assert_called_with(45)
        node._start_playback.assert_called_once()

        # Force frame sync resets offset to 0 and aligns directly to remote frame 12
        _feed_datagram(node, {"sender_id": "peer-1", "action": "force_frame_sync", "frame": 12})
        assert node.sync_offset == 0
        node.set_position.assert_called_with(12)
    finally:
        if node.udp_socket:
            node.udp_socket.close()
