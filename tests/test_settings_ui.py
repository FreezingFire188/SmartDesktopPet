import sys
from PyQt5.QtWidgets import QApplication
from src.gui.settings_window import SettingsWindow

def main():
    app = QApplication(sys.argv)
    window = SettingsWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
