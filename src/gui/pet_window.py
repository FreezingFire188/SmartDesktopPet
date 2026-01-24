import sys
import os
import time
import random
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QMenu, QAction, QApplication
from PyQt5.QtCore import Qt, QPoint, pyqtSignal, QUrl, QTimer, QObject, pyqtSlot, QEvent, QRect, QThread
from PyQt5.QtGui import QCursor, QMouseEvent, QPainterPath, QRegion, QBitmap, QPainter
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEnginePage, QWebEngineSettings
from PyQt5.QtWebChannel import QWebChannel

from src.config import config_manager
from src.gui.overlay_widgets import ChatBubble, InputBar
from src.gui.tray_icon import SystemTray
from src.core.worker import ChatWorker
from src.core.voice import TTSEngine, ASREngine

import win32gui
import win32con

class WebBridge(QObject):
    """Bridge for JavaScript to Python communication"""
    web_ready = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

    @pyqtSlot(str)
    def log(self, message):
        print(f"[JS Log]: {message}")
    
    @pyqtSlot(str)
    def clicked(self, area):
        print(f"[JS Click]: {area}")
        # Here we could trigger specific logic in python if needed
        # e.g. self.parent().handle_click(area)

    @pyqtSlot(bool)
    def updateHitState(self, is_hit):
        if self.parent():
            self.parent().handle_hit_state(is_hit)

    @pyqtSlot()
    def on_web_ready(self):
        print("[Bridge] Web content ready")
        self.web_ready.emit()

class ASRCorrectionWorker(QThread):
    finished = pyqtSignal(str)

    def __init__(self, agent, text):
        super().__init__()
        self.agent = agent
        self.text = text

    def run(self):
        try:
            if self.agent:
                corrected = self.agent.correct_asr(self.text)
                self.finished.emit(corrected)
            else:
                self.finished.emit(self.text)
        except Exception as e:
            print(f"[ASRWorker] Error: {e}")
            self.finished.emit(self.text)

