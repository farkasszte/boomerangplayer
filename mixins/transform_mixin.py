"""
TransformMixin — zoom, mirror, rotate, apply_transformations, resize.
"""

import logging
from PyQt6.QtCore import Qt, QTimer, QPointF
from PyQt6.QtWidgets import QGraphicsView
from PyQt6.QtGui import QTransform


from typing import TYPE_CHECKING

logger = logging.getLogger("BoomerangPlayer")

if TYPE_CHECKING:
    from PyQt6.QtWidgets import QMainWindow, QSlider, QLabel, QSpinBox
    from components import ZoomView, GPUPixmapItem
    TransformMixinBase = QMainWindow
else:
    TransformMixinBase = object


class TransformMixin(TransformMixinBase):
    if TYPE_CHECKING:
        zoomSlider: QSlider
        zoomLevel: float
        view: ZoomView
        zoomValueLabel: QSpinBox
        pixmapItem: GPUPixmapItem | None
        isMirrored: bool
        isMirroredVertical: bool
        rotationAngle: int
        last_applied_transform: QTransform
        last_transform_state: tuple | None
        loadingOverlay: QLabel
    # ------------------------------------------------------------------ #
    # Zoom                                                                 #
    # ------------------------------------------------------------------ #

    def update_zoom(self, value):
        snapped = round(value / 20) * 20
        if snapped < 100:
            snapped = 100
        if snapped != value:
            self.zoomSlider.setValue(snapped)
            return
        if snapped == 100:
            # 100% means "fit": also keeps the frame clear of the fullscreen overlays
            self.fit_view_to_frame()
            return
        self.zoomLevel = snapped / 100.0
        factor = self.zoomLevel / self.view.zoomLevel

        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.view.scale(factor, factor)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

        self.view.zoomLevel = self.zoomLevel
        self.sync_zoom_ui(self.zoomLevel)

    def sync_zoom_ui(self, zoom_level):
        self.zoomLevel = zoom_level
        val = int(zoom_level * 100)
        self._apply_sync_zoom(val)

    def _apply_sync_zoom(self, val):
        self.zoomSlider.blockSignals(True)
        self.zoomSlider.setValue(val)
        self.zoomSlider.setSliderPosition(val)
        self.zoomSlider.blockSignals(False)
        if hasattr(self, 'zoomValueLabel') and self.zoomValueLabel:
            self.zoomValueLabel.blockSignals(True)
            self.zoomValueLabel.setValue(val)
            self.zoomValueLabel.blockSignals(False)
        self.zoomSlider.update()

    def reset_zoom(self):
        """Reset video zoom and pan back to 100% (fit cleanly in the viewport)."""
        has_frame = (
            hasattr(self, 'pixmapItem') and self.pixmapItem is not None
            and self.pixmapItem.hasFrame()
        )
        if has_frame:
            self.fit_view_to_frame()
        else:
            if hasattr(self, 'view') and self.view is not None:
                self.view.resetTransform()
                self.view.zoomLevel = 1.0
            if hasattr(self, 'zoomSlider') and self.zoomSlider is not None:
                self.sync_zoom_ui(1.0)
            else:
                self.zoomLevel = 1.0
        self.update_loading_overlay_geometry()

    # ------------------------------------------------------------------ #
    # Mirror / rotate                                                      #
    # ------------------------------------------------------------------ #

    def toggle_mirror(self):
        self.isMirrored = not self.isMirrored
        self.apply_transformations(fit=True)
        
        self.save_current_markers()

    def toggle_vertical_mirror(self):
        self.isMirroredVertical = not self.isMirroredVertical
        self.apply_transformations(fit=True)
        
        self.save_current_markers()

    def rotate_video(self):
        self.rotate_video_right()

    def rotate_video_right(self):
        self.rotationAngle = (self.rotationAngle + 90) % 360
        self.apply_transformations(fit=True)
        
        self.save_current_markers()

    def rotate_video_left(self):
        self.rotationAngle = (self.rotationAngle - 90) % 360
        self.apply_transformations(fit=True)
        
        self.save_current_markers()

    # ------------------------------------------------------------------ #
    # Core transform application                                           #
    # ------------------------------------------------------------------ #

    _FULLSCREEN_SIDEBARS = (
        ('globalSettingsContainer', 'global_settings', 'left'),
        ('settingsContainer', 'settings', 'left'),
        ('imageAdjContainer', 'image_adj', 'left'),
        ('subtitleContainer', 'subtitle', 'left'),
        ('audioContainer', 'audio', 'right'),
        ('playlistContainer', 'playlist', 'right'),
        ('drawingContainer', 'drawing', 'right'),
    )

    def _fullscreen_side_insets(self):
        """Width of the fullscreen sidebar overlays: (left, right) in viewport px.

        The title bar and the controls card are deliberately NOT reserved: they
        auto-hide after 3 seconds, so reserving them would resize the frame on
        every show/hide. They may cover the frame until they disappear. The
        sidebars are a persistent user choice, so the frame is fitted next to
        them — also while they are momentarily hidden by the controls auto-hide
        (their width stays reserved, so the frame does not jump).
        """
        if not getattr(self, 'is_full_screen', False) or not getattr(self, 'view', None):
            return 0, 0
        vw = self.view.viewport().width()
        if vw <= 0:
            return 0, 0

        pending = getattr(self, 'sidebars_hidden_by_controls', None)
        left = 0
        right = 0
        for attr, key, side in self._FULLSCREEN_SIDEBARS:
            container = getattr(self, attr, None)
            # Only overlays (children of the window) can cover the viewport
            if container is None or container.parent() is not self:
                continue
            if pending is not None and key in pending:
                visible = pending[key]
            else:
                visible = not container.isHidden()
            if not visible:
                continue
            width = min(container.width(), vw)
            if side == 'left':
                left += width
            else:
                right += width

        # Degenerate case (panels cover the whole view): fall back to full width
        if left + right >= vw:
            return 0, 0
        return left, right

    def fit_view_to_frame(self):
        """Fit the frame into the part of the viewport left free by the sidebars.

        QGraphicsView.fitInView() always fits the whole viewport (leaving a 2px
        margin) and ignores the fullscreen overlays, so the sidebars covered the
        left/right edge of the frame. This scales the frame to the free band,
        centres it there and snaps it to whole device pixels.
        """
        if not getattr(self, 'view', None) or not getattr(self, 'pixmapItem', None):
            return
        if not self.pixmapItem.hasFrame():
            return
        item_rect = self.pixmapItem.sceneBoundingRect()
        if (getattr(self, 'compare_mode', 'off') == 'side_by_side'
                and getattr(self, 'comparePixmapItem', None) is not None
                and self.comparePixmapItem.isVisible()):
            item_rect = item_rect.united(self.comparePixmapItem.sceneBoundingRect())
        if item_rect.isEmpty():
            return

        vw = self.view.viewport().width()
        vh = self.view.viewport().height()
        if vw <= 0 or vh <= 0:
            return

        left, right = self._fullscreen_side_insets()
        avail_w = max(1, vw - left - right)
        scale = min(avail_w / item_rect.width(), vh / item_rect.height())

        # Keep the scene large around the frame, otherwise centreOn() below is
        # clamped to the scene bounds and the frame drifts off-centre.
        max_dim = max(item_rect.width(), item_rect.height()) * 2
        self.view.setSceneRect(-max_dim, -max_dim, max_dim * 4, max_dim * 4)

        # Snap the displayed size to whole device pixels: fractional edges both
        # blur the frame and let sub-pixel rounding eat into the free band.
        dw = max(1, min(avail_w, int(item_rect.width() * scale)))
        dh = max(1, min(vh, int(item_rect.height() * scale)))
        scale = min(dw / item_rect.width(), dh / item_rect.height())

        self.view.resetTransform()
        self.view.scale(scale, scale)
        # Put the frame centre in the middle of the free band next to the sidebars.
        target_left = left + (avail_w - dw) // 2
        dx = (vw / 2.0 - (target_left + dw / 2.0)) / scale
        self.view.centerOn(item_rect.center() + QPointF(dx, 0.0))

        self.view.zoomLevel = 1.0
        if hasattr(self, 'zoomSlider') and self.zoomSlider is not None:
            self.sync_zoom_ui(1.0)

        logger.debug(f"[fit_view_to_frame] viewport={vw}x{vh}, insets={left}/{right}, "
                     f"item={item_rect.width():.0f}x{item_rect.height():.0f}, scale={scale:.4f}")

    def apply_transformations(self, fit=False):
        if not hasattr(self, 'pixmapItem') or self.pixmapItem is None:
            return

        if not self.pixmapItem.hasFrame():
            return

        fsize = self.pixmapItem.frameSize()
        cx = fsize.width() / 2.0
        cy = fsize.height() / 2.0

        transform = QTransform()
        transform.translate(cx, cy)

        if self.isMirrored:
            transform.scale(-1, 1)
        if self.isMirroredVertical:
            transform.scale(1, -1)

        if self.rotationAngle != 0:
            transform.rotate(self.rotationAngle)

        transform.translate(-cx, -cy)

        if not hasattr(self, 'last_applied_transform') or self.last_applied_transform != transform:
            self.pixmapItem.setTransform(transform)
            self.last_applied_transform = transform

        if hasattr(self, 'view') and self.view:
            current_state = (
                fsize.width(), fsize.height(),
                self.rotationAngle, self.isMirrored, self.isMirroredVertical
            )
            if current_state != self.last_transform_state:
                self.last_transform_state = current_state
                max_dim = max(fsize.width(), fsize.height()) * 2
                self.view.setSceneRect(-max_dim, -max_dim, max_dim * 4, max_dim * 4)

            if fit:
                self.fit_view_to_frame()

            if hasattr(self, 'update_compare_frame') and getattr(self, 'compare_mode', 'off') != 'off':
                self.update_compare_frame()

            self.update_loading_overlay_geometry()

    def update_loading_overlay_geometry(self):
        if not hasattr(self, 'loadingOverlay') or not self.loadingOverlay:
            return
        if not self.loadingOverlay.isVisible():
            return
        if not hasattr(self, 'view') or not self.view:
            return

        from PyQt6.QtCore import QRect
        geom = QRect(0, 0, self.view.width(), self.view.height())

        if hasattr(self, 'pixmapItem') and self.pixmapItem:
            if self.pixmapItem.hasFrame():
                scene_rect = self.pixmapItem.sceneBoundingRect()
                viewport_rect = self.view.mapFromScene(scene_rect).boundingRect()
                if viewport_rect.isValid() and viewport_rect.width() > 0 and viewport_rect.height() > 0:
                    geom = viewport_rect

        self.loadingOverlay.setGeometry(geom)

        text_len = max(len(self.loadingOverlay.text()), 1)
        font = self.loadingOverlay.font()
        font_size = min(24, max(12, int(geom.width() / (text_len * 0.6))))
        font.setPixelSize(font_size)
        self.loadingOverlay.setFont(font)

    # ------------------------------------------------------------------ #
    # Resize event                                                         #
    # ------------------------------------------------------------------ #

    def resizeEvent(self, event):
        super().resizeEvent(event)
        
        if (hasattr(self, 'pixmapItem') and self.pixmapItem
                and self.pixmapItem.hasFrame()
                and self.view
                and getattr(self, 'zoomLevel', 1.0) == 1.0):
            if not hasattr(self, '_fit_in_view_timer'):
                self._fit_in_view_timer = QTimer(self)
                self._fit_in_view_timer.setSingleShot(True)
                self._fit_in_view_timer.timeout.connect(self._do_fit_in_view)
            self._fit_in_view_timer.start(0)  # Defer execution to next event loop cycle

        self.update_loading_overlay_geometry()

    def _do_fit_in_view(self):
        if (hasattr(self, 'pixmapItem') and self.pixmapItem
                and self.pixmapItem.hasFrame()
                and self.view
                and getattr(self, 'zoomLevel', 1.0) == 1.0):
            self.fit_view_to_frame()
