"""Background worker and FFmpeg command builders for loop segment export."""

import os
import subprocess
import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QRectF
from PyQt6.QtGui import QImage, QPainter, QTransform

from core.formatting import apply_software_adjustments


def build_encode_args(fmt_text: str, codec_lib: str, quality_val: int) -> list[str]:
    """Build FFmpeg video codec arguments for MP4/MKV/GIF export."""
    if "GIF" in fmt_text:
        return []
    crf = int((100 - quality_val) * 0.4) + 10
    if codec_lib == "av1_nvenc":
        return ["-c:v", "av1_nvenc", "-rc", "vbr", "-cq", str(crf), "-preset", "p4", "-pix_fmt", "yuv420p"]
    if codec_lib == "av1_amf":
        return ["-c:v", "av1_amf", "-rc", "qvbr", "-qvbr_quality_level", str(crf), "-preset", "quality", "-pix_fmt", "yuv420p"]
    if codec_lib == "av1_qsv":
        return ["-c:v", "av1_qsv", "-global_quality", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p"]
    if codec_lib == "libx265":
        return ["-c:v", "libx265", "-crf", str(crf), "-preset", "fast", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", str(crf), "-preset", "fast", "-pix_fmt", "yuv420p"]


def build_atempo_filters(speed_mult: float) -> list[str]:
    """Build a chain of FFmpeg atempo filters for arbitrary speed multipliers."""
    af_filters = []
    temp = float(speed_mult)
    while temp > 2.0:
        af_filters.append("atempo=2.0")
        temp /= 2.0
    while temp < 0.5:
        af_filters.append("atempo=0.5")
        temp /= 0.5
    if abs(temp - 1.0) > 0.01:
        af_filters.append(f"atempo={temp:.3f}")
    return af_filters


def build_loop_ffmpeg_cmd(
    *,
    ffmpeg_path: str,
    input_file: str,
    output_file: str,
    start_sec: float,
    duration_sec: float | None,
    is_lossless: bool,
    fmt_text: str,
    codec_lib: str,
    quality_val: int,
    vf_filters: list[str],
    apply_speed: bool,
    speed_mult: float,
    mute_audio: bool,
) -> list[str]:
    """Assemble the FFmpeg command for lossless or re-encoded loop segment export."""
    if mute_audio or "GIF" in fmt_text:
        audio_args = ["-an"]
    elif is_lossless:
        audio_args = ["-c:a", "copy"]
    elif apply_speed and speed_mult != 1.0:
        af_str = ",".join(build_atempo_filters(speed_mult))
        audio_args = ["-filter_complex", f"[0:a]{af_str}[aout]", "-map", "[aout]"]
    else:
        audio_args = ["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"]

    video_map_args = ["-map", "0:v"]
    vf_arg = ["-vf", ",".join(vf_filters)] if vf_filters else []

    if is_lossless:
        encode_args = ["-c:v", "copy"]
    elif "GIF" in fmt_text:
        vf_str = ",".join(vf_filters)
        if vf_str:
            complex_filter = f"[0:v]{vf_str}[vfilt];[vfilt]split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse[gifout]"
        else:
            complex_filter = "[0:v]split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse[gifout]"
        video_map_args = ["-filter_complex", complex_filter, "-map", "[gifout]"]
        encode_args = []
        vf_arg = []
    else:
        encode_args = build_encode_args(fmt_text, codec_lib, quality_val)

    cmd = [ffmpeg_path, "-y", "-ss", f"{start_sec:.6f}", "-i", input_file]
    if duration_sec is not None:
        cmd.extend(["-t", f"{duration_sec:.6f}"])
    cmd.extend(video_map_args + vf_arg + audio_args + encode_args + [output_file])
    return cmd


class AnnotatedLoopExportThread(QThread):
    """Background worker that extracts, adjusts, composites drawings, and pipes frames to FFmpeg."""

    progress_updated = pyqtSignal(int, int)
    status_updated = pyqtSignal(str)
    finished_export = pyqtSignal(str, bool, str)

    def __init__(
        self,
        *,
        ffmpeg_path: str,
        input_file: str,
        output_file: str,
        start_f: int,
        end_f: int,
        fps: float,
        is_motion: bool,
        cached_frames: dict,
        overlay_image: QImage,
        render_w: int,
        render_h: int,
        out_width: int,
        out_height: int,
        scale_factor: float,
        rotation_angle: int,
        is_mirrored: bool,
        is_mirrored_vertical: bool,
        apply_adjustments: bool,
        adj_params: tuple,
        ffmpeg_cmd: list[str],
        gpu_enabled: bool = False,
        video_codec: str | None = None,
        qv_value: int = 2,
        is_hdr: bool = False,
        color_transfer: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.ffmpeg_path = ffmpeg_path
        self.input_file = input_file
        self.output_file = output_file
        self.start_f = start_f
        self.end_f = end_f
        self.fps = fps if fps > 0 else 30.0
        self.is_motion = is_motion
        self.cached_frames = dict(cached_frames)
        self.overlay_image = overlay_image
        self.render_w = render_w
        self.render_h = render_h
        self.out_width = out_width
        self.out_height = out_height
        self.scale_factor = scale_factor
        self.rotation_angle = rotation_angle
        self.is_mirrored = is_mirrored
        self.is_mirrored_vertical = is_mirrored_vertical
        self.apply_adjustments = apply_adjustments
        self.adj_params = adj_params
        self.ffmpeg_cmd = ffmpeg_cmd
        self.gpu_enabled = gpu_enabled
        self.video_codec = video_codec
        self.qv_value = qv_value
        self.is_hdr = is_hdr
        self.color_transfer = color_transfer
        self._is_cancelled = False
        self._process = None

    def cancel(self):
        self._is_cancelled = True
        if self._process is not None:
            try:
                self._process.kill()
            except OSError:
                pass

    def _prefetch_missing_frames(self, creationflags: int):
        missing = [f for f in range(self.start_f, self.end_f + 1) if f not in self.cached_frames]
        if not missing or self._is_cancelled:
            return
        self.status_updated.emit("Extracting frames...")
        actual_start = max(0, missing[0] - 1) if self.is_motion else missing[0]
        actual_count = missing[-1] - missing[0] + 1
        start_time = actual_start / self.fps
        approx_time = max(0.0, start_time - 0.5)
        exact_delta = start_time - approx_time

        cmd = [self.ffmpeg_path, "-y"]
        if approx_time > 0:
            cmd.extend(["-ss", f"{approx_time:.6f}"])
        cmd.extend(["-i", self.input_file])
        if exact_delta > 0:
            cmd.extend(["-ss", f"{exact_delta:.6f}"])
        if self.is_hdr:
            transfer_in = "arib-std-b67" if self.color_transfer == "arib-std-b67" else "smpte2084"
            cmd.extend([
                "-vf",
                f"zscale=matrixin=bt2020nc:transferin={transfer_in}:primariesin=bt2020:matrix=bt709:transfer=linear:primaries=bt709,tonemap=tonemap=mobius:desat=0,zscale=transfer=bt709,format=yuv420p"
            ])
        cmd.extend(["-vframes", str(actual_count), "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", str(self.qv_value), "-"])

        proc = subprocess.Popen(cmd, creationflags=creationflags, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._process = proc
        buffer = bytearray()
        frame_idx = missing[0]
        while not self._is_cancelled:
            chunk = proc.stdout.read(65536)
            if not chunk:
                break
            buffer.extend(chunk)
            while True:
                s_idx = buffer.find(b'\xff\xd8')
                if s_idx == -1:
                    if len(buffer) > 1:
                        del buffer[:-1]
                    break
                e_idx = buffer.find(b'\xff\xd9', s_idx)
                if e_idx == -1:
                    if s_idx > 0:
                        del buffer[:s_idx]
                    break
                self.cached_frames[frame_idx] = bytes(buffer[s_idx:e_idx + 2])
                frame_idx += 1
                del buffer[:e_idx + 2]
        proc.wait()
        self._process = None

    def _load_frame_qimage(self, idx: int) -> QImage:
        data = self.cached_frames.get(idx)
        img = QImage()
        if isinstance(data, bytes):
            img.loadFromData(data)
        elif isinstance(data, str):
            img.load(data)
        return img

    def run(self):
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        try:
            self._prefetch_missing_frames(creationflags)
            if self._is_cancelled:
                self._cleanup_cancelled()
                self.finished_export.emit(self.output_file, False, "Cancelled")
                return

            process = subprocess.Popen(
                self.ffmpeg_cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            self._process = process

            total = max(1, self.end_f - self.start_f + 1)
            transform = QTransform()
            if self.is_mirrored:
                transform.scale(-1, 1)
            if self.is_mirrored_vertical:
                transform.scale(1, -1)
            angle = int(self.rotation_angle) % 360
            if angle != 0:
                transform.rotate(angle)
            has_transform = self.is_mirrored or self.is_mirrored_vertical or angle != 0

            for offset, f_idx in enumerate(range(self.start_f, self.end_f + 1), start=1):
                if self._is_cancelled:
                    break
                self.progress_updated.emit(offset, total)

                img = self._load_frame_qimage(f_idx)
                if img.isNull():
                    continue

                if self.apply_adjustments:
                    img = img.convertToFormat(QImage.Format.Format_ARGB32)
                    ptr = img.bits()
                    ptr.setsize(img.sizeInBytes())
                    arr = np.frombuffer(ptr, np.uint8).reshape((img.height(), img.width(), 4))
                    apply_software_adjustments(arr, *self.adj_params)

                if has_transform:
                    img = img.transformed(transform, Qt.TransformationMode.SmoothTransformation)

                canvas = QImage(self.render_w, self.render_h, QImage.Format.Format_RGBA8888)
                canvas.fill(Qt.GlobalColor.black)
                painter = QPainter(canvas)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.drawImage(QRectF(0, 0, self.render_w, self.render_h), img)
                if not self.overlay_image.isNull():
                    painter.drawImage(QRectF(0, 0, self.render_w, self.render_h), self.overlay_image)
                painter.end()

                if self.scale_factor != 1.0 or canvas.width() != self.out_width or canvas.height() != self.out_height:
                    canvas = canvas.scaled(
                        self.out_width,
                        self.out_height,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    if canvas.width() != self.out_width or canvas.height() != self.out_height:
                        canvas = canvas.scaled(
                            self.out_width,
                            self.out_height,
                            Qt.AspectRatioMode.IgnoreAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )

                if canvas.format() != QImage.Format.Format_RGBA8888:
                    canvas = canvas.convertToFormat(QImage.Format.Format_RGBA8888)

                ptr = canvas.bits()
                ptr.setsize(canvas.sizeInBytes())
                process.stdin.write(bytes(ptr))

            if process.stdin:
                process.stdin.close()
            process.wait()
            self._process = None

            if self._is_cancelled:
                self._cleanup_cancelled()
                self.finished_export.emit(self.output_file, False, "Cancelled")
            elif process.returncode == 0:
                self.finished_export.emit(self.output_file, True, "")
            else:
                self.finished_export.emit(self.output_file, False, f"FFmpeg exited with code {process.returncode}")
        except Exception as e:
            self._process = None
            if self._is_cancelled:
                self._cleanup_cancelled()
            self.finished_export.emit(self.output_file, False, str(e))

    def _cleanup_cancelled(self):
        try:
            if os.path.exists(self.output_file):
                os.remove(self.output_file)
        except OSError:
            pass
