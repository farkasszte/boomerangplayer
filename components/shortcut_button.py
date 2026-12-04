from PyQt6.QtCore import Qt, pyqtSignal
from qfluentwidgets import PushButton

from translations import tr

class ShortcutButton(PushButton):
    keyChanged = pyqtSignal(int)

    # Keys whose Qt name is English and has a Hungarian equivalent
    _KEY_NAME_KEYS = {
        int(Qt.Key.Key_Space): 'key_space',
        int(Qt.Key.Key_Left): 'key_left',
        int(Qt.Key.Key_Right): 'key_right',
        int(Qt.Key.Key_Up): 'key_up',
        int(Qt.Key.Key_Down): 'key_down',
    }
    
    def __init__(self, key_code, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.key_code = key_code
        self.is_recording = False
        self.update_text()
        self.clicked.connect(self.start_recording)
        
    def update_text(self):
        if self.is_recording:
            self.setText("...")
        else:
            name_key = self._KEY_NAME_KEYS.get(int(self.key_code))
            if name_key:
                self.setText(tr(name_key))
                return
            try:
                from PyQt6.QtGui import QKeySequence
                text = QKeySequence(self.key_code).toString() if self.key_code else ""
                self.setText(text or tr('shortcut_none'))
            except Exception:
                self.setText(tr('shortcut_none'))
            
    def start_recording(self):
        self.is_recording = True
        self.update_text()
        self.setFocus()
        
    def focusOutEvent(self, event):
        if self.is_recording:
            self.is_recording = False
            self.update_text()
        super().focusOutEvent(event)
        
    def keyPressEvent(self, event):
        if self.is_recording:
            key = event.key()
            if key != Qt.Key.Key_Escape:
                self.key_code = key
                self.keyChanged.emit(key)
            self.is_recording = False
            self.update_text()
            self.clearFocus()
        else:
            super().keyPressEvent(event)
