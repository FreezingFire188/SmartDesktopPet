import sys
import unittest
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QObject
from unittest.mock import MagicMock

# Ensure we can import src
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.gui.chat_window import ChatWindow
from src.gui.pet_window import PetWindow

class TestChatWindowSignal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Create QApplication if it doesn't exist
        if not QApplication.instance():
            cls.app = QApplication([])
        else:
            cls.app = QApplication.instance()

    def test_closed_signal(self):
        """Test that ChatWindow emits closed signal when closeEvent is triggered"""
        agent_mock = MagicMock()
        chat = ChatWindow(agent_mock)
        
        # Mock slot
        slot_mock = MagicMock()
        chat.closed.connect(slot_mock)
        
        # Trigger closeEvent
        chat.close()
        
        # Verify signal emitted
        slot_mock.assert_called_once()
        
        chat.deleteLater()

if __name__ == '__main__':
    unittest.main()
