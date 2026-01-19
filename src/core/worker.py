from PyQt5.QtCore import QThread, pyqtSignal
from src.core.state import PetState
from src.utils.text_filter import EmotionFilter, remove_think_tag

class ChatWorker(QThread):
    """
    Worker thread for handling LLM chat asynchronously.
    """
    new_message = pyqtSignal(str) # Emits chunks or full tokens
    state_changed = pyqtSignal(str) # Emits state/motion changes
    speech_ready = pyqtSignal(str) # Emits full clean text for TTS
    finished = pyqtSignal()

    def __init__(self, agent, user_input):
        super().__init__()
        self.agent = agent
        self.user_input = user_input

    def run(self):
        try:
            print(f"[Worker] Calling LLM with input: {self.user_input}")
            # Start thinking
            self.state_changed.emit(PetState.THINKING.value)
            
            emotion_filter = EmotionFilter()
            first_chunk = True
            full_clean_text = ""
            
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
                    full_clean_text += text_chunk
            
            # Flush any remaining text
            remaining = emotion_filter.flush()
            if remaining:
                self.new_message.emit(remaining)
                full_clean_text += remaining
            
            print(f"\n[LLM Raw Output]: {full_raw_response}")

            # Emit speech ready
            if full_clean_text.strip():
                # Clean think tags for TTS
                tts_text = remove_think_tag(full_clean_text)
                if tts_text.strip():
                    self.speech_ready.emit(tts_text)
                
        except Exception as e:
            self.new_message.emit(f"Error: {str(e)}")
        
        # Return to Idle
        self.state_changed.emit(PetState.IDLE.value)
        self.finished.emit()
