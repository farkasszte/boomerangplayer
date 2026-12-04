import sys
import unittest

from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import QApplication

app = QApplication.instance()
if app is None:
    app = QApplication(sys.argv)

from player_window import PlayerWindow


class TestViewFit(unittest.TestCase):
    """Frame fitting in fullscreen: sidebars are reserved, the transient
    title bar / controls card may cover the frame while they are visible."""

    @classmethod
    def setUpClass(cls):
        cls.win = PlayerWindow()

    @classmethod
    def tearDownClass(cls):
        cls.win.hide()

    def setUp(self):
        self.win.resize(1600, 900)
        self.win.is_full_screen = True
        self.win.widgetLayout.setContentsMargins(0, 0, 0, 0)

        # Build the fullscreen overlay layout the way toggle_full_screen() does
        if hasattr(self.win, 'titleBar'):
            self.win.titleBar.setParent(self.win)
            self.win.titleBar.show()
            self.win.titleBar.setGeometry(0, 0, self.win.width(), 32)
        if hasattr(self.win, 'playerLayout') and hasattr(self.win, 'controlsCard'):
            self.win.playerLayout.removeWidget(self.win.controlsCard)
            self.win.controlsCard.setParent(self.win)
            self.win.controlsCard.show()
            self.win.controlsCard.setGeometry(0, self.win.height() - 120, self.win.width(), 120)

        for container in self.sidebars():
            container.hide()

        self.win.show()
        app.processEvents()

        self.set_frame(1920, 1080)
        self.win.fit_view_to_frame()
        app.processEvents()

    def tearDown(self):
        # Restore windowed layout and state
        if hasattr(self.win, 'controls_timer'):
            self.win.controls_timer.stop()
        self.win.is_full_screen = False
        self.win.sidebars_hidden_by_controls = None
        self.win.widgetLayout.setContentsMargins(0, 32, 0, 0)
        if hasattr(self.win, 'playerLayout') and hasattr(self.win, 'controlsCard'):
            self.win.controlsCard.setParent(self.win.playerInterface)
            self.win.playerLayout.addWidget(self.win.controlsCard, stretch=0)
            self.win.controlsCard.show()
        if hasattr(self.win, 'titleBar'):
            self.win.titleBar.show()
        self.win.hide()

    def sidebars(self):
        return [getattr(self.win, name) for name in (
            'playlistContainer', 'drawingContainer', 'settingsContainer',
            'globalSettingsContainer', 'subtitleContainer', 'audioContainer',
            'imageAdjContainer') if hasattr(self.win, name)]

    def open_sidebar(self, name, side):
        container = getattr(self.win, name)
        if container.parent() is not self.win:
            container.setParent(self.win)
        container.show()
        width = 260
        x = 0 if side == 'left' else self.win.view.viewport().width() - width
        container.setGeometry(x, 32, width, self.win.height() - 32)
        self.win.fit_view_to_frame()
        app.processEvents()
        return container

    def set_frame(self, w, h):
        img = QImage(w, h, QImage.Format.Format_RGB32)
        img.fill(0x334455)
        self.win.pixmapItem.setPixmap(QPixmap.fromImage(img))

    def frame_rect(self):
        """Frame rect in viewport pixels as (x0, y0, x1, y1)."""
        mapped = self.win.view.mapFromScene(self.win.pixmapItem.sceneBoundingRect())
        xs = [p.x() for p in mapped]
        ys = [p.y() for p in mapped]
        return min(xs), min(ys), max(xs), max(ys)

    def test_frame_fills_viewport_without_sidebars(self):
        vw = self.win.view.viewport().width()
        vh = self.win.view.viewport().height()
        x0, y0, x1, y1 = self.frame_rect()

        self.assertAlmostEqual(x0, 0.0, delta=1.5)
        self.assertAlmostEqual(y0, 0.0, delta=1.5)
        self.assertAlmostEqual(x1, vw, delta=1.5)
        self.assertAlmostEqual(y1, vh, delta=1.5)

    def test_left_sidebar_is_reserved(self):
        self.open_sidebar('settingsContainer', 'left')
        vw = self.win.view.viewport().width()
        x0, y0, x1, y1 = self.frame_rect()

        self.assertGreaterEqual(x0, 260 - 0.01, "frame runs under the left sidebar")
        self.assertLessEqual(x1, vw + 0.01)
        self.assertLessEqual(x1 - x0, vw - 260 + 0.01)

    def test_right_sidebar_is_reserved(self):
        self.open_sidebar('playlistContainer', 'right')
        vw = self.win.view.viewport().width()
        x0, y0, x1, y1 = self.frame_rect()

        self.assertLessEqual(x1, vw - 260 + 0.01, "frame runs under the right sidebar")
        self.assertGreaterEqual(x0, -0.01)

    def test_both_sidebars_are_reserved(self):
        self.open_sidebar('settingsContainer', 'left')
        self.open_sidebar('playlistContainer', 'right')
        vw = self.win.view.viewport().width()
        x0, y0, x1, y1 = self.frame_rect()

        self.assertGreaterEqual(x0, 260 - 0.01)
        self.assertLessEqual(x1, vw - 260 + 0.01)

    def test_sidebar_reservation_survives_controls_autohide(self):
        self.open_sidebar('playlistContainer', 'right')
        before = self.frame_rect()

        # The controls auto-hide also hides the sidebars; the reserved band must
        # stay, otherwise the frame would jump on every mouse move.
        self.win.hide_controls()
        app.processEvents()
        after = self.frame_rect()

        self.assertAlmostEqual(before[0], after[0], delta=1.5)
        self.assertAlmostEqual(before[2], after[2], delta=1.5)

    def test_controls_autohide_does_not_resize_frame(self):
        before = self.frame_rect()
        self.win.hide_controls()
        app.processEvents()
        after = self.frame_rect()

        self.assertAlmostEqual(before[0], after[0], delta=1.5)
        self.assertAlmostEqual(before[1], after[1], delta=1.5)
        self.assertAlmostEqual(before[2], after[2], delta=1.5)
        self.assertAlmostEqual(before[3], after[3], delta=1.5)

    def test_no_reservation_in_windowed_mode(self):
        self.open_sidebar('playlistContainer', 'right')
        self.win.is_full_screen = False
        self.win.fit_view_to_frame()
        app.processEvents()

        vw = self.win.view.viewport().width()
        vh = self.win.view.viewport().height()
        x0, y0, x1, y1 = self.frame_rect()
        self.assertAlmostEqual(x0, 0.0, delta=1.5)
        self.assertAlmostEqual(y0, 0.0, delta=1.5)
        self.assertAlmostEqual(x1, vw, delta=1.5)
        self.assertAlmostEqual(y1, vh, delta=1.5)

    def test_rotated_frame_respects_sidebars(self):
        self.win.rotationAngle = 90
        self.win.apply_transformations(fit=True)
        self.open_sidebar('settingsContainer', 'left')
        app.processEvents()

        vw = self.win.view.viewport().width()
        x0, y0, x1, y1 = self.frame_rect()

        self.assertGreaterEqual(x0, 260 - 0.01)
        self.assertLessEqual(x1, vw + 0.01)
        # Rotated 1920x1080 frame is portrait
        self.assertAlmostEqual(x1 - x0, (y1 - y0) * 1080 / 1920, delta=2.0)
        self.win.rotationAngle = 0

    def test_reset_zoom_restores_fit_and_shortcut_is_registered(self):
        from PyQt6.QtCore import Qt
        from utils import DEFAULT_CONFIG

        self.assertEqual(DEFAULT_CONFIG['shortcuts'].get('reset_zoom'), Qt.Key.Key_R)
        self.assertEqual(int(self.win.shortcuts.get('reset_zoom', 0)), int(Qt.Key.Key_R))

        # Zoom in & pan off-center
        self.win.update_zoom(300)
        self.win.view.translate(120, -80)
        self.assertGreater(self.win.zoomLevel, 1.0)
        self.assertGreater(self.win.zoomSlider.value(), 100)

        # Reset zoom restores 100% and refits cleanly within fullscreen sidebars
        self.open_sidebar('settingsContainer', 'left')
        self.win.reset_zoom()
        app.processEvents()

        self.assertEqual(self.win.zoomLevel, 1.0)
        self.assertEqual(self.win.view.zoomLevel, 1.0)
        self.assertEqual(self.win.zoomSlider.value(), 100)
        self.assertEqual(self.win.zoomValueLabel.value(), 100)
        x0, y0, x1, y1 = self.frame_rect()
        self.assertGreaterEqual(x0, 260 - 0.01)
        self.assertLessEqual(x1, self.win.view.viewport().width() + 0.01)

        # Zoom in again and verify the UI reset button works too
        self.win.zoomSlider.setValue(240)
        app.processEvents()
        self.assertEqual(self.win.zoomLevel, 2.4)
        self.win.zoomResetBtn.click()
        app.processEvents()
        self.assertEqual(self.win.zoomLevel, 1.0)
        self.assertEqual(self.win.zoomSlider.value(), 100)


if __name__ == '__main__':
    unittest.main()
