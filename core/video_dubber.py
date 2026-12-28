# core/video_dubber.py
import json
import subprocess
import shutil
from pathlib import Path
from typing import Optional, Callable, List, Dict, Any

from core.khmer_tts import KhmerTTS
from core.translator import KhmerTranslator

try:
    from faster_whisper import WhisperModel
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    print("⚠️ faster-whisper not installed. Run: pip install faster-whisper")


class VideoDubber:
    def __init__(self):
        self.tts = KhmerTTS()
        self.translator = KhmerTranslator()
        self.whisper_model = None
        
    def load_whisper(self, callback=None):
        if not WHISPER_AVAILABLE:
            return False
        if self.whisper_model is None:
            if callback:
                callback(5, "📥 Loading Whisper model...")
            self.whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
        return True
        
    def dub_video(self, video_path: str, options: Dict[str, Any], 
                  callback: Optional[Callable[[int, str], None]] = None) -> Optional[str]:
        try:
            output_dir = Path(options.get("output_dir", "outputs"))
            output_dir.mkdir(parents=True, exist_ok=True)
            
            segments_file = output_dir / "segments_khmer.json"
            source_lang = options.get("source_lang", "zh")
            
            if not WHISPER_AVAILABLE:
                if callback:
                    callback(0, "❌ faster-whisper not installed")
                return None
            
            if callback:
                callback(5, f"🎤 Auto-detecting {source_lang.upper()} speech...")
            
            if not self.load_whisper(callback):
                return None
            
            # Extract audio
            if callback:
                callback(8, "🎬 Extracting audio...")
                
            audio_file = output_dir / "temp_audio.wav"
            extract_cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-vn",
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                str(audio_file)
            ]
            subprocess.run(extract_cmd, capture_output=True, text=True)
            
            if not audio_file.exists():
                if callback:
                    callback(0, "❌ No audio track")
                return None
            
            # Transcribe
            if callback:
                callback(15, "🎤 Transcribing speech...")
            
            lang_map = {"zh": "zh", "en": "en", "auto": None}
            language = lang_map.get(source_lang, None)
            
            segments_result = []
            segments, info = self.whisper_model.transcribe(str(audio_file), language=language, beam_size=5)
            
            if callback:
                callback(25, f"📝 Detected: {info.language}")
            
            for seg in segments:
                segments_result.append({
                    "start": seg.start,
                    "end": seg.end,
                    "text": seg.text.strip()
                })
            
            if callback:
                callback(30, f"📝 Found {len(segments_result)} segments")
            
            # Translate each segment
            output_segments = []
            total = len(segments_result)
            
            for idx, seg in enumerate(segments_result):
                progress = 30 + int((idx + 1) / total * 40)
                if callback:
                    callback(progress, f"🔄 Translating {idx+1}/{total}")
                
                original_text = seg["text"]
                
                # Format time
                start_time = seg["start"]
                end_time = seg["end"]
                start_str = f"{int(start_time//3600):02d}:{int((start_time%3600)//60):02d}:{int(start_time%60):02d}.{int((start_time%1)*1000):03d}"
                end_str = f"{int(end_time//3600):02d}:{int((end_time%3600)//60):02d}:{int(end_time%60):02d}.{int((end_time%1)*1000):03d}"
                
                # Translate to Khmer
                khmer_text = self.translator.translate(original_text, source_lang)
                
                output_segments.append({
                    "start": start_str,
                    "end": end_str,
                    "text": original_text,
                    "khmer_text": khmer_text or original_text
                })
            
            # Cleanup temp audio
            if audio_file.exists():
                audio_file.unlink()
            
            if not output_segments:
                if callback:
                    callback(0, "❌ No speech detected")
                return None
            
            # Save JSON
            with open(segments_file, 'w', encoding='utf-8') as f:
                json.dump(output_segments, ensure_ascii=False, indent=2, fp=f)
            
            if callback:
                callback(70, f"✅ Generated {len(output_segments)} segments")
                callback(72, "🔊 Generating Khmer TTS...")
            
            # Generate TTS
            tts_dir = output_dir / "tts_segments"
            tts_dir.mkdir(exist_ok=True)
            
            audio_files = []
            for idx, seg in enumerate(output_segments):
                khmer_text = seg.get("khmer_text", "")
                if khmer_text:
                    tts_file = tts_dir / f"seg_{idx:04d}.mp3"
                    self.tts.save_to_file(khmer_text, str(tts_file))
                    audio_files.append(str(tts_file))
                    progress = 72 + int((idx + 1) / len(output_segments) * 10)
                    if callback:
                        callback(progress, f"TTS {idx+1}/{len(output_segments)}")
            
            if not audio_files:
                if callback:
                    callback(0, "❌ No TTS generated")
                return None
            
            # Merge audio
            if callback:
                callback(85, "🎧 Merging audio...")
            
            merged_audio = output_dir / "khmer_voice_full.mp3"
            
            if len(audio_files) == 1:
                shutil.copy(audio_files[0], merged_audio)
            else:
                with open(output_dir / "audio_list.txt", "w") as f:
                    for af in audio_files:
                        f.write(f"file '{af}'\n")
                
                concat_cmd = [
                    "ffmpeg", "-y",
                    "-f", "concat",
                    "-safe", "0",
                    "-i", str(output_dir / "audio_list.txt"),
                    "-c:a", "libmp3lame", 
                    "-q:a", "2",
                    str(merged_audio)
                ]
                subprocess.run(concat_cmd, capture_output=True, text=True)
            
            # Replace audio
            if callback:
                callback(90, "🎬 Replacing audio...")
            
            output_video_name = "final_khmer_dub.mp4"
            output_video = output_dir / output_video_name

            # 🔥 FORCE RE-ENCODE & REGENERATE PTS FOR ALL CASES
            # ការកំណត់នេះធានាថាវាដំណើរការទាំង Transcribe និង Generate Selected Audio
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-i", str(merged_audio),
                "-c:v", "libx264",          # Re-encode video to fix corrupted NAL units
                "-c:a", "aac",              # Encode audio to AAC
                "-map", "0:v:0",            # Take video from input 0
                "-map", "1:a:0",            # Take audio from input 1
                "-fflags", "+genpts",       # Regenerate PTS to fix broken timestamps
                "-shortest",
                str(output_video)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                print("=" * 50)
                print("❌ FULL FFMPEG ERROR (Check these lines):")
                print(result.stderr)
                print("=" * 50)
                if callback:
                    callback(0, f"❌ FFmpeg error: {result.stderr[:200]}")
                return None
            
            if output_video.exists() and output_video.stat().st_size > 0:
                if callback:
                    callback(100, f"✅ Complete! Video: {output_video}")
                return str(output_video)
            else:
                if callback:
                    callback(0, "❌ Output video is empty (0 bytes).")
                return None
            
        except Exception as e:
            if callback:
                callback(0, f"❌ Unexpected error in dub_video: {e}")
            return None