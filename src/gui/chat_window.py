from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QTextEdit, QLineEdit, QPushButton, QHBoxLayout)
from PyQt5.QtCore import Qt, QThread, pyqtSignal

class Worker(QThread):
    new_message = pyqtSignal(str)
    finished = pyqtSignal()

    def __init__(self, agent, user_input):
        super().__init__()
        self.agent = agent
        self.user_input = user_input

    def run(self):
        try:
            # We assume agent.chat yields chunks or status updates
            for chunk in self.agent.chat(self.user_input):
                self.new_message.emit(chunk)
        except Exception as e:
            self.new_message.emit(f"Error: {str(e)}")
        self.finished.emit()

class ChatWindow(QWidget):
    def __init__(self, agent):
        super().__init__()
        self.agent = agent
        self.setWindowTitle("桌宠聊天")
        self.resize(400, 500)
        self.initUI()
        self.worker = None

    def initUI(self):
        layout = QVBoxLayout()
        
        self.history = QTextEdit()
        self.history.setReadOnly(True)
        layout.addWidget(self.history)
        
        input_layout = QHBoxLayout()
        self.input_box = QLineEdit()
        self.input_box.returnPressed.connect(self.send_message)
        
        self.send_btn = QPushButton("发送")
        self.send_btn.clicked.connect(self.send_message)
        
        self.stop_btn = QPushButton("停止")
        self.stop_btn.clicked.connect(self.stop_generation)
        self.stop_btn.setEnabled(False)
        
        input_layout.addWidget(self.input_box)
        input_layout.addWidget(self.send_btn)
        input_layout.addWidget(self.stop_btn)
        
        layout.addLayout(input_layout)
        self.setLayout(layout)

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def send_message(self):
        text = self.input_box.text().strip()
        if not text:
            return
            
        self.history.append(f"<b>You:</b> {text}")
        self.input_box.clear()
        self.input_box.setDisabled(True)
        self.send_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        
        self.worker = Worker(self.agent, text)
        self.worker.new_message.connect(self.handle_response)
        self.worker.finished.connect(self.enable_input)
        
        self.history.append("<b>Pet:</b> ")
        self.worker.start()

    def stop_generation(self):
        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()
            self.enable_input()
            self.history.append(" [已停止]")

    def handle_response(self, text):
        cursor = self.history.textCursor()
        cursor.movePosition(cursor.End)
        cursor.insertText(text)
        self.history.setTextCursor(cursor)
        self.history.ensureCursorVisible()

    def enable_input(self):
        self.input_box.setDisabled(False)
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.input_box.setFocus()
        self.history.append("") # Newline for next turn
