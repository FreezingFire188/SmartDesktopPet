from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QTextEdit, QLineEdit, QPushButton, QHBoxLayout,
    QTabWidget, QTableWidget, QTableWidgetItem, QHeaderView, QLabel, 
    QMessageBox, QSplitter
)
from PyQt5.QtCore import Qt, pyqtSignal, QDateTime
from src.core.worker import ChatWorker
import time

class ChatWindow(QWidget):
    state_changed = pyqtSignal(str)
    closed = pyqtSignal()

    def __init__(self, agent):
        super().__init__()
        self.agent = agent
        self.setWindowTitle("桌宠控制台")
        self.resize(600, 700)
        self.worker = None
        self.initUI()

    def initUI(self):
        main_layout = QVBoxLayout()
        
        # Tabs
        self.tabs = QTabWidget()
        
        # Tab 1: Chat
        self.chat_tab = QWidget()
        self.init_chat_tab()
        self.tabs.addTab(self.chat_tab, "对话")
        
        # Tab 2: Context
        self.context_tab = QWidget()
        self.init_context_tab()
        self.tabs.addTab(self.context_tab, "上下文")

        # Tab 3: Memories
        self.memory_tab = QWidget()
        self.init_memory_tab()
        self.tabs.addTab(self.memory_tab, "记忆库")
        
        # Tab 4: Diaries (Summaries)
        self.diary_tab = QWidget()
        self.init_diary_tab()
        self.tabs.addTab(self.diary_tab, "日记本")
        
        main_layout.addWidget(self.tabs)
        self.setLayout(main_layout)
        
        # Hook tab change to refresh data
        self.tabs.currentChanged.connect(self.on_tab_changed)

    def init_chat_tab(self):
        layout = QVBoxLayout()
        
        self.history = QTextEdit()
        self.history.setReadOnly(True)
        layout.addWidget(self.history)
        
        input_layout = QHBoxLayout()
        self.input_box = QLineEdit()
        self.input_box.setPlaceholderText("在此输入对话...")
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
        self.chat_tab.setLayout(layout)

    def init_context_tab(self):
        layout = QVBoxLayout()
        
        tool_layout = QHBoxLayout()
        self.refresh_ctx_btn = QPushButton("刷新上下文")
        self.refresh_ctx_btn.clicked.connect(self.load_context)
        tool_layout.addWidget(self.refresh_ctx_btn)
        tool_layout.addStretch()
        
        layout.addLayout(tool_layout)
        
        self.context_view = QTextEdit()
        self.context_view.setReadOnly(True)
        # Set font to monospace for better JSON readability
        self.context_view.setStyleSheet("font-family: Consolas, monospace;")
        layout.addWidget(self.context_view)
        
        self.context_tab.setLayout(layout)

    def init_memory_tab(self):
        layout = QVBoxLayout()
        
        # Toolbar
        tool_layout = QHBoxLayout()
        self.refresh_mem_btn = QPushButton("刷新记忆")
        self.refresh_mem_btn.clicked.connect(self.load_memories)
        tool_layout.addWidget(self.refresh_mem_btn)
        tool_layout.addStretch()
        
        layout.addLayout(tool_layout)
        
        # Table
        self.mem_table = QTableWidget()
        self.mem_table.setColumnCount(4)
        self.mem_table.setHorizontalHeaderLabels(["时间", "类型", "对象", "内容"])
        self.mem_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.mem_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.mem_table.setAlternatingRowColors(True)
        
        layout.addWidget(self.mem_table)
        self.memory_tab.setLayout(layout)

    def init_diary_tab(self):
        layout = QVBoxLayout()
        
        # Toolbar
        tool_layout = QHBoxLayout()
        self.refresh_diary_btn = QPushButton("刷新日记")
        self.refresh_diary_btn.clicked.connect(self.load_diaries)
        tool_layout.addWidget(self.refresh_diary_btn)
        tool_layout.addStretch()
        
        layout.addLayout(tool_layout)
        
        # Splitter: List on left, Content on right
        splitter = QSplitter(Qt.Horizontal)
        
        self.diary_list = QTableWidget()
        self.diary_list.setColumnCount(2)
        self.diary_list.setHorizontalHeaderLabels(["时间", "摘要"])
        self.diary_list.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.diary_list.setSelectionBehavior(QTableWidget.SelectRows)
        self.diary_list.clicked.connect(self.show_diary_detail)
        
        self.diary_content = QTextEdit()
        self.diary_content.setReadOnly(True)
        
        splitter.addWidget(self.diary_list)
        splitter.addWidget(self.diary_content)
        splitter.setSizes([200, 400])
        
        layout.addWidget(splitter)
        self.diary_tab.setLayout(layout)

    def on_tab_changed(self, index):
        if index == 1: # Context Tab
            self.load_context()
        elif index == 2: # Memory Tab
            self.load_memories()
        elif index == 3: # Diary Tab
            self.load_diaries()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.closed.emit()

    # --- Chat Logic ---

    def send_message(self):
        text = self.input_box.text().strip()
        if not text:
            return
            
        self.history.append(f"<b>You:</b> {text}")
        self.input_box.clear()
        self.input_box.setDisabled(True)
        self.send_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        
        # Corrected: Use ChatWorker instead of Worker
        self.worker = ChatWorker(self.agent, text)
        self.worker.new_message.connect(self.handle_response)
        self.worker.finished.connect(self.enable_input)
        self.worker.state_changed.connect(self.propagate_state)
        
        self.history.append("<b>Pet:</b> ")
        self.worker.start()

    def propagate_state(self, state):
        self.state_changed.emit(state)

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
        self.history.append("") 

    # --- Context Logic ---
    
    def load_context(self):
        if not self.agent:
            return
        
        import json
        try:
            # Format history as pretty JSON
            history_text = json.dumps(self.agent.history, indent=2, ensure_ascii=False)
            self.context_view.setText(history_text)
        except Exception as e:
            self.context_view.setText(f"Error loading context: {e}")

    # --- Memory Logic ---

    def load_memories(self):
        if not self.agent or not self.agent.memory_manager:
            return

        try:
            # Fetch all memories (limit 1000)
            memories = self.agent.memory_manager.list_memories(limit=1000)
            # Sort by time desc
            memories.sort(key=lambda x: x.get("created_at", 0), reverse=True)
            
            self.mem_table.setRowCount(0)
            for mem in memories:
                # Skip diaries in this view to keep it clean, or keep them? 
                # Let's keep them but maybe user wants to see specific types.
                # For now show all.
                
                row = self.mem_table.rowCount()
                self.mem_table.insertRow(row)
                
                ts = mem.get("created_at", 0)
                time_str = QDateTime.fromSecsSinceEpoch(int(ts)).toString("MM-dd HH:mm:ss")
                
                self.mem_table.setItem(row, 0, QTableWidgetItem(time_str))
                self.mem_table.setItem(row, 1, QTableWidgetItem(mem.get("type", "")))
                self.mem_table.setItem(row, 2, QTableWidgetItem(mem.get("subject", "")))
                self.mem_table.setItem(row, 3, QTableWidgetItem(mem.get("content", "")))
        except Exception as e:
            print(f"Error loading memories: {e}")
            self.mem_table.setRowCount(0)

    def load_diaries(self):
        if not self.agent or not self.agent.memory_manager:
            return

        try:
            # Fetch diaries
            memories = self.agent.memory_manager.list_memories(limit=100, memory_type="diary")
            memories.sort(key=lambda x: x.get("created_at", 0), reverse=True)
            
            self.diary_cache = memories # Store for detail view
            self.diary_list.setRowCount(0)
            
            for i, mem in enumerate(memories):
                row = self.diary_list.rowCount()
                self.diary_list.insertRow(row)
                
                ts = mem.get("created_at", 0)
                time_str = QDateTime.fromSecsSinceEpoch(int(ts)).toString("yyyy-MM-dd")
                
                content = mem.get("content", "")
                preview = content[:20] + "..." if len(content) > 20 else content
                
                # Store index in item data
                item_date = QTableWidgetItem(time_str)
                item_date.setData(Qt.UserRole, i)
                
                self.diary_list.setItem(row, 0, item_date)
                self.diary_list.setItem(row, 1, QTableWidgetItem(preview))
                
        except Exception as e:
            print(f"Error loading diaries: {e}")

    def show_diary_detail(self, index):
        row = index.row()
        item = self.diary_list.item(row, 0)
        idx = item.data(Qt.UserRole)
        
        if 0 <= idx < len(self.diary_cache):
            mem = self.diary_cache[idx]
            full_text = f"【时间】: {QDateTime.fromSecsSinceEpoch(int(mem.get('created_at', 0))).toString('yyyy-MM-dd HH:mm:ss')}\n"
            full_text += f"【内容】:\n{mem.get('content', '')}"
            self.diary_content.setText(full_text)
