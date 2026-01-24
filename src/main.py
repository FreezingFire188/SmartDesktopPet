import sys
import os

# Suppress Qt warning about missing MIME database
os.environ["QT_LOGGING_RULES"] = "*.debug=false;qt.qpa.fonts.warning=false;qt.core.qmetaobject.warning=false"

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtWidgets import QApplication
from src.gui.pet_window import PetWindow
from src.gui.settings_window import SettingsWindow
from src.gui.chat_window import ChatWindow
from src.core.agent import Agent

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False) # Prevent app from exiting when closing auxiliary windows
    
    # Initialize Core
    # We initialize agent lazily or in a background thread if it takes too long, 
    # but for now synchronous is fine as we expect local connections.
    agent = Agent()
    
    # Create Windows
    pet = PetWindow(agent)
    settings = SettingsWindow()
    chat = ChatWindow(agent)
    
    # Connect signals
    pet.open_settings_signal.connect(settings.show)
    pet.open_chat_signal.connect(chat.show)
    chat.state_changed.connect(pet.change_state)
    
    # Reload when settings are saved
    settings.settings_saved.connect(agent.reload)
    settings.settings_saved.connect(pet.reload_config)
    
    # Reset transparency state when settings window is closed
    settings.closed.connect(pet.reset_transparency_state)
    chat.closed.connect(pet.reset_transparency_state)
    
    pet.show()
    
    # Cleanup on exit
    def cleanup():
        print("Starting application cleanup...")
        if agent:
            try:
                # 尝试自动整理
                # agent.consolidate_memories() 内部会自动判断是否达到整理阈值
                print("[Cleanup] Checking for memory consolidation...")
                result = agent.consolidate_memories()
                print(f"[Cleanup] Consolidation result: {result}")
                
                # 再次保存 Session (consolidate_memories 内部其实已经调了，但双重保险无害)
                agent.save_session()
            except Exception as e:
                print(f"[Cleanup] Error saving memories: {e}")

        for client in agent.mcp_clients:
            client.close()
            
    app.aboutToQuit.connect(cleanup)
    
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
