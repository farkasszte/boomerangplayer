"""CompareMixin — in-window Side-by-Side and Onion-Skin dual-video comparison."""

import logging
import os
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtGui import QImage, QPainter, QTransform
from translations import tr

logger = logging.getLogger("BoomerangPlayer")


class CompareMixin:
    """Provides Side-by-Side and Onion-Skin comparison against a second video or image."""

    def init_compare_state(self):
        self.compare_file_path = None
        self.compare_video_path = None
        self.compare_is_motion_photo = False
        self.compare_is_image = False
        self.compare_fps = 30.0
        self.compare_total_frames = 0
        self.compare_video_codec = None
        self.compare_is_hdr = False
        self.compare_color_transfer = ""
        self.compare_cached_frames = {}
        self.compare_decoded_cache = {}
        self.compare_temp_dir = None
        self.compare_probe_thread = None
        self.compare_extraction_thread = None
        self.compare_last_center = -1
        self.compare_last_rendered_key = None

        self.compare_mode = 'off'  # 'off', 'side_by_side', 'onion_skin'
        self.compare_opacity = 0.5
        self.compare_split_ratio = 1.0
        self.compare_frame_offset = 0

    def _cancel_compare_threads(self):
        if getattr(self, 'compare_probe_thread', None) is not None:
            try:
                self.compare_probe_thread.probe_finished.disconnect()
            except (TypeError, RuntimeError):
                pass
            if self.compare_probe_thread.isRunning():
                self.compare_probe_thread.cancel()
                self.compare_probe_thread.wait(300)
            self.compare_probe_thread = None

        if getattr(self, 'compare_extraction_thread', None) is not None:
            try:
                self.compare_extraction_thread.finished_extraction.disconnect()
            except (TypeError, RuntimeError):
                pass
            if self.compare_extraction_thread.isRunning():
                self.compare_extraction_thread.cancel()
                self.compare_extraction_thread.wait(300)
            self.compare_extraction_thread = None

    def cleanup_compare(self):
        self._cancel_compare_threads()
        if getattr(self, 'compare_temp_dir', None) and os.path.exists(self.compare_temp_dir):
            from core.cache_cleanup import safe_rmtree
            safe_rmtree(self.compare_temp_dir, retries=3, delay=0.1)
        self.compare_temp_dir = None
        self.compare_file_path = None
        self.compare_video_path = None
        self.compare_cached_frames = {}
        self.compare_decoded_cache = {}
        self.compare_total_frames = 0
        self.compare_last_center = -1
        self.compare_last_rendered_key = None
        if hasattr(self, 'comparePixmapItem') and self.comparePixmapItem is not None:
            self.comparePixmapItem.setImage(QImage())
            self.comparePixmapItem.hide()
        if hasattr(self, 'compareFileLabel') and self.compareFileLabel is not None:
            self.compareFileLabel.setText("—")

    def closeEvent(self, event):
        self.cleanup_compare()
        try:
            super().closeEvent(event)
        except AttributeError:
            pass

    def browse_comparison_video(self):
        from mixins.file_dialog import MediaFileDialog, VIDEO_EXTS, IMAGE_EXTS
        path = MediaFileDialog.get_open_file(
            self,
            getattr(self, 'config', {}),
            title=tr('compare_select_video'),
            filters=[
                (tr('all_media'), VIDEO_EXTS + IMAGE_EXTS),
                (tr('video_files'), VIDEO_EXTS),
                (tr('image_files'), IMAGE_EXTS),
            ],
        )
        if path:
            self.load_comparison_video(path)

    def load_comparison_video(self, file_path: str, async_probe: bool = True):
        if not file_path or not os.path.exists(file_path):
            return

        self.cleanup_compare()
        self.compare_file_path = file_path
        if hasattr(self, 'compareFileLabel') and self.compareFileLabel is not None:
            self.compareFileLabel.setText(os.path.basename(file_path))

        # Auto-switch from 'off' to 'side_by_side' when the user loads a comparison file
        if self.compare_mode == 'off':
            self.set_compare_mode('side_by_side')

        is_image = file_path.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tiff'))
        is_jpeg = is_image and file_path.lower().endswith(('.jpg', '.jpeg'))

        if is_image and not is_jpeg:
            self._finalize_compare_probe(file_path, {
                'is_motion_photo': False,
                'video_path': file_path,
                'is_image': True,
                'info': None,
            })
            return

        if async_probe:
            from workers.threads import MediaProbeThread
            self.compare_probe_thread = MediaProbeThread(
                file_path, check_motion_photo=is_jpeg, parent=self
            )
            self.compare_probe_thread.probe_finished.connect(self._on_compare_probe_finished)
            self.compare_probe_thread.start()
        else:
            from core.media_probe import probe_media_info, get_embedded_video_offset
            is_motion = False
            video_path = file_path
            if is_jpeg and get_embedded_video_offset(file_path) is not None:
                is_motion = True
            info = None if (is_image and not is_motion) else probe_media_info(video_path)
            self._finalize_compare_probe(file_path, {
                'is_motion_photo': is_motion,
                'video_path': video_path,
                'is_image': is_image and not is_motion,
                'info': info,
            })

    def _on_compare_probe_finished(self, file_path, result):
        if self.compare_probe_thread is not None:
            self.compare_probe_thread.wait(200)
            self.compare_probe_thread = None
        if file_path != self.compare_file_path:
            return
        self._finalize_compare_probe(file_path, result)

    def _finalize_compare_probe(self, file_path, result):
        if result.get('temp_dir'):
            self.compare_temp_dir = result['temp_dir']
        self.compare_is_motion_photo = bool(result.get('is_motion_photo', False))
        self.compare_video_path = result.get('video_path', file_path)
        self.compare_is_image = bool(result.get('is_image', False))

        if self.compare_is_image:
            self.compare_cached_frames = {0: file_path}
            self.compare_total_frames = 1
            self.compare_fps = 1.0
            self.update_compare_frame(fit_if_needed=True)
            return

        info = result.get('info') or {}
        self.compare_fps = float(info.get('fps', 30.0))
        self.compare_total_frames = max(1, int(info.get('nb_frames', 0)) + (1 if self.compare_is_motion_photo else 0))
        self.compare_video_codec = info.get('codec')
        self.compare_is_hdr = bool(info.get('is_hdr', False))
        self.compare_color_transfer = info.get('color_transfer', '')
        self.compare_cached_frames = {0: file_path} if self.compare_is_motion_photo else {}

        target_idx = self._get_target_compare_index()
        self.request_compare_extraction(target_idx, force=True)

    def _get_target_compare_index(self) -> int:
        if self.compare_is_image or self.compare_total_frames <= 1:
            return 0
        base = getattr(self, 'current_cache_index', 0)
        return max(0, min(self.compare_total_frames - 1, base + int(getattr(self, 'compare_frame_offset', 0))))

    def request_compare_extraction(self, center_frame: int, force: bool = False):
        if not self.compare_file_path or self.compare_is_image or self.compare_total_frames <= 0:
            return
        if self.compare_mode == 'off':
            return

        if self.compare_extraction_thread is not None and self.compare_extraction_thread.isRunning():
            t_start = getattr(self.compare_extraction_thread, 'player_start', -1)
            t_end = getattr(self.compare_extraction_thread, 'player_end', -1)
            if t_start <= center_frame <= t_end:
                return
            if force:
                try:
                    self.compare_extraction_thread.finished_extraction.disconnect()
                except (TypeError, RuntimeError):
                    pass
                self.compare_extraction_thread.cancel()
                self.compare_extraction_thread.wait(300)
                self.compare_extraction_thread = None
            else:
                return

        half_win = 90
        start_f = max(0, center_frame - 20)
        end_f = min(max(0, self.compare_total_frames - 1), center_frame + half_win)
        missing = [i for i in range(start_f, end_f + 1) if i not in self.compare_cached_frames]
        if not missing:
            self.compare_last_center = center_frame
            return

        actual_start = missing[0]
        actual_num = missing[-1] - missing[0] + 1
        start_number = None
        if self.compare_is_motion_photo:
            s_player = max(1, actual_start)
            e_player = actual_start + actual_num - 1
            if s_player > e_player:
                return
            actual_start = s_player - 1
            actual_num = e_player - s_player + 1
            start_number = s_player

        self.compare_last_center = center_frame
        from workers.threads import FrameExtractionThread
        cfg = getattr(self, 'config', {})
        self.compare_extraction_thread = FrameExtractionThread(
            self.compare_video_path or self.compare_file_path,
            actual_start,
            actual_num,
            self.compare_fps,
            None,
            self,
            gpu_enabled=cfg.get('gpu_acceleration', False),
            start_number=start_number,
            video_codec=self.compare_video_codec,
            qv_value=cfg.get('qv_value', 2),
            is_hdr=self.compare_is_hdr,
            color_transfer=self.compare_color_transfer,
        )
        self.compare_extraction_thread.player_start = start_f
        self.compare_extraction_thread.player_end = end_f
        self.compare_extraction_thread.finished_extraction.connect(self._on_compare_extraction_finished)
        self.compare_extraction_thread.start()

    def _on_compare_extraction_finished(self, frame_dict, _temp_dir, _start_frame, _num_frames):
        if self.compare_extraction_thread is not None:
            self.compare_extraction_thread.wait(200)
            self.compare_extraction_thread = None
        if not self.compare_file_path or not frame_dict:
            return

        merged = {**self.compare_cached_frames, **frame_dict}
        if self.compare_total_frames > 240:
            center = self._get_target_compare_index()
            for k in [k for k in merged if abs(k - center) > 160 and (not self.compare_is_motion_photo or k != 0)]:
                del merged[k]
        self.compare_cached_frames = merged
        self.update_compare_frame(fit_if_needed=True)

    def set_compare_mode(self, mode: str):
        if mode not in ('off', 'side_by_side', 'onion_skin'):
            mode = 'off'
        prev_mode = getattr(self, 'compare_mode', 'off')
        self.compare_mode = mode
        if hasattr(self, 'compareModeCombo') and self.compareModeCombo is not None:
            idx_map = {'off': 0, 'side_by_side': 1, 'onion_skin': 2}
            self.compareModeCombo.blockSignals(True)
            self.compareModeCombo.setCurrentIndex(idx_map[mode])
            self.compareModeCombo.blockSignals(False)
        if hasattr(self, '_sync_compare_controls_visibility'):
            self._sync_compare_controls_visibility()

        self.compare_last_rendered_key = None
        if mode != 'off' and self.compare_file_path and self.compare_total_frames > 0:
            target_idx = self._get_target_compare_index()
            if target_idx not in self.compare_cached_frames:
                self.request_compare_extraction(target_idx, force=True)
        self.update_compare_frame(fit_if_needed=(prev_mode != mode))

    def set_compare_opacity(self, pct: int):
        self.compare_opacity = max(0.0, min(1.0, pct / 100.0))
        self.compare_last_rendered_key = None
        self.update_compare_frame()

    def set_compare_split_ratio(self, pct: int):
        self.compare_split_ratio = max(0.05, min(1.0, pct / 100.0))
        self.compare_last_rendered_key = None
        self.update_compare_frame()

    def set_compare_frame_offset(self, offset: int):
        self.compare_frame_offset = int(offset)
        self.compare_last_rendered_key = None
        target_idx = self._get_target_compare_index()
        if target_idx not in self.compare_cached_frames:
            self.request_compare_extraction(target_idx, force=True)
        self.update_compare_frame()

    def _get_compare_qimage(self, idx: int) -> QImage:
        if idx in self.compare_decoded_cache:
            return self.compare_decoded_cache[idx]
        data = self.compare_cached_frames.get(idx)
        if data is None:
            return QImage()
        img = QImage()
        if isinstance(data, bytes):
            img.loadFromData(data)
        elif isinstance(data, str):
            img.load(data)
        if not img.isNull():
            self.compare_decoded_cache[idx] = img
            while len(self.compare_decoded_cache) > 32:
                farthest = max(self.compare_decoded_cache.keys(), key=lambda k: abs(k - idx))
                del self.compare_decoded_cache[farthest]
        return img

    def update_compare_frame(self, fit_if_needed: bool = False):
        item = getattr(self, 'comparePixmapItem', None)
        primary_item = getattr(self, 'pixmapItem', None)
        if item is None or primary_item is None:
            return

        if self.compare_mode == 'off' or not self.compare_file_path or not primary_item.hasFrame():
            was_visible = item.isVisible()
            item.hide()
            if was_visible and fit_if_needed and hasattr(self, 'fit_view_to_frame'):
                self.fit_view_to_frame()
            return

        target_idx = self._get_target_compare_index()
        if target_idx not in self.compare_cached_frames and not self.compare_is_image:
            self.request_compare_extraction(target_idx)
            return

        if not self.compare_is_image and abs(target_idx - self.compare_last_center) > 25:
            self.request_compare_extraction(target_idx)

        comp_img = self._get_compare_qimage(target_idx)
        if comp_img.isNull():
            return

        p_size = primary_item.frameSize()
        pw, ph = p_size.width(), p_size.height()
        if pw <= 0 or ph <= 0:
            return

        gpu_enabled = bool(getattr(self, 'config', {}).get('gpu_acceleration', False))
        item.gpu_enabled = gpu_enabled

        render_key = (
            self.compare_mode,
            target_idx,
            pw,
            ph,
            round(self.compare_opacity, 3),
            round(self.compare_split_ratio, 3),
            int(getattr(self, 'rotationAngle', 0)) % 360,
            bool(getattr(self, 'isMirrored', False)),
            bool(getattr(self, 'isMirroredVertical', False)),
        )

        if self.compare_mode == 'onion_skin':
            if render_key != self.compare_last_rendered_key:
                scaled = comp_img.scaled(
                    pw, ph, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                canvas = QImage(pw, ph, QImage.Format.Format_RGBA8888)
                canvas.fill(Qt.GlobalColor.transparent)
                painter = QPainter(canvas)
                dx = (pw - scaled.width()) // 2
                dy = (ph - scaled.height()) // 2
                painter.drawImage(dx, dy, scaled)
                painter.end()

                if self.compare_split_ratio < 1.0:
                    cut_w = max(1, min(pw, int(round(pw * self.compare_split_ratio))))
                    canvas = canvas.copy(0, 0, cut_w, ph)

                item.setImage(canvas)
                self.compare_last_rendered_key = render_key

            item.setTransform(primary_item.transform())
            item.setPos(0.0, 0.0)
            item.setOpacity(self.compare_opacity)
            item.show()
            if fit_if_needed and hasattr(self, 'fit_view_to_frame'):
                self.fit_view_to_frame()

        elif self.compare_mode == 'side_by_side':
            if render_key != self.compare_last_rendered_key:
                # Apply the same rotation/mirror as the primary frame so both views align cleanly
                t_img = comp_img
                tr_xform = QTransform()
                if getattr(self, 'isMirrored', False):
                    tr_xform.scale(-1, 1)
                if getattr(self, 'isMirroredVertical', False):
                    tr_xform.scale(1, -1)
                angle = int(getattr(self, 'rotationAngle', 0)) % 360
                if angle != 0:
                    tr_xform.rotate(angle)
                if not tr_xform.isIdentity():
                    t_img = t_img.transformed(tr_xform, Qt.TransformationMode.SmoothTransformation)

                p_rect = primary_item.sceneBoundingRect()
                target_h = max(1, int(round(p_rect.height())))
                scaled = t_img.scaledToHeight(target_h, Qt.TransformationMode.SmoothTransformation)
                item.setImage(scaled)
                self.compare_last_rendered_key = render_key

            p_rect = primary_item.sceneBoundingRect()
            item.setTransform(QTransform())
            item.setPos(p_rect.right() + 16.0, p_rect.top())
            item.setOpacity(1.0)
            item.show()
            if fit_if_needed and hasattr(self, 'fit_view_to_frame'):
                self.fit_view_to_frame()
