"""Theme-aware local SVG icon wrapper compatible with qfluentwidgets FluentIconBase."""

from PyQt6.QtGui import QColor, QIcon
from qfluentwidgets import FluentIconBase, Theme, isDarkTheme
from qfluentwidgets.common.icon import SvgIconEngine, drawSvgIcon, writeSvg

from core.paths import get_resource_path


class ThemedSvgIcon(FluentIconBase):
    """FluentIconBase loaded from ``resources/<filename>`` with automatic Dark/Light recoloring."""

    def __init__(self, filename: str):
        super().__init__()
        self.filename = filename

    def path(self, theme=Theme.AUTO) -> str:
        return get_resource_path(f"resources/{self.filename}")

    def _effective_fill(self, theme=Theme.AUTO) -> str:
        if theme == Theme.DARK:
            return "#ffffff"
        if theme == Theme.LIGHT:
            return "#1c1c1c"
        return "#ffffff" if isDarkTheme() else "#1c1c1c"

    def icon(self, theme=Theme.AUTO, color: QColor = None) -> QIcon:
        svg_path = self.path(theme)
        fill = QColor(color).name() if color is not None else self._effective_fill(theme)
        return QIcon(SvgIconEngine(writeSvg(svg_path, fill=fill)))

    def render(self, painter, rect, theme=Theme.AUTO, indexes=None, **attributes):
        svg_path = self.path(theme)
        attrs = dict(attributes)
        attrs.setdefault("fill", self._effective_fill(theme))
        svg_bytes = writeSvg(svg_path, indexes, **attrs).encode()
        drawSvgIcon(svg_bytes, painter, rect)
