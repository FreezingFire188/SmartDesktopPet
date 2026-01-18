from PyQt5.QtCore import QThread, pyqtSignal
from src.core.state import PetState
from src.utils.text_filter import EmotionFilter

class ChatWorker(QThread):
    """
    Worker thread for handling LLM chat asynchronously.
    """
    new_message = pyqtSignal(str) # Emits chunks or full tokens
    state_changed = pyqtSignal(str) # Emits state/motion changes
    finished = pyqtSignal()

    def __init__(self, agent, user_input):
        super().__init__()
        self.agent = agent
        self.user_input = user_input

    def run(self):
        try:
            # Start thinking
            self.state_changed.emit(PetState.THINKING.value)
            
            emotion_filter = EmotionFilter()
            first_chunk = True
            
            # We assume agent.chat yields chunks or status updates
            full_raw_response = ""
            for chunk in self.agent.chat(self.user_input):
                full_raw_response += chunk
                if first_chunk:
                    # Switch to Speaking when first content arrives
                    self.state_changed.emit(PetState.SPEAKING.value)
                    first_chunk = False
                
                # Process emotions
                text_chunk = emotion_filter.process(chunk)
                
                # Emit any found emotions as state changes
                for emotion in emotion_filter.get_emotions():
                    # Check if emotion is a standard state or pass as is
                    self.state_changed.emit(emotion)
                
                if text_chunk:
                    self.new_message.emit(text_chunk)
            
            # Flush any remaining text
            remaining = emotion_filter.flush()
            if remaining:
                self.new_message.emit(remaining)
            
            print(f"\n[LLM Raw Output]: {full_raw_response}")
                
        except Exception as e:
            self.new_message.emit(f"Error: {str(e)}")
        
        # Return to Idle
        self.state_changed.emit(PetState.IDLE.value)
        self.finished.emit()
