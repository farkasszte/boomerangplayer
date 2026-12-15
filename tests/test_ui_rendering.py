import unittest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QRect
from PyQt6.QtGui import QPaintEvent
import sys

app = QApplication.instance()
if app is None:
    app = QApplication(sys.argv)

from player_window import PlayerWindow
from mixins.ui_mixin import PlayerInterface


class TestUIRendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.win = PlayerWindow()

    def test_player_interface_attributes(self):
        pi = self.win.playerInterface
        self.assertIsInstance(pi, PlayerInterface)
        self.assertTrue(pi.testAttribute(Qt.WidgetAttribute.WA_StyledBackground))
        self.assertTrue(pi.testAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent))
        self.assertTrue(pi.autoFillBackground())

    def test_player_interface_paint_event(self):
        pi = self.win.playerInterface
        event = QPaintEvent(QRect(0, 0, 100, 100))
        # Ensure paintEvent executes cleanly without error
        try:
            pi.paintEvent(event)
        except Exception as e:
            self.fail(f"paintEvent raised exception: {e}")

    def test_controls_card_attributes(self):
        cc = self.win.controlsCard
        self.assertTrue(cc.testAttribute(Qt.WidgetAttribute.WA_StyledBackground))
        self.assertTrue(cc.autoFillBackground())

    def test_stacked_widget_attributes(self):
        sw = self.win.stackedWidget
        self.assertTrue(sw.testAttribute(Qt.WidgetAttribute.WA_StyledBackground))
        self.assertTrue(sw.autoFillBackground())

    def test_update_pixmap_from_cache(self):
        from PyQt6.QtGui import QImage
        from PyQt6.QtCore import QByteArray, QBuffer, QIODevice
        
        test_img = QImage(64, 64, QImage.Format.Format_RGB32)
        test_img.fill(0xFF00FF)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        test_img.save(buf, "JPEG")
        buf.close()
        
        self.win.frame_cache = {0: bytes(ba)}
        self.win.current_frame_index = 0
        
        orig_gpu = self.win.config.get('gpu_acceleration', True)
        try:
            for gpu_flag in (True, False):
                self.win.config['gpu_acceleration'] = gpu_flag
                self.win.update_pixmap_from_cache()
        finally:
            self.win.config['gpu_acceleration'] = orig_gpu
            self.win.config.flush()

    def test_frameless_margins_and_opaque_background(self):
        self.assertFalse(self.win.isMicaEffectEnabled())
        self.assertEqual(self.win._normalBackgroundColor().alpha(), 255)
        self.assertFalse(self.win.playlistContainer.isHidden())
        if sys.platform == 'win32':
            self.assertTrue(bool(self.win.windowFlags() & Qt.WindowType.FramelessWindowHint))
            self.win.show()
            app.processEvents()
            margins = self.win.windowHandle().frameMargins()
            self.assertEqual((margins.left(), margins.top(), margins.right(), margins.bottom()), (0, 0, 0, 0))
            self.assertEqual(self.win.geometry(), self.win.frameGeometry())
            self.win.refresh_window_frame()
            app.processEvents()
            self.assertEqual(self.win.geometry(), self.win.frameGeometry())
            self.win.hide()

    def test_dialogs_do_not_create_native_child_siblings(self):
        from PyQt6.QtWidgets import QMessageBox
        from mixins.file_dialog import MediaFileDialog

        self.assertTrue(app.testAttribute(Qt.ApplicationAttribute.AA_DontCreateNativeWidgetSiblings))
        self.assertTrue(self.win.testAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors))

        # Test delete confirmation dialog (QMessageBox + style_dialog)
        box = QMessageBox(self.win)
        self.win.style_dialog(box)
        self.assertTrue(box.testAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors))
        self.assertFalse(self.win.stackedWidget.testAttribute(Qt.WidgetAttribute.WA_NativeWindow))
        self.assertIsNone(self.win.stackedWidget.windowHandle())
        self.assertFalse(self.win.titleBar.testAttribute(Qt.WidgetAttribute.WA_NativeWindow))
        self.assertIsNone(self.win.titleBar.windowHandle())
        box.deleteLater()

        # Test open media dialog (MediaFileDialog)
        dlg = MediaFileDialog(self.win, self.win.config)
        self.assertTrue(dlg.testAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors))
        self.assertFalse(self.win.stackedWidget.testAttribute(Qt.WidgetAttribute.WA_NativeWindow))
        self.assertIsNone(self.win.stackedWidget.windowHandle())
        self.assertFalse(self.win.titleBar.testAttribute(Qt.WidgetAttribute.WA_NativeWindow))
        self.assertIsNone(self.win.titleBar.windowHandle())
        dlg.deleteLater()

    def test_gpu_pixmap_item_hidpi_projection_bounds(self):
        from PyQt6.QtGui import QImage, QMatrix4x4, QVector4D

        img = QImage(1920, 1080, QImage.Format.Format_RGB32)
        self.win.pixmapItem.setImage(img)
        self.win.apply_transformations(fit=True)

        viewport = self.win.view.viewport()
        world_matrix = QMatrix4x4(self.win.pixmapItem.sceneTransform() * self.win.view.viewportTransform())
        proj = QMatrix4x4()
        proj.ortho(0, viewport.width(), viewport.height(), 0, -1, 1)
        mvp = proj * world_matrix

        tl_ndc = mvp.map(QVector4D(0.0, 0.0, 0.0, 1.0))
        br_ndc = mvp.map(QVector4D(1920.0, 1080.0, 0.0, 1.0))

        self.assertGreaterEqual(tl_ndc.x(), -1.01)
        self.assertLessEqual(tl_ndc.y(), 1.01)
        self.assertLessEqual(br_ndc.x(), 1.01)
        self.assertGreaterEqual(br_ndc.y(), -1.01)

    def test_playlist_drag_drop_and_manual_reorder(self):
        from PyQt6.QtWidgets import QListWidgetItem

        pl = self.win.playlistList
        self.assertTrue(self.win.playlistContainer.acceptDrops())
        self.assertTrue(pl.acceptDrops())
        self.assertTrue(pl.viewport().acceptDrops())
        self.assertTrue(pl.dragEnabled())

        # Ensure layout mode changes never disable drag & drop
        self.win.update_playlist_layout(force_reload_thumbs=False)
        self.assertTrue(pl.acceptDrops())
        self.assertTrue(pl.viewport().acceptDrops())
        self.assertTrue(pl.dragEnabled())

        pl.clear()
        for name in ["a.mp4", "b.mp4", "c.mp4", "d.mp4"]:
            it = QListWidgetItem(name)
            it.setData(Qt.ItemDataRole.UserRole, name)
            pl.addItem(it)

        # Move index 0 ("a.mp4") after index 2 ("c.mp4") -> target_row = 3
        pl.move_rows([0], 3)
        order = [pl.item(i).data(Qt.ItemDataRole.UserRole) for i in range(pl.count())]
        self.assertEqual(order, ["b.mp4", "c.mp4", "a.mp4", "d.mp4"])

        # Move index 3 ("d.mp4") to the top -> target_row = 0
        pl.move_rows([3], 0)
        order = [pl.item(i).data(Qt.ItemDataRole.UserRole) for i in range(pl.count())]
        self.assertEqual(order, ["d.mp4", "b.mp4", "c.mp4", "a.mp4"])

        # Multi-select move: move indices [0, 2] ("d.mp4", "c.mp4") to end -> target_row = 4
        pl.move_rows([0, 2], 4)
        order = [pl.item(i).data(Qt.ItemDataRole.UserRole) for i in range(pl.count())]
        self.assertEqual(order, ["b.mp4", "a.mp4", "d.mp4", "c.mp4"])
        pl.clear()

    def test_win32_taskbar_icon_and_appwindow_style(self):
        self.assertFalse(self.win.windowIcon().isNull())
        if sys.platform == 'win32' and app.platformName() != 'offscreen':
            import ctypes
            import win32con
            import win32gui

            self.win.show()
            app.processEvents()
            hwnd = int(self.win.winId())
            ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
            self.assertTrue(bool(ex_style & win32con.WS_EX_APPWINDOW))
            self.assertFalse(bool(ex_style & win32con.WS_EX_TOOLWINDOW))
            self.assertNotEqual(win32gui.SendMessage(hwnd, win32con.WM_GETICON, win32con.ICON_BIG, 0), 0)
            self.assertNotEqual(win32gui.SendMessage(hwnd, win32con.WM_GETICON, win32con.ICON_SMALL, 0), 0)
            self.assertNotEqual(ctypes.windll.user32.GetClassLongPtrW(hwnd, -14), 0)
            self.win.hide()

    def test_playlist_playback_start_and_delete_confirmation(self):
        import os
        import tempfile
        from unittest.mock import patch
        from PyQt6.QtWidgets import QListWidgetItem
        from PyQt6.QtTest import QTest

        pl = self.win.playlistList
        pl.clear()
        fd, tmp = tempfile.mkstemp(suffix=".mp4")
        os.close(fd)
        try:
            it = QListWidgetItem(os.path.basename(tmp))
            it.setData(Qt.ItemDataRole.UserRole, tmp)
            pl.addItem(it)
            pl.setCurrentItem(it)
            it.setSelected(True)

            # 1. Double-clicking / Enter on playlist item enables autoplay_next and calls load_video
            self.win.autoplay_next = False
            with patch.object(self.win, 'load_video') as mock_load:
                self.win.on_playlist_item_clicked(it)
                self.assertTrue(self.win.autoplay_next)
                mock_load.assert_called_once_with(tmp)

            self.win.autoplay_next = False
            with patch.object(self.win, 'load_video') as mock_load:
                pl.setFocus()
                QTest.keyClick(pl, Qt.Key.Key_Return)
                app.processEvents()
                self.assertTrue(self.win.autoplay_next)
                mock_load.assert_called_once_with(tmp)

            # 2. Space in focused playlistList routes to play_pause (which loads & starts item when none loaded)
            self.win.currentFilePath = None
            self.win.autoplay_next = False
            with patch.object(self.win, 'load_video') as mock_load:
                QTest.keyClick(pl, Qt.Key.Key_Space)
                app.processEvents()
                self.assertTrue(self.win.autoplay_next)
                mock_load.assert_called_once_with(tmp)

            # 3. Physical delete requires confirmation; cancelling preserves file and item
            self.win.autoplay_next = False
            with patch.object(self.win, '_confirm_physical_delete', return_value=False) as mock_confirm:
                QTest.keyClick(pl, Qt.Key.Key_Delete)
                app.processEvents()
                mock_confirm.assert_called_once()
                self.assertTrue(os.path.exists(tmp))
                self.assertEqual(pl.count(), 1)
        finally:
            pl.clear()
            if os.path.exists(tmp):
                os.remove(tmp)

    def test_gpu_pixmap_item_remains_indexed_across_zoom_and_pan(self):
        from PyQt6.QtGui import QImage

        self.win.pixmapItem.setImage(QImage())
        img = QImage(1920, 1080, QImage.Format.Format_RGBA8888)
        img.fill(0xFF2288CC)
        self.win.pixmapItem.gpu_enabled = True
        self.win.pixmapItem.setImage(img)
        self.win.apply_transformations(fit=True)
        app.processEvents()

        for z in (100, 140, 200, 300, 500, 1000):
            self.win.update_zoom(z)
            for cx, cy in ((960, 540), (1700, 950), (150, 150)):
                self.win.view.centerOn(cx, cy)
                app.processEvents()
                vp_scene = self.win.view.mapToScene(self.win.view.viewport().rect()).boundingRect()
                self.assertIn(
                    self.win.pixmapItem,
                    self.win.scene.items(vp_scene),
                    f"GPUPixmapItem missing from BSP scene items at zoom={z}, center=({cx},{cy})"
                )

    def test_fast_seek_buttons_and_shortcuts_registered(self):
        self.assertTrue(hasattr(self.win, 'seekBack5sButton'))
        self.assertTrue(hasattr(self.win, 'seekForward5sButton'))
        self.assertIn('seek_back_5s', self.win.shortcuts)
        self.assertIn('seek_forward_5s', self.win.shortcuts)
        self.assertTrue(hasattr(self.win, 'seekStepSlider'))
        self.assertTrue(hasattr(self.win, 'seekStepSpin'))
        self.assertEqual(self.win.seekStepSlider.minimum(), 1)
        self.assertEqual(self.win.seekStepSlider.maximum(), 10)

        orig = self.win.config.get('seek_step_seconds', 5)
        try:
            self.win.seekStepSlider.setValue(8)
            app.processEvents()
            self.assertEqual(self.win.get_seek_step_seconds(), 8)
            self.assertIn("8", self.win.seekForward5sButton.toolTip())
        finally:
            self.win.seekStepSlider.setValue(orig)
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
