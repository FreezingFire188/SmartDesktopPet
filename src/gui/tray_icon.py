
from PyQt5.QtWidgets import QSystemTrayIcon, QMenu, QAction, QApplication
from PyQt5.QtGui import QIcon
from PyQt5.QtCore import QObject, pyqtSignal

class SystemTray(QSystemTrayIcon):
    """
    系统托盘图标，用于在窗口隐藏或穿透模式下控制程序
    """
    restore_signal = pyqtSignal()
    lock_signal = pyqtSignal(bool) # True: Locked (Click-through), False: Unlocked
    quit_signal = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()
        
    def init_ui(self):
        # TODO: 使用自定义图标，暂时使用系统默认或占位符
        self.setIcon(QIcon("assets/icon.png")) 
        self.setToolTip("智能桌宠")
        
        # 菜单
        self.menu = QMenu()
        
        # 显示/隐藏
        self.restore_action = QAction("显示/隐藏", self)
        self.restore_action.triggered.connect(self.restore_signal.emit)
        
        # 锁定模式 (鼠标穿透)
        self.lock_action = QAction("锁定鼠标穿透", self)
        self.lock_action.setCheckable(True)
        self.lock_action.setChecked(False)
        self.lock_action.triggered.connect(self.on_lock_toggled)
        
        # 退出
        self.quit_action = QAction("退出", self)
        self.quit_action.triggered.connect(self.quit_signal.emit)
        
        self.menu.addAction(self.restore_action)
        self.menu.addAction(self.lock_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)
        
        self.setContextMenu(self.menu)
        self.show()

    def on_lock_toggled(self, checked):
        if checked:
            self.lock_action.setText("解锁鼠标穿透")
        else:
            self.lock_action.setText("锁定鼠标穿透")
        self.lock_signal.emit(checked)