class PetWindow(QWidget):
    open_settings_signal = pyqtSignal()
    open_chat_signal = pyqtSignal()
    consolidation_finished_signal = pyqtSignal(str) # 新增信号

    def __init__(self, agent=None):
        super().__init__()
        self.config = config_manager.get_config()
        self.agent = agent
        
        # Connect consolidation signal
        self.consolidation_finished_signal.connect(self.on_consolidation_finished)
        
        # 初始化语音引擎
        self.tts_engine = TTSEngine()
        self.tts_engine.playback_finished.connect(self.resume_listening)
        
        self.asr_engine = ASREngine()
        self.asr_engine.wake_word_detected.connect(self.on_wake_word)
        self.asr_engine.listening_started.connect(lambda: self.change_state("Listening"))
        self.asr_engine.listening_stopped.connect(lambda: self.change_state("Idle"))
        self.asr_engine.text_recognized.connect(self.handle_voice_input)
        self.asr_engine.error_occurred.connect(self.on_asr_error)
        
        self.has_speech = False
        self.asr_buffer = []
        self.asr_buffer_timer = QTimer(self)
        self.asr_buffer_timer.setSingleShot(True)
        self.asr_buffer_timer.timeout.connect(self.process_buffered_asr)
        
        # 启动唤醒词检测
        if self.asr_engine.is_available():
            self.asr_engine.start_wake_word_detection()
        else:
            print("[Voice] ASR Model missing")
            # 延时提示，确保UI已加载
            QTimer.singleShot(2000, lambda: self.chat_bubble.set_text("语音功能受限：\n请运行 scripts/download_model.py\n下载 Vosk 中文模型", animate=True))
        
        self.drag_position = QPoint()
        self.drag_start_pos = QPoint()
        self.is_dragging = False
        self.is_web_ready = False
        self.bridge = WebBridge(self) # Pass self as parent
        self.bridge.web_ready.connect(self.set_web_ready)
        
        self.initUI()
        
        # Initialize Overlays
        self.chat_bubble = ChatBubble()
        self.chat_bubble.closed.connect(self.stop_chat)
        self.input_bar = InputBar()
        self.input_bar.send_signal.connect(self.handle_user_input)
        
        # Mouse tracking timer
        # Ref: UI Doc 4.1 Main View - Visual Tracking
        self.track_timer = QTimer(self)
        self.track_timer.timeout.connect(self.track_mouse)
        self.track_timer.start(50) # 20 FPS

        # 记录当前是否穿透，避免重复设置
        self.is_transparent_input = False
        self.is_locked_mode = False

        # Initialize System Tray
        self.tray = SystemTray(self)
        self.tray.restore_signal.connect(self.toggle_visibility)
        self.tray.lock_signal.connect(self.set_lock_mode)
        self.tray.quit_signal.connect(self.cleanup_and_exit)

        # Conversation State Management
        self.is_in_conversation_mode = False
        self.conversation_timer = QTimer(self)
        self.conversation_timer.setSingleShot(True)
        self.conversation_timer.timeout.connect(self.end_conversation_mode)

        # Autonomous Behavior
        self.last_interaction_time = time.time()
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self.on_idle_timeout)
        self.idle_timer.start(10000) # Check every 10s

    def initUI(self):
        # Window Flags
        # Ref: UI Doc 4.1 Main View - Frameless & Transparent
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        # Layout
        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(self.layout)

        # WebEngine
        self.webview = QWebEngineView()
        self.webview.page().setBackgroundColor(Qt.transparent)
        # 必须设置此属性以确保 WebEngine 的透明背景能正确透出
        self.webview.setAttribute(Qt.WA_TranslucentBackground) 
        
        # Enable local file access for Live2D resources
        settings = self.webview.settings()
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        
        # Setup WebChannel
        self.channel = QWebChannel()
        self.channel.registerObject("backend", self.bridge)
        self.webview.page().setWebChannel(self.channel)

        # Load Content
        project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        html_path = os.path.join(project_root, "assets", "web", "index.html")
        self.webview.setUrl(QUrl.fromLocalFile(html_path))
        
        # Install event filter to capture mouse events for dragging
        # FocusProxy is the actual widget handling input in WebEngine
        if self.webview.focusProxy():
            self.webview.focusProxy().installEventFilter(self)
        else:
            self.webview.installEventFilter(self)

        self.layout.addWidget(self.webview)

        # Position & Size
        self.move(self.config.pet.x, self.config.pet.y)
        # Ref: Optimize size ratio to reduce transparency gap
        # Changed from 500x500 to 350x550 to better fit vertical Live2D characters
        self.resize(550, 550)
        
        # Apply initial mask
        self.update_mask()
        
        # Save default flags for restoring from lock mode
        self.default_flags = self.windowFlags()

    def moveEvent(self, event):
        super().moveEvent(event)
        self.update_overlay_positions()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_mask()
        self.update_overlay_positions()

    def update_mask(self):
        # Create a rounded rectangle mask to cut off transparent corners
        # This allows clicking through the empty corners
        path = QPainterPath()
        # Radius = 50px for smooth corners
        path.addRoundedRect(0, 0, self.width(), self.height(), 50, 50)
        
        region = QRegion(path.toFillPolygon().toPolygon())
        self.setMask(region)

    def on_idle_timeout(self):
        """Check if we should trigger autonomous behavior"""
        # If in conversation or chatting, do not interrupt
        if self.is_in_conversation_mode or (hasattr(self, 'worker') and self.worker and self.worker.isRunning()):
            return
            
        idle_duration = time.time() - self.last_interaction_time
        
        # 5 minutes (300s) threshold
        if idle_duration > 300:
            if random.random() < 0.3: # 30% chance to do a random motion
                self.trigger_random_action()
            elif random.random() < 0.05: # 5% chance to say something
                self.trigger_autonomous_chat()

    def trigger_random_action(self):
        """Play a random idle motion"""
        if self.webview.page():
            print("[Idle] Triggering random motion")
            # Calling setState('Idle') in JS which picks a random motion with Idle tag
            self.webview.page().runJavaScript("setState('Idle');")
            # Update time to avoid spamming
            self.last_interaction_time = time.time() - 200 # Reset to 200s so we can trigger again sooner than 300s

    def trigger_autonomous_chat(self):
        """Proactively say something"""
        print("[Idle] Triggering autonomous chat")
        
        # Simple predefined list for now, to be safe
        greetings = [
            "有点无聊了呢...",
            "你在忙什么呀？",
            "要注意休息哦！",
            "哼，都不理我...",
            "发呆中..."
        ]
        text = random.choice(greetings)
        
        # Display and speak
        self.chat_bubble.set_text(text, animate=True)
        if hasattr(self, 'tts_engine'):
             self.tts_engine.speak(text)
             
        # Reset full timer
        self.last_interaction_time = time.time()

    def cleanup_and_exit(self):
        """Exit application with cleanup"""
        print("Exiting...")
        self.hide()
        self.chat_bubble.hide()
        self.input_bar.hide()
        
        # Show a tray message
        if self.tray.isVisible():
            self.tray.showMessage("智能桌宠", "正在整理今天的记忆，请稍候...", 1, 3000)
        
        # Process events to ensure UI updates happen
        QApplication.processEvents()
        
        # Cleanup logic is now handled in main.py via aboutToQuit signal
        # to avoid duplication and ensure it runs on any exit path.
        
        QApplication.instance().quit()

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
            self.input_bar.hide()
            self.chat_bubble.hide()
        else:
            self.show()
            self.activateWindow()

    def set_lock_mode(self, locked):
        self.is_locked_mode = locked # 记录锁定状态
        self.hide()
        if locked:
            # Enable click-through
            # Note: Changing flags requires show() to take effect
            self.setWindowFlags(self.default_flags | Qt.WindowTransparentForInput)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self.is_transparent_input = True # Sync state
            self.show()
            self.chat_bubble.set_text("已锁定：鼠标穿透模式开启", animate=True)
            QTimer.singleShot(3000, self.chat_bubble.hide)
        else:
            # Disable click-through
            self.setWindowFlags(self.default_flags)
            self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            self.is_transparent_input = False # Sync state
            self.show()
            self.chat_bubble.set_text("已解锁", animate=True)
            QTimer.singleShot(2000, self.chat_bubble.hide)
        
    def update_overlay_positions(self):
        # UI Doc 4.2 Chat Bubble: Optimized for visual center
        # UI Doc 4.3 Input Bar: Optimized for visual center
        
        # Calculate visual center of the pet (assuming centered in window)
        center_x = self.x() + self.width() // 2
        
        # Chat Bubble Position
        # Place bubble near the head (top center-ish)
        # Existing bubble has arrow on the left bottom (offset 30px)
        # So we align the arrow with the character's head
        if self.chat_bubble.isVisible():
            # Align arrow (at x=30) with center_x
            bubble_x = center_x + 20 
            # Place vertically near the top quarter of the window
            bubble_y = self.y() + 60
            self.chat_bubble.move(bubble_x, bubble_y)
            # Ensure bubble is on top of the pet window
            self.chat_bubble.raise_()
             
        # Input Bar Position
        # Move closer to the model, overlapping the bottom area slightly
        # Instead of being outside the window, float it near the bottom feet area
        if self.input_bar.isVisible():
            input_x = self.x() + (self.width() - self.input_bar.width()) // 2
            # 80px from bottom edge, putting it nicely inside the window area
            input_y = self.y() + self.height() - 80
            self.input_bar.move(input_x, input_y)

    def handle_user_input(self, text):
        print(f"[Main] Processing user input: {text}")
        self.last_interaction_time = time.time()
        if not self.agent:
            self.chat_bubble.set_text("Agent not initialized")
            return
            
        # 停止唤醒检测，避免录入自己的声音
        self.asr_engine.stop_wake_word_detection()
        self.has_speech = False
        
        # Reset conversation timer
        if self.is_in_conversation_mode:
            self.conversation_timer.start(30000) # 30s timeout
            
        # Hide Input Bar (it auto hides, but we can force it or leave it)
        # self.input_bar.hide_animated() 
        
        # Start Worker
        self.worker = ChatWorker(self.agent, text)
        self.worker.new_message.connect(self.on_agent_response)
        self.worker.state_changed.connect(self.change_state)
        self.worker.speech_ready.connect(self.on_speech_ready)
        self.worker.finished.connect(self.on_agent_finished)
        self.worker.start()
        
        # Clear/Prepare Bubble
        self.chat_bubble.set_text("...", animate=True)
        self.update_overlay_positions()

    def on_agent_response(self, chunk):
        # First chunk replaces "..."
        if self.chat_bubble.label.text() == "...":
            self.chat_bubble.set_text(chunk, animate=False)
        else:
            self.chat_bubble.append_text(chunk)
        self.update_overlay_positions()

    def on_speech_ready(self, text):
        self.has_speech = True
        self.tts_engine.speak(text)

    def on_agent_finished(self):
        # State transition is now handled by worker
        if not self.has_speech:
            self.resume_listening()

    def on_wake_word(self):
        print("[Voice] Wake word detected")
        self.chat_bubble.set_text("听着呢...", animate=True)
        
        # Enter conversation mode
        self.is_in_conversation_mode = True
        self.conversation_timer.start(30000) # 30s timeout
        
        # Don't stop detection, just switch mode
        # self.asr_engine.stop_wake_word_detection() 
        self.asr_engine.listen_once()

    def end_conversation_mode(self):
        print("[Voice] Conversation timeout, returning to idle")
        self.is_in_conversation_mode = False
        self.asr_engine.cancel_listening()
        # Optional: visual feedback
        # self.chat_bubble.set_text("...", animate=True)
        # QTimer.singleShot(1000, self.chat_bubble.hide)
        self.change_state("Idle")

    def handle_voice_input(self, text):
        # 停止唤醒检测，避免录入自己的声音
        self.asr_engine.stop_wake_word_detection()
        
        # 缓冲机制：将短时间内连续识别的文本拼接
        self.asr_buffer.append(text)
        current_text = "".join(self.asr_buffer)
        
        # 实时更新气泡，给用户反馈
        self.chat_bubble.set_text(f"你说: {current_text}...", animate=True)
        
        # 重置定时器，等待更多输入或超时处理
        # 800ms 阈值：如果800ms内没有新输入，则认为说话结束
        self.asr_buffer_timer.start(800)

    def process_buffered_asr(self):
        """
        定时器触发：处理缓冲区的语音文本
        1. 拼接文本
        2. 调用 LLM 进行纠错 (ASR Correction)
        """
        if not self.asr_buffer:
            return
            
        full_text = "".join(self.asr_buffer)
        self.asr_buffer = [] # 清空缓冲区
        
        print(f"[Voice] Processing buffered text: {full_text}")
        
        # Check config for ASR correction
        if config_manager.get_config().voice.enable_asr_correction:
            self.chat_bubble.set_text(f"你说: {full_text}\n(正在确认...)", animate=True)
            # 启动后台线程进行纠错，避免卡顿 UI
            self.asr_worker = ASRCorrectionWorker(self.agent, full_text)
            self.asr_worker.finished.connect(self.on_asr_corrected)
            self.asr_worker.start()
        else:
            # Skip correction
            self.on_asr_corrected(full_text)

    def on_asr_corrected(self, text):
        """
        ASR 纠错完成
        """
        print(f"[Voice] Corrected text: {text}")
        
        # 如果纠错前后文本有变化，可以高亮显示（可选）
        self.chat_bubble.set_text(f"你说: {text}", animate=True)
        
        # 延迟一下以便用户看清最终结果，然后交给 Agent 处理
        QTimer.singleShot(600, lambda: self.handle_user_input(text))

    def on_asr_error(self, error):
        self.chat_bubble.set_text(f"听不清: {error}", animate=True)
        self.change_state("Idle")
        QTimer.singleShot(2000, self.resume_listening)

    def resume_listening(self):
        print("[Voice] Resuming wake word detection")
        self.asr_engine.start_wake_word_detection()
        
        # 语音播放完毕，延迟关闭气泡
        # 给用户一点时间看完文字
        if self.chat_bubble.isVisible():
            QTimer.singleShot(3000, self.chat_bubble.hide)

        # If in conversation mode, immediately start listening for command
        if self.is_in_conversation_mode:
            self.asr_engine.listen_once()
            self.conversation_timer.start(30000) # Reset timer on resume
        
    def closeEvent(self, event):
        self.asr_engine.stop_wake_word_detection()
        self.tts_engine.stop()
        super().closeEvent(event)

    def stop_chat(self):
        if hasattr(self, 'worker') and self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()
            self.worker = None
        self.change_state("Idle")

    def eventFilter(self, source, event):
        # Handle dragging manually since WebEngine eats events
        if event.type() in [QEvent.MouseButtonPress, QEvent.MouseButtonDblClick]:
            self.last_interaction_time = time.time()
            
        if event.type() == QEvent.MouseButtonPress:
            if event.button() == Qt.LeftButton:
                self.drag_start_pos = event.globalPos()
                self.drag_position = event.globalPos() - self.frameGeometry().topLeft()
                self.is_dragging = False
                return False 
            elif event.button() == Qt.RightButton:
                self.show_context_menu(event.globalPos())
                return True
        elif event.type() == QEvent.MouseButtonDblClick:
             # UI Doc 4.3 Input Bar Trigger: Double Click
             if event.button() == Qt.LeftButton:
                 self.input_bar.show_animated()
                 self.update_overlay_positions()
                 return True
        elif event.type() == QEvent.MouseMove:
            if event.buttons() == Qt.LeftButton:
                # Add threshold to distinguish click from drag
                if not self.is_dragging:
                    dist = (event.globalPos() - self.drag_start_pos).manhattanLength()
                    if dist > 5:
                        self.is_dragging = True
                
                if self.is_dragging:
                    self.move(event.globalPos() - self.drag_position)
                    return False # Let webview know mouse moved? Or True to consume?
                    # If we consume it, Webview might think mouse stopped.
                    # But if we don't, Webview might handle drag internally.
                    # Usually for window drag, we don't care if webview sees it.
        elif event.type() == QEvent.MouseButtonRelease:
            if event.button() == Qt.LeftButton:
                self.is_dragging = False
                self.config.pet.x = self.x()
                self.config.pet.y = self.y()
                config_manager.save_config()
                return False
                
        return super().eventFilter(source, event)

    def track_mouse(self):
        # REQ-P1-002: Visual Following & Dynamic Passthrough
        if not self.is_web_ready:
            return

        global_pos = QCursor.pos()
        local_pos = self.mapFromGlobal(global_pos)

        # 始终发送坐标给 JS，用于视线追踪和像素检测
        # JS 会回调 handle_hit_state
        # 注意：这里需要考虑 DPI 缩放，QCursor.pos 是物理像素还是逻辑像素？
        # mapFromGlobal 转换后是逻辑像素（在启用了 High DPI Scaling 的情况下）
        # JS 端 window.innerWidth 也是逻辑像素
        # 所以坐标系应该是匹配的
        script = f"setMousePos({local_pos.x()}, {local_pos.y()}); checkPixelAlpha({local_pos.x()}, {local_pos.y()});"
        if self.webview.page():
             self.webview.page().runJavaScript(script)

    def handle_hit_state(self, is_hit):
        # 如果正在拖拽或者鼠标左键被按下，保持当前状态
        
        # 仅在非锁定模式下生效
        if self.is_locked_mode: 
             return

        # 正常情况下，如果正在交互，不改变穿透状态
        # 但如果是强制重置状态 (None)，则忽略交互检查，优先恢复正确的窗口属性
        if self.is_transparent_input is not None:
            if self.is_dragging or (QApplication.mouseButtons() & Qt.LeftButton):
                return

        # 根据 JS 返回的像素命中状态切换穿透属性
        if is_hit:
            # 鼠标在有像素的区域：不穿透，可交互
            if self.is_transparent_input is not False:
                # 清除穿透属性 (Qt 层面)
                self.setAttribute(Qt.WA_TransparentForMouseEvents, False)

                # Windows API 层面清除穿透
                hwnd = self.winId()
                ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
                # 移除 WS_EX_TRANSPARENT
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex_style & ~win32con.WS_EX_TRANSPARENT)
                
                # 强制刷新窗口框架，确保样式立即生效
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED | win32con.SWP_NOACTIVATE)
                
                self.is_transparent_input = False
        else:
            # 鼠标在透明区域：穿透，可点击桌面
            if self.is_transparent_input is not True:
                # 强制应用穿透属性 (Qt 层面)
                self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                
                # Windows API 层面强制穿透 (最可靠)
                hwnd = self.winId()
                ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
                win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex_style | win32con.WS_EX_TRANSPARENT | win32con.WS_EX_LAYERED)
                
                # 强制刷新窗口框架
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED | win32con.SWP_NOACTIVATE)
                
                self.is_transparent_input = True

    def reset_transparency_state(self):
        """强制重置穿透状态，用于从设置页返回等场景"""
        # 延迟一小段时间以等待窗口管理器完成焦点切换
        QTimer.singleShot(100, self._do_reset_transparency)

    def _do_reset_transparency(self):
        # 1. 强制先移除穿透属性，确保一定可交互
        hwnd = self.winId()
        ex_style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if ex_style & win32con.WS_EX_TRANSPARENT:
             win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex_style & ~win32con.WS_EX_TRANSPARENT)
             win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 
                 win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED | win32con.SWP_NOACTIVATE)

        # 2. 设置状态为 False (已交互)，如果后续 JS 检测到透明会再次触发 handle_hit_state 修正
        self.is_transparent_input = False
        self.is_dragging = False
        self.activateWindow()
        
        # 3. 强制更新一次 WebEngine，防止渲染卡死
        if hasattr(self, 'webview'):
            self.webview.update()

    def change_state(self, state):
        # REQ-P1-003: State Driven Animation
        # States: Idle, Listening, Thinking, Speaking
        if not self.is_web_ready:
            return

        script = f"setState('{state}');"
        if self.webview.page():
            self.webview.page().runJavaScript(script)

    def set_web_ready(self):
        self.is_web_ready = True
        
        # Load Live2D Model
        # Calculate relative path from index.html (in assets/web) to model file
        model_path = self.config.pet.model_path
        if model_path.startswith("assets/"):
             # Convert "assets/live2d/..." to "../live2d/..."
             js_model_path = "../" + model_path[7:]
        else:
             # Assume it's an absolute path or relative to something else
             # For now, let's try to handle the common case
             js_model_path = model_path
             
        # Fix Windows backslashes
        js_model_path = js_model_path.replace("\\", "/")
        
        print(f"[Python] Loading model from: {js_model_path}")
        self.webview.page().runJavaScript(f"loadModel('{js_model_path}');")

    def show_context_menu(self, pos):
        # UI Doc 4.4 Context Menu
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: white;
                border: 1px solid #e0e0e0;
                border-radius: 12px;
                padding: 5px;
            }
            QMenu::item {
                background-color: transparent;
                padding: 8px 24px;
                color: #333;
                border-radius: 6px;
                font-family: 'Microsoft YaHei';
                font-size: 13px;
                height: 20px;
            }
            QMenu::item:selected {
                background-color: #F5F5F5;
            }
            QMenu::separator {
                height: 1px;
                background: #f0f0f0;
                margin: 4px 10px;
            }
        """)
        
        # Add shadow to menu
        menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WA_TranslucentBackground)
        
        # Note: Standard QMenu shadow is tricky with rounded corners in QSS.
        # We rely on OS shadow or QGraphicsEffect if needed, but for now simple QSS.
        
        chat_action = QAction("对话", self)
        chat_action.triggered.connect(self.open_chat_signal.emit)
        
        settings_action = QAction("设置", self)
        settings_action.triggered.connect(self.open_settings_signal.emit)
        
        reset_action = QAction("重置位置", self)
        reset_action.triggered.connect(lambda: self.move(100, 100))

        consolidate_action = QAction("整理记忆", self)
        consolidate_action.triggered.connect(self.consolidate_memories)

        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self.cleanup_and_exit)
        
        menu.addAction(chat_action)
        menu.addAction(settings_action)
        menu.addAction(reset_action)
        menu.addAction(consolidate_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        
        menu.exec_(pos)
        
    def consolidate_memories(self):
        if not self.agent:
            return
        self.chat_bubble.set_text("正在整理记忆...", animate=True)
        
        import threading
        def run_consolidation():
            try:
                print("[UI] Starting consolidation thread...")
                result = self.agent.consolidate_memories()
                print(f"[UI] Consolidation done: {result}")
                self.consolidation_finished_signal.emit(result)
            except Exception as e:
                print(f"[UI] Consolidation thread error: {e}")
                import traceback
                traceback.print_exc()
                self.consolidation_finished_signal.emit(f"整理出错: {str(e)}")
            
        t = threading.Thread(target=run_consolidation)
        t.daemon = True # Ensure thread dies if app exits
        t.start()
        
    def on_consolidation_finished(self, result: str):
        self.chat_bubble.set_text(result, animate=True)

    def reload_config(self):
        self.config = config_manager.get_config()
