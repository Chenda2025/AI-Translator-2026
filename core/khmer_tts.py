# core/khmer_tts.py
# -*- coding: utf-8 -*-
import subprocess
from pathlib import Path
from typing import Optional, Callable, Dict, Any
from core.voxcpm_tts import VoxCPM2Engine

class KhmerTTS:
    """
    Unified Khmer TTS Engine
    Supports both Microsoft Edge TTS and VoxCPM 2 (Ultra Human-like AI Voice)
    """
    
    def __init__(self, engine_type: str = "edge-tts"):
        self.engine_type = engine_type  # 'edge-tts' or 'voxcpm2'
        self.voices = {
            # Edge-TTS voices
            "male": "km-KH-PisethNeural",
            "female": "km-KH-SreymomNeural",
            "male-narration": "km-KH-PisethNeural",
            "female-narration": "km-KH-SreymomNeural",
            # VoxCPM 2 voices
            "voxcpm-male": "voxcpm-male",
            "voxcpm-female": "voxcpm-female",
            "voxcpm-narration": "voxcpm-narration",
            "voxcpm-clone": "voxcpm-clone",
        }
        self.current_voice = "female"
        self.voxcpm = VoxCPM2Engine()
        
    def set_engine(self, engine_type: str):
        """Set active engine: 'edge-tts' or 'voxcpm2'"""
        self.engine_type = engine_type

    def set_voice(self, voice_type: str):
        """Set voice identifier"""
        if voice_type in self.voices:
            self.current_voice = voice_type
            if "voxcpm" in voice_type:
                self.engine_type = "voxcpm2"
            
    def load(self, callback=None):
        if self.engine_type == "voxcpm2":
            health = self.voxcpm.check_health()
            if callback:
                callback(health.get("message", "✅ VoxCPM 2 ready"))
            return True
        else:
            if callback:
                callback("✅ Khmer TTS ready (Edge TTS)")
            return True
        
    def speak(self, text: str, callback=None) -> bool:
        """Speak Khmer text"""
        if not text or not text.strip():
            return False
            
        try:
            import tempfile
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp:
                tmp_path = tmp.name
            
            saved = self.save_to_file(text, tmp_path, callback=callback)
            if not saved or not Path(tmp_path).exists():
                return False
                
            import pygame
            pygame.mixer.init()
            pygame.mixer.music.load(tmp_path)
            pygame.mixer.music.play()
            
            while pygame.mixer.music.get_busy():
                import time
                time.sleep(0.1)
            
            pygame.mixer.music.unload()
            try:
                Path(tmp_path).unlink()
            except Exception:
                pass
            
            if callback:
                callback(100, "Speaking...")
            return True
        except Exception as e:
            if callback:
                callback(0, f"Error: {e}")
            return False
    
    def save_to_file(self, text: str, output_path: str, speed: float = 1.0, emotion: str = "normal", callback=None) -> bool:
        """Save Khmer TTS to audio file (MP3/WAV) with emotion-aware expression"""
        if not text or not text.strip():
            return False
            
        try:
            out_file = Path(output_path)
            out_file.parent.mkdir(parents=True, exist_ok=True)

            # Check if VoxCPM 2 is requested
            is_voxcpm = self.engine_type == "voxcpm2" or "voxcpm" in str(self.current_voice)

            if is_voxcpm:
                ok, _, err = self.voxcpm.generate(
                    text=text,
                    voice=self.current_voice,
                    emotion=emotion,
                    speed=speed,
                    output_file=out_file,
                    allow_fallback=True
                )
                if ok and out_file.exists() and out_file.stat().st_size > 500:
                    if callback:
                        callback(f"✅ Saved (VoxCPM 2, {emotion}): {output_path}")
                    return True
                else:
                    if callback:
                        callback(f"⚠️ VoxCPM 2 fallback: {err}")

            # Edge-TTS (Default or Fallback)
            edge_voice = self.voices.get(self.current_voice, "km-KH-SreymomNeural")
            if "voxcpm" in edge_voice:
                edge_voice = "km-KH-SreymomNeural" if "female" in edge_voice else "km-KH-PisethNeural"

            em_rate_delta = 0
            em_pitch_str = "+0Hz"
            em_key = (emotion or "normal").lower().strip()
            if em_key in ("angry", "shout"):
                em_rate_delta = 14
                em_pitch_str = "+4Hz"
            elif em_key in ("laugh", "excited"):
                em_rate_delta = 10
                em_pitch_str = "+2Hz"
            elif em_key in ("sad", "cry"):
                em_rate_delta = -10
                em_pitch_str = "-3Hz"
            elif em_key == "fear":
                em_rate_delta = 15
                em_pitch_str = "+5Hz"
            elif em_key == "whisper":
                em_rate_delta = -6
                em_pitch_str = "-2Hz"

            rate_pct = int((speed - 1.0) * 100) + em_rate_delta
            rate_str = f"{rate_pct:+d}%"

            # 1. Try direct python edge_tts Communicate
            try:
                import asyncio
                import edge_tts

                async def _run_direct():
                    communicate = edge_tts.Communicate(
                        text, edge_voice, rate=rate_str if rate_pct != 0 else "+0%", pitch=em_pitch_str
                    )
                    await communicate.save(str(out_file))

                asyncio.run(_run_direct())
                if out_file.exists() and out_file.stat().st_size > 500:
                    if callback:
                        callback(f"✅ Saved (Edge-TTS, {emotion}): {output_path}")
                    return True
            except Exception as py_err:
                pass

            # 2. Fallback to subprocess via sys.executable
            import sys
            cmd = [
                sys.executable,
                "-m",
                "edge_tts",
                "--voice", edge_voice,
                "--text", text,
                "--pitch", em_pitch_str,
                "--write-media", str(out_file)
            ]
            if rate_pct != 0:
                cmd.extend(["--rate", rate_str])

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0 and out_file.exists() and out_file.stat().st_size > 500:
                if callback:
                    callback(f"✅ Saved (Edge-TTS, {emotion}): {output_path}")
                return True
            else:
                if callback:
                    callback(f"❌ Failed: {result.stderr}")
                return False
                
        except Exception as e:
            if callback:
                callback(f"Error: {e}")
            return False
