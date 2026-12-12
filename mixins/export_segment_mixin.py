"""
ExportSegmentMixin — save/export loop segment of the video.
"""

import os
import subprocess
from PyQt6.QtWidgets import QDialog
from PyQt6.QtGui import QImage
from PyQt6.QtCore import Qt
from translations import tr
from utils import mark_temp_dir_owner
from components.marker_dialogs import SaveLoopOptionsDialog
from mixins.file_dialog import MediaFileDialog
from utils import get_resource_path, apply_software_adjustments
from workers.threads import ProcessMonitorThread
from workers.export_worker import AnnotatedLoopExportThread, build_encode_args, build_atempo_filters, build_loop_ffmpeg_cmd

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QMainWindow, QSlider
    from config import Configuration
    ExportSegmentMixinBase = QMainWindow
else:
    ExportSegmentMixinBase = object


class ExportSegmentMixin(ExportSegmentMixinBase):
    if TYPE_CHECKING:
        current_cache_index: int
        cached_frame_dict: dict
        fps: float
        speedSlider: QSlider
        brightnessSlider: QSlider
        contrastSlider: QSlider
        gammaSlider: QSlider
        saturationSlider: QSlider
        hueSlider: QSlider
        tempSlider: QSlider
        exposureSlider: QSlider
        sharpenSlider: QSlider
        blurSlider: QSlider
        invertButton: any
        view: any
        pixmapItem: any
        currentFilePath: str | None
        currentVideoPath: str | None
        total_frames: int
        progressBar: any
        isMirrored: bool
        isMirroredVertical: bool
        rotationAngle: int
        is_motion_photo: bool
        
        get_active_loop_range: callable
        update_pixmap_from_cache: callable
        _get_adj_lut: callable

    def save_loop_segment(self):
        if not self.currentFilePath:
            return

        dialog = SaveLoopOptionsDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        is_lossless = dialog.modeCombo.currentIndex() == 0
        fmt_text = dialog.formatCombo.currentText()
        codec_idx = dialog.codecCombo.currentIndex()
        if codec_idx == 0:
            codec_lib = "libx264"
        elif codec_idx == 1:
            codec_lib = "libx265"
        else:
            codec_lib = getattr(dialog, 'av1_encoder', "libx264")
        quality_val = dialog.qualitySlider.value()
        scale_idx = dialog.scaleCombo.currentIndex()
        include_drawings = dialog.drawingsCheckbox.isChecked()
        apply_adjustments = dialog.adjustmentsCheckbox.isChecked()
        apply_speed = dialog.speedCheckbox.isChecked()
        mute_audio = dialog.muteCheckbox.isChecked()

        input_file = getattr(self, 'currentVideoPath', self.currentFilePath)
        is_motion = getattr(self, 'is_motion_photo', False)

        # Determine file extension and filter
        ext = ".mp4"
        file_filter = "Video Files (*.mp4)"
        if is_lossless:
            ext = os.path.splitext(input_file)[1] or ".mp4"
            file_filter = f"Video Files (*{ext} *.mp4 *.mkv)"
        else:
            if "MP4" in fmt_text:
                ext = ".mp4"
                file_filter = "Video Files (*.mp4)"
            elif "MKV" in fmt_text:
                ext = ".mkv"
                file_filter = "Video Files (*.mkv)"
            elif "GIF" in fmt_text:
                ext = ".gif"
                file_filter = "Animated GIF (*.gif)"

        fileName = MediaFileDialog.get_save_file(
            self,
            getattr(self, 'config', {}),
            title=tr('save_loop'),
            default_name=f"loop{ext}",
            filters=[(file_filter, (ext,))],
        )
        if not fileName:
            return

        ffmpeg_path = get_resource_path("ffmpeg.exe" if os.name == 'nt' else "ffmpeg")
        if not os.path.exists(ffmpeg_path):
            ffmpeg_path = "ffmpeg"

        start_f, end_f = self.get_active_loop_range()
        
        # Map player frames to actual video frames for ffmpeg
        if is_motion:
            start_f_vid = max(0, start_f - 1)
            end_f_vid = max(0, end_f - 1)
        else:
            start_f_vid = start_f
            end_f_vid = end_f

        if self.fps > 0:
            start_sec = max(0.0, (start_f_vid / self.fps) - 0.001)
            frames_count = max(1, end_f_vid - start_f_vid)
            duration_sec = (frames_count / self.fps) + 0.005
        else:
            start_sec = 0.0
            duration_sec = (end_f_vid - start_f_vid) / 30.0

        speed_mult = self.speedSlider.value() / 100.0 if hasattr(self, 'speedSlider') else 1.0

        if include_drawings and not is_lossless:
            self._start_annotated_loop_export(
                ffmpeg_path=ffmpeg_path,
                input_file=input_file,
                file_name=fileName,
                start_f=start_f,
                end_f=end_f,
                start_sec=start_sec,
                duration_sec=duration_sec,
                is_motion=is_motion,
                fmt_text=fmt_text,
                codec_lib=codec_lib,
                quality_val=quality_val,
                scale_idx=scale_idx,
                apply_adjustments=apply_adjustments,
                apply_speed=apply_speed,
                speed_mult=speed_mult,
                mute_audio=mute_audio,
            )
            return

        # Case A & B: Lossless Stream Copy or Custom Re-encode WITHOUT drawings (Fast ffmpeg direct execution)
        vf_filters = []
        if not is_lossless:
            if getattr(self, 'isMirrored', False):
                vf_filters.append("hflip")
            if getattr(self, 'isMirroredVertical', False):
                vf_filters.append("vflip")
            angle = int(getattr(self, 'rotationAngle', 0)) % 360
            if angle == 90:
                vf_filters.append("transpose=1")
            elif angle == 180:
                vf_filters.append("hflip,vflip")
            elif angle == 270:
                vf_filters.append("transpose=2")

            if apply_adjustments:
                b_val = self.brightnessSlider.value() / 100.0
                c_val = self.contrastSlider.value() / 100.0
                g_val = self.gammaSlider.value() / 100.0
                exp_val = self.exposureSlider.value() if hasattr(self, 'exposureSlider') else 0
                b_val += exp_val / 100.0
                vf_filters.append(f"eq=brightness={b_val:.3f}:contrast={c_val:.3f}:gamma={g_val:.3f}")

                hue_val = self.hueSlider.value() if hasattr(self, 'hueSlider') else 0
                sat_val = self.saturationSlider.value() / 100.0
                if hue_val != 0 or sat_val != 1.0:
                    vf_filters.append(f"hue=h={hue_val}:s={sat_val:.3f}")

                if hasattr(self, 'invertButton') and self.invertButton.isChecked():
                    vf_filters.append("negate")

                sharpen_val = self.sharpenSlider.value() if hasattr(self, 'sharpenSlider') else 0
                blur_val = self.blurSlider.value() if hasattr(self, 'blurSlider') else 0
                if sharpen_val > 0:
                    amount = (sharpen_val / 100.0) * 1.5
                    vf_filters.append(f"unsharp=5:5:{amount:.3f}:5:5:0.0")
                if blur_val > 0:
                    rad = (blur_val / 100.0) * 5.0
                    vf_filters.append(f"gblur=sigma={rad:.3f}")

        scale_factors = [1.0, 0.75, 0.5, 2.0, 1.5]
        scale_factor = scale_factors[scale_idx]
        if not is_lossless and scale_factor != 1.0:
            vf_filters.append(f"scale=trunc(iw*{scale_factor}/2)*2:trunc(ih*{scale_factor}/2)*2")

        if not is_lossless and apply_speed and speed_mult != 1.0:
            vf_filters.append(f"setpts=PTS/{speed_mult:.3f}")

        dur_arg = None if (end_f == 0 or end_f >= self.progressBar.maximum()) else duration_sec
        cmd = build_loop_ffmpeg_cmd(
            ffmpeg_path=ffmpeg_path,
            input_file=input_file,
            output_file=fileName,
            start_sec=start_sec,
            duration_sec=dur_arg,
            is_lossless=is_lossless,
            fmt_text=fmt_text,
            codec_lib=codec_lib,
            quality_val=quality_val,
            vf_filters=vf_filters,
            apply_speed=apply_speed,
            speed_mult=speed_mult,
            mute_audio=mute_audio,
        )

        try:
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            process = subprocess.Popen(cmd, creationflags=creationflags)

            self.export_monitor = ProcessMonitorThread(process, fileName, self)
            self.export_monitor.finished_export.connect(self.on_export_finished)
            self.export_monitor.start()

            from qfluentwidgets import InfoBar, InfoBarPosition
            InfoBar.info(
                title=tr('save_loop'),
                content=tr('export_started'),
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=2000,
                parent=self
            )
        except Exception as e:
            print(f"Error saving loop: {e}")

    def _start_annotated_loop_export(
        self,
        *,
        ffmpeg_path,
        input_file,
        file_name,
        start_f,
        end_f,
        start_sec,
        duration_sec,
        is_motion,
        fmt_text,
        codec_lib,
        quality_val,
        scale_idx,
        apply_adjustments,
        apply_speed,
        speed_mult,
        mute_audio,
    ):
        """Render the vector overlay once on the GUI thread and run per-frame piping in a QThread."""
        from PyQt6.QtGui import QPainter
        from PyQt6.QtCore import QRectF
        from PyQt6.QtWidgets import QProgressDialog

        if not self.pixmapItem or not self.pixmapItem.hasFrame():
            return

        scene_rect = self.pixmapItem.sceneBoundingRect()
        render_w = max(1, int(round(scene_rect.width())))
        render_h = max(1, int(round(scene_rect.height())))

        scale_factors = [1.0, 0.75, 0.5, 2.0, 1.5]
        scale_factor = scale_factors[scale_idx]
        out_width = int(render_w * scale_factor) if scale_factor != 1.0 else render_w
        out_height = int(render_h * scale_factor) if scale_factor != 1.0 else render_h
        out_width = max(2, (out_width // 2) * 2)
        out_height = max(2, (out_height // 2) * 2)

        # Capture static vector annotations onto a transparent QImage once on the GUI thread.
        overlay_img = QImage(render_w, render_h, QImage.Format.Format_RGBA8888)
        overlay_img.fill(Qt.GlobalColor.transparent)
        cursor_visible = False
        if hasattr(self.view, 'cursor_item') and self.view.cursor_item:
            cursor_visible = self.view.cursor_item.isVisible()
            self.view.cursor_item.setVisible(False)
        text_preview_visible = False
        if hasattr(self.view, 'text_preview_item') and self.view.text_preview_item:
            text_preview_visible = self.view.text_preview_item.isVisible()
            self.view.text_preview_item.setVisible(False)
        pixmap_visible = self.pixmapItem.isVisible()
        self.pixmapItem.setVisible(False)
        try:
            painter = QPainter(overlay_img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self.view.scene().render(painter, QRectF(0, 0, render_w, render_h), scene_rect)
            painter.end()
        finally:
            self.pixmapItem.setVisible(pixmap_visible)
            if hasattr(self.view, 'cursor_item') and self.view.cursor_item:
                self.view.cursor_item.setVisible(cursor_visible)
            if hasattr(self.view, 'text_preview_item') and self.view.text_preview_item:
                self.view.text_preview_item.setVisible(text_preview_visible)

        audio_input_args = []
        audio_map_args = ["-an"]
        if not mute_audio and "GIF" not in fmt_text:
            audio_input_args = ["-ss", f"{start_sec:.6f}", "-t", f"{duration_sec:.6f}", "-i", input_file]
            if apply_speed and speed_mult != 1.0:
                af_str = ",".join(build_atempo_filters(speed_mult))
                audio_map_args = ["-filter_complex", f"[1:a]{af_str}[aout]", "-map", "[aout]"]
            else:
                audio_map_args = ["-map", "1:a?", "-c:a", "aac", "-b:a", "192k"]

        filter_complex_parts = []
        video_map_label = "0:v"
        if apply_speed and speed_mult != 1.0:
            filter_complex_parts.append(f"[0:v]setpts=PTS/{speed_mult:.3f}[vout]")
            video_map_label = "[vout]"

        if "GIF" in fmt_text:
            src_label = "[vout]" if video_map_label == "[vout]" else "[0:v]"
            filter_complex_parts.append(f"{src_label}split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse[gifout]")
            video_map_label = "[gifout]"
            audio_map_args = ["-an"]
            encode_args = []
        else:
            encode_args = build_encode_args(fmt_text, codec_lib, quality_val)

        filter_complex_arg = ["-filter_complex", ";".join(filter_complex_parts)] if filter_complex_parts else []
        cmd = [
            ffmpeg_path, "-y",
            "-f", "rawvideo",
            "-pixel_format", "rgba",
            "-video_size", f"{out_width}x{out_height}",
            "-framerate", f"{self.fps if self.fps > 0 else 30.0:.6f}",
            "-i", "-",
        ] + audio_input_args + filter_complex_arg + ["-map", video_map_label] + audio_map_args + encode_args + [file_name]

        b = self.brightnessSlider.value()
        c = self.contrastSlider.value() / 100.0
        g = self.gammaSlider.value() / 100.0
        s = self.saturationSlider.value() / 100.0
        hue_val = self.hueSlider.value() if hasattr(self, 'hueSlider') else 0
        temp_val = self.tempSlider.value() if hasattr(self, 'tempSlider') else 0
        exp_val = self.exposureSlider.value() if hasattr(self, 'exposureSlider') else 0
        exposure_mult = 1.0 + exp_val / 50.0 if exp_val >= 0 else 1.0 + exp_val / 111.0
        invert_val = 1.0 if (hasattr(self, 'invertButton') and self.invertButton.isChecked()) else 0.0
        sharpen_val = self.sharpenSlider.value() if hasattr(self, 'sharpenSlider') else 0
        blur_val = self.blurSlider.value() if hasattr(self, 'blurSlider') else 0
        adj_params = (b, c, g, s, hue_val, temp_val, exposure_mult, invert_val, sharpen_val, blur_val)

        total_frames_count = max(1, end_f - start_f + 1)
        progress = QProgressDialog(tr('save_loop'), tr('cancel'), 0, total_frames_count, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)
        self._export_progress_dialog = progress

        worker = AnnotatedLoopExportThread(
            ffmpeg_path=ffmpeg_path,
            input_file=input_file,
            output_file=file_name,
            start_f=start_f,
            end_f=end_f,
            fps=self.fps,
            is_motion=is_motion,
            cached_frames=self.cached_frame_dict,
            overlay_image=overlay_img,
            render_w=render_w,
            render_h=render_h,
            out_width=out_width,
            out_height=out_height,
            scale_factor=scale_factor,
            rotation_angle=int(getattr(self, 'rotationAngle', 0)),
            is_mirrored=getattr(self, 'isMirrored', False),
            is_mirrored_vertical=getattr(self, 'isMirroredVertical', False),
            apply_adjustments=apply_adjustments,
            adj_params=adj_params,
            ffmpeg_cmd=cmd,
            gpu_enabled=self.config.get('gpu_acceleration', False) if hasattr(self, 'config') else False,
            video_codec=getattr(self, 'video_codec', None),
            qv_value=self.config.get('qv_value', 2) if hasattr(self, 'config') else 2,
            is_hdr=getattr(self, 'is_hdr', False),
            color_transfer=getattr(self, 'color_transfer', ""),
            parent=self,
        )
        self.annotated_export_worker = worker

        def _on_progress(cur, tot):
            if hasattr(self, '_export_progress_dialog') and self._export_progress_dialog:
                self._export_progress_dialog.setMaximum(tot)
                self._export_progress_dialog.setValue(cur)
                self._export_progress_dialog.setLabelText(f"{tr('save_loop')}... ({cur}/{tot})")

        def _on_status(msg):
            if hasattr(self, '_export_progress_dialog') and self._export_progress_dialog:
                self._export_progress_dialog.setLabelText(msg)

        def _on_finished(fname, success, err):
            if hasattr(self, '_export_progress_dialog') and self._export_progress_dialog:
                self._export_progress_dialog.close()
                self._export_progress_dialog = None
            if worker:
                worker.wait(200)
            self.annotated_export_worker = None
            if err == "Cancelled":
                return
            self.on_export_finished(fname, success, err)

        progress.canceled.connect(worker.cancel)
        worker.progress_updated.connect(_on_progress)
        worker.status_updated.connect(_on_status)
        worker.finished_export.connect(_on_finished)
        worker.start()

    def on_export_finished(self, filename, success, error_msg):
        from qfluentwidgets import InfoBar, InfoBarPosition
        if success:
            InfoBar.success(
                title=tr('save_loop'),
                content=f"{tr('ok')}: {os.path.basename(filename)}",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=3500,
                parent=self
            )
        else:
            InfoBar.error(
                title=tr('save_loop'),
                content=f"Error: {error_msg}",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=5000,
                parent=self
            )
