from PyQt5.QtWidgets import (QWidget, QLabel, QLineEdit, QPushButton, 
                             QHBoxLayout, QVBoxLayout, QGraphicsDropShadowEffect)
from PyQt5.QtCore import Qt, QPropertyAnimation, QRect, QRectF, QEasingCurve, QTimer, QPoint, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QBrush, QPen, QPainterPath, QFont

class BubbleFrame(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Draw inside the frame
        # Reserve space at bottom for arrow
        rect = QRectF(self.rect().adjusted(0, 0, 0, -10))
        
        path = QPainterPath()
        path.addRoundedRect(rect, 20, 20)
        
        # Arrow
        arrow_x = 30
        arrow_y = rect.bottom()
        
        path.moveTo(arrow_x, arrow_y)
        path.lineTo(arrow_x + 10, arrow_y + 10)
        path.lineTo(arrow_x + 20, arrow_y)
        path.closeSubpath()
        
        painter.setBrush(QBrush(QColor(255, 255, 255, 230)))
        painter.setPen(Qt.NoPen)
        painter.drawPath(path)

class ChatBubble(QWidget):
    """
    UI Doc 4.2 Chat Bubble
    - Floating bubble with text.
    - Arrow pointing to character.
    - Animations.
    """
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # Setup Window
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating) # Don't steal focus
        
        # Main Layout with margins for shadow
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        
        # Container Frame
        self.container = BubbleFrame()
        self.main_layout.addWidget(self.container)
        
        # Content Layout inside Container
        self.layout = QVBoxLayout(self.container)
        self.layout.setContentsMargins(20, 15, 20, 25) 
        
        # Header layout for close button
        header_layout = QHBoxLayout()
        header_layout.addStretch()
        
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(20, 20)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.close_bubble)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #999;
                border: none;
                font-weight: bold;
                font-size: 16px;
            }
            QPushButton:hover {
                color: #ff6b6b;
            }
        """)
        header_layout.addWidget(self.close_btn)
        
        self.layout.addLayout(header_layout)

        self.label = QLabel("")
        self.label.setWordWrap(True)
        self.label.setStyleSheet("color: #4A4A4A; font-family: 'Microsoft YaHei'; font-size: 14px; background: transparent;")
        self.layout.addWidget(self.label)
        
        # Shadow on Container
        shadow = QGraphicsDropShadowEffect(self.container)
        shadow.setBlurRadius(15)
        shadow.setColor(QColor(0, 0, 0, 30))
        shadow.setOffset(0, 4)
        self.container.setGraphicsEffect(shadow)
        
        # State
        self.target_text = ""
        self.current_text = ""
        self.typing_timer = QTimer()
        self.typing_timer.timeout.connect(self.type_next_char)
        
        # Hide initially
        self.hide()

    def close_bubble(self):
        self.typing_timer.stop()
        self.hide()
        self.closed.emit()

    def set_text(self, text, animate=True):
        if not text:
            return
            
        self.target_text = text
        self.current_text = ""
        self.label.setText("")
        
        # Adjust size
        # We resize the whole widget. The layout will handle the rest.
        # Estimate width
        width = min(300, max(150, len(text) * 15))
        # Add margins to width
        total_width = width + 20 # 10+10 margins
        self.setFixedWidth(total_width)
        self.adjustSize()
        
        self.show()
        
        if animate:
            self.setWindowOpacity(0)
            self.anim = QPropertyAnimation(self, b"windowOpacity")
            self.anim.setDuration(300)
            self.anim.setStartValue(0)
            self.anim.setEndValue(1)
            self.anim.start()
            
        self.typing_timer.start(50)

    def append_text(self, text):
        """For streaming input"""
        if not self.isVisible():
            self.show()
            self.setWindowOpacity(1)
            
        self.target_text += text
        
        # Dynamic width adjustment for streaming content
        # If text gets longer, widen the bubble up to max limit to avoid vertical squashing
        new_width = min(300, max(150, len(self.target_text) * 15))
        if new_width + 20 > self.width():
            self.setFixedWidth(new_width + 20)
            
        if not self.typing_timer.isActive():
            self.typing_timer.start(30)

    def type_next_char(self):
        if len(self.current_text) < len(self.target_text):
            self.current_text += self.target_text[len(self.current_text)]
            self.label.setText(self.current_text)
            self.adjustSize() 
        else:
            self.typing_timer.stop()
            # Double check to ensure full text is displayed
            if self.label.text() != self.target_text:
                self.label.setText(self.target_text)
                self.adjustSize()

    # paintEvent removed (handled by BubbleFrame)

class InputBar(QWidget):
    """
    UI Doc 4.3 Input Bar
    - Suspended below character.
    - Capsule shape.
    - Auto-hide.
    """
    send_signal = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        self.resize(300, 70) # Increased size for margins
        
        # Main Layout
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        
        # Container
        self.container = QWidget()
        self.container.setObjectName("Container")
        self.container.setStyleSheet("""
            QWidget#Container {
                background-color: rgba(255, 255, 255, 240);
                border: 1px solid #f0f0f0;
                border-radius: 20px;
            }
        """)
        
        self.main_layout.addWidget(self.container)
        
        # Inner Layout
        layout = QHBoxLayout(self.container)
        layout.setContentsMargins(5, 5, 5, 5)
        
        # Input Box
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("和 Taibai 说点什么...")
        self.input_box.setStyleSheet("""
            QLineEdit {
                border: none;
                background: transparent;
                font-size: 14px;
                color: #4A4A4A;
                padding: 0 10px;
            }
        """)
        self.input_box.returnPressed.connect(self.on_send)
        
        # Send Button
        self.send_btn = QPushButton("➤") 
        self.send_btn.setFixedSize(32, 32)
        self.send_btn.setCursor(Qt.PointingHandCursor)
        self.send_btn.clicked.connect(self.on_send)
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #87CEEB;
                color: white;
                border-radius: 16px;
                font-size: 14px;
                border: none;
            }
            QPushButton:hover {
                background-color: #70B8DB;
            }
            QPushButton:pressed {
                background-color: #5FA0BF;
            }
        """)
        
        layout.addWidget(self.input_box)
        layout.addWidget(self.send_btn)

        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide_animated)
        self.close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #aaa;
                border: none;
                font-size: 18px;
                border-radius: 12px;
            }
            QPushButton:hover {
                background-color: #f0f0f0;
                color: #666;
            }
        """)
        layout.addWidget(self.close_btn)
        
        # Auto-hide timer
        self.hide_timer = QTimer()
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide_animated)
        
        # Shadow on Container
        shadow = QGraphicsDropShadowEffect(self.container)
        shadow.setBlurRadius(10)
        shadow.setColor(QColor(0, 0, 0, 20))
        shadow.setOffset(0, 2)
        self.container.setGraphicsEffect(shadow)

    # paintEvent removed (handled by Container QSS)

    def on_send(self):
        text = self.input_box.text().strip()
        if text:
            self.send_signal.emit(text)
            self.input_box.clear()
            # self.hide_animated() 

    def show_animated(self):
        self.setWindowOpacity(0)
        self.show()
        self.input_box.setFocus()
        
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(200)
        self.anim.setStartValue(0)
        self.anim.setEndValue(1)
        self.anim.start()
        
        self.hide_timer.stop()

    def hide_animated(self):
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(300)
        self.anim.setStartValue(1)
        self.anim.setEndValue(0)
        self.anim.finished.connect(self.hide)
        self.anim.start()

    def focusOutEvent(self, event):
        self.hide_timer.start(3000)
        super().focusOutEvent(event)
