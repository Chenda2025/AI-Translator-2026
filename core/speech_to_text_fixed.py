# core/speech_to_text_fixed.py
import subprocess
from pathlib import Path
import speech_recognition as sr

def extract_audio_improved(video_path: str, output_path: str = None) -> str:
    """Extract audio with better quality for speech recognition"""
    if output_path is None:
        output_path = str(Path("outputs/temp/improved_audio.wav"))
    
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    
    # Better ffmpeg settings for speech recognition
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",      # 16kHz sample rate
        "-ac", "1",          # Mono
        "-af", "volume=2.0", # Boost volume
        str(output_path)
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0 and Path(output_path).exists():
        return output_path
    return None

def test_audio(video_path: str):
    """Test if audio has speech"""
    audio_file = extract_audio_improved(video_path)
    if not audio_file:
        print("Failed to extract audio")
        return
    
    # Check audio duration
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", 
           "-of", "default=noprint_wrappers=1:nokey=1", audio_file]
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0:
        duration = float(result.stdout.strip())
        print(f"Audio duration: {duration} seconds")
        
        if duration < 1:
            print("⚠️ Audio is too short!")
        else:
            print(f"✅ Audio length: {duration} seconds")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        test_audio(sys.argv[1])
