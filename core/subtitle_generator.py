# core/subtitle_generator.py
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Callable, List, Dict, Any
import re
import os

# Try to import speech recognition
try:
    import speech_recognition as sr
    SR_AVAILABLE = True
    print("✅ SpeechRecognition loaded")
except ImportError:
    SR_AVAILABLE = False
    print("⚠️ SpeechRecognition not installed. Installing...")
    subprocess.run([ "pip", "install", "SpeechRecognition", "-q" ])
    import speech_recognition as sr
    SR_AVAILABLE = True

from core.translator import KhmerTranslator

class SubtitleGenerator:
    def __init__(self):
        self.translator = KhmerTranslator()
        self.recognizer = sr.Recognizer() if SR_AVAILABLE else None
        
    def extract_audio_from_video(self, video_path: str, callback=None) -> Optional[str]:
        """Extract audio from video with better quality"""
        try:
            audio_path = Path("outputs/temp/audio_for_transcribe.wav")
            audio_path.parent.mkdir(parents=True, exist_ok=True)
            
            if callback:
                callback(10, "🎤 Extracting audio from video...")
            
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-vn",
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                "-af", "volume=2.0",
                str(audio_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0 and audio_path.exists() and audio_path.stat().st_size > 1000:
                size_kb = audio_path.stat().st_size // 1024
                if callback:
                    callback(20, f"✅ Audio extracted ({size_kb} KB)")
                return str(audio_path)
            else:
                if callback:
                    callback(0, "❌ Failed to extract audio")
                return None
                
        except Exception as e:
            if callback:
                callback(0, f"Error: {e}")
            return None
    
    def get_audio_duration(self, audio_path: str) -> float:
        """Get audio duration in seconds"""
        try:
            cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", 
                   "-of", "default=noprint_wrappers=1:nokey=1", audio_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0 and result.stdout.strip():
                return float(result.stdout.strip())
        except:
            pass
        return 0
    
    def get_speech_segments(self, audio_path: str, callback=None) -> List[tuple]:
        """Get speech segments using energy detection"""
        try:
            if callback:
                callback(25, "🔍 Analyzing audio for speech...")
            
            # Use ffmpeg to detect speech regions
            cmd = [
                "ffmpeg", "-i", audio_path,
                "-af", "silencedetect=noise=-30dB:d=0.5",
                "-f", "null", "-"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            silence_starts = []
            silence_ends = []
            
            for line in result.stderr.split('\n'):
                if 'silence_start:' in line:
                    parts = line.split('silence_start:')
                    if len(parts) > 1:
                        try:
                            start = float(parts[1].split()[0])
                            silence_starts.append(start)
                        except:
                            pass
                elif 'silence_end:' in line:
                    parts = line.split('silence_end:')
                    if len(parts) > 1:
                        try:
                            end = float(parts[1].split()[0])
                            silence_ends.append(end)
                        except:
                            pass
            
            duration = self.get_audio_duration(audio_path)
            segments = []
            
            if silence_starts and silence_ends:
                prev_end = 0
                for i in range(min(len(silence_starts), len(silence_ends))):
                    if silence_starts[i] > prev_end + 0.3:
                        start = prev_end
                        end = silence_starts[i]
                        if end - start >= 1.0:
                            segments.append((start, end))
                    prev_end = silence_ends[i]
                
                if prev_end < duration and duration - prev_end >= 1.0:
                    segments.append((prev_end, duration))
            else:
                # If no silence detected, use fixed segments
                segment_duration = 5.0
                for start in range(0, int(duration), int(segment_duration)):
                    end = min(start + segment_duration, duration)
                    if end - start >= 1.0:
                        segments.append((start, end))
            
            if callback:
                callback(30, f"✅ Found {len(segments)} speech segments")
            
            return segments
            
        except Exception as e:
            if callback:
                callback(30, f"⚠️ Using simple segmentation: {e}")
            # Simple fallback
            duration = self.get_audio_duration(audio_path)
            segments = []
            segment_duration = 5.0
            for start in range(0, int(duration), int(segment_duration)):
                end = min(start + segment_duration, duration)
                if end - start >= 1.0:
                    segments.append((start, end))
            return segments
    
    def transcribe_segment(self, audio_path: str, start: float, end: float, callback=None) -> str:
        """Transcribe a single audio segment using Google Speech Recognition"""
        if not self.recognizer:
            return ""
        
        temp_audio = None
        try:
            # Create temp file for segment
            temp_audio = Path("outputs/temp/segment_temp.wav")
            temp_audio.parent.mkdir(parents=True, exist_ok=True)
            
            # Extract segment
            cmd = [
                "ffmpeg", "-y",
                "-i", audio_path,
                "-ss", str(start),
                "-to", str(end),
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                str(temp_audio)
            ]
            subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if not temp_audio.exists() or temp_audio.stat().st_size < 1000:
                return ""
            
            # Recognize speech
            with sr.AudioFile(str(temp_audio)) as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.3)
                audio_data = self.recognizer.record(source)
            
            # Try Google recognition
            text = self.recognizer.recognize_google(audio_data, language="en-US")
            return text.strip()
            
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as e:
            print(f"   ⚠️ Google API error: {e}")
            return ""
        except Exception as e:
            print(f"   ⚠️ Error: {e}")
            return ""
        finally:
            # Cleanup temp file
            if temp_audio and temp_audio.exists():
                try:
                    temp_audio.unlink()
                except:
                    pass
    
    def generate_from_video(self, video_path: str, source_lang: str = "en",
                           callback=None) -> List[Dict]:
        """Main function: Generate subtitles from video automatically"""
        
        if callback:
            callback(5, "🎬 Starting automatic speech detection...")
        
        # Step 1: Extract audio
        audio_path = self.extract_audio_from_video(video_path, callback)
        if not audio_path:
            return []
        
        # Step 2: Get speech segments
        segments_time = self.get_speech_segments(audio_path, callback)
        
        if not segments_time:
            if callback:
                callback(0, "❌ No speech segments detected")
            return []
        
        # Step 3: Transcribe each segment
        if callback:
            callback(35, "🎤 Transcribing speech segments...")
        
        segments = []
        total = len(segments_time)
        
        for idx, (start, end) in enumerate(segments_time):
            progress = 35 + int((idx + 1) / total * 40)
            if callback:
                callback(progress, f"Transcribing {idx+1}/{total} ({start:.1f}-{end:.1f}s)")
            
            text = self.transcribe_segment(audio_path, start, end, callback)
            
            if text and len(text) > 3:
                # Translate to Khmer
                khmer_text = self.translator.translate(text, source_lang)
                
                segments.append({
                    "start": round(start, 2),
                    "end": round(end, 2),
                    "text": text,
                    "khmer_text": khmer_text or text
                })
                if callback:
                    callback(progress, f"   ✅ Got: {text[:50]}...")
            else:
                if callback:
                    callback(progress, f"   ⚠️ No speech detected in this segment")
        
        # Step 4: Cleanup
        try:
            Path(audio_path).unlink()
        except:
            pass
        
        if callback:
            if segments:
                callback(100, f"✅ Generated {len(segments)} subtitle segments")
            else:
                callback(0, "❌ No speech detected. Make sure video has clear English audio.")
        
        return segments
    
    def save_segments(self, segments: List[Dict], output_path: Path) -> None:
        """Save segments to JSON file"""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(segments, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        print(f"✅ Saved {len(segments)} segments to {output_path}")
        
    def load_segments(self, file_path: Path) -> List[Dict]:
        """Load segments from JSON file"""
        if not file_path.exists():
            return []
        return json.loads(file_path.read_text(encoding="utf-8"))
