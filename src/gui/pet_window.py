import sys
from PyQt5.QtWidgets import QWidget, QLabel, QVBoxLayout, QMenu, QAction, QApplication
from PyQt5.QtCore import Qt, QPoint, pyqtSignal
from PyQt5.QtGui import QPixmap, QPainter, QColor, QBrush

from src.config import config_manager

class PetWindow(QWidget):
    open_settings_signal = pyqtSignal()
    open_chat_signal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.config = config_manager.get_config()
        self.initUI()
        self.drag_position = QPoint()

    def initUI(self):
        # Window Flags
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        # Layout
        self.layout = QVBoxLayout()
        self.setLayout(self.layout)

        # Pet Image/Representation
        self.pet_label = QLabel(self)
        self.pet_label.setAlignment(Qt.AlignCenter)
        self.update_appearance()
        
        self.layout.addWidget(self.pet_label)

        # Position
        self.move(self.config.pet.x, self.config.pet.y)
        self.resize(200, 200)

    def update_appearance(self):
        # Placeholder for pet appearance
        # Draws a blue circle with eyes
        pixmap = QPixmap(150, 150)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Body
        painter.setBrush(QBrush(QColor(100, 150, 250, 200)))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, 150, 150)
        
        # Eyes
        painter.setBrush(QBrush(Qt.white))
        painter.drawEllipse(40, 50, 20, 20)
        painter.drawEllipse(90, 50, 20, 20)
        
        # Pupils
        painter.setBrush(QBrush(Qt.black))
        painter.drawEllipse(48, 58, 8, 8)
        painter.drawEllipse(98, 58, 8, 8)
        
        painter.end()
        self.pet_label.setPixmap(pixmap)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
        elif event.button() == Qt.RightButton:
            self.show_context_menu(event.globalPos())

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self.drag_position)
            event.accept()
            
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.config.pet.x = self.x()
            self.config.pet.y = self.y()
            config_manager.save_config()

    def show_context_menu(self, pos):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: white;
                border: 1px solid #ccc;
            }
            QMenu::item {
                padding: 5px 20px;
            }
            QMenu::item:selected {
                background-color: #e0e0e0;
            }
        """)
        
        chat_action = QAction("对话", self)
        settings_action = QAction("设置", self)
        quit_action = QAction("退出", self)
        
        chat_action.triggered.connect(self.open_chat)
        settings_action.triggered.connect(self.emit_open_settings)
        quit_action.triggered.connect(QApplication.instance().quit)
        
        menu.addAction(chat_action)
        menu.addAction(settings_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        
        menu.exec_(pos)

    def open_chat(self):
        self.open_chat_signal.emit()

    def emit_open_settings(self):
        self.open_settings_signal.emit()

    def reload_config(self):
        self.config = config_manager.get_config()
        self.setWindowOpacity(self.config.pet.opacity)
        if self.config.pet.always_on_top:
            self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowStaysOnTopHint)
        
        # Scale handling would require resizing the label or pixmap
        # For simplicity, we just resize the window for now
        base_size = 200
        new_size = int(base_size * self.config.pet.scale)
        self.resize(new_size, new_size)
        self.update_appearance()
        self.show() # Re-show to apply flags
