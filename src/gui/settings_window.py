from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
                             QPushButton, QTabWidget, QFormLayout, QListWidget, 
                             QMessageBox, QCheckBox)
from PyQt5.QtCore import pyqtSignal
from src.config import config_manager, MCPServerConfig

class SettingsWindow(QWidget):
    settings_saved = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("桌宠设置")
        self.resize(500, 400)
        self.initUI()

    def initUI(self):
        layout = QVBoxLayout()
        self.tabs = QTabWidget()
        
        # Initialize Tabs
        self.general_tab = QWidget()
        self.ollama_tab = QWidget()
        self.mcp_tab = QWidget()
        
        self.init_general_tab()
        self.init_ollama_tab()
        self.init_mcp_tab()
        
        self.tabs.addTab(self.general_tab, "通用")
        self.tabs.addTab(self.ollama_tab, "Ollama")
        self.tabs.addTab(self.mcp_tab, "MCP 工具")
        
        layout.addWidget(self.tabs)
        
        # Save Button
        save_btn = QPushButton("保存配置")
        save_btn.clicked.connect(self.save_settings)
        layout.addWidget(save_btn)
        
        self.setLayout(layout)

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def init_general_tab(self):
        layout = QFormLayout()
        self.scale_input = QLineEdit()
        self.opacity_input = QLineEdit()
        self.top_check = QCheckBox("始终置顶")
        
        layout.addRow("缩放比例 (0.5-2.0):", self.scale_input)
        layout.addRow("透明度 (0.1-1.0):", self.opacity_input)
        layout.addRow("", self.top_check)
        
        self.general_tab.setLayout(layout)

    def init_ollama_tab(self):
        layout = QFormLayout()
        self.ollama_url = QLineEdit()
        self.ollama_model = QLineEdit()
        self.system_prompt = QLineEdit()
        
        layout.addRow("API 地址:", self.ollama_url)
        layout.addRow("模型名称:", self.ollama_model)
        layout.addRow("系统提示词:", self.system_prompt)
        
        self.ollama_tab.setLayout(layout)

    def init_mcp_tab(self):
        layout = QVBoxLayout()
        
        self.mcp_list = QListWidget()
        layout.addWidget(QLabel("已配置的 MCP 服务器:"))
        layout.addWidget(self.mcp_list)
        
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("添加")
        del_btn = QPushButton("删除")
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(del_btn)
        
        add_btn.clicked.connect(self.add_mcp_server)
        del_btn.clicked.connect(self.del_mcp_server)
        
        layout.addLayout(btn_layout)
        self.mcp_tab.setLayout(layout)

    def showEvent(self, event):
        # Load config when window is shown
        config = config_manager.get_config()
        
        # General
        self.scale_input.setText(str(config.pet.scale))
        self.opacity_input.setText(str(config.pet.opacity))
        self.top_check.setChecked(config.pet.always_on_top)
        
        # Ollama
        self.ollama_url.setText(config.ollama.base_url)
        self.ollama_model.setText(config.ollama.model)
        self.system_prompt.setText(config.ollama.system_prompt)
        
        # MCP
        self.mcp_list.clear()
        for server in config.mcp_servers:
            self.mcp_list.addItem(f"{server.name} ({server.command})")

    def save_settings(self):
        config = config_manager.get_config()
        
        try:
            # Update Config Object
            config.pet.scale = float(self.scale_input.text())
            config.pet.opacity = float(self.opacity_input.text())
            config.pet.always_on_top = self.top_check.isChecked()
            
            config.ollama.base_url = self.ollama_url.text()
            config.ollama.model = self.ollama_model.text()
            config.ollama.system_prompt = self.system_prompt.text()
            
            # Save to file
            config_manager.save_config()
            self.settings_saved.emit()
            QMessageBox.information(self, "成功", "设置已保存")
            self.hide()
        except ValueError:
            QMessageBox.warning(self, "错误", "请输入有效的数值")

    def add_mcp_server(self):
        # TODO: Implement a dialog to add MCP server details
        QMessageBox.information(self, "提示", "请在配置文件中手动添加 MCP 服务器 (暂未实现GUI添加)")

    def del_mcp_server(self):
        row = self.mcp_list.currentRow()
        if row >= 0:
            config = config_manager.get_config()
            del config.mcp_servers[row]
            self.mcp_list.takeItem(row)
