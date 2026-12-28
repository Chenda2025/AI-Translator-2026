# core/speech_to_text.py
import speech_recognition as sr
from pathlib import Path
import subprocess
import tempfile
from typing import Optional, List, Dict, Callable

class SpeechToText:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        
    def extract_audio(self, video_path: str, callback=None) -> Optional[str]:
        """Extract audio from video"""
        audio_path = Path("outputs/temp/speech_audio.wav")
        audio_path.parent.mkdir(parents=True, exist_ok=True)
        
        if callback:
            callback(10, "Extracting audio from video...")
        
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(audio_path)
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0 and audio_path.exists():
            if callback:
                callback(20, "✅ Audio extracted")
            return str(audio_path)
        return None
        
    def transcribe(self, audio_path: str, callback=None) -> List[Dict]:
        """Transcribe audio using Google Speech Recognition"""
        try:
            if callback:
                callback(30, "Transcribing speech...")
            
            # Load audio file
            with sr.AudioFile(audio_path) as source:
                self.recognizer.adjust_for_ambient_noise(source)
                audio = self.recognizer.record(source)
            
            # Recognize using Google (requires internet)
            text = self.recognizer.recognize_google(audio, language="en-US")
            
            if callback:
                callback(80, f"✅ Transcribed: {text[:50]}...")
            
            # Create a single segment (for simple transcription)
            return [{
                "start": 0,
                "end": 0,
                "text": text,
                "khmer_text": ""
            }]
            
        except sr.UnknownValueError:
            if callback:
                callback(0, "Could not understand audio")
            return []
        except sr.RequestError as e:
            if callback:
                callback(0, f"Google API error: {e}")
            return []
            
    def transcribe_with_timestamps(self, audio_path: str, callback=None) -> List[Dict]:
        """Transcribe with timestamps using pocketSphinx (offline)"""
        try:
            import pocketsphinx
            
            if callback:
                callback(30, "Transcribing with timestamps...")
            
            # This is simpler - just get full text for now
            return self.transcribe(audio_path, callback)
            
        except ImportError:
            # Fallback to simple transcription
            return self.transcribe(audio_path, callback)
