import sys
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication, QGraphicsScene
from components import GPUPixmapItem, ZoomView
from mixins.compare_mixin import CompareMixin
from mixins.transform_mixin import TransformMixin

app = QApplication.instance() or QApplication(sys.argv)


class _DummyCompareHost(TransformMixin, CompareMixin):
    def __init__(self):
        self.config = {'gpu_acceleration': False}
        self.scene = QGraphicsScene()
        self.view = ZoomView(self.scene)
        self.view.resize(800, 600)
        self.pixmapItem = GPUPixmapItem()
        self.comparePixmapItem = GPUPixmapItem()
        self.comparePixmapItem.setZValue(1)
        self.comparePixmapItem.hide()
        self.scene.addItem(self.pixmapItem)
        self.scene.addItem(self.comparePixmapItem)
        self.current_cache_index = 0
        self.isMirrored = False
        self.isMirroredVertical = False
        self.rotationAngle = 0
        self.last_transform_state = None
        self.zoomLevel = 1.0
        self.init_compare_state()

    def _fullscreen_side_insets(self):
        return (0, 0)

    def sync_zoom_ui(self, _z):
        pass

    def save_current_markers(self):
        pass


def test_compare_side_by_side_and_onion_skin(tmp_path):
    host = _DummyCompareHost()
    primary = QImage(320, 180, QImage.Format.Format_RGBA8888)
    primary.fill(Qt.GlobalColor.blue)
    host.pixmapItem.setImage(primary)

    comp_path = tmp_path / "comp.png"
    comp = QImage(640, 360, QImage.Format.Format_RGBA8888)
    comp.fill(Qt.GlobalColor.red)
    assert comp.save(str(comp_path))

    host.load_comparison_video(str(comp_path), async_probe=False)
    assert host.compare_mode == 'side_by_side'
    assert host.comparePixmapItem.isVisible()
    assert host.comparePixmapItem.pos().x() > 320
    assert host.comparePixmapItem.frameSize().height() == 180

    # Switch to Onion-Skin with 40% opacity and 50% horizontal split
    host.set_compare_mode('onion_skin')
    host.set_compare_opacity(40)
    host.set_compare_split_ratio(50)
    assert host.comparePixmapItem.isVisible()
    assert abs(host.comparePixmapItem.opacity() - 0.4) < 1e-6
    assert host.comparePixmapItem.pos().x() == 0.0
    assert host.comparePixmapItem.frameSize().width() == 160

    # Clear comparison
    host.cleanup_compare()
    assert not host.comparePixmapItem.isVisible()
    assert host.compare_file_path is None
