# core/video_processor.py
import os
from pathlib import Path
from typing import Optional, Callable
import subprocess

class VideoProcessor:
    @staticmethod
    def extract_audio(video_path: str, output_path: str = None, callback=None) -> Optional[str]:
        try:
            if callback:
                callback(10, "Loading video...")
            
            # Use ffmpeg directly instead of moviepy
            if output_path is None:
                output_path = str(Path("outputs/temp/audio.wav"))
            
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            if callback:
                callback(30, "Extracting audio with ffmpeg...")
            
            # FFmpeg command to extract audio
            cmd = [
                "ffmpeg", "-y",
                "-i", video_path,
                "-vn",
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                output_path
            ]
            
            # Run ffmpeg
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True
            )
            
            if result.returncode != 0:
                if callback:
                    callback(0, f"FFmpeg error: {result.stderr[:100]}")
                return None
            
            if callback:
                callback(100, "Audio extracted successfully")
            
            # Verify file exists and has size
            if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
                return output_path
            else:
                if callback:
                    callback(0, "Audio file is empty")
                return None
            
        except Exception as e:
            if callback:
                callback(0, f"Error: {str(e)}")
            return None
    
    @staticmethod
    def get_video_info(video_path: str) -> dict:
        """Get video information using ffprobe"""
        try:
            cmd = [
                "ffprobe", "-v", "quiet",
                "-print_format", "json",
                "-show_streams",
                video_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                import json
                return json.loads(result.stdout)
            return {}
        except Exception:
            return {}
