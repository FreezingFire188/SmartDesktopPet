import os
import json
import asyncio
import threading
import queue
import pygame
import edge_tts
import pyaudio
import vosk
from PyQt5.QtCore import QObject, pyqtSignal

class TTSEngine(QObject):
    """
    Handles Text-to-Speech using edge-tts.
    """
    playback_finished = pyqtSignal()

    def __init__(self, voice="zh-CN-XiaoxiaoNeural", rate="+0%", volume="+0%"):
        super().__init__()
        self.voice = voice
        self.rate = rate
        self.volume = volume
        self.temp_file = "temp_tts.mp3"
        self._init_pygame()
        self.queue = []
        self.is_playing = False
        self.stop_flag = False

    def _init_pygame(self):
        try:
            pygame.mixer.init()
        except Exception as e:
            print(f"Error initializing pygame mixer: {e}")

    def speak(self, text):
        """
        Add text to the speech queue.
        """
        if not text.strip():
            return
        
        threading.Thread(target=self._run_tts, args=(text,)).start()

    def stop(self):
        self.stop_flag = True
        try:
            pygame.mixer.music.stop()
        except:
            pass
        self.queue = []

    def _run_tts(self, text):
        asyncio.run(self._generate_and_play(text))

    async def _generate_and_play(self, text):
        if self.stop_flag:
            self.stop_flag = False
            return

        try:
            communicate = edge_tts.Communicate(text, self.voice, rate=self.rate, volume=self.volume)
            await communicate.save(self.temp_file)
            
            if self.stop_flag:
                return

            self._play_audio(self.temp_file)
        except Exception as e:
            print(f"TTS Error: {e}")

    def _play_audio(self, file_path):
        try:
            pygame.mixer.music.load(file_path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                if self.stop_flag:
                    pygame.mixer.music.stop()
                    break
                pygame.time.Clock().tick(10)
            
            # Clean up
            pygame.mixer.music.unload()
            self.playback_finished.emit()
            
        except Exception as e:
            print(f"Audio Playback Error: {e}")

class ASREngine(QObject):
    """
    Handles Automatic Speech Recognition and Wake Word Detection using Vosk (Offline).
    """
    wake_word_detected = pyqtSignal()
    listening_started = pyqtSignal()
    listening_stopped = pyqtSignal()
    text_recognized = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, wake_words=["hey taibai", "太白", "小白"]):
        super().__init__()
        self.wake_words = [w.lower() for w in wake_words]
        self.running = False
        self.is_listening = False
        self.audio_thread = None
        
        # Initialize Vosk
        self.model_path = self._find_model()
        self.model = None
        self.recognizer = None
        
        if self.model_path:
            try:
                vosk.SetLogLevel(-1) # Silence Vosk logs
                self.model = vosk.Model(self.model_path)
                self.recognizer = vosk.KaldiRecognizer(self.model, 16000)
            except Exception as e:
                print(f"Failed to load Vosk model: {e}")
        else:
            print("Vosk model not found. ASR disabled.")

    def _find_model(self):
        # Look for model in assets/models
        # 尝试使用相对路径以避免中文路径编码问题
        try:
            cwd = os.getcwd()
            base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            
            # 如果当前工作目录是项目根目录，尝试使用相对路径
            if base_path.lower() == cwd.lower():
                rel_base = "."
            else:
                # Fallback to absolute path if not running from root
                rel_base = base_path
        except:
             rel_base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

        models_dir = os.path.join(rel_base, "assets", "models")
        
        # Priority 1: Large Model (High Accuracy)
        large_model = os.path.join(models_dir, "vosk-model-cn-0.22")
        if os.path.exists(large_model):
            print(f"[Voice] Loaded Large Model: {large_model}")
            return large_model

        # Priority 2: Small Model (Lightweight)
        small_model = os.path.join(models_dir, "vosk-model-small-cn-0.22")
        if os.path.exists(small_model):
            print(f"[Voice] Loaded Small Model: {small_model}")
            return small_model
            
        # Priority 3: Any other model
        if os.path.exists(models_dir):
            for item in os.listdir(models_dir):
                full_path = os.path.join(models_dir, item)
                if os.path.isdir(full_path) and "vosk-model" in item:
                    return full_path
        
        return None

    def is_available(self):
        return self.model is not None

    def start_wake_word_detection(self):
        if not self.model:
            self.error_occurred.emit("ASR模型未加载")
            return

        if self.running:
            return

        self.running = True
        self.audio_thread = threading.Thread(target=self._audio_loop)
        self.audio_thread.daemon = True
        self.audio_thread.start()

    def stop_wake_word_detection(self):
        self.running = False
        if self.audio_thread:
            self.audio_thread.join(timeout=1.0)
            self.audio_thread = None

    def listen_once(self):
        """
        Switch to active listening mode. 
        In this simplified implementation, we just set a flag that we are 'expecting' a command.
        The actual loop is always running.
        """
        self.is_listening = True
        self.listening_started.emit()

    def cancel_listening(self):
        """
        Cancel active listening mode (revert to wake word detection only).
        """
        self.is_listening = False
        self.listening_stopped.emit()

    def _audio_loop(self):
        p = pyaudio.PyAudio()
        try:
            stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=8000)
        except Exception as e:
            self.error_occurred.emit(f"无法打开麦克风: {e}")
            return

        print("[ASR] Listening...")
        
        while self.running:
            try:
                data = stream.read(4000, exception_on_overflow=False)
                
                if self.recognizer.AcceptWaveform(data):
                    # Full result
                    result = json.loads(self.recognizer.Result())
                    text = result.get('text', '').replace(' ', '')
                    
                    if text:
                        print(f"[ASR] Final: {text}")
                        if self.is_listening:
                            self.text_recognized.emit(text)
                            self.is_listening = False # Reset after one command
                            self.listening_stopped.emit()
                        else:
                            # Check wake word in final result too
                            # If wake word is found in final result, treat it as command
                            if self._check_wake_word(text):
                                # It contains wake word, so we treat the whole sentence as input
                                # This handles "WakeWord Command" spoken together
                                self.text_recognized.emit(text)
                                self.is_listening = False
                                self.listening_stopped.emit()

                else:
                    # Partial result (fast)
                    partial = json.loads(self.recognizer.PartialResult())
                    partial_text = partial.get('partial', '').replace(' ', '')
                    
                    if partial_text and not self.is_listening:
                        # Check wake word in partial result for fast response
                        if self._check_wake_word(partial_text):
                            # Don't reset! Let it flow to final result
                            # Just switch state so we capture the full sentence
                            self.is_listening = True
            
            except Exception as e:
                print(f"[ASR] Error: {e}")
                break

        stream.stop_stream()
        stream.close()
        p.terminate()

    def _check_wake_word(self, text):
        for word in self.wake_words:
            if word in text:
                print(f"[ASR] Wake word detected: {word}")
                self.wake_word_detected.emit()
                return True
        return False
