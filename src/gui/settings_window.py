from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
    QPushButton, QTabWidget, QFormLayout, QListWidget, 
    QMessageBox, QCheckBox, QSlider, QSpinBox, QTextEdit,
    QComboBox, QGroupBox, QProgressBar, QTableWidget, QTableWidgetItem,
    QHeaderView
)
from PyQt5.QtCore import pyqtSignal, Qt, QThread
from src.config import config_manager, MCPServerConfig
from src.core.emotion_state import get_emotion_state_manager
from src.core.memory_manager import get_memory_manager


class MemoryLoadWorker(QThread):
    loaded = pyqtSignal(list, str)

    def __init__(self, memory_manager) -> None:
        super().__init__()
        self.memory_manager = memory_manager

    def run(self) -> None:
        try:
            entries = self.memory_manager.list_memories()
            self.loaded.emit(entries, "")
        except Exception as e:
            self.loaded.emit([], str(e))


class MemoryDeleteWorker(QThread):
    deleted = pyqtSignal(str, str)

    def __init__(self, memory_manager, mem_id: str) -> None:
        super().__init__()
        self.memory_manager = memory_manager
        self.mem_id = mem_id

    def run(self) -> None:
        try:
            self.memory_manager.delete_memory(self.mem_id)
            self.deleted.emit(self.mem_id, "")
        except Exception as e:
            self.deleted.emit(self.mem_id, str(e))

