"""Per-window Qt bindings. Keep captions separate from application data."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel

from translations import EN, Translator


class Interface(Translator):
    def __init__(self, language):
        super().__init__(language)
        self.captions = {}
        self.tips = {}
        self.choices = []

    def caption(self, widget, source, **values):
        self.captions[widget] = source, values
        widget.setText(self(source).format(**values) if values else self(source))

    def tip(self, widget, source):
        self.tips[widget] = source
        widget.setToolTip(self(source))

    def collect(self, window):
        # Capture only known captions at construction, before live data arrives.
        # Never translate user text, saved sessions, widget IDs or model values.
        for cls in (QLabel, QAbstractButton, QComboBox):
            for widget in window.findChildren(cls):
                if widget.toolTip() in EN:
                    self.tip(widget, widget.toolTip())
                if isinstance(widget, QComboBox):
                    if widget not in (window.sessions, window.language_combo):
                        self.choices.append(widget)
                        for i in range(widget.count()):
                            source = widget.itemText(i)
                            if source in EN:
                                widget.setItemData(i, source, Qt.ItemDataRole.UserRole + 1)
                elif widget not in self.captions and widget.text() in EN:
                    self.caption(widget, widget.text())

    def refresh(self):
        for widget, (source, values) in self.captions.items():
            widget.setText(self(source).format(**values) if values else self(source))
        for widget, source in self.tips.items():
            widget.setToolTip(self(source))
        for combo in self.choices:
            with QSignalBlocker(combo):
                for i in range(combo.count()):
                    source = combo.itemData(i, Qt.ItemDataRole.UserRole + 1)
                    if source:
                        combo.setItemText(i, self(source))
