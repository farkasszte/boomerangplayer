"""
LoaderMixin — media file/folder loading, ffprobe metadata extraction, and saved zoom level recovery.
"""

import os
import subprocess
import json
import logging
from PyQt6.QtCore import Qt, QUrl, QTimer, QPointF
from PyQt6.QtMultimedia import QMediaPlayer
from utils import mark_temp_dir_owner
from qfluentwidgets import FluentIcon
from utils import get_resource_path, format_time, VERSION, get_embedded_video_offset, get_ffprobe_path, probe_media_info
from translations import tr

logger = logging.getLogger("Loader")

AUDIO_EXTS = ('.mp3', '.wav', '.aac', '.flac', '.m4a', '.ogg', '.wma')


def _parse_positive_float(val):
    if val is None or val == 'N/A':
        return None
    try:
        parsed = float(val)
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QMainWindow, QPushButton, QSlider, QLabel
    from PyQt6.QtMultimedia import QAudioOutput
    from config import Configuration
    from components import GPUPixmapItem
    LoaderMixinBase = QMainWindow
else:
    LoaderMixinBase = object


class LoaderMixin(LoaderMixinBase):
    if TYPE_CHECKING:
        config: Configuration
        mediaPlayer: QMediaPlayer
        audioOutput: QAudioOutput
        current_temp_dir: str | None
        currentFilePath: str | None
        currentVideoPath: str | None
        video_codec: str | None
        is_hdr: bool
        color_transfer: str
        color_primaries: str
        last_transform_state: tuple | None
        is_motion_photo: bool
        motion_photo_original_path: str | None
        is_audio_only: bool
        cached_frame_dict: dict
        cached_file_path: str | None
        current_cache_index: int
        fps: float
        total_frames: int
        playButton: QPushButton
        subtitleLabel: QLabel | None
        subtitles: list
        subtitleFilePath: str | None
        playlistData: dict
        ffprobe_fps: float
        ffprobe_duration: float
        ffprobe_nb_frames: int
        audio_tracks_info: list
        speedSlider: QSlider
        progressBar: QSlider
        view: any
        pixmapItem: GPUPixmapItem | None
        markers: list
        loadingOverlay: QLabel
        is_loading_video: bool

        load_playlist_by_path: callable
        add_files_to_playlist: callable
        stop_playback: callable
        cleanup_cache: callable
        save_current_markers: callable
        sync_progress_bar: callable
        update_pixmap_from_cache: callable
        apply_transformations: callable
        start_full_extraction: callable
        load_markers_for_current: callable
        generate_audio_placeholder: callable
        update_duration: callable
        handle_metadata_change: callable
        auto_load_subtitles_for_video: callable
        update_zoom: callable
        sync_zoom_ui: callable

    def open_media(self):
        """Custom file picker — avoids QFileDialog which corrupts DWM rendering in fullscreen."""
        if getattr(self, '_open_media_dialog', None) is not None:
            self._open_media_dialog.raise_()
            self._open_media_dialog.activateWindow()
            return
        from mixins.file_dialog import MediaFileDialog
        dialog = MediaFileDialog(self, self.config)
        self._open_media_dialog = dialog
        dialog.finished.connect(self._on_open_media_finished)
        dialog.show()

    def _on_open_media_finished(self, result):
        dialog = self._open_media_dialog
        self._open_media_dialog = None
        if result and hasattr(dialog, 'selected_files') and dialog.selected_files:
            self._process_selected_files(dialog.selected_files)
        if hasattr(self, 'refresh_window_frame'):
            self.refresh_window_frame()

    def _process_selected_files(self, selected):
        video_exts = ('.mp4', '.mkv', '.avi', '.mov', '.wmv', '.m4v', '.webm', '.flv', '.mpg', '.mpeg', '.ogv')
        image_exts = ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tiff')
        audio_exts = ('.mp3', '.wav', '.aac', '.flac', '.m4a', '.ogg', '.wma')
        playlist_exts = ('.bpl', '.json')
        all_exts = video_exts + image_exts + audio_exts + playlist_exts

        def is_bpl_playlist(filepath):
            if not os.path.isfile(filepath):
                return False
            if filepath.lower().endswith('.bpl'):
                return True
            if filepath.lower().endswith('.json'):
                try:
                    with open(filepath, 'r', encoding='utf-8') as pf:
                        prefix = pf.read(512)
                        return 'boomerangplaylist' in prefix
                except Exception:
                    return False
            return False

        files_to_add = []
        playlist_files = []
        for path in selected:
            if os.path.isdir(path):
                for f in sorted(os.listdir(path)):
                    if f.lower().endswith(all_exts):
                        fpath = os.path.join(path, f)
                        if is_bpl_playlist(fpath):
                            playlist_files.append(fpath)
                        elif not f.lower().endswith('.json'):
                            files_to_add.append(fpath)
            elif os.path.isfile(path):
                if is_bpl_playlist(path):
                    playlist_files.append(path)
                elif not path.lower().endswith('.json'):
                    files_to_add.append(path)

        loaded_playlist = False
        if playlist_files:
            loaded_playlist = self.load_playlist_by_path(playlist_files[0], silent=True)
            if files_to_add:
                self.add_files_to_playlist(files_to_add)
        elif files_to_add:
            self.add_files_to_playlist(files_to_add)

        if not loaded_playlist and files_to_add:
            if self.mediaPlayer.playbackState() == QMediaPlayer.PlaybackState.StoppedState or not self.currentFilePath:
                self.load_video(files_to_add[0])

    def _cancel_probe_thread(self):
        probe_thread = getattr(self, '_probe_thread', None)
        if probe_thread is not None:
            try:
                probe_thread.probe_finished.disconnect()
            except (TypeError, RuntimeError):
                pass
            if probe_thread.isRunning():
                probe_thread.cancel()
                probe_thread.wait(300)
            self._probe_thread = None
        self._is_probing_media = False

    def _on_media_ready(self, filePath):
        """Lifecycle hook called once media metadata is ready (extended by AudioMixin)."""
        pass

    def load_video(self, filePath, async_probe=True):
        logger.info(f"load_video started for: {filePath}")
        was_playing = getattr(self, 'is_playing', False)
        self.stop_playback()
        if hasattr(self, '_cancel_pending_seek'):
            self._cancel_pending_seek()
        self._cancel_probe_thread()
        self.was_playing_before_cache_miss = was_playing
        self.frame_accumulator = 0.0
        self.last_advance_ms = 0
        self.loop_count = 0

        logger.info("Setting mediaPlayer source to empty and cleaning up cache/markers")
        self.mediaPlayer.setSource(QUrl())
        self.cleanup_cache()
        self.save_current_markers()
        is_image = False
        try:
            self.is_loading_video = True
            if hasattr(self, 'subtitles'):
                self.subtitles = []
                self.subtitleFilePath = None
                if hasattr(self, 'subtitleLabel') and self.subtitleLabel:
                    self.subtitleLabel.hide()
            self.currentFilePath = filePath
            self.currentVideoPath = filePath
            self.video_codec = None
            self.is_hdr = False
            self.color_transfer = ""
            self.color_primaries = ""
            self.last_transform_state = None
            self.is_motion_photo = False
            self.motion_photo_original_path = None
            self.is_audio_only = False
            self.audio_tracks_info = []
            if hasattr(self, 'initial_fit_done'):
                delattr(self, 'initial_fit_done')

            is_image = filePath.lower().endswith(
                ('.jpg', '.jpeg', '.png', '.bmp', '.webp', '.tiff')
            )
            logger.info(f"File recognized as image: {is_image}")
            is_jpeg = is_image and filePath.lower().endswith(('.jpg', '.jpeg'))

            if is_image and not is_jpeg:
                self._finalize_loaded_media(filePath, filePath, False, True, None)
                return

            if async_probe:
                from workers.threads import MediaProbeThread
                self._is_probing_media = True
                if hasattr(self, 'loadingOverlay') and self.loadingOverlay:
                    self.loadingOverlay.show()
                self._probe_thread = MediaProbeThread(
                    filePath,
                    check_motion_photo=is_jpeg,
                    temp_dir=self.current_temp_dir,
                    parent=self,
                )
                self._probe_thread.probe_finished.connect(self._on_media_probe_finished)
                self._probe_thread.start()
                return

            # Synchronous path (used by deterministic tests or explicit callers)
            video_path = filePath
            is_motion = False
            if is_jpeg:
                logger.info("Checking for embedded video in JPEG (motion photo)...")
                embedded_offset = get_embedded_video_offset(filePath)
                if embedded_offset is not None:
                    is_motion = True
                    if not self.current_temp_dir:
                        import tempfile
                        self.current_temp_dir = tempfile.mkdtemp(prefix="boomerang_frames_")
                        mark_temp_dir_owner(self.current_temp_dir)
                    temp_video_path = os.path.join(self.current_temp_dir, "extracted_video.mp4")
                    with open(filePath, 'rb') as f:
                        f.seek(embedded_offset)
                        video_data = f.read()
                    with open(temp_video_path, 'wb') as f:
                        f.write(video_data)
                    video_path = temp_video_path
                    is_image = False

            info = None if is_image else self._probe_and_apply_info(video_path)
            self._finalize_loaded_media(filePath, video_path, is_motion, is_image, info)

        except Exception as e:
            self._is_probing_media = False
            self.is_loading_video = False
            logger.exception(f"Error opening file: {filePath}")
            from qfluentwidgets import InfoBar, InfoBarPosition
            InfoBar.error(
                title=tr('file_info_title'),
                content=f"Error opening file: {e}",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=5000,
                parent=self
            )

    def _on_media_probe_finished(self, filePath, result):
        self._is_probing_media = False
        if self._probe_thread:
            self._probe_thread.wait()
            self._probe_thread = None

        if filePath != self.currentFilePath:
            return

        if result.get('error'):
            self.is_loading_video = False
            if hasattr(self, 'loadingOverlay') and self.loadingOverlay:
                self.loadingOverlay.hide()
            logger.error(f"Error probing file {filePath}: {result['error']}")
            return

        if result.get('temp_dir') and not self.current_temp_dir:
            self.current_temp_dir = result['temp_dir']
            mark_temp_dir_owner(self.current_temp_dir)

        try:
            self._finalize_loaded_media(
                filePath,
                result.get('video_path', filePath),
                bool(result.get('is_motion_photo', False)),
                bool(result.get('is_image', False)),
                result.get('info'),
            )
        except Exception as e:
            self.is_loading_video = False
            logger.exception(f"Error finalizing media load for {filePath}")
            from qfluentwidgets import InfoBar, InfoBarPosition
            InfoBar.error(
                title=tr('file_info_title'),
                content=f"Error opening file: {e}",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=5000,
                parent=self
            )

    def _apply_probe_info_dict(self, info):
        self.audio_tracks_info = list(info.get('audio_tracks_info', []))
        self.is_audio_only = bool(info.get('is_audio_only', False))
        self.is_hdr = bool(info.get('is_hdr', False))
        self.color_transfer = info.get('color_transfer', '')
        self.color_primaries = info.get('color_primaries', '')
        self.video_codec = info.get('codec')
        return (
            float(info.get('fps', 30.0)),
            float(info.get('duration_ms', 0.0)),
            int(info.get('nb_frames', 0)),
        )

    def _probe_and_apply_info(self, video_path):
        info = probe_media_info(video_path)
        self._apply_probe_info_dict(info)
        return info

    def _finalize_loaded_media(self, filePath, video_path, is_motion_photo, is_image, info):
        self.is_motion_photo = is_motion_photo
        self.motion_photo_original_path = filePath if is_motion_photo else None
        self.currentVideoPath = video_path

        if is_image:
            logger.info("Processing as static image...")
            if hasattr(self, 'loadingOverlay') and self.loadingOverlay:
                self.loadingOverlay.hide()
            self.was_playing_before_cache_miss = False
            self.cached_frame_dict = {0: filePath}
            self.cached_file_path = filePath
            self.current_cache_index = 0
            self.fps = 1.0
            self.total_frames = 0
            self.sync_progress_bar()
            self.update_pixmap_from_cache()
            self.apply_transformations(fit=True)
            if hasattr(self, '_apply_file_saved_zoom'):
                self._apply_file_saved_zoom()
            self.mediaPlayer.stop()
            self.setWindowTitle(f"Boomerang Player v{VERSION} - {os.path.basename(filePath)}")
        else:
            if info is not None:
                fps, duration_ms, total_frames = self._apply_probe_info_dict(info)
            else:
                fps, duration_ms, total_frames = self.get_video_info(video_path)
            if self.is_motion_photo:
                total_frames += 1

            if fps > 0:
                self.fps = fps

            self.cached_frame_dict = {0: filePath} if self.is_motion_photo else {}
            self.current_cache_index = 0

            if self.is_motion_photo:
                self.setWindowTitle(f"Boomerang Player v{VERSION} - [Motion Photo] {os.path.basename(filePath)}")
            elif self.is_audio_only:
                self.setWindowTitle(f"Boomerang Player v{VERSION} - [Audio] {os.path.basename(filePath)}")
            else:
                self.setWindowTitle(f"Boomerang Player v{VERSION} - {os.path.basename(filePath)}")

            self.ffprobe_fps = fps
            self.ffprobe_duration = duration_ms
            self.ffprobe_nb_frames = total_frames
            self.fps = fps
            self.total_frames = total_frames

            self.update_duration(duration_ms)

            logger.info(f"Setting QMediaPlayer source to: {self.currentVideoPath}")
            if hasattr(self, '_load_audio_source'):
                self._load_audio_source(
                    self.currentVideoPath,
                    target_pos_ms=0,
                    auto_play=False,
                    is_chunk_switch=False
                )
            else:
                self.mediaPlayer.setSource(QUrl.fromLocalFile(self.currentVideoPath))
                self.mediaPlayer.pause()

            self.playButton.setIcon(FluentIcon.PLAY)
            self.playButton.setEnabled(True)

        logger.info("Loading saved markers for file...")
        self.load_markers_for_current()

        if not is_image and hasattr(self, 'auto_load_subtitles_for_video'):
            logger.info("Checking for subtitles...")
            self.auto_load_subtitles_for_video(filePath)

        if not is_image:
            if self.is_audio_only:
                if hasattr(self, 'loadingOverlay') and self.loadingOverlay:
                    self.loadingOverlay.hide()
                logger.info("Generating placeholder for audio file...")
                self.generate_audio_placeholder()
                self.update_pixmap_from_cache()
                self.apply_transformations(fit=True)
                if hasattr(self, '_apply_file_saved_zoom'):
                    self._apply_file_saved_zoom()
            else:
                logger.info("Initializing cache and starting full video frame extraction...")
                self.update_pixmap_from_cache()
                self.start_full_extraction()

        if getattr(self, 'autoplay_next', False):
            if is_image:
                self.autoplay_next = False
                if hasattr(self, '_autoplay_direction'):
                    delattr(self, '_autoplay_direction')
            elif self.is_audio_only:
                self.autoplay_next = False
                forced_dir = getattr(self, '_autoplay_direction', None)
                if hasattr(self, '_autoplay_direction'):
                    delattr(self, '_autoplay_direction')
                loop_mode = self.loopCombo.currentIndex()
                if forced_dir is False or (forced_dir is None and loop_mode == 2):
                    self.isForward = False
                    self.current_cache_index = max(0, self.total_frames - 1)
                else:
                    self.isForward = True
                    self.current_cache_index = 0
                self._start_playback()
        elif self.is_audio_only and getattr(self, 'was_playing_before_cache_miss', False):
            self.was_playing_before_cache_miss = False
            self._start_playback()

        self._on_media_ready(filePath)
        logger.info(f"load_video completed successfully for: {filePath}")

        if hasattr(self, 'refresh_window_frame'):
            self.refresh_window_frame()
        if not hasattr(self, '_apply_file_saved_zoom'):
            self.is_loading_video = False

    def get_video_info(self, file_path):
        """Get FPS and duration using ffprobe, supporting both video and audio-only files."""
        logger.info(f"get_video_info started for: {file_path}")
        return self._probe_and_apply_info(file_path) if False else self._apply_probe_info_dict(probe_media_info(file_path))

    def _apply_file_saved_zoom(self):
        if not self.currentFilePath:
            return
        
        data = self.playlistData.get(self.currentFilePath, {})
        zoom = data.get('zoom', 100)
        center_x = data.get('centerX', data.get('scrollX', None))
        center_y = data.get('centerY', data.get('scrollY', None))
        
        current_file = self.currentFilePath
        QTimer.singleShot(100, lambda: self._execute_file_saved_zoom(zoom, center_x, center_y, current_file))

    def _execute_file_saved_zoom(self, zoom, center_x, center_y, target_file):
        if self.currentFilePath != target_file:
            self.is_loading_video = False
            return
            
        val = int(zoom * 100) if zoom < 10 else int(zoom)
        self.update_zoom(val)
        
        if hasattr(self, 'view') and self.view:
            # At 100% the frame must sit in the area left free by the fullscreen
            # overlays, so a saved pan position must not override the fit.
            if getattr(self, 'zoomLevel', 1.0) > 1.0:
                if center_x is not None and center_y is not None:
                    self.view.centerOn(QPointF(center_x, center_y))
                elif hasattr(self, 'pixmapItem') and self.pixmapItem:
                    self.view.centerOn(self.pixmapItem.boundingRect().center())
            
        self.is_loading_video = False