class SettingsWindow(QWidget):
    settings_saved = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("智能桌宠 - 配置中心")
        self.resize(800, 600)
        self.emotion_state_manager = get_emotion_state_manager()
        self.memory_manager = get_memory_manager()
        self.memory_loader = None
        self.memory_deleter = None
        self.initUI()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)

    def initUI(self):
        main_layout = QVBoxLayout()
        self.tabs = QTabWidget()
        
        # Initialize Tabs
        self.basic_tab = QWidget()
        self.llm_tab = QWidget()
        self.memory_state_tab = QWidget()
        self.perception_tab = QWidget()
        self.mcp_tab = QWidget()
        
        self.init_basic_tab()
        self.init_llm_tab()
        self.init_memory_state_tab()
        self.init_perception_tab()
        self.init_mcp_tab()
        
        self.tabs.addTab(self.basic_tab, "🖥️ 基础设置")
        self.tabs.addTab(self.llm_tab, "🧠 模型与人设")
        self.tabs.addTab(self.memory_state_tab, "❤️ 记忆与状态")
        self.tabs.addTab(self.perception_tab, "👁️ 屏幕感知")
        self.tabs.addTab(self.mcp_tab, "🔌 MCP 扩展")
        
        main_layout.addWidget(self.tabs)
        
        # Bottom Buttons
        btn_layout = QHBoxLayout()
        save_btn = QPushButton("💾 保存配置")
        save_btn.clicked.connect(self.save_settings)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.close)
        
        btn_layout.addStretch()
        btn_layout.addWidget(save_btn)
        btn_layout.addWidget(cancel_btn)
        
        main_layout.addLayout(btn_layout)
        self.setLayout(main_layout)

    def showEvent(self, event):
        self.load_settings()
        super().showEvent(event)

    # --- Tab 1: Basic Settings ---
    def init_basic_tab(self):
        layout = QFormLayout()
        
        # Appearance
        appearance_group = QGroupBox("外观设置")
        app_layout = QFormLayout()
        
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(50, 200)
        self.scale_spin.setSuffix("%")
        self.scale_spin.setSingleStep(10)
        
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(10, 100)
        self.opacity_label = QLabel("100%")
        self.opacity_slider.valueChanged.connect(
            lambda v: self.opacity_label.setText(f"{v}%")
        )
        
        self.top_check = QCheckBox("始终置顶")
        
        app_layout.addRow("缩放比例:", self.scale_spin)
        app_layout.addRow("透明度:", self.create_slider_row(self.opacity_slider, self.opacity_label))
        app_layout.addRow("", self.top_check)
        appearance_group.setLayout(app_layout)
        
        # LLM Provider
        provider_group = QGroupBox("模型后端选择")
        prov_layout = QFormLayout()
        self.llm_type_combo = QComboBox()
        self.llm_type_combo.addItems(["Ollama (本地)", "Online API (在线)"])
        prov_layout.addRow("当前使用:", self.llm_type_combo)
        provider_group.setLayout(prov_layout)
        
        layout.addRow(appearance_group)
        layout.addRow(provider_group)
        self.basic_tab.setLayout(layout)

    # --- Tab 2: LLM & Persona ---
    def init_llm_tab(self):
        layout = QVBoxLayout()
        
        # Persona
        persona_group = QGroupBox("人设配置 (System Prompt)")
        persona_layout = QVBoxLayout()
        self.system_prompt_edit = QTextEdit()
        self.system_prompt_edit.setPlaceholderText("在此输入桌宠的人设、性格和行为规则...")
        persona_layout.addWidget(self.system_prompt_edit)
        persona_layout.addWidget(QLabel("支持变量: {user_name}, {time}"))
        persona_group.setLayout(persona_layout)
        
        # Parameters
        param_group = QGroupBox("模型参数调优")
        param_layout = QFormLayout()
        
        self.temp_slider = QSlider(Qt.Horizontal)
        self.temp_slider.setRange(0, 100) # 0.0 - 1.0
        self.temp_label = QLabel("0.7")
        self.temp_slider.valueChanged.connect(
            lambda v: self.temp_label.setText(f"{v/100:.1f}")
        )
        
        self.top_p_slider = QSlider(Qt.Horizontal)
        self.top_p_slider.setRange(0, 100) # 0.0 - 1.0
        self.top_p_label = QLabel("0.9")
        self.top_p_slider.valueChanged.connect(
            lambda v: self.top_p_label.setText(f"{v/100:.1f}")
        )
        
        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setRange(128, 8192)
        self.max_tokens_spin.setSingleStep(128)
        
        # API Config (Ollama/Online specific)
        self.api_url_edit = QLineEdit()
        self.model_name_edit = QLineEdit()
        
        param_layout.addRow("Temperature (随机性):", self.create_slider_row(self.temp_slider, self.temp_label))
        param_layout.addRow("Top_P (多样性):", self.create_slider_row(self.top_p_slider, self.top_p_label))
        param_layout.addRow("Max Tokens:", self.max_tokens_spin)
        param_layout.addRow("API Base URL:", self.api_url_edit)
        param_layout.addRow("Model Name:", self.model_name_edit)
        
        param_group.setLayout(param_layout)
        
        layout.addWidget(persona_group, stretch=1)
        layout.addWidget(param_group, stretch=0)
        self.llm_tab.setLayout(layout)

    # --- Tab 3: Memory & State ---
    def init_memory_state_tab(self):
        layout = QVBoxLayout()
        
        # Emotional State
        state_group = QGroupBox("当前情感状态 (只读)")
        state_layout = QFormLayout()
        
        self.mood_bar = QProgressBar()
        self.mood_bar.setFormat("Mood: %v")
        self.mood_bar.setStyleSheet("QProgressBar::chunk { background-color: #FFB7C5; }")
        
        self.intimacy_bar = QProgressBar()
        self.intimacy_bar.setFormat("Intimacy: %v")
        self.intimacy_bar.setRange(0, 1000)
        self.intimacy_bar.setStyleSheet("QProgressBar::chunk { background-color: #87CEEB; }")
        
        self.energy_bar = QProgressBar()
        self.energy_bar.setFormat("Energy: %v")
        self.energy_bar.setStyleSheet("QProgressBar::chunk { background-color: #90EE90; }")
        
        state_layout.addRow("心情:", self.mood_bar)
        state_layout.addRow("亲密度:", self.intimacy_bar)
        state_layout.addRow("体力:", self.energy_bar)
        state_group.setLayout(state_layout)
        
        # Memory Management
        mem_group = QGroupBox("长期记忆管理 (ChromaDB)")
        mem_layout = QVBoxLayout()
        
        self.mem_table = QTableWidget()
        self.mem_table.setColumnCount(3)
        self.mem_table.setHorizontalHeaderLabels(["ID", "类型", "记忆内容"])
        self.mem_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        
        mem_btn_layout = QHBoxLayout()
        self.refresh_mem_btn = QPushButton("刷新列表")
        self.del_mem_btn = QPushButton("删除选中")
        mem_btn_layout.addWidget(self.refresh_mem_btn)
        mem_btn_layout.addWidget(self.del_mem_btn)
        mem_btn_layout.addStretch()
        
        mem_layout.addWidget(self.mem_table)
        mem_layout.addLayout(mem_btn_layout)
        mem_group.setLayout(mem_layout)
        
        layout.addWidget(state_group)
        layout.addWidget(mem_group)
        self.memory_state_tab.setLayout(layout)
        self.refresh_mem_btn.clicked.connect(self.refresh_memories)
        self.del_mem_btn.clicked.connect(self.delete_selected_memory)

    # --- Tab 4: Perception ---
    def init_perception_tab(self):
        layout = QFormLayout()
        
        self.ocr_check = QCheckBox("启用屏幕感知 (OCR)")
        self.ocr_interval_spin = QSpinBox()
        self.ocr_interval_spin.setRange(60, 3600)
        self.ocr_interval_spin.setSuffix(" 秒")
        
        self.asr_correction_check = QCheckBox("启用语音识别纠错 (ASR Correction)")
        asr_info = QLabel("使用 LLM 修正语音识别结果，可能增加延迟。")
        asr_info.setStyleSheet("color: gray;")

        info_label = QLabel("注意：开启 OCR 可能会增加 CPU 占用。截屏数据仅在内存中处理，不会保存到硬盘。")
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: gray;")
        
        layout.addRow("", self.ocr_check)
        layout.addRow("检测间隔:", self.ocr_interval_spin)
        layout.addRow(info_label)
        layout.addRow(QLabel("")) # Spacer
        layout.addRow("", self.asr_correction_check)
        layout.addRow("", asr_info)
        
        self.perception_tab.setLayout(layout)

    # --- Tab 5: MCP ---
    def init_mcp_tab(self):
        layout = QVBoxLayout()
        
        self.mcp_list = QListWidget()
        layout.addWidget(QLabel("已配置的 MCP 服务器:"))
        layout.addWidget(self.mcp_list)
        
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("添加 (暂未实现)")
        del_btn = QPushButton("删除")
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(del_btn)
        
        del_btn.clicked.connect(self.del_mcp_server)
        
        layout.addLayout(btn_layout)
        self.mcp_tab.setLayout(layout)

    # --- Helper Methods ---
    def create_slider_row(self, slider, label):
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(slider)
        layout.addWidget(label)
        return widget

    def load_settings(self):
        config = config_manager.get_config()
        
        # Basic
        self.scale_spin.setValue(int(config.pet.scale * 100))
        self.opacity_slider.setValue(int(config.pet.opacity * 100))
        self.top_check.setChecked(config.pet.always_on_top)
        self.llm_type_combo.setCurrentIndex(0 if config.llm_type == "ollama" else 1)
        
        # LLM (Load based on type)
        if config.llm_type == "ollama":
            self.system_prompt_edit.setText(config.ollama.system_prompt)
            self.temp_slider.setValue(int(config.ollama.temperature * 100))
            self.top_p_slider.setValue(int(config.ollama.top_p * 100))
            # self.max_tokens_spin.setValue(config.ollama.num_predict) # num_predict vs max_tokens
            self.api_url_edit.setText(config.ollama.base_url)
            self.model_name_edit.setText(config.ollama.model)
        else:
            self.system_prompt_edit.setText(config.online_llm.system_prompt)
            self.temp_slider.setValue(int(config.online_llm.temperature * 100))
            self.top_p_slider.setValue(int(config.online_llm.top_p * 100))
            self.max_tokens_spin.setValue(config.online_llm.max_tokens)
            self.api_url_edit.setText(config.online_llm.base_url)
            self.model_name_edit.setText(config.online_llm.model)
            
        # Perception
        self.ocr_check.setChecked(config.perception.enable_ocr)
        self.ocr_interval_spin.setValue(config.perception.ocr_interval)
        self.asr_correction_check.setChecked(config.voice.enable_asr_correction)
        
        # MCP
        self.mcp_list.clear()
        for server in config.mcp_servers:
            self.mcp_list.addItem(f"{server.name} ({server.command})")
            
        state = self.emotion_state_manager.get_state()
        self.mood_bar.setValue(state.mood)
        self.intimacy_bar.setValue(state.intimacy)
        self.energy_bar.setValue(state.energy)
        self.refresh_memories()

    def save_settings(self):
        config = config_manager.get_config()
        
        try:
            # Basic
            config.pet.scale = self.scale_spin.value() / 100.0
            config.pet.opacity = self.opacity_slider.value() / 100.0
            config.pet.always_on_top = self.top_check.isChecked()
            config.llm_type = "ollama" if self.llm_type_combo.currentIndex() == 0 else "online"
            
            # LLM
            temp = self.temp_slider.value() / 100.0
            top_p = self.top_p_slider.value() / 100.0
            sys_prompt = self.system_prompt_edit.toPlainText()
            url = self.api_url_edit.text()
            model = self.model_name_edit.text()
            
            if config.llm_type == "ollama":
                config.ollama.temperature = temp
                config.ollama.top_p = top_p
                config.ollama.system_prompt = sys_prompt
                config.ollama.base_url = url
                config.ollama.model = model
            else:
                config.online_llm.temperature = temp
                config.online_llm.top_p = top_p
                config.online_llm.system_prompt = sys_prompt
                config.online_llm.max_tokens = self.max_tokens_spin.value()
                config.online_llm.base_url = url
                config.online_llm.model = model
            
            # Perception
            config.perception.enable_ocr = self.ocr_check.isChecked()
            config.perception.ocr_interval = self.ocr_interval_spin.value()
            config.voice.enable_asr_correction = self.asr_correction_check.isChecked()
            
            config_manager.save_config()
            self.settings_saved.emit()
            QMessageBox.information(self, "成功", "配置已保存！")
            self.close()
            
        except Exception as e:
            QMessageBox.warning(self, "错误", f"保存失败: {str(e)}")

    def del_mcp_server(self):
        row = self.mcp_list.currentRow()
        if row >= 0:
            config = config_manager.get_config()
            del config.mcp_servers[row]
            self.mcp_list.takeItem(row)

    def refresh_memories(self) -> None:
        if self.memory_loader and self.memory_loader.isRunning():
            return
        self.refresh_mem_btn.setEnabled(False)
        self.memory_loader = MemoryLoadWorker(self.memory_manager)
        self.memory_loader.loaded.connect(self.on_memories_loaded)
        self.memory_loader.start()

    def on_memories_loaded(self, entries: list, error: str) -> None:
        self.refresh_mem_btn.setEnabled(True)
        if error:
            QMessageBox.warning(self, "错误", f"记忆加载失败: {error}")
            return
        self.mem_table.setRowCount(0)
        for entry in entries:
            row = self.mem_table.rowCount()
            self.mem_table.insertRow(row)
            self.mem_table.setItem(row, 0, QTableWidgetItem(str(entry.get("id", ""))))
            self.mem_table.setItem(row, 1, QTableWidgetItem(str(entry.get("type", ""))))
            self.mem_table.setItem(row, 2, QTableWidgetItem(str(entry.get("content", ""))))

    def delete_selected_memory(self) -> None:
        row = self.mem_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "提示", "请选择要删除的记忆")
            return
        mem_id_item = self.mem_table.item(row, 0)
        if mem_id_item is None:
            QMessageBox.warning(self, "错误", "未找到记忆 ID")
            return
        mem_id = mem_id_item.text().strip()
        if not mem_id:
            QMessageBox.warning(self, "错误", "未找到记忆 ID")
            return
        if self.memory_deleter and self.memory_deleter.isRunning():
            return
        self.del_mem_btn.setEnabled(False)
        self.memory_deleter = MemoryDeleteWorker(self.memory_manager, mem_id)
        self.memory_deleter.deleted.connect(self.on_memory_deleted)
        self.memory_deleter.start()

    def on_memory_deleted(self, mem_id: str, error: str) -> None:
        self.del_mem_btn.setEnabled(True)
        if error:
            QMessageBox.warning(self, "错误", f"删除失败: {error}")
            return
        self.refresh_memories()
