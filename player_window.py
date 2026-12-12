import os
import sys
import warnings

from PyQt6.QtCore import Qt, QTimer, QElapsedTimer
from PyQt6.QtGui import QIcon, QColor, QPalette
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput

# Silence qfluentwidgets during import
import contextlib
import io

with contextlib.redirect_stdout(io.StringIO()):
    import qfluentwidgets
    from qfluentwidgets import FluentWindow
    
    qfluentwidgets.HELP_MESSAGE = False

from PyQt6.QtCore import qInstallMessageHandler
from utils import get_resource_path, qt_message_handler, load_markers, VERSION
from translations import set_lang
from mixins.cache_mixin import CacheMixin
from mixins.playback_mixin import PlaybackMixin
from mixins.loader_mixin import LoaderMixin
from mixins.transform_mixin import TransformMixin
from mixins.volume_mixin import VolumeMixin
from mixins.marker_mixin import MarkerMixin
from mixins.export_frame_mixin import ExportFrameMixin
from mixins.export_segment_mixin import ExportSegmentMixin
from mixins.playlist_mixin import PlaylistMixin
from mixins.drawing_mixin import DrawingMixin
from mixins.settings_mixin import SettingsMixin
from mixins.global_settings_mixin import GlobalSettingsMixin
from mixins.ipc_sync_mixin import IPCSyncMixin
from mixins.ui_mixin import UIMixin
from mixins.subtitle_mixin import SubtitleMixin
from mixins.audio_mixin import AudioMixin
from mixins.adjustment_mixin import AdjustmentMixin
from mixins.image_adj_settings_mixin import ImageAdjSettingsMixin
from mixins.compare_mixin import CompareMixin

qInstallMessageHandler(qt_message_handler)


