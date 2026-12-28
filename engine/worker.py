# engine/worker.py
from PySide6.QtCore import QThread, Signal
from core.video_dubber import VideoDubber

class DubWorker(QThread):
    log_signal = Signal(str)
    progress_signal = Signal(int)
    done_signal = Signal(str)
    
    def __init__(self, video_path: str, options: dict):
        super().__init__()
        self.video_path = video_path
        self.options = options
        self.dubber = VideoDubber()
        
    def run(self):
        try:
            def callback(progress, message):
                self.progress_signal.emit(progress)
                self.log_signal.emit(message)
                
            result = self.dubber.dub_video(
                self.video_path,
                self.options,
                callback
            )
            
            if result:
                self.done_signal.emit(result)
            else:
                self.done_signal.emit("")
                
        except Exception as e:
            self.log_signal.emit(f"Error: {e}")
            self.done_signal.emit("")
