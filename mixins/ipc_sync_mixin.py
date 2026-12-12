"""
IPCSyncMixin — Multi-Instance Peer-to-Peer Playback Synchronization using UDP local sockets.
"""

import uuid
import json
from PyQt6.QtCore import Qt
from PyQt6.QtNetwork import QUdpSocket, QHostAddress


class IPCSyncMixin:
    DEFAULT_SYNC_PORT = 28357
    DEFAULT_SYNC_GROUP = "239.255.43.21"

    def init_ipc_sync(self):
        self.sync_instance_id = uuid.uuid4().hex
        self.sync_offset = None
        self._block_broadcast = False
        self.ipc_sync_ok = False
        self.ipc_sync_error = ""
        self.udp_socket = None
        self._bind_ipc_socket()

    def _get_sync_endpoint(self):
        cfg = getattr(self, 'config', None) or {}
        try:
            port = int(cfg.get('ipc_sync_port', self.DEFAULT_SYNC_PORT))
        except (TypeError, ValueError):
            port = self.DEFAULT_SYNC_PORT
        port = max(1024, min(65535, port))
        group = str(cfg.get('ipc_sync_group', self.DEFAULT_SYNC_GROUP) or self.DEFAULT_SYNC_GROUP)
        return group, port

    def _bind_ipc_socket(self):
        import logging
        log = logging.getLogger("BoomerangPlayer")

        if getattr(self, 'udp_socket', None) is not None:
            try:
                self.udp_socket.readyRead.disconnect()
            except (TypeError, RuntimeError):
                pass
            try:
                if hasattr(self, 'multicast_group'):
                    self.udp_socket.leaveMulticastGroup(self.multicast_group)
                self.udp_socket.close()
                self.udp_socket.deleteLater()
            except Exception:
                pass
            self.udp_socket = None

        group_str, port = self._get_sync_endpoint()
        self.ipc_sync_port = port
        self.multicast_group = QHostAddress(group_str)

        sock = QUdpSocket(self)
        self.udp_socket = sock

        bound = sock.bind(
            QHostAddress(QHostAddress.SpecialAddress.AnyIPv4),
            port,
            QUdpSocket.BindFlag.ShareAddress | QUdpSocket.BindFlag.ReuseAddressHint,
        )
        if not bound:
            self.ipc_sync_ok = False
            self.ipc_sync_error = sock.errorString() or f"Failed to bind UDP port {port}"
            log.warning(f"[IPCSync] {self.ipc_sync_error}")
            if hasattr(self, 'update_sync_lock_button_style'):
                self.update_sync_lock_button_style()
            return False

        joined = sock.joinMulticastGroup(self.multicast_group)
        if not joined:
            self.ipc_sync_ok = False
            self.ipc_sync_error = sock.errorString() or f"Failed to join multicast group {group_str}"
            log.warning(f"[IPCSync] {self.ipc_sync_error}")
        else:
            self.ipc_sync_ok = True
            self.ipc_sync_error = ""
            log.info(
                f"[IPCSync] Bound UDP socket and joined multicast {group_str} "
                f"on port {port}. Instance ID: {self.sync_instance_id}"
            )

        sock.readyRead.connect(self.handle_incoming_sync)
        if hasattr(self, 'update_sync_lock_button_style'):
            self.update_sync_lock_button_style()
        return self.ipc_sync_ok

    def reinit_ipc_sync(self, port=None, group=None):
        """Re-bind the UDP sync socket on a new port/channel and reset sync offset."""
        cfg = getattr(self, 'config', None)
        if cfg is not None:
            if port is not None:
                cfg['ipc_sync_port'] = int(port)
            if group is not None:
                cfg['ipc_sync_group'] = str(group)
        self.sync_offset = None
        return self._bind_ipc_socket()

    def broadcast_sync_event(self, action, value=None):
        if (
            not getattr(self, 'isSyncLocked', False)
            or getattr(self, '_block_broadcast', False)
            or not getattr(self, 'udp_socket', None)
            or not getattr(self, 'ipc_sync_ok', True)
        ):
            return

        payload = {
            "sender_id": self.sync_instance_id,
            "action": action,
            "value": value,
            "frame": getattr(self, 'current_cache_index', 0)
        }

        data = json.dumps(payload).encode('utf-8')
        _, port = self._get_sync_endpoint()
        self.udp_socket.writeDatagram(data, self.multicast_group, port)

    def force_frame_sync_broadcast(self):
        if not getattr(self, 'ipc_sync_ok', True):
            return
        self.sync_offset = 0

        payload = {
            "sender_id": self.sync_instance_id,
            "action": "force_frame_sync",
            "value": None,
            "frame": getattr(self, 'current_cache_index', 0)
        }

        data = json.dumps(payload).encode('utf-8')

        if hasattr(self, 'multicast_group') and getattr(self, 'udp_socket', None):
            _, port = self._get_sync_endpoint()
            self.udp_socket.writeDatagram(data, self.multicast_group, port)
            import logging
            logging.getLogger("BoomerangPlayer").info(f"[IPCSync] Broadcasted force_frame_sync at frame: {payload['frame']}")

    def handle_incoming_sync(self):
        while self.udp_socket.hasPendingDatagrams():
            size = self.udp_socket.pendingDatagramSize()
            if size > 8192 or size < 2:
                # Discard oversized or malformed datagrams
                self.udp_socket.readDatagram(size)
                continue

            datagram, host, port = self.udp_socket.readDatagram(size)
            
            try:
                payload = json.loads(datagram.decode('utf-8'))
                if not isinstance(payload, dict):
                    raise ValueError("Datagram payload is not a JSON object")
            except Exception as e:
                import logging
                logging.getLogger("BoomerangPlayer").error(f"[IPCSync] Error decoding UDP datagram: {e}")
                continue
                
            sender_id = payload.get("sender_id")
            action = payload.get("action")
            value = payload.get("value")
            remote_frame = payload.get("frame", 0)

            # Schema validation
            if not isinstance(sender_id, str) or not isinstance(action, str) or not isinstance(remote_frame, (int, float)):
                continue
                
            # 1. Ignore own echoed packets
            if sender_id == self.sync_instance_id:
                continue
                
            # 2. Ignore if sync lock is disabled locally
            if not getattr(self, 'isSyncLocked', False):
                continue
                
            # Block broadcast loop recursion
            self._block_broadcast = True
            
            try:
                # 3. Synchronize Offset on seek/play/sync_state/sync_reply
                if action in ["sync_state", "sync_reply"]:
                    self.sync_offset = getattr(self, 'current_cache_index', 0) - remote_frame
                    import logging
                    logging.getLogger("BoomerangPlayer").info(f"[IPCSync] Offset synchronized via {action} to: {self.sync_offset} frames relative to remote")
                elif action in ["seek", "play"] and self.sync_offset is None:
                    self.sync_offset = getattr(self, 'current_cache_index', 0) - remote_frame
                    import logging
                    logging.getLogger("BoomerangPlayer").info(f"[IPCSync] Offset synchronized via {action} to: {self.sync_offset} frames relative to remote")

                if action == "sync_state":
                    # Send our state back so the sender can establish theirs
                    self._block_broadcast = False
                    try:
                        self.broadcast_sync_event("sync_reply", None)
                    finally:
                        self._block_broadcast = True

                elif action == "sync_reply":
                    # Already synchronized offset above
                    pass

                elif action == "play":
                    if value:
                        speed = value.get("speed", 100)
                        if hasattr(self, 'speedSlider'):
                            self.speedSlider.setValue(speed)
                        
                        is_forward = value.get("isForward", True)
                        self.isForward = is_forward

                    # Align seek position before playing
                    if self.sync_offset is not None and hasattr(self, 'total_frames') and self.total_frames > 0:
                        target_frame = remote_frame + self.sync_offset
                        target_frame = max(0, min(self.total_frames - 1, target_frame))
                        
                        if target_frame != self.current_cache_index:
                            
                            self.set_position(target_frame)

                    
                    self._start_playback()

                elif action == "pause":
                    
                    self.stop_playback()

                elif action == "step":
                    if value is not None:
                        
                        self.step_frame(int(value))

                elif action == "seek":
                    if self.sync_offset is not None and hasattr(self, 'total_frames') and self.total_frames > 0:
                        target_frame = remote_frame + self.sync_offset
                        target_frame = max(0, min(self.total_frames - 1, target_frame))
                        
                        if target_frame != self.current_cache_index:
                            
                            self.set_position(target_frame)

                elif action == "speed":
                    if value is not None and hasattr(self, 'speedSlider'):
                        self.speedSlider.setValue(int(value))

                elif action == "force_frame_sync":
                    self.sync_offset = 0
                    if hasattr(self, 'total_frames') and self.total_frames > 0:
                        target_frame = max(0, min(self.total_frames - 1, remote_frame))
                        
                        if target_frame != self.current_cache_index:
                            
                            self.set_position(target_frame)

            except Exception as e:
                import logging
                logging.getLogger("BoomerangPlayer").error(f"[IPCSync] Error processing action {action}: {e}")
            finally:
                self._block_broadcast = False
