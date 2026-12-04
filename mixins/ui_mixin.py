"""
UIMixin — top-level init_ui orchestrator, playlist sidebar, drawing sidebar,
          controls bar, keyboard events.
"""

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QPixmap, QIcon
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFrame,
                              QSplitter, QLabel, QGridLayout,
                              QGraphicsScene, QGraphicsView,
                              QAbstractItemView)
from qfluentwidgets import (FluentIcon, ToolButton, CaptionLabel,
                             SwitchButton, PushButton)
from components import DropListWidget, MarkerSlider, ZoomView, GPUPixmapItem
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from styles import (FLUENT_SLIDER_STYLE, COMPACT_BTN_STYLE, MENU_STYLE,
                    ACTION_BTN_STYLE, TOOL_BTN_STYLE)
from translations import tr
from PyQt6.QtWidgets import QMenu, QButtonGroup
from PyQt6.QtMultimedia import QMediaDevices
import qfluentwidgets
import ctypes

# Import sub-mixins
from mixins.ui.playlist_sidebar_ui import PlaylistSidebarUIMixin
from mixins.ui.drawing_sidebar_ui import DrawingSidebarUIMixin
from mixins.ui.controls_card_ui import ControlsCardUIMixin
from mixins.ui.style_mixin import StyleUIMixin
from mixins.ui.shortcut_mixin import ShortcutUIMixin
from mixins.ui.fullscreen_mixin import FullscreenUIMixin
from mixins.ui.subtitle_sidebar_ui import SubtitleSidebarUIMixin
from mixins.ui.audio_sidebar_ui import AudioSidebarUIMixin

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QMainWindow, QStackedWidget, QHBoxLayout
    from qfluentwidgets import NavigationInterface
    from PyQt6.QtMultimedia import QAudioOutput
    from config import Configuration
    UIMixinBase = QMainWindow
else:
    UIMixinBase = object

class UIMixin(
    PlaylistSidebarUIMixin,
    DrawingSidebarUIMixin,
    ControlsCardUIMixin,
    StyleUIMixin,
    ShortcutUIMixin,
    FullscreenUIMixin,
    SubtitleSidebarUIMixin,
    AudioSidebarUIMixin,
    UIMixinBase
):
    if TYPE_CHECKING:
        stackedWidget: QStackedWidget
        navigationInterface: NavigationInterface
        hBoxLayout: QHBoxLayout
        config: Configuration
        audioOutput: QAudioOutput
        pixmapItem: GPUPixmapItem | None
        update_ui_texts: callable

class PlayerInterface(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAutoFillBackground(True)
        from PyQt6.QtGui import QPalette
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Window, Qt.GlobalColor.black)
        self.setPalette(palette)

    def paintEvent(self, event):
        from PyQt6.QtGui import QPainter
        painter = QPainter(self)
        painter.fillRect(event.rect(), Qt.GlobalColor.black)
        painter.end()
        super().paintEvent(event)

