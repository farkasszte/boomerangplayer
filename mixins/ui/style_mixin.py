from styles import get_styles, get_bg_pressed

class StyleUIMixin:
    def refresh_custom_styles(self, accent_color=None, bg_color=None):
        """Updates all custom styled components when accent or background color changes."""
        if not accent_color:
            
            accent_color = self.config.get('accent_color', '#00f2ff')
        if not bg_color:
            
            bg_color = self.config.get('bg_color', '#202020')

        
        inverse_text = self.config.get('inverse_text', False)
        s = get_styles(accent_color, bg_color, inverse_text)
        fg_color = "#1c1c1c" if inverse_text else "#ffffff"
        border_color = "rgba(0, 0, 0, 0.35)" if inverse_text else "rgba(255, 255, 255, 0.1)"
        bg_translucent = "rgba(0, 0, 0, 0.04)" if inverse_text else "rgba(255, 255, 255, 0.05)"
        bg_hover = "rgba(0, 0, 0, 0.08)" if inverse_text else "rgba(255, 255, 255, 0.1)"
        bg_pressed = get_bg_pressed(inverse_text)

        # Update main UI elements
        sliders = ['progressBar', 'penSizeSlider', 'speedSlider', 'zoomSlider', 'cacheSlider', 'qvSlider',
                   'brightnessSlider', 'contrastSlider', 'gammaSlider', 'saturationSlider', 'opacitySlider',
                   'hueSlider', 'tempSlider', 'exposureSlider', 'sharpenSlider', 'blurSlider',
                   'subFontSizeSlider', 'subBgOpacitySlider', 'subOutlineWidthSlider',
                   'subShadowBlurSlider', 'subShadowDxSlider', 'subShadowDySlider',
                   'subVOffsetSlider', 'subHOffsetSlider', 'subOffsetSlider',
                   'loopCountSlider']
        for slider_name in sliders:
            if hasattr(self, slider_name):
                slider = getattr(self, slider_name)
                slider.setStyleSheet(s['FLUENT_SLIDER_STYLE'])
        
        # Tool buttons
        tool_btns = ['penTool', 'lineTool', 'arrowTool', 'textTool', 'rectTool', 
                     'ellipseTool', 'triangleTool', 'objEraserTool', 'areaEraserTool', 'measureTool', 'watermarkTool']
        for btn_name in tool_btns:
            if hasattr(self, btn_name):
                btn = getattr(self, btn_name)
                btn.setStyleSheet(s['TOOL_BTN_STYLE'])
        
        # Action buttons
        action_btns = ['saveScreenshotBtn', 'sidebarUndoBtn', 'sidebarClearBtn', 'gsSaveBtn', 'gsResetDefaultsBtn', 'thumbSizeBtn',
                       'syncFrameButton', 'saveLoopButton', 'saveFrameButton', 'mirrorButton', 
                        'mirrorVerticalButton', 'rotateLeftButton', 'rotateRightButton', 'resetAdjButton', 'infoButton', 'invertButton',
                        'smartMarkButton', 'manageMarkersButton', 'deleteMarkerButton', 'clearMarkersButton',
                        'penColorBtn', 'btn_add', 'btn_sort', 'btn_save', 'btn_clear']
        for btn_name in action_btns:
            if hasattr(self, btn_name):
                btn = getattr(self, btn_name)
                btn.setStyleSheet(s['ACTION_BTN_STYLE'])

        # Menus
        menus = ['addMenu', 'sortMenu', 'removeMenu']
        for menu_name in menus:
            if hasattr(self, menu_name):
                menu = getattr(self, menu_name)
                menu.setStyleSheet(s['MENU_STYLE'])

        # Playback buttons styling (seamless button group without border overlap)
        pb_btns = ['seekBack5sButton', 'stepBackButton', 'playBackwardButton', 'fullScreenButton', 'playButton', 'stepForwardButton', 'seekForward5sButton']
        for i, btn_name in enumerate(pb_btns):
            if hasattr(self, btn_name):
                btn = getattr(self, btn_name)
                if i == 0:
                    btn_style = f"""
                        ToolButton {{
                            border: 1px solid {border_color};
                            border-top-left-radius: 4px;
                            border-bottom-left-radius: 4px;
                            background: {bg_translucent};
                            padding: 0px; min-width: 32px; min-height: 32px; max-height: 32px; margin: 0px;
                            outline: none;
                        }}
                        ToolButton:hover {{ background: {bg_hover}; }}
                        ToolButton:pressed {{ background: {bg_pressed}; }}
                    """
                elif i == len(pb_btns) - 1:
                    btn_style = f"""
                        ToolButton {{
                            border: 1px solid {border_color};
                            border-left: none;
                            border-top-right-radius: 4px;
                            border-bottom-right-radius: 4px;
                            background: {bg_translucent};
                            padding: 0px; min-width: 32px; min-height: 32px; max-height: 32px; margin: 0px;
                            outline: none;
                        }}
                        ToolButton:hover {{ background: {bg_hover}; }}
                        ToolButton:pressed {{ background: {bg_pressed}; }}
                    """
                else:
                    btn_style = f"""
                        ToolButton {{
                            border: 1px solid {border_color};
                            border-left: none;
                            border-radius: 0px;
                            background: {bg_translucent};
                            padding: 0px; min-width: 32px; min-height: 32px; max-height: 32px; margin: 0px;
                            outline: none;
                        }}
                        ToolButton:hover {{ background: {bg_hover}; }}
                        ToolButton:pressed {{ background: {bg_pressed}; }}
                    """
                btn.setStyleSheet(btn_style)

        # Controls card bottom row tool buttons styling
        cc_btns = [
            'toggleSettingsButton', 'toggleImageAdjustButton', 'globalSettingsButton', 'toggleSubtitlePanelButton', 'aboutButton',
            'volumeButton', 'toggleAudioButton', 'togglePlaylistButton', 'toggleDrawingButton'
        ]
        for btn_name in cc_btns:
            if hasattr(self, btn_name):
                btn = getattr(self, btn_name)
                btn.setFixedSize(32, 32)
                btn.setStyleSheet(f"""
                    ToolButton {{
                        border: 1px solid {border_color};
                        border-radius: 4px;
                        background: {bg_translucent};
                        color: {fg_color};
                        min-width: 32px;
                        min-height: 32px;
                        outline: none;
                    }}
                    ToolButton:hover {{
                        background: {bg_hover};
                    }}
                    ToolButton:pressed {{
                        background: {bg_pressed};
                    }}
                """)

        # Regenerate controls card play/pause icons
        if hasattr(self, 'flippedPlayIcon'):
            from qfluentwidgets import FluentIcon
            from PyQt6.QtGui import QPixmap, QIcon
            from PyQt6.QtCore import QSize
            play_pixmap = FluentIcon.PLAY.icon().pixmap(QSize(24, 24))
            flipped_play_pixmap = QPixmap.fromImage(play_pixmap.toImage().mirrored(True, False))
            self.flippedPlayIcon = QIcon(flipped_play_pixmap)
            self.normalPlayIcon = FluentIcon.PLAY.icon()
            self.pauseIcon = FluentIcon.PAUSE.icon()

        if hasattr(self, 'update_play_icons'):
            self.update_play_icons()

        # Regenerate and apply controls card icons
        if hasattr(self, 'toggleSettingsButton'):
            from qfluentwidgets import FluentIcon
            from core.icons import ThemedSvgIcon
            icons_map = {
                'toggleSettingsButton': FluentIcon.VIDEO,
                'toggleImageAdjustButton': FluentIcon.PHOTO,
                'globalSettingsButton': FluentIcon.SETTING,
                'toggleSubtitlePanelButton': FluentIcon.CHAT,
                'aboutButton': FluentIcon.INFO,
                'toggleAudioButton': FluentIcon.MUSIC,
                'seekBack5sButton': getattr(self, 'seekBack5sIcon', None) or ThemedSvgIcon('seek_back_5.svg'),
                'stepBackButton': FluentIcon.LEFT_ARROW,
                'stepForwardButton': FluentIcon.RIGHT_ARROW,
                'seekForward5sButton': getattr(self, 'seekForward5sIcon', None) or ThemedSvgIcon('seek_forward_5.svg'),
                'fullScreenButton': FluentIcon.FULL_SCREEN,
                'togglePlaylistButton': FluentIcon.MENU,
                'toggleDrawingButton': FluentIcon.EDIT,
                'zoomResetBtn': FluentIcon.SYNC,
                'zoomWindowResetBtn': FluentIcon.SYNC,
            }
            for btn_name, icon in icons_map.items():
                if hasattr(self, btn_name):
                    getattr(self, btn_name).setIcon(icon)
            
            if hasattr(self, 'volumeButton'):
                if getattr(self, 'userMutedIntent', False):
                    
                    self.volumeButton.setIcon(FluentIcon.MUTE)
                else:
                    
                    self.volumeButton.setIcon(FluentIcon.VOLUME)

        # Update palette border in drawing mixin if it exists
        if hasattr(self, 'paletteButtons') and hasattr(self, 'update_palette_ui'):
            self.update_palette_ui()

        # Update ComboBox
        if hasattr(self, 'loopCombo'):
            self.loopCombo.setStyleSheet(s['COMBO_STYLE'])
        if hasattr(self, 'chunkCombo'):
            self.chunkCombo.setStyleSheet(s['COMBO_STYLE'])
        if hasattr(self, 'audioTrackCombo'):
            self.audioTrackCombo.setStyleSheet(s['COMBO_STYLE'])
        if hasattr(self, 'audioEqPresetCombo'):
            self.audioEqPresetCombo.setStyleSheet(s['COMBO_STYLE'])
        for combo_name in ['subTrackCombo', 'subFontCombo']:
            if hasattr(self, combo_name):
                getattr(self, combo_name).setStyleSheet(s['COMBO_STYLE'])

        # Update SpinBoxes
        spinboxes = ['speedValueLabel', 'zoomValueLabel', 'cacheValueLabel', 'qvValueSpinBox',
                     'brightnessSpinBox', 'contrastSpinBox', 'gammaSpinBox', 'saturationSpinBox',
                     'hueSpinBox', 'tempSpinBox', 'exposureSpinBox', 'sharpenSpinBox', 'blurSpinBox',
                     'penSizeLabel', 'subFontSizeSpin', 'subBgOpacitySpin', 'subOutlineWidthSpin',
                     'subShadowBlurSpin', 'subShadowDxSpin', 'subShadowDySpin', 'subOffsetSpin',
                     'subHOffsetSpin', 'subVOffsetSpin', 'loopCountSpin']
        for spin_name in spinboxes:
            if hasattr(self, spin_name):
                spin = getattr(self, spin_name)
                spin.setStyleSheet(s['SPINBOX_STYLE'])

        # Update SwitchButtons
        switches = ['zoomToLoopToggle', 'zoomToWindowToggle', 'gsGPUToggle', 'thumbToggle', 'fileNameToggle', 'laserModeToggle', 'chronometerToggle', 'drawModeToggle', 'lockSyncToggle']
        for sw_name in switches:
            if hasattr(self, sw_name):
                sw = getattr(self, sw_name)
                # Apply SWITCH_STYLE
                sw.setStyleSheet(s['SWITCH_STYLE'])

        for reset_btn_name in ('zoomResetBtn', 'zoomWindowResetBtn'):
            btn = getattr(self, reset_btn_name, None)
            if btn:
                btn.setStyleSheet(f"""
                    ToolButton {{
                        border: none;
                        border-radius: 4px;
                        background: transparent;
                    }}
                    ToolButton:hover {{
                        background: {bg_hover};
                    }}
                    ToolButton:pressed {{
                        background: {bg_pressed};
                    }}
                """)

        # Update Global Settings Trigger buttons
        gs_btns = ['gsLangBtn', 'gsAudioBtn', 'gsSkinsBtn', 'gsShortcutsBtn', 'gsFileInfoBtn', 'gsAboutBtn']


        for btn_name in gs_btns:
            if hasattr(self, btn_name):
                btn = getattr(self, btn_name)
                btn.setStyleSheet(s['TRIGGER_STYLE'])

        if hasattr(self, 'chronoTimeLabel') and self.chronoTimeLabel:
            self.chronoTimeLabel.setStyleSheet(f"font-size: 26px; font-weight: bold; font-family: 'Segoe UI Semibold', 'Courier New'; color: {accent_color};")
        if hasattr(self, 'chronoSectionLabel') and self.chronoSectionLabel:
            self.chronoSectionLabel.setStyleSheet(f"font-size: 12px; color: {fg_color}; line-height: 140%;")
        if hasattr(self, 'chronoPositionLabel') and self.chronoPositionLabel:
            self.chronoPositionLabel.setStyleSheet(f"font-size: 12px; color: {fg_color}; line-height: 140%;")

        # Update pen color label
        if hasattr(self, 'penSizeLabel'):
            from PyQt6.QtWidgets import QLabel
            if isinstance(self.penSizeLabel, QLabel):
                self.penSizeLabel.setStyleSheet(
                    f"color: {fg_color}; font-size: 13px; font-weight: 500; "
                    "background: transparent; border: none !important;"
                )

        # Update first three rows text of drawing panel
        for label_name in ['drawModeToggleLabel', 'laserModeToggleLabel', 'chronometerToggleLabel']:
            if hasattr(self, label_name):
                lbl = getattr(self, label_name)
                lbl.setStyleSheet(f"color: {fg_color}; font-size: 13px;")

        # Update Sidebar Titles and Category Labels
        titles = ['settingsTitle', 'imageAdjTitle', 'globalSettingsTitle', 'drawingSidebarTitle', 'playlistLabel']
        for t_name in titles:
            if hasattr(self, t_name):
                getattr(self, t_name).setStyleSheet(s['TITLE_STYLE'])
        
        captions = ['gsGeneralLabel', 'gsShortcutsLabel']
        for c_name in captions:
            if hasattr(self, c_name):
                getattr(self, c_name).setStyleSheet(s['CAPTION_STYLE'])

        # Convert hex background color to rgb
        def hex_to_rgb(hex_color):
            hex_color = hex_color.lstrip('#')
            return ",".join([str(int(hex_color[i:i+2], 16)) for i in (0, 2, 4)])

        
        opacity = getattr(self, 'pending_panel_opacity', self.config.get('panel_opacity', 100))
        opacity_float = opacity / 100.0
        rgb_bg = hex_to_rgb(bg_color)
        
        if opacity_float >= 1.0:
            panel_bg_style = f"background-color: rgb({rgb_bg}); border: none;"
        else:
            panel_bg_style = f"background-color: rgba({rgb_bg}, {opacity_float}); border: none;"
        win_bg_style = f"PlayerWindow {{ background-color: {bg_color}; }}"
        title_bg_style = f"background-color: {bg_color}; border: none;"

        # Apply window opacity to the main window
        self.setWindowOpacity(opacity_float)

        # Also apply to active skins dialog if present
        if getattr(self, 'active_skins_dialog', None) is not None:
            try:
                self.active_skins_dialog.setWindowOpacity(opacity_float)
            except Exception:
                pass

        # Update Background Colors
        # Main window (PlayerWindow)
        if hasattr(self, 'setCustomBackgroundColor'):
            self.setCustomBackgroundColor(bg_color, bg_color)
        self.setStyleSheet(win_bg_style)
        
        # Title bar
        if hasattr(self, 'titleBar'):
            self.titleBar.setStyleSheet(title_bg_style)
            
        # Set stackedWidget & playerInterface background to black for video contrast
        if hasattr(self, 'stackedWidget'):
            self.stackedWidget.setStyleSheet("QStackedWidget { background-color: black; border: none; }")
            self.stackedWidget.setAutoFillBackground(True)
        if hasattr(self, 'playerInterface'):
            self.playerInterface.setStyleSheet("QWidget#playerInterface { background-color: black; border: none; }")
            self.playerInterface.setAutoFillBackground(True)
            
        # Set mainSplitter background to transparent
        if hasattr(self, 'mainSplitter'):
            self.mainSplitter.setStyleSheet(
                "QSplitter { background-color: transparent; } QSplitter::handle { background: transparent; }"
            )
            
        # Controls card (Footer)
        if hasattr(self, 'controlsCard'):
            self.controlsCard.setStyleSheet(panel_bg_style)
            self.controlsCard.setAutoFillBackground(True)
            from PyQt6.QtGui import QPalette, QColor
            c_pal = self.controlsCard.palette()
            c_pal.setColor(QPalette.ColorRole.Window, QColor(bg_color))
            self.controlsCard.setPalette(c_pal)
            
        # Sidebars
        sidebar_containers = ['settingsContainer', 'imageAdjContainer', 'globalSettingsContainer', 
                              'drawingContainer', 'playlistContainer', 'audioContainer', 'subtitleContainer']
        for container_name in sidebar_containers:
            if hasattr(self, container_name):
                c = getattr(self, container_name)
                if container_name == 'drawingContainer':
                    c.setStyleSheet(
                        f"{panel_bg_style} QScrollBar {{ width: 0px; height: 0px; }}"
                    )
                else:
                    c.setStyleSheet(panel_bg_style)
                from PyQt6.QtGui import QPalette, QColor
                c_pal = c.palette()
                c_pal.setColor(QPalette.ColorRole.Window, QColor(bg_color))
                c.setPalette(c_pal)


                
        # Drawing scroll area and widget
        if hasattr(self, 'drawingScrollWidget'):
            self.drawingScrollWidget.setStyleSheet("background: transparent;")
        if hasattr(self, 'drawingScrollArea'):
            self.drawingScrollArea.setStyleSheet("background: transparent; border: none;")
            
        # Settings scroll widget
        if hasattr(self, 'settingsScrollWidget'):
            self.settingsScrollWidget.setStyleSheet("background: transparent;")
        if hasattr(self, 'imageAdjScrollWidget'):
            self.imageAdjScrollWidget.setStyleSheet("background: transparent;")
        if hasattr(self, 'imageAdjScrollArea'):
            self.imageAdjScrollArea.setStyleSheet("background: transparent; border: none;")
        if hasattr(self, 'gsScrollWidget'):
            self.gsScrollWidget.setStyleSheet("background: transparent;")
        if hasattr(self, 'audioScrollArea'):
            self.audioScrollArea.setStyleSheet("background: transparent; border: none;")
        if hasattr(self, 'audioScrollWidget'):
            self.audioScrollWidget.setStyleSheet("background: transparent;")
        if hasattr(self, 'subtitleScrollArea'):
            self.subtitleScrollArea.setStyleSheet("background: transparent; border: none;")
        if hasattr(self, 'subtitleScrollWidget'):
            self.subtitleScrollWidget.setStyleSheet("background: transparent;")

        # Playlist list selection style
        if hasattr(self, '_update_playlist_list_stylesheet'):
            self._update_playlist_list_stylesheet()

        if hasattr(self, 'update_sync_lock_button_style'):
            self.update_sync_lock_button_style()

        if hasattr(self, 'update_lock_icon'):
            self.update_lock_icon()

        # Refresh EQ slider accent colors
        if hasattr(self, 'eq_sliders'):
            for slider in self.eq_sliders:
                if hasattr(slider, 'setAccentColor'):
                    slider.setAccentColor(accent_color)

        if hasattr(self, 'active_skins_dialog') and self.active_skins_dialog:
            try:
                self.active_skins_dialog.refresh_dialog_styles()
            except Exception:
                pass

        self.update()
        if hasattr(self, 'playerInterface'):
            self.playerInterface.update()


