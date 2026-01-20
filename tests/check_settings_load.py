import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt5.QtWidgets import QApplication
from src.gui.settings_window import SettingsWindow

def test_startup():
    app = QApplication(sys.argv)
    try:
        window = SettingsWindow()
        # Verify signal existence
        assert hasattr(window, 'closed'), "SettingsWindow missing 'closed' signal"
        print("SettingsWindow instantiated successfully and has 'closed' signal.")
    except Exception as e:
        print(f"Failed to instantiate SettingsWindow: {e}")
        sys.exit(1)
    sys.exit(0)

if __name__ == "__main__":
    test_startup()