class UIMixin(
    PlaylistSidebarUIMixin,
    DrawingSidebarUIMixin,
    ControlsCardUIMixin,
    StyleUIMixin,
    ShortcutUIMixin,
    FullscreenUIMixin,
    SubtitleSidebarUIMixin,
    AudioSidebarUIMixin,
    UIMixinBase
):
    if TYPE_CHECKING:
        from config import Configuration
        from PyQt6.QtMultimedia import QAudioOutput
        from components import GPUPixmapItem
        config: Configuration
        audioOutput: QAudioOutput
        pixmapItem: GPUPixmapItem | None
        update_ui_texts: callable

    def init_ui(self):
        # Main interface widget
        self.playerInterface = PlayerInterface()
        self.playerLayout = QVBoxLayout(self.playerInterface)
        self.playerLayout.setContentsMargins(0, 0, 0, 0)
        self.playerLayout.setSpacing(0)

        # Ensure stackedWidget also fills background properly
        if hasattr(self, 'stackedWidget'):
            self.stackedWidget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self.stackedWidget.setAutoFillBackground(True)
            from PyQt6.QtGui import QPalette
            stk_pal = self.stackedWidget.palette()
            stk_pal.setColor(QPalette.ColorRole.Window, Qt.GlobalColor.black)
            self.stackedWidget.setPalette(stk_pal)

        self.mainSplitter = QSplitter(Qt.Orientation.Horizontal)
        self.mainSplitter.setHandleWidth(1)
        self.mainSplitter.setStyleSheet("QSplitter::handle { background: transparent; }")

        self.scene = QGraphicsScene()
        self.view = ZoomView(self.scene, self.playerInterface)
        
        self.view.filesDropped.connect(self.handle_view_drop)
        
        self.view.zoomChanged.connect(self.on_user_zoom_changed)
        self.view.setStyleSheet("border: none; background: black;")

        # Build all sidebars (mixin methods)
        
        self.init_global_settings_sidebar()
        self.init_video_settings_sidebar()
        self.init_image_adj_sidebar()
        self.init_subtitle_sidebar()
        self.init_audio_sidebar()
        self._init_playlist_sidebar()
        self._init_drawing_sidebar()

        for container in [
            self.globalSettingsContainer, self.settingsContainer, self.imageAdjContainer,
            self.subtitleContainer, self.audioContainer, self.playlistContainer, self.drawingContainer
        ]:
            if hasattr(container, 'setAttribute'):
                container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.mainSplitter.addWidget(self.globalSettingsContainer)
        self.mainSplitter.addWidget(self.settingsContainer)
        self.mainSplitter.addWidget(self.imageAdjContainer)
        self.mainSplitter.addWidget(self.subtitleContainer)
        self.mainSplitter.addWidget(self.view)
        self.mainSplitter.addWidget(self.audioContainer)
        self.mainSplitter.addWidget(self.playlistContainer)
        self.mainSplitter.addWidget(self.drawingContainer)
        self.mainSplitter.setStretchFactor(4, 1)
        self.mainSplitter.setSizes([0, 0, 0, 0, 10000, 0, 260, 0])

        self.playerLayout.addWidget(self.mainSplitter, stretch=1)

        # Pen preview (needs to happen after drawing sidebar is built)
        
        self.update_pen_preview()

        self.pixmapItem = GPUPixmapItem()
        self.update_gpu_state()
        self.scene.addItem(self.pixmapItem)

        # Loading overlay
        from styles import get_styles
        default_styles = get_styles(self.config.get('accent_color', '#00f2ff'), self.config.get('bg_color', '#202020'))

        self.loadingOverlay = QLabel(tr('caching'), self.view)
        self.loadingOverlay.setStyleSheet(default_styles['LOADING_OVERLAY_STYLE'])
        self.loadingOverlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loadingOverlay.hide()

        # Dynamic show/setText overrides to keep overlay geometry and font synchronized with the video frame bounds
        orig_show = self.loadingOverlay.show
        orig_setText = self.loadingOverlay.setText
        
        def custom_show():
            orig_show()
            if hasattr(self, 'update_loading_overlay_geometry'):
                self.update_loading_overlay_geometry()
                
        def custom_setText(text):
            orig_setText(text)
            if hasattr(self, 'update_loading_overlay_geometry'):
                self.update_loading_overlay_geometry()
                
        self.loadingOverlay.show = custom_show
         
        self.loadingOverlay.setText = custom_setText

        # Chronometer Overlay
        self.chronometerOverlay = QFrame(self.view)
        self.chronometerOverlay.setStyleSheet(default_styles['CHRONO_OVERLAY_STYLE'])
        self.chronometerOverlayLayout = QVBoxLayout(self.chronometerOverlay)
        self.chronometerOverlayLayout.setContentsMargins(12, 10, 12, 10)
        self.chronometerOverlayLayout.setSpacing(4)
        
        self.chronoTimeLabel = QLabel("00:00.000")
        accent = self.config.get('accent_color', '#00f2ff')
        inverse_text = self.config.get('inverse_text', False)
        fg_color = "#1c1c1c" if inverse_text else "#ffffff"
        self.chronoTimeLabel.setStyleSheet(f"font-size: 24px; font-weight: bold; font-family: 'Segoe UI Semibold', 'Courier New'; color: {accent};")
        self.chronoSectionLabel = QLabel("")
        self.chronoSectionLabel.setStyleSheet(f"font-size: 12px; color: {fg_color}; line-height: 140%;")
        self.chronoPositionLabel = QLabel("")
        self.chronoPositionLabel.setStyleSheet(f"font-size: 12px; color: {fg_color}; line-height: 140%;")
        
        self.chronometerOverlayLayout.addWidget(self.chronoTimeLabel)
        self.chronometerOverlayLayout.addWidget(self.chronoSectionLabel)
        self.chronometerOverlayLayout.addWidget(self.chronoPositionLabel)
        
        self.chronometerOverlay.adjustSize()
        self.chronometerOverlay.move(20, 20)
        self.chronometerOverlay.hide()

        # Premium drag feature
        def overlayMousePressEvent(event):
            if event.button() == Qt.MouseButton.LeftButton:
                
                self.chronometerOverlay._drag_start_pos = event.globalPosition().toPoint() - self.chronometerOverlay.pos()
                event.accept()
                
        def overlayMouseMoveEvent(event):
            if event.buttons() & Qt.MouseButton.LeftButton and hasattr(self.chronometerOverlay, '_drag_start_pos'):
                new_pos = event.globalPosition().toPoint() - self.chronometerOverlay._drag_start_pos
                vx = max(10, min(self.view.width() - self.chronometerOverlay.width() - 10, new_pos.x()))
                vy = max(10, min(self.view.height() - self.chronometerOverlay.height() - 10, new_pos.y()))
                self.chronometerOverlay.move(vx, vy)
                event.accept()

         
        self.chronometerOverlay.mousePressEvent = overlayMousePressEvent
         
        self.chronometerOverlay.mouseMoveEvent = overlayMouseMoveEvent

        # Controls card
        self._init_controls_card()

        self.playerLayout.addWidget(self.controlsCard, stretch=0)
        self.playerLayout.setContentsMargins(0, 0, 0, 0)

        # Register with FluentWindow
        self.playerInterface.setObjectName("playerInterface")
        self.stackedWidget.addWidget(self.playerInterface)
        self.stackedWidget.setCurrentWidget(self.playerInterface)
        self.navigationInterface.hide()
        self.navigationInterface.setFixedWidth(0)
        self.stackedWidget.setContentsMargins(0, 0, 0, 0)
        self.hBoxLayout.setContentsMargins(0, 0, 0, 0)
        self.hBoxLayout.setSpacing(0)
        self.playerLayout.setContentsMargins(0, 0, 0, 0)
        self.playerLayout.setSpacing(0)


        # Startup audio device
        device_id = self.config.get('audio_device', '')
        if device_id:
            for device in QMediaDevices.audioOutputs():
                d_id = (device.id().data().decode()
                        if hasattr(device.id(), 'data') else str(device.id()))
                if d_id == device_id:
                    self.audioOutput.setDevice(device)
                    break

        self.refresh_custom_styles()
        self.update_ui_texts()
        self.is_full_screen = False
        self.sidebar_states_before_fs = {}
        self.setup_shortcuts()

    def update_gpu_state(self):
        if hasattr(self, 'view') and self.pixmapItem is not None:
            enabled = self.config.get('gpu_acceleration', False)
            
            # Switch viewport dynamically
            if enabled:
                if not isinstance(self.view.viewport(), QOpenGLWidget):
                    gl_v = QOpenGLWidget()
                    gl_v.setUpdateBehavior(QOpenGLWidget.UpdateBehavior.NoPartialUpdate)
                    gl_v.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
                    gl_v.setAutoFillBackground(True)
                    # Force full viewport update to prevent "ghosting" / leaving previous frames
                    self.view.setViewport(gl_v)
                    self.scene.setBackgroundBrush(Qt.GlobalColor.black)
                    self.view.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
            else:
                if isinstance(self.view.viewport(), QOpenGLWidget):
                    from PyQt6.QtWidgets import QWidget
                    self.view.setViewport(QWidget())
                    self.view.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate)
            
            self.pixmapItem.gpu_enabled = enabled
            self.pixmapItem.update()

    def update_sidebar_margins(self):
        if not hasattr(self, 'globalSettingsLayout') or not hasattr(self, 'settingsLayout') \
           or not hasattr(self, 'drawingSidebarLayout') or not hasattr(self, 'playlistLayout'):
            return

        bottom_margin = 10
            
        if hasattr(self, 'globalSettingsLayout'):
            self.globalSettingsLayout.setContentsMargins(10, 10, 4, bottom_margin)
        if hasattr(self, 'settingsLayout'):
            self.settingsLayout.setContentsMargins(10, 10, 4, bottom_margin)
        if hasattr(self, 'imageAdjLayout'):
            self.imageAdjLayout.setContentsMargins(10, 10, 4, bottom_margin)
        if hasattr(self, 'subtitleLayout'):
            self.subtitleLayout.setContentsMargins(10, 10, 4, bottom_margin)
        if hasattr(self, 'audioLayout'):
            self.audioLayout.setContentsMargins(10, 10, 4, bottom_margin)
        if hasattr(self, 'drawingSidebarLayout'):
            self.drawingSidebarLayout.setContentsMargins(10, 10, 4, bottom_margin)
        if hasattr(self, 'playlistLayout'):
            self.playlistLayout.setContentsMargins(10, 10, 4, bottom_margin)

    def update_sidebar_fullscreen_state(self):
        if not hasattr(self, 'globalSettingsContainer') or not hasattr(self, 'settingsContainer') \
           or not hasattr(self, 'imageAdjContainer') or not hasattr(self, 'playlistContainer') \
           or not hasattr(self, 'drawingContainer') or not hasattr(self, 'mainSplitter'):
            return

        is_fs = getattr(self, 'is_full_screen', False)
        
        sidebars = [
            ('global_settings', self.globalSettingsContainer, 'left', 0),
            ('settings', self.settingsContainer, 'left', 1),
            ('image_adj', self.imageAdjContainer, 'left', 2),
            ('subtitle', self.subtitleContainer, 'left', 3),
            ('audio', self.audioContainer, 'right', 5),
            ('playlist', self.playlistContainer, 'right', 6),
            ('drawing', self.drawingContainer, 'right', 7)
        ]
        
        if is_fs:
            h = self.controlsCard.height() if (hasattr(self, 'controlsCard') and not self.controlsCard.isHidden()) else 0
            sidebar_height = self.height() - h if h > 0 else self.height()
            
            title_bar_h = self.titleBar.height() if hasattr(self, 'titleBar') and not self.titleBar.isHidden() else 0
            for name, container, side, original_idx in sidebars:
                was_visible = not container.isHidden()
                if container.parent() != self:
                    container.setParent(self)
                # Keep original visibility state
                container.setVisible(was_visible)
                
                if was_visible:
                    container.raise_()
                    width = 260
                    x = 0 if side == 'left' else (self.width() - width)
                    container.setGeometry(x, title_bar_h, width, sidebar_height - title_bar_h)
            
            # Always raise the title bar and controls card above the sidebars in fullscreen
            if hasattr(self, 'titleBar'):
                self.titleBar.raise_()
            if hasattr(self, 'controlsCard') and not self.controlsCard.isHidden():
                self.controlsCard.raise_()

            # Overlays changed size/visibility: refit the frame into the free area
            # so the title bar and controls card never cut it off.
            if getattr(self, 'zoomLevel', 1.0) == 1.0 and hasattr(self, 'fit_view_to_frame'):
                self.fit_view_to_frame()
        else:
            # Restore to mainSplitter in original index order
            for name, container, side, original_idx in sidebars:
                was_visible = not container.isHidden()
                if container.parent() != self.mainSplitter:
                    self.mainSplitter.insertWidget(original_idx, container)
                container.setVisible(was_visible)
            
            # Enforce mutual exclusivity on the same side in windowed mode
            if not self.globalSettingsContainer.isHidden():
                if not self.settingsContainer.isHidden(): self.settingsContainer.hide()
                if not self.imageAdjContainer.isHidden(): self.imageAdjContainer.hide()
                if not self.subtitleContainer.isHidden(): self.subtitleContainer.hide()
            if not self.settingsContainer.isHidden():
                if not self.globalSettingsContainer.isHidden(): self.globalSettingsContainer.hide()
                if not self.imageAdjContainer.isHidden(): self.imageAdjContainer.hide()
                if not self.subtitleContainer.isHidden(): self.subtitleContainer.hide()
            if not self.imageAdjContainer.isHidden():
                if not self.globalSettingsContainer.isHidden(): self.globalSettingsContainer.hide()
                if not self.settingsContainer.isHidden(): self.settingsContainer.hide()
                if not self.subtitleContainer.isHidden(): self.subtitleContainer.hide()
            if not self.subtitleContainer.isHidden():
                if not self.globalSettingsContainer.isHidden(): self.globalSettingsContainer.hide()
                if not self.settingsContainer.isHidden(): self.settingsContainer.hide()
                if not self.imageAdjContainer.isHidden(): self.imageAdjContainer.hide()

            if hasattr(self, 'audioContainer') and not self.audioContainer.isHidden():
                if not self.playlistContainer.isHidden():
                    self.playlistContainer.hide()
                if not self.drawingContainer.isHidden():
                    self.drawingContainer.hide()
            if not self.playlistContainer.isHidden() and not self.drawingContainer.isHidden():
                self.drawingContainer.hide()
            
            # Restore windowed sizes dynamically based on actual visibility of the sidebars
            sizes = [
                260 if not self.globalSettingsContainer.isHidden() else 0,
                260 if not self.settingsContainer.isHidden() else 0,
                260 if not self.imageAdjContainer.isHidden() else 0,
                260 if not self.subtitleContainer.isHidden() else 0,
                10000,
                260 if hasattr(self, 'audioContainer') and not self.audioContainer.isHidden() else 0,
                260 if not self.playlistContainer.isHidden() else 0,
                260 if not self.drawingContainer.isHidden() else 0
            ]
            self.mainSplitter.setSizes(sizes)

        # Trigger full window update to clear any reparenting ghost artifacts in backing store
        self.update()
        if hasattr(self, 'playerInterface'):
            self.playerInterface.update()
