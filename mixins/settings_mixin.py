"""
SettingsMixin — video settings sidebar builder (speed, zoom, cache,
                image adjustments, loop controls, action grid).
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QFrame, QVBoxLayout, QHBoxLayout,
                              QWidget, QComboBox)
from components import SafeSpinBox as QSpinBox, NoWheelSlider
from qfluentwidgets import (CaptionLabel, SwitchButton, PushButton,
                             SingleDirectionScrollArea, ToolButton, FluentIcon,
                             FluentIconBase, Theme)
from styles import (FLUENT_SLIDER_STYLE, TOOL_BTN_STYLE, ACTION_BTN_STYLE, get_color_tokens)
from translations import tr
import os


class LocalIcon(FluentIconBase):
    def __init__(self, filename):
        self.filename = filename

    def path(self, theme=Theme.AUTO):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(base_dir, 'resources', self.filename)


LOCK_ICON = LocalIcon('lock.svg')
UNLOCK_ICON = LocalIcon('unlock.svg')



from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QMainWindow, QSlider, QLabel, QComboBox
    from config import Configuration
    SettingsMixinBase = QMainWindow
else:
    SettingsMixinBase = object


class SettingsMixin(SettingsMixinBase):
    if TYPE_CHECKING:
        config: Configuration
        cache_window_half: int
        cacheValueLabel: QSpinBox
        cacheSlider: QSlider
        chunkCombo: QComboBox
        loopCombo: QComboBox
        speedSlider: QSlider
        speedValueLabel: QSpinBox
        zoomSlider: QSlider
        zoomValueLabel: QSpinBox
        isSpeedLocked: bool
        speedLockBtn: ToolButton
        is_motion_photo: bool
        
        update_zoom: callable
        update_pixmap_from_cache: callable

    def init_video_settings_sidebar(self):
        self._color_tokens = get_color_tokens(
            self.config.get('accent_color', '#00f2ff'),
            self.config.get('bg_color', '#202020'),
            self.config.get('inverse_text', False)
        )
        t = self._color_tokens
        self.settingsContainer = QFrame()
        self.settingsContainer.setMinimumWidth(260)
        self.settingsContainer.setStyleSheet(f"background: {t['bg']}; border: none;")
        self.settingsLayout = QVBoxLayout(self.settingsContainer)
        self.settingsLayout.setContentsMargins(10, 10, 4, 10)
        self.settingsLayout.setSpacing(6)

        self.settingsTitle = CaptionLabel(tr('video_settings'))
        self.settingsTitle.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {t['fg']};")
        self.settingsLayout.addWidget(self.settingsTitle)

        self.scrollArea = SingleDirectionScrollArea(self.settingsContainer, Qt.Orientation.Vertical)
        self.scrollArea.setWidgetResizable(True)
        self.scrollArea.setStyleSheet("background: transparent; border: none;")
        self.scrollArea.setFrameShape(QFrame.Shape.NoFrame)
        self.scrollArea.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scrollArea.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.settingsScrollWidget = QWidget()
        self.settingsScrollWidget.setStyleSheet("background: transparent;")
        self.settingsInnerLayout = QVBoxLayout(self.settingsScrollWidget)
        self.settingsInnerLayout.setContentsMargins(0, 0, 0, 0)
        self.settingsInnerLayout.setSpacing(6)

        self.scrollArea.setWidget(self.settingsScrollWidget)
        self.settingsLayout.addWidget(self.scrollArea)

        # Playback Section Header
        self.playbackLabel = CaptionLabel(tr('playback'))
        self.playbackLabel.setStyleSheet(f"font-weight: bold; margin-top: 10px; color: {self._color_tokens['sec_fg']};")
        self.settingsInnerLayout.addWidget(self.playbackLabel)

        self._build_speed_section()
        self._build_seek_step_section()
        self._build_zoom_section()
        self._build_cache_section()
        self._build_loop_section()
        self._build_markers_section()
        self._build_sync_section()
        self._build_compare_section()

        self.settingsInnerLayout.addStretch(1)
        self.settingsContainer.hide()

    # ------------------------------------------------------------------ #
    # Sub-builders                                                         #
    # ------------------------------------------------------------------ #

    def _build_speed_section(self):
        speedHeader = QHBoxLayout()
        self.speedLabel = CaptionLabel(tr('playback_speed'))
        self.speedValueLabel = QSpinBox()
        self.speedValueLabel.setRange(10, 500)
        self.speedValueLabel.setValue(100)
        self.speedValueLabel.setSuffix("%")
        self.speedValueLabel.setFixedWidth(80)
        self.speedValueLabel.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        
        # Speed lock state
        self.isSpeedLocked = self.config.get('speed_locked', False)
        self.speedLockBtn = ToolButton(UNLOCK_ICON, self.settingsContainer)
        self.speedLockBtn.setCheckable(True)
        self.speedLockBtn.setFixedWidth(32)
        self.speedLockBtn.setFixedHeight(32)
        self.speedLockBtn.setStyleSheet("""
            ToolButton {
                background: transparent;
                border: none;
                border-radius: 4px;
            }
            ToolButton:hover {
                background: rgba(255, 255, 255, 0.08);
            }
            ToolButton:pressed {
                background: rgba(255, 255, 255, 0.04);
            }
        """)
        
        def toggle_speed_lock():
            self.isSpeedLocked = not self.isSpeedLocked
            self.config['speed_locked'] = self.isSpeedLocked
            self.config.save()
            self.update_lock_icon()
            
        self.speedLockBtn.clicked.connect(toggle_speed_lock)
        self.update_lock_icon()

        speedHeader.addWidget(self.speedLabel)
        speedHeader.addStretch(1)
        speedHeader.addWidget(self.speedLockBtn)
        speedHeader.addWidget(self.speedValueLabel)

        self.speedSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.speedSlider.setRange(10, 500)
        self.speedSlider.setValue(100)
        self.speedSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.speedSlider.setToolTip(tr('tip_playback_speed'))
        
        def update_speed(val):
            rounded_val = round(val / 5) * 5
            self.speedValueLabel.blockSignals(True)
            self.speedValueLabel.setValue(rounded_val)
            self.speedValueLabel.blockSignals(False)
            if val != rounded_val:
                self.speedSlider.blockSignals(True)
                self.speedSlider.setValue(rounded_val)
                self.speedSlider.blockSignals(False)
            
            # Apply playback speed change
            rate = rounded_val / 100.0
            if hasattr(self, 'mediaPlayer') and self.mediaPlayer is not None:
                self.mediaPlayer.setPlaybackRate(rate)
            if not getattr(self, '_block_broadcast', False) and hasattr(self, 'broadcast_sync_event'):
                
                self.broadcast_sync_event("speed", rounded_val)

        self.speedSlider.valueChanged.connect(update_speed)
        self.speedValueLabel.valueChanged.connect(update_speed)
        
        self.settingsInnerLayout.addLayout(speedHeader)
        self.settingsInnerLayout.addWidget(self.speedSlider)

    def _build_seek_step_section(self):
        seekHeader = QHBoxLayout()
        self.seekStepLabel = CaptionLabel(tr('seek_step'))
        self.seekStepSpin = QSpinBox()
        self.seekStepSpin.setRange(1, 10)
        try:
            current_step = max(1, min(10, int(self.config.get('seek_step_seconds', 5))))
        except (TypeError, ValueError):
            current_step = 5
        self.seekStepSpin.setValue(current_step)
        self.seekStepSpin.setSuffix(" s")
        self.seekStepSpin.setFixedWidth(80)
        self.seekStepSpin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.seekStepSpin.setToolTip(tr('tip_seek_step'))

        seekHeader.addWidget(self.seekStepLabel)
        seekHeader.addStretch(1)
        seekHeader.addWidget(self.seekStepSpin)

        self.seekStepSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.seekStepSlider.setRange(1, 10)
        self.seekStepSlider.setSingleStep(1)
        self.seekStepSlider.setPageStep(1)
        self.seekStepSlider.setValue(current_step)
        self.seekStepSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.seekStepSlider.setToolTip(tr('tip_seek_step'))

        def update_seek_step(val):
            step = max(1, min(10, int(val)))
            self.seekStepSpin.blockSignals(True)
            self.seekStepSpin.setValue(step)
            self.seekStepSpin.blockSignals(False)
            self.seekStepSlider.blockSignals(True)
            self.seekStepSlider.setValue(step)
            self.seekStepSlider.blockSignals(False)
            self.config['seek_step_seconds'] = step
            self.config.save()
            if hasattr(self, 'update_seek_step_tooltips'):
                self.update_seek_step_tooltips()

        self.seekStepSlider.valueChanged.connect(update_seek_step)
        self.seekStepSpin.valueChanged.connect(update_seek_step)

        self.settingsInnerLayout.addLayout(seekHeader)
        self.settingsInnerLayout.addWidget(self.seekStepSlider)

    def _build_zoom_section(self):
        zoomGroup = QVBoxLayout()
        zoomGroup.setSpacing(5)
        zoomHeader = QHBoxLayout()
        self.zoomLabel = CaptionLabel(tr('zoom'))
        self.zoomResetBtn = ToolButton(FluentIcon.SYNC, self.settingsContainer)
        self.zoomResetBtn.setFixedSize(24, 24)
        self.zoomResetBtn.setToolTip(tr('tip_reset_zoom'))
        self.zoomResetBtn.setStyleSheet("""
            ToolButton {
                background: transparent;
                border: none;
                border-radius: 4px;
            }
            ToolButton:hover {
                background: rgba(255, 255, 255, 0.08);
            }
            ToolButton:pressed {
                background: rgba(255, 255, 255, 0.04);
            }
        """)
        if hasattr(self, 'reset_zoom'):
            self.zoomResetBtn.clicked.connect(self.reset_zoom)
        self.zoomValueLabel = QSpinBox()
        self.zoomValueLabel.setRange(100, 1000)
        self.zoomValueLabel.setValue(100)
        self.zoomValueLabel.setSuffix("%")
        self.zoomValueLabel.setFixedWidth(80)
        self.zoomValueLabel.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        zoomHeader.addWidget(self.zoomLabel)
        zoomHeader.addStretch(1)
        zoomHeader.addWidget(self.zoomResetBtn)
        zoomHeader.addWidget(self.zoomValueLabel)
        zoomGroup.addLayout(zoomHeader)

        self.zoomSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.zoomSlider.setRange(100, 1000)
        self.zoomSlider.setValue(100)
        self.zoomSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.zoomSlider.setToolTip(tr('tip_zoom'))
        
        def update_zoom_val(val):
            rounded_val = round(val / 20) * 20
            if rounded_val < 100:
                rounded_val = 100
            
            self.zoomValueLabel.blockSignals(True)
            self.zoomValueLabel.setValue(rounded_val)
            self.zoomValueLabel.blockSignals(False)
            if val != rounded_val:
                self.zoomSlider.blockSignals(True)
                self.zoomSlider.setValue(rounded_val)
                self.zoomSlider.blockSignals(False)
            
            # Apply zoom transform
            self.zoomLevel = rounded_val / 100.0
            if hasattr(self, 'view') and self.view is not None:
                if rounded_val == 100 and hasattr(self, 'fit_view_to_frame'):
                    # 100% means "fit": re-centre the frame in the area left
                    # free by the fullscreen overlays (title bar / controls).
                    self.fit_view_to_frame()
                else:
                    from PyQt6.QtWidgets import QGraphicsView
                    factor = self.zoomLevel / self.view.zoomLevel
                    self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
                    self.view.scale(factor, factor)
                    self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
                    self.view.zoomLevel = self.zoomLevel

        self.zoomSlider.valueChanged.connect(update_zoom_val)
        self.zoomValueLabel.valueChanged.connect(update_zoom_val)
        
        zoomGroup.addWidget(self.zoomSlider)

        self.settingsInnerLayout.addLayout(zoomGroup)

    def _build_cache_section(self):
        cacheGroup = QVBoxLayout()
        cacheGroup.setSpacing(5)
        cacheHeader = QHBoxLayout()
        self.cacheLabel = CaptionLabel(tr('cache_window'))
        self.cacheValueLabel = QSpinBox()
        self.cacheValueLabel.setRange(100, 3000)
        self.cacheValueLabel.setValue(self.cache_window_half)
        self.cacheValueLabel.setFixedWidth(80)
        self.cacheValueLabel.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        cacheHeader.addWidget(self.cacheLabel)
        cacheHeader.addStretch(1)
        cacheHeader.addWidget(self.cacheValueLabel)
        cacheGroup.addLayout(cacheHeader)

        self.cacheSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.cacheSlider.setRange(100, 3000)
        self.cacheSlider.setSingleStep(10)
        self.cacheSlider.setPageStep(50)
        self.cacheSlider.setValue(self.cache_window_half)
        self.cacheSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.cacheSlider.setToolTip(tr('tip_cache_window'))

        def update_cache_size(val):
            rounded_val = (val // 10) * 10
            self.cache_window_half = rounded_val
            self.cacheValueLabel.blockSignals(True)
            self.cacheValueLabel.setValue(rounded_val)
            self.cacheValueLabel.blockSignals(False)
            if val != rounded_val:
                self.cacheSlider.blockSignals(True)
                self.cacheSlider.setValue(rounded_val)
                self.cacheSlider.blockSignals(False)
            
            # Save to config
            self.config['cache_window'] = rounded_val
            self.config.save()
            
            # Debounce: only trigger extraction 300ms after the last slider movement
            if hasattr(self, '_cache_debounce_timer'):
                self._cache_debounce_timer.stop()
            from PyQt6.QtCore import QTimer
            self._cache_debounce_timer = QTimer()
            self._cache_debounce_timer.setSingleShot(True)
            self._cache_debounce_timer.timeout.connect(
                
                lambda: self.request_frame_extraction(self.current_cache_index, force=True)
                        if getattr(self, 'currentFilePath', None) else None
            )
            self._cache_debounce_timer.start(300)

        self.cacheSlider.valueChanged.connect(update_cache_size)
        self.cacheValueLabel.valueChanged.connect(self.cacheSlider.setValue)
        cacheGroup.addWidget(self.cacheSlider)
        
        # Prefetch Chunk Size Combobox
        chunkLayout = QHBoxLayout()
        chunkLayout.setContentsMargins(0, 4, 0, 4)
        self.chunkLabel = CaptionLabel(tr('prefetch_chunk_size'))
        self.chunkCombo = QComboBox()
        self.chunkCombo.addItems([
            tr('chunk_full'),
            tr('chunk_half'),
            tr('chunk_quarter'),
            tr('chunk_sixth')
        ])
        self.chunkCombo.setFixedWidth(120)
        self.chunkCombo.setCurrentIndex(self.config.get('prefetch_chunk_idx', 0))
        
        def update_chunk_idx(idx):
            self.config['prefetch_chunk_idx'] = idx
            self.config.save()
            if getattr(self, 'currentFilePath', None):
                self.request_frame_extraction(self.current_cache_index, force=True)
                
        self.chunkCombo.currentIndexChanged.connect(update_chunk_idx)
        chunkLayout.addWidget(self.chunkLabel)
        chunkLayout.addStretch(1)
        chunkLayout.addWidget(self.chunkCombo)
        cacheGroup.addLayout(chunkLayout)
        
        # --- MJPEG Quality Slider ---
        qvGroup = QVBoxLayout()
        qvGroup.setSpacing(5)
        qvHeader = QHBoxLayout()
        self.qvLabel = CaptionLabel(tr('mjpeg_quality'))
        self.qvValueSpinBox = QSpinBox()
        self.qvValueSpinBox.setRange(1, 31)
        default_qv = self.config.get('qv_value', 2)
        self.qvValueSpinBox.setValue(default_qv)
        self.qvValueSpinBox.setFixedWidth(80)
        self.qvValueSpinBox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        qvHeader.addWidget(self.qvLabel)
        qvHeader.addStretch(1)
        qvHeader.addWidget(self.qvValueSpinBox)
        qvGroup.addLayout(qvHeader)

        self.qvSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.qvSlider.setRange(1, 31)
        self.qvSlider.setValue(default_qv)
        self.qvSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.qvSlider.setToolTip(tr('tip_mjpeg_quality'))
        
        def update_qv(val):
            self.config['qv_value'] = val
            self.config.save()
            
            self.qvValueSpinBox.blockSignals(True)
            self.qvValueSpinBox.setValue(val)
            self.qvValueSpinBox.blockSignals(False)
            
            self.qvSlider.blockSignals(True)
            self.qvSlider.setValue(val)
            self.qvSlider.blockSignals(False)
            
            # Debounce extraction
            if hasattr(self, '_qv_debounce_timer'):
                self._qv_debounce_timer.stop()
            from PyQt6.QtCore import QTimer
            self._qv_debounce_timer = QTimer()
            self._qv_debounce_timer.setSingleShot(True)
            self._qv_debounce_timer.timeout.connect(
                
                lambda: self.request_frame_extraction(self.current_cache_index, force=True)
                        if getattr(self, 'currentFilePath', None) else None
            )
            self._qv_debounce_timer.start(300)

        self.qvSlider.valueChanged.connect(update_qv)
        self.qvValueSpinBox.valueChanged.connect(update_qv)
        qvGroup.addWidget(self.qvSlider)
        cacheGroup.addLayout(qvGroup)
        
        self.settingsInnerLayout.addLayout(cacheGroup)
        hline2 = QFrame()
        hline2.setFrameShape(QFrame.Shape.HLine)
        hline2.setFrameShadow(QFrame.Shadow.Sunken)
        self.settingsInnerLayout.addWidget(hline2)


    def _build_loop_section(self):
        loopGroup = QVBoxLayout()
        loopGroup.setSpacing(10)

        # Loop mode header label
        self.loopLabel = CaptionLabel(tr('loop'))
        self.loopLabel.setStyleSheet(f"font-weight: bold; margin-top: 10px; color: {self._color_tokens['sec_fg']};")
        loopGroup.addWidget(self.loopLabel)

        # The loop mode dropdown combo box
        self.loopCombo = QComboBox()
        self.loopCombo.addItems([tr('loop_none'), tr('loop_forward'), tr('loop_backward'), tr('loop_pingpong')])
        self.loopCombo.setCurrentIndex(3)
        self.loopCombo.setToolTip(tr('tip_loop_mode'))
        
        self.loopCombo.currentIndexChanged.connect(self.on_loop_mode_changed)
        loopGroup.addWidget(self.loopCombo)

        # Advance playlist after loops toggle row
        advancePlaylistRow = QHBoxLayout()
        self.advancePlaylistLabel = CaptionLabel(tr('advance_playlist_after_loop'))
        self.advancePlaylistToggle = SwitchButton()
        self.advancePlaylistToggle.setChecked(self.config.get('advance_playlist_after_loop', False))
        self.advancePlaylistToggle.setOnText(tr('on'))
        self.advancePlaylistToggle.setOffText(tr('off'))
        self.advancePlaylistToggle.setToolTip(tr('tip_advance_playlist_after_loop'))
        
        def toggle_advance_playlist(checked):
            self.config['advance_playlist_after_loop'] = checked
            self.config.save()
            
        self.advancePlaylistToggle.checkedChanged.connect(toggle_advance_playlist)
        advancePlaylistRow.addWidget(self.advancePlaylistLabel)
        advancePlaylistRow.addStretch(1)
        advancePlaylistRow.addWidget(self.advancePlaylistToggle)
        loopGroup.addLayout(advancePlaylistRow)

        # Loop count spin box row
        loopCountHeader = QHBoxLayout()
        self.loopCountLabel = CaptionLabel(tr('advance_playlist_loop_count'))
        self.loopCountSpin = QSpinBox()
        self.loopCountSpin.setRange(1, 10)
        self.loopCountSpin.setValue(self.config.get('advance_playlist_loop_count', 1))
        self.loopCountSpin.setFixedWidth(80)
        self.loopCountSpin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.loopCountSpin.setToolTip(tr('tip_advance_playlist_loop_count'))
        loopCountHeader.addWidget(self.loopCountLabel)
        loopCountHeader.addStretch(1)
        loopCountHeader.addWidget(self.loopCountSpin)
        loopGroup.addLayout(loopCountHeader)

        # Loop count slider
        self.loopCountSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.loopCountSlider.setRange(1, 10)
        self.loopCountSlider.setValue(self.config.get('advance_playlist_loop_count', 1))
        self.loopCountSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.loopCountSlider.setToolTip(tr('tip_advance_playlist_loop_count'))
        
        def change_loop_count(val):
            self.config['advance_playlist_loop_count'] = val
            self.config.save()
            self.loopCountSpin.blockSignals(True)
            self.loopCountSpin.setValue(val)
            self.loopCountSpin.blockSignals(False)
            self.loopCountSlider.blockSignals(True)
            self.loopCountSlider.setValue(val)
            self.loopCountSlider.blockSignals(False)
            
        self.loopCountSlider.valueChanged.connect(change_loop_count)
        self.loopCountSpin.valueChanged.connect(change_loop_count)
        loopGroup.addWidget(self.loopCountSlider)

        # Save loop and Save frame buttons inside the Hurok section
        self.saveLoopButton = PushButton(tr('save_loop'))
        self.saveLoopButton.setToolTip(tr('tip_save_loop'))
        
        self.saveLoopButton.clicked.connect(self.save_loop_segment)
        self.saveFrameButton = PushButton(tr('save_frame'))
        self.saveFrameButton.setToolTip(tr('tip_save_frame'))
        
        self.saveFrameButton.clicked.connect(self.save_current_frame)

        for btn in [self.saveLoopButton, self.saveFrameButton]:
            btn.setStyleSheet(ACTION_BTN_STYLE)

        loopSaveLayout = QHBoxLayout()
        loopSaveLayout.setSpacing(6)
        loopSaveLayout.addWidget(self.saveLoopButton)
        loopSaveLayout.addWidget(self.saveFrameButton)
        loopGroup.addLayout(loopSaveLayout)

        self.settingsInnerLayout.addLayout(loopGroup)

        hline4 = QFrame()
        hline4.setFrameShape(QFrame.Shape.HLine)
        hline4.setFrameShadow(QFrame.Shadow.Sunken)
        self.settingsInnerLayout.addWidget(hline4)

    def _build_markers_section(self):
        markersGroup = QVBoxLayout()
        markersGroup.setSpacing(10)

        # Markers section header
        self.markersTitleLabel = CaptionLabel(tr('markers_title'))
        self.markersTitleLabel.setStyleSheet(f"font-weight: bold; margin-top: 10px; color: {self._color_tokens['sec_fg']};")
        markersGroup.addWidget(self.markersTitleLabel)

        # Set up buttons with ACTION_BTN_STYLE
        self.smartMarkButton = PushButton(tr('mark'))
        self.smartMarkButton.setToolTip(tr('tip_mark'))
        self.manageMarkersButton = PushButton(tr('manage_markers'))
        self.manageMarkersButton.setToolTip(tr('tip_manage_markers'))
        self.deleteMarkerButton = PushButton(tr('delete'))
        self.deleteMarkerButton.setToolTip(tr('tip_delete_marker'))
        self.clearMarkersButton = PushButton(tr('reset'))
        self.clearMarkersButton.setToolTip(tr('tip_reset_markers'))

        for btn in [self.smartMarkButton, self.manageMarkersButton, self.deleteMarkerButton, self.clearMarkersButton]:
            btn.setStyleSheet(ACTION_BTN_STYLE)
            
            btn.clicked.connect(self.add_smart_marker if btn == self.smartMarkButton else
                                
                                self.show_markers_dialog if btn == self.manageMarkersButton else
                                
                                self.delete_nearest_marker if btn == self.deleteMarkerButton else
                                
                                self.clear_loop_markers)

        # Mark and Manage Markers in row 1
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        row1.addWidget(self.smartMarkButton)
        row1.addWidget(self.manageMarkersButton)
        markersGroup.addLayout(row1)

        # Delete and Reset in row 2 below row 1
        row2 = QHBoxLayout()
        row2.setSpacing(6)
        row2.addWidget(self.deleteMarkerButton)
        row2.addWidget(self.clearMarkersButton)
        markersGroup.addLayout(row2)

        # Zoom to loop toggle
        zoomToLoopGroup = QHBoxLayout()
        self.zoomToLoopLabel = CaptionLabel(tr('zoom_to_loop'))
        self.zoomToLoopToggle = SwitchButton()
        self.zoomToLoopToggle.setChecked(False)
        self.zoomToLoopToggle.setOnText(tr('on'))
        self.zoomToLoopToggle.setOffText(tr('off'))
        self.zoomToLoopToggle.setToolTip(tr('tip_zoom_to_loop'))

        def toggle_zoom_to_loop(checked):
            self.is_zoomed_loop = checked
            if checked:
                self.zoomToWindowToggle.blockSignals(True)
                self.zoomToWindowToggle.setChecked(False)
                self.zoomToWindowToggle.blockSignals(False)
                self.is_zoomed_window = False
            self.sync_progress_bar()

        self.zoomToLoopToggle.checkedChanged.connect(toggle_zoom_to_loop)
        zoomToLoopGroup.addWidget(self.zoomToLoopLabel)
        zoomToLoopGroup.addStretch(1)
        zoomToLoopGroup.addWidget(self.zoomToLoopToggle)
        markersGroup.addLayout(zoomToLoopGroup)

        # Zoom to window toggle + reset button
        zoomToWindowGroup = QHBoxLayout()
        self.zoomToWindowLabel = CaptionLabel(tr('zoom_to_window'))
        
        self.zoomWindowResetBtn = ToolButton(FluentIcon.SYNC, self.settingsContainer)
        self.zoomWindowResetBtn.setFixedSize(24, 24)
        self.zoomWindowResetBtn.setToolTip(tr('tip_reset_zoom_window'))
        self.zoomWindowResetBtn.setStyleSheet("""
            ToolButton {
                background: transparent;
                border: none;
                border-radius: 4px;
            }
            ToolButton:hover {
                background: rgba(255, 255, 255, 0.08);
            }
            ToolButton:pressed {
                background: rgba(255, 255, 255, 0.04);
            }
        """)
        
        self.zoomToWindowToggle = SwitchButton()
        self.zoomToWindowToggle.setChecked(False)
        self.zoomToWindowToggle.setOnText(tr('on'))
        self.zoomToWindowToggle.setOffText(tr('off'))
        self.zoomToWindowToggle.setToolTip(tr('tip_zoom_to_window'))

        def toggle_zoom_to_window(checked):
            self.is_zoomed_window = checked
            if checked:
                self.zoomToLoopToggle.blockSignals(True)
                self.zoomToLoopToggle.setChecked(False)
                self.zoomToLoopToggle.blockSignals(False)
                self.is_zoomed_loop = False
                self.zoom_window_anchor = self.current_cache_index
            self.sync_progress_bar()

        def reset_zoom_window():
            self.zoom_window_anchor = self.current_cache_index
            self.sync_progress_bar()

        self.zoomToWindowToggle.checkedChanged.connect(toggle_zoom_to_window)
        self.zoomWindowResetBtn.clicked.connect(reset_zoom_window)
        
        zoomToWindowGroup.addWidget(self.zoomToWindowLabel)
        zoomToWindowGroup.addStretch(1)
        zoomToWindowGroup.addWidget(self.zoomWindowResetBtn)
        zoomToWindowGroup.addWidget(self.zoomToWindowToggle)
        markersGroup.addLayout(zoomToWindowGroup)

        self.settingsInnerLayout.addLayout(markersGroup)

        hline_m = QFrame()
        hline_m.setFrameShape(QFrame.Shape.HLine)
        hline_m.setFrameShadow(QFrame.Shadow.Sunken)
        self.settingsInnerLayout.addWidget(hline_m)

    def _build_sync_section(self):
        syncGroup = QVBoxLayout()
        syncGroup.setSpacing(10)

        syncHeader = QHBoxLayout()
        self.syncLabel = CaptionLabel(tr('sync_title'))
        self.syncLabel.setStyleSheet(f"font-weight: bold; margin-top: 10px; color: {self._color_tokens['sec_fg']};")
        syncHeader.addWidget(self.syncLabel)
        syncGroup.addLayout(syncHeader)

        # Sync lock toggle row
        syncLockRow = QHBoxLayout()
        self.syncLockLabel = CaptionLabel(tr('sync_lock'))
        self.lockSyncToggle = SwitchButton()
        
        self.lockSyncToggle.setChecked(self.isSyncLocked)
        self.lockSyncToggle.setOnText(tr('on'))
        self.lockSyncToggle.setOffText(tr('off'))
        self.lockSyncToggle.setToolTip(tr('tip_sync_lock'))
        
        self.lockSyncToggle.checkedChanged.connect(self.toggle_sync_lock)
        syncLockRow.addWidget(self.syncLockLabel)
        syncLockRow.addStretch(1)
        syncLockRow.addWidget(self.lockSyncToggle)
        syncGroup.addLayout(syncLockRow)

        # Sync channel selector (ports 28357..28364)
        syncChannelRow = QHBoxLayout()
        self.syncChannelLabel = CaptionLabel(tr('sync_channel'))
        self.syncChannelCombo = QComboBox()
        current_port = int(self.config.get('ipc_sync_port', 28357))
        for ch in range(1, 9):
            port = 28356 + ch
            self.syncChannelCombo.addItem(f"#{ch} ({port})", port)
        ch_idx = max(0, min(7, current_port - 28357))
        self.syncChannelCombo.setCurrentIndex(ch_idx)
        self.syncChannelCombo.currentIndexChanged.connect(self._on_sync_channel_changed)
        syncChannelRow.addWidget(self.syncChannelLabel)
        syncChannelRow.addStretch(1)
        syncChannelRow.addWidget(self.syncChannelCombo)
        syncGroup.addLayout(syncChannelRow)

        # Force sync frame button
        self.syncFrameButton = PushButton(tr('sync_frame'))
        self.syncFrameButton.setToolTip(tr('tip_sync_frame'))
        
        self.syncFrameButton.clicked.connect(self.force_frame_sync_broadcast)
        self.syncFrameButton.setEnabled(True)
        self.syncFrameButton.setStyleSheet(ACTION_BTN_STYLE)
        syncGroup.addWidget(self.syncFrameButton)

        self.settingsInnerLayout.addLayout(syncGroup)

        hline_sync = QFrame()
        hline_sync.setFrameShape(QFrame.Shape.HLine)
        hline_sync.setFrameShadow(QFrame.Shadow.Sunken)
        self.settingsInnerLayout.addWidget(hline_sync)

    def _build_compare_section(self):
        compareGroup = QVBoxLayout()
        compareGroup.setSpacing(8)

        self.compareLabel = CaptionLabel(tr('compare_title'))
        self.compareLabel.setStyleSheet(f"font-weight: bold; margin-top: 10px; color: {self._color_tokens['sec_fg']};")
        compareGroup.addWidget(self.compareLabel)

        modeRow = QHBoxLayout()
        self.compareModeLabel = CaptionLabel(tr('compare_mode'))
        self.compareModeCombo = QComboBox()
        self.compareModeCombo.addItems([
            tr('compare_off'),
            tr('compare_side_by_side'),
            tr('compare_onion_skin'),
        ])
        self.compareModeCombo.currentIndexChanged.connect(self._on_compare_mode_changed)
        modeRow.addWidget(self.compareModeLabel)
        modeRow.addStretch(1)
        modeRow.addWidget(self.compareModeCombo)
        compareGroup.addLayout(modeRow)

        btnRow = QHBoxLayout()
        self.compareLoadButton = PushButton(tr('compare_load'))
        self.compareLoadButton.setStyleSheet(ACTION_BTN_STYLE)
        self.compareLoadButton.clicked.connect(self.browse_comparison_video)
        self.compareClearButton = ToolButton(FluentIcon.CLOSE, self.settingsContainer)
        self.compareClearButton.setToolTip(tr('compare_clear'))
        self.compareClearButton.setFixedSize(32, 32)
        self.compareClearButton.clicked.connect(self.cleanup_compare)
        btnRow.addWidget(self.compareLoadButton, 1)
        btnRow.addWidget(self.compareClearButton)
        compareGroup.addLayout(btnRow)

        self.compareFileLabel = CaptionLabel("—")
        self.compareFileLabel.setStyleSheet(f"color: {self._color_tokens['sec_fg']}; font-size: 12px;")
        compareGroup.addWidget(self.compareFileLabel)

        offsetRow = QHBoxLayout()
        self.compareOffsetLabel = CaptionLabel(tr('compare_offset'))
        self.compareOffsetSpin = QSpinBox()
        self.compareOffsetSpin.setRange(-10000, 10000)
        self.compareOffsetSpin.setValue(0)
        self.compareOffsetSpin.setFixedWidth(90)
        self.compareOffsetSpin.valueChanged.connect(self.set_compare_frame_offset)
        offsetRow.addWidget(self.compareOffsetLabel)
        offsetRow.addStretch(1)
        offsetRow.addWidget(self.compareOffsetSpin)
        compareGroup.addLayout(offsetRow)

        opacityRow = QHBoxLayout()
        self.compareOpacityLabel = CaptionLabel(tr('compare_opacity'))
        self.compareOpacityValueLabel = CaptionLabel("50%")
        opacityRow.addWidget(self.compareOpacityLabel)
        opacityRow.addStretch(1)
        opacityRow.addWidget(self.compareOpacityValueLabel)
        compareGroup.addLayout(opacityRow)

        self.compareOpacitySlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.compareOpacitySlider.setRange(0, 100)
        self.compareOpacitySlider.setValue(50)
        self.compareOpacitySlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.compareOpacitySlider.valueChanged.connect(self._on_compare_opacity_changed)
        compareGroup.addWidget(self.compareOpacitySlider)

        splitRow = QHBoxLayout()
        self.compareSplitLabel = CaptionLabel(tr('compare_split'))
        self.compareSplitValueLabel = CaptionLabel("100%")
        splitRow.addWidget(self.compareSplitLabel)
        splitRow.addStretch(1)
        splitRow.addWidget(self.compareSplitValueLabel)
        compareGroup.addLayout(splitRow)

        self.compareSplitSlider = NoWheelSlider(Qt.Orientation.Horizontal)
        self.compareSplitSlider.setRange(5, 100)
        self.compareSplitSlider.setValue(100)
        self.compareSplitSlider.setStyleSheet(FLUENT_SLIDER_STYLE)
        self.compareSplitSlider.valueChanged.connect(self._on_compare_split_changed)
        compareGroup.addWidget(self.compareSplitSlider)

        self.settingsInnerLayout.addLayout(compareGroup)
        self._sync_compare_controls_visibility()

    def _on_compare_mode_changed(self, idx):
        modes = ['off', 'side_by_side', 'onion_skin']
        mode = modes[idx] if 0 <= idx < len(modes) else 'off'
        if hasattr(self, 'set_compare_mode'):
            self.set_compare_mode(mode)

    def _on_compare_opacity_changed(self, val):
        if hasattr(self, 'compareOpacityValueLabel'):
            self.compareOpacityValueLabel.setText(f"{val}%")
        if hasattr(self, 'set_compare_opacity'):
            self.set_compare_opacity(val)

    def _on_compare_split_changed(self, val):
        if hasattr(self, 'compareSplitValueLabel'):
            self.compareSplitValueLabel.setText(f"{val}%")
        if hasattr(self, 'set_compare_split_ratio'):
            self.set_compare_split_ratio(val)

    def _sync_compare_controls_visibility(self):
        is_onion = getattr(self, 'compare_mode', 'off') == 'onion_skin'
        for w_name in (
            'compareOpacityLabel', 'compareOpacityValueLabel', 'compareOpacitySlider',
            'compareSplitLabel', 'compareSplitValueLabel', 'compareSplitSlider',
        ):
            w = getattr(self, w_name, None)
            if w is not None:
                w.setVisible(is_onion)

    def _on_sync_channel_changed(self, idx):
        if not hasattr(self, 'syncChannelCombo') or self.syncChannelCombo is None:
            return
        port = self.syncChannelCombo.itemData(idx)
        if port and hasattr(self, 'reinit_ipc_sync'):
            ok = self.reinit_ipc_sync(port=int(port))
            if not ok:
                from qfluentwidgets import InfoBar, InfoBarPosition
                InfoBar.warning(
                    title=tr('sync_title'),
                    content=tr('sync_socket_error').format(error=getattr(self, 'ipc_sync_error', 'UDP error')),
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    position=InfoBarPosition.TOP,
                    duration=4000,
                    parent=self,
                )

    def update_lock_icon(self):
        if not hasattr(self, 'speedLockBtn') or not self.speedLockBtn:
            return
        self.speedLockBtn.setChecked(self.isSpeedLocked)
        if self.isSpeedLocked:
            from qfluentwidgets import themeColor
            # Render the SVG using the active theme accent color
            self.speedLockBtn.setIcon(LOCK_ICON.icon(color=themeColor()))
            self.speedLockBtn.setToolTip(tr('tip_speed_locked'))
        else:
            from PyQt6.QtGui import QColor
            # Render the SVG using white/dark color depending on setting
            unlocked_color = '#1c1c1c' if self.config.get('inverse_text', False) else '#ffffff'
            self.speedLockBtn.setIcon(UNLOCK_ICON.icon(color=QColor(unlocked_color)))
            self.speedLockBtn.setToolTip(tr('tip_speed_unlocked'))