class PlayerWindow(
    AudioMixin,
    CacheMixin, PlaybackMixin, LoaderMixin, TransformMixin, VolumeMixin,
    MarkerMixin, ExportFrameMixin, ExportSegmentMixin, PlaylistMixin, DrawingMixin,
    SettingsMixin, GlobalSettingsMixin, IPCSyncMixin, UIMixin,
    SubtitleMixin, AdjustmentMixin, ImageAdjSettingsMixin, CompareMixin,
    FluentWindow
):
    """
    Main application window inheriting 18 mixins.
    
    WARNING: cooperative multiple inheritance is used here. Lifecycle methods like closeEvent
    and load_video depend on Method Resolution Order (MRO) chaining (e.g. calling super().closeEvent(event)
    or super().load_video(filePath)). Altering the order of mixins or introducing new ones
    might break the chaining and lifecycle hooks if not carefully managed.
    """
    def __init__(self):
        # Load config & language
        from config import Configuration
        self.config = Configuration()
        set_lang(self.config.get('language', 'en'))
        
        # Asynchronously detect best hardware decoder at startup
        from utils import detect_best_hwaccel_async
        detect_best_hwaccel_async(self.config)

        # Attributes that must exist before super().__init__() (triggers resize)
        self.videoItem = None
        self.view = None

        from qfluentwidgets import setTheme, Theme, setThemeColor
        setTheme(Theme.LIGHT if self.config.get('inverse_text', False) else Theme.DARK)
        
        self.accent_color = self.config.get('accent_color', '#00f2ff')
        from PyQt6.QtGui import QColor
        from PyQt6.QtWidgets import QApplication
        setThemeColor(QColor(self.accent_color))
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontCreateNativeWidgetSiblings, True)

        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors, True)
        self.BORDER_WIDTH = 8  # Wider resize grip (default 5 is too narrow, especially on HiDPI)
        self._win32_hicon_big = None
        self._win32_hicon_small = None
        icon_path = get_resource_path("resources/app_icon.ico")
        if not os.path.exists(icon_path):
            icon_path = get_resource_path("resources/app_icon.png")
        self._app_icon = QIcon(icon_path)
        self.setWindowIcon(self._app_icon)
        if hasattr(self, 'titleBar') and hasattr(self.titleBar, 'setIcon'):
            self.titleBar.setIcon(self._app_icon)
        self.setWindowTitle(f"Boomerang Player v{VERSION}")
        self.titleBar.setFixedHeight(32)
        
        # Target the top-level window directly to avoid cascading
        bg_col = self.config.get('bg_color', '#202020')
        if hasattr(self, 'setMicaEffectEnabled'):
            self.setMicaEffectEnabled(False)
        if hasattr(self, 'setCustomBackgroundColor'):
            self.setCustomBackgroundColor(bg_col, bg_col)
        if sys.platform == 'win32' and hasattr(self, 'windowEffect'):
            try:
                import ctypes
                hwnd = int(self.winId())
                self.windowEffect.disableBlurBehindWindow(hwnd)
                self.windowEffect.removeBackgroundEffect(hwnd)
                # Reset DWMWA_SYSTEMBACKDROP_TYPE (38) to DWMSBT_NONE (1) to undo FramelessWindow/FluentWidget Mica init
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, 38, ctypes.byref(ctypes.c_int(1)), 4
                )
                self.windowEffect.addWindowAnimation(hwnd)
                self.windowEffect.addShadowEffect(hwnd)
            except Exception:
                pass
        self.setStyleSheet(f"PlayerWindow {{ background-color: {bg_col}; }}")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        from PyQt6.QtGui import QPalette
        win_pal = self.palette()
        win_pal.setColor(QPalette.ColorRole.Window, QColor(bg_col))
        self.setPalette(win_pal)
        
        self.widgetLayout.setContentsMargins(0, 32, 0, 0)

        # Add a left margin to the logo by inserting spacing at the beginning of the layout (prevents squeezing)
        self.titleBar.hBoxLayout.insertSpacing(0, 12)

        # Remove titleLabel from the layout so we can position it manually and center it perfectly relative to the window width
        if hasattr(self.titleBar, 'titleLabel') and self.titleBar.titleLabel:
            self.titleBar.hBoxLayout.removeWidget(self.titleBar.titleLabel)

        # ---- Application state ----------------------------------------
        self.active_skins_dialog = None
        self.currentFilePath = None
        self.currentVideoPath = None

        self.playlistData = load_markers()
        self.isPingPong = True
        self.isForward = True
        self.zoomLevel = 1.0
        self.markers = []
        self.active_loop_start = 0
        self.active_loop_end = 0
        self.needs_range_update = True
        self.fps = 30.0
        self.userMutedIntent = False
        self.isMirrored = False
        self.isMirroredVertical = False
        self.rotationAngle = 0
        self.last_transform_state = None
        self.is_loading_video = False
        self.isSyncLocked = False

        # ---- Media player ---------------------------------------------
        from core.audio_adapter import MediaPlayerAdapter
        self.mediaPlayer = MediaPlayerAdapter(self)
        self.audioOutput = QAudioOutput()
        self.mediaPlayer.setAudioOutput(self.audioOutput)

        # ---- System volume --------------------------------------------
        from utils import get_system_volume_control
        self.volume_ctrl = get_system_volume_control()

        # ---- Cache / playback variables --------------------------------
        self.cached_frame_dict = {}
        self.current_temp_dir = None
        self.extraction_thread = None
        self.cached_file_path = None
        self.current_cache_index = 0
        self.last_extracted_center = -1
        self.cache_window_half = self.config.get('cache_window', 900)
        self.is_zoomed_loop = False
        self.is_zoomed_window = False
        self.zoom_window_anchor = 0
        self.total_frames = 0
        self.is_playing = False
        self.is_scrubbing = False
        self.was_playing_before_cache_miss = False

        # ---- Shortcuts ------------------------------------------------
        self.shortcuts = self.config.get('shortcuts', {})
        if 'act_full_screen' not in self.shortcuts:
            self.shortcuts['act_full_screen'] = int(Qt.Key.Key_F)
        if 'reset_zoom' not in self.shortcuts:
            self.shortcuts['reset_zoom'] = int(Qt.Key.Key_R)

        # ---- Build UI (UIMixin) ----------------------------------------
        self.init_ui()
        if hasattr(self, 'view') and self.view:
            self.view.strokesChanged.connect(self.save_drawings_to_markers)
        self.init_subtitle_state()
        self.init_audio_state()
        self.init_compare_state()
        if hasattr(self, 'refresh_custom_styles'):
            self.refresh_custom_styles()
        
        # Load palette color
        palette = self.config.get('palette', ['#000000', '#FFFFFF', '#FF0000', '#FFFF00', '#00FF00', '#0000FF'])
        active_idx = self.config.get('active_color_index', 2)
        if 0 <= active_idx < len(palette):
            self.view.pen_color = QColor(palette[active_idx])
        
        # Update preview
        self.update_pen_preview()

        # ---- Media player signal connections ---------------------------
        self.mediaPlayer.durationChanged.connect(self.update_duration)
        self.mediaPlayer.playbackStateChanged.connect(self.handle_state_change)
        self.mediaPlayer.mediaStatusChanged.connect(self.handle_status_change)
        self.mediaPlayer.metaDataChanged.connect(self.handle_metadata_change)
        self.mediaPlayer.errorOccurred.connect(self.handle_media_error)

        # ---- Playback timer -------------------------------------------
        self.playbackTimer = QTimer()
        self.playbackTimer.setTimerType(Qt.TimerType.PreciseTimer)
        self.playbackTimer.timeout.connect(self.advance_frame)
        self.elapsedTimer = QElapsedTimer()
        self.last_advance_ms = 0

        # ---- UDP Multi-Instance Sync ----------------------------------
        self.init_ipc_sync()

        # ---- Window geometry based on screen dimensions ----------------
        self.init_window_geometry()

        # ---- Startup FFmpeg/FFprobe availability check ----------------
        QTimer.singleShot(350, self._check_media_tools_on_startup)

    def _check_media_tools_on_startup(self):
        from core.paths import check_media_tools_available
        from translations import tr
        from qfluentwidgets import InfoBar, InfoBarPosition
        ffmpeg_ok, ffprobe_ok = check_media_tools_available()
        missing = []
        if not ffmpeg_ok:
            missing.append("ffmpeg")
        if not ffprobe_ok:
            missing.append("ffprobe")
        if missing:
            InfoBar.warning(
                title=tr('ffmpeg_missing_title'),
                content=tr('ffmpeg_missing_msg').format(tools=", ".join(missing)),
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                position=InfoBarPosition.TOP,
                duration=8000,
                parent=self,
            )

    def init_window_geometry(self):
        """Set initial window size and position based on screen dimensions (one tier smaller than screen)."""
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QApplication

        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if not screen:
            self.resize(1440, 810)
            return

        avail = screen.availableGeometry()
        sw = avail.width()
        sh = avail.height()

        # Resolution tiers (one category smaller than current screen resolution):
        # 4K UHD (>= 3840) -> 2560 x 1440
        # QHD 2K (>= 2560) -> 1920 x 1080
        # Full HD (>= 1920) -> 1440 x 810 (e.g. 1920 -> 1440)
        # HD+ (>= 1600) -> 1280 x 720
        # HD (>= 1280) -> 1024 x 576
        # Smaller (< 1280) -> 960 x 540
        if sw >= 3840:
            w, h = 2560, 1440
        elif sw >= 2560:
            w, h = 1920, 1080
        elif sw >= 1920:
            w, h = 1440, 810
        elif sw >= 1600:
            w, h = 1280, 720
        elif sw >= 1280:
            w, h = 1024, 576
        else:
            w, h = 960, 540

        # Safety clamp to ensure window fits inside available screen work area with margin
        max_w = int(sw * 0.9)
        max_h = int(sh * 0.9)
        if w > max_w or h > max_h:
            scale = min(max_w / w, max_h / h)
            w = int(w * scale)
            h = int(h * scale)

        self.resize(w, h)

        # Center window in the available workspace of the active monitor
        x = avail.x() + (avail.width() - w) // 2
        y = avail.y() + (avail.height() - h) // 2
        self.move(x, y)



    def updateFrameless(self):
        """Override AcrylicWindow.updateFrameless to avoid Qt 6.10+ NoTitleBarBackgroundHint (-8px frameMargins bug)."""
        if sys.platform == 'win32':
            stay_on_top = (
                Qt.WindowType.WindowStaysOnTopHint
                if self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
                else Qt.WindowType(0)
            )
            self.setWindowFlags(
                Qt.WindowType.Window
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowMinMaxButtonsHint
                | Qt.WindowType.WindowSystemMenuHint
                | stay_on_top
            )
            if hasattr(self, 'windowEffect'):
                hwnd = int(self.winId())
                self.windowEffect.addWindowAnimation(hwnd)
                self.windowEffect.addShadowEffect(hwnd)
            self._apply_win32_window_icon()
        else:
            super().updateFrameless()

    def _apply_win32_window_icon(self):
        """Ensure Windows taskbar and Alt+Tab display the application icon for frameless windows."""
        if sys.platform != 'win32':
            return
        try:
            import ctypes
            import win32con
            import win32gui

            hwnd = int(self.winId())
            ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            new_ex_style = (ex_style | win32con.WS_EX_APPWINDOW) & ~win32con.WS_EX_TOOLWINDOW
            if new_ex_style != ex_style:
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, new_ex_style)

            icon_path = get_resource_path("resources/app_icon.ico")
            if os.path.exists(icon_path):
                user32 = ctypes.windll.user32
                IMAGE_ICON = 1
                LR_LOADFROMFILE = 0x0010
                if not getattr(self, '_win32_hicon_big', None):
                    cx = user32.GetSystemMetrics(win32con.SM_CXICON)
                    cy = user32.GetSystemMetrics(win32con.SM_CYICON)
                    self._win32_hicon_big = user32.LoadImageW(None, icon_path, IMAGE_ICON, cx, cy, LR_LOADFROMFILE)
                if not getattr(self, '_win32_hicon_small', None):
                    cxs = user32.GetSystemMetrics(win32con.SM_CXSMICON)
                    cys = user32.GetSystemMetrics(win32con.SM_CYSMICON)
                    self._win32_hicon_small = user32.LoadImageW(None, icon_path, IMAGE_ICON, cxs, cys, LR_LOADFROMFILE)

                if self._win32_hicon_big:
                    win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_BIG, self._win32_hicon_big)
                    user32.SetClassLongPtrW(hwnd, -14, self._win32_hicon_big)  # GCLP_HICON
                if self._win32_hicon_small:
                    win32gui.SendMessage(hwnd, win32con.WM_SETICON, win32con.ICON_SMALL, self._win32_hicon_small)
                    user32.SetClassLongPtrW(hwnd, -34, self._win32_hicon_small)  # GCLP_HICONSM
        except Exception:
            pass

    def refreshBackgroundBlurEffect(self):
        """No-op: prevent AcrylicWindow from toggling WS_THICKFRAME / SWP_FRAMECHANGED on maximize."""
        pass

    def showEvent(self, event):
        super().showEvent(event)
        if sys.platform == 'win32' and hasattr(self, 'windowEffect') and not getattr(self, '_win32_frame_initialized', False):
            self._win32_frame_initialized = True
            try:
                import ctypes
                import win32con
                import win32gui
                hwnd = int(self.winId())
                self.windowEffect.disableBlurBehindWindow(hwnd)
                self.windowEffect.removeBackgroundEffect(hwnd)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, 38, ctypes.byref(ctypes.c_int(1)), 4
                )
                self.windowEffect.addWindowAnimation(hwnd)
                self.windowEffect.addShadowEffect(hwnd)
                self._apply_win32_window_icon()
                win32gui.SetWindowPos(
                    hwnd, None, 0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER
                    | win32con.SWP_NOACTIVATE | win32con.SWP_FRAMECHANGED
                )
            except Exception:
                pass

    def closeEvent(self, event):
        super().closeEvent(event)
        if sys.platform == 'win32':
            try:
                import ctypes
                for attr in ('_win32_hicon_big', '_win32_hicon_small'):
                    hicon = getattr(self, attr, None)
                    if hicon:
                        ctypes.windll.user32.DestroyIcon(hicon)
                        setattr(self, attr, None)
            except Exception:
                pass

    def refresh_window_frame(self):
        title = getattr(self, '_original_window_title', self.windowTitle())
        self.customSetTitle(title)
        if hasattr(self, 'playlistContainer') and self.playlistContainer:
            self.playlistContainer.update()
        if hasattr(self, 'controlsCard') and self.controlsCard:
            self.controlsCard.update()
        if hasattr(self, 'playerInterface') and self.playerInterface:
            self.playerInterface.update()
        if hasattr(self, 'stackedWidget') and self.stackedWidget:
            self.stackedWidget.update()
        if hasattr(self, 'view') and self.view and self.view.viewport():
            self.view.viewport().update()
        self.update()

    def setWindowTitle(self, title):
        super().setWindowTitle(title)
        self.customSetTitle(title)

    def customSetTitle(self, title):
        self._original_window_title = title
        if hasattr(self, 'titleBar') and hasattr(self.titleBar, 'titleLabel') and self.titleBar.titleLabel:
            from PyQt6.QtGui import QFontMetrics
            from PyQt6.QtCore import Qt
            
            title_lbl = self.titleBar.titleLabel
            max_w = max(100, self.width() - 320)
            metrics = QFontMetrics(title_lbl.font())
            elided = metrics.elidedText(title, Qt.TextElideMode.ElideRight, max_w)
            title_lbl.setText(elided)
            title_lbl.adjustSize()
            
            margins = self.titleBar.hBoxLayout.contentsMargins()
            content_h = self.titleBar.height() - margins.top() - margins.bottom()
            x = (self.titleBar.width() - title_lbl.width()) // 2
            y = margins.top() + (content_h - title_lbl.height()) // 2
            title_lbl.move(x, y)
            self.titleBar.update()



    def event(self, event):
        from PyQt6.QtCore import QEvent
        if event.type() in (QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate, QEvent.Type.ActivationChange):
            self.refresh_window_frame()
        return super().event(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Fix the title bar position and size when navigationInterface is hidden
        if hasattr(self, 'titleBar') and not getattr(self, 'is_full_screen', False):
            self.titleBar.move(0, 0)
            self.titleBar.resize(self.width(), self.titleBar.height())
            
            # Manually center titleLabel strictly relative to the window width, applying elide to prevent overlaps
            if hasattr(self.titleBar, 'titleLabel') and self.titleBar.titleLabel:
                full_text = getattr(self, '_original_window_title', self.windowTitle())
                self.customSetTitle(full_text)

        if getattr(self, 'is_full_screen', False):
            # Reposition title bar overlay in fullscreen
            if hasattr(self, 'titleBar') and self.titleBar.isVisible():
                self.titleBar.move(0, 0)
                self.titleBar.resize(self.width(), self.titleBar.height())
            # Reposition controls card overlay in fullscreen
            if hasattr(self, 'controlsCard') and self.controlsCard.parent() == self:
                h = max(80, self.controlsCard.sizeHint().height())
                self.controlsCard.setGeometry(0, self.height() - h, self.width(), h)
        else:
            # In windowed mode, ensure controlsCard is inside playerLayout if it was reparented to self
            if hasattr(self, 'controlsCard') and self.controlsCard.parent() == self:
                if hasattr(self, 'playerLayout') and hasattr(self, 'playerInterface'):
                    self.controlsCard.setParent(self.playerInterface)
                    self.playerLayout.addWidget(self.controlsCard, stretch=0)
                    self.controlsCard.show()

        if hasattr(self, 'update_sidebar_fullscreen_state'):
            self.update_sidebar_fullscreen_state()
        if hasattr(self, 'update_sidebar_margins'):
            self.update_sidebar_margins()
        if hasattr(self, 'position_subtitle_label'):
            self.position_subtitle_label()
        if hasattr(self, 'playerInterface'):
            self.playerInterface.update()
        self.update()

