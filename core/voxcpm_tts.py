# core/voxcpm_tts.py
# -*- coding: utf-8 -*-
"""
VoxCPM 2 - Ultra-Realistic Human-like AI Text-to-Speech Engine
Supports:
- 30 languages including Khmer (km) and multilingual mixing
- Tokenizer-free diffusion-autoregressive continuous speech synthesis
- OpenAI-compatible API Server Mode (vLLM / FastChat / remote GPU)
- Local in-process Python engine (PyTorch MPS / CUDA / CPU)
- Voice Design (natural language style/character prompt)
- Voice Cloning (reference audio prompt)
- Automatic fallback to Edge-TTS if VoxCPM 2 service is unreachable
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple, Union

import requests


EMOTION_PROMPTS = {
    "angry": "Speaking with intense anger, fierce and aggressive tone with sharp emphasis and fiery emotion.",
    "laugh": "Laughing joyfully, chuckling happily while speaking with bright, cheerful and humorous emotion.",
    "excited": "High-energy, shouting and enthusiastic with powerful volume and excitement.",
    "shout": "Shouting loudly with high volume, intense vocal projection and strong urgency.",
    "sad": "Weeping, melancholic, choked up with deep sorrow, heartbreak and tearful sadness.",
    "cry": "Crying and sobbing with grief, vulnerable, sorrowful and trembling voice.",
    "fear": "Trembling with panic, gasping in fear and terror, breathless and distressed.",
    "whisper": "Speaking in a quiet, soft and tense secret whisper with breathy delivery.",
    "calm": "Calm, composed and smooth conversational tone with relaxed pacing.",
    "narration": "A professional documentary and drama recap narrator, rich and immersive with cinematic presence.",
    "normal": "Natural spoken Cambodian voice with lifelike breathing, cadence, and clear pronunciation.",
}


class VoxCPM2Engine:
    """
    VoxCPM 2 Text-to-Speech Synthesis Engine
    Provides high-fidelity, expressive human-like speech with dynamic emotion & tempo matching.
    """

    _local_model_instance = None
    _local_model_lock = None

    def __init__(
        self,
        endpoint: str = "http://localhost:8000/v1/audio/speech",
        api_key: str = "",
        mode: str = "api",  # 'api' or 'local'
        device: str = "auto",  # 'auto', 'mps', 'cuda', 'cpu'
        logger: Optional[Callable[[str], None]] = None,
    ):
        self.endpoint = endpoint or "http://localhost:8000/v1/audio/speech"
        self.api_key = api_key or ""
        self.mode = mode or "api"
        self.device = device or "auto"
        self.logger = logger or (lambda msg: print(f"[VoxCPM2] {msg}"))
        self._session = requests.Session()
        self._ref_audio_cache: Dict[str, Tuple[str, str]] = {}

        # Default Voice Design Prompts for Khmer / Multilingual
        self.default_prompts = {
            "voxcpm-male": (
                "A confident, warm, and natural Cambodian male storyteller with human-like breathing, "
                "expressive cadence, and crystal-clear pronunciation."
            ),
            "voxcpm-female": (
                "A sweet, gentle, and engaging Cambodian female narrator with lifelike intonation, "
                "clear diction, and smooth emotional expression."
            ),
            "voxcpm-narration": (
                "A professional documentary and drama recap narrator, rich and immersive, "
                "speaking clearly with realistic pauses and cinematic presence."
            ),
            "voxcpm-clone": "",
        }

    def get_prompt_with_emotion(self, voice: str, emotion: str = "normal", custom_prompt: Optional[str] = None) -> str:
        """Compose voice design prompt with character emotion styling."""
        if custom_prompt:
            base = custom_prompt
        else:
            base = self.default_prompts.get(voice, self.default_prompts.get("voxcpm-male", ""))

        em_key = (emotion or "normal").lower().strip()
        emotion_text = EMOTION_PROMPTS.get(em_key, "")

        if emotion_text and em_key != "normal":
            return f"{base} Emotion & Style: {emotion_text}"
        return base

    def log(self, message: str) -> None:
        if self.logger:
            self.logger(f"[VoxCPM2] {message}")

    def check_health(self) -> Dict[str, Any]:
        """
        Check whether VoxCPM 2 is available via API or Local module.
        """
        status = {
            "engine": "VoxCPM 2",
            "mode": self.mode,
            "api_endpoint": self.endpoint,
            "api_online": False,
            "local_installed": False,
            "ready": False,
            "message": "",
        }

        # Check local module availability
        try:
            import importlib.util
            if importlib.util.find_spec("voxcpm") is not None:
                status["local_installed"] = True
        except Exception:
            status["local_installed"] = False

        # Check API health
        try:
            base_url = self.endpoint.split("/v1/")[0] if "/v1/" in self.endpoint else self.endpoint
            health_url = f"{base_url}/health" if "/v1/" in self.endpoint else self.endpoint
            
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            try:
                resp = requests.get(health_url, headers=headers, timeout=3.0)
                if resp.status_code in [200, 404, 405]:
                    status["api_online"] = True
            except Exception:
                # Quick fallback check on root or endpoint
                try:
                    resp = requests.get(self.endpoint, headers=headers, timeout=3.0)
                    if resp.status_code in [200, 404, 405]:
                        status["api_online"] = True
                except Exception:
                    pass
        except Exception as e:
            self.log(f"Health check error: {e}")

        if self.mode == "api" and status["api_online"]:
            status["ready"] = True
            status["message"] = "✅ VoxCPM 2 API Server កំពុងដំណើរការធម្មតា"
        elif self.mode == "local" and status["local_installed"]:
            status["ready"] = True
            status["message"] = "✅ VoxCPM 2 Local Engine ត្រូវបានដំឡើងរួចរាល់"
        elif status["api_online"]:
            status["ready"] = True
            status["message"] = "✅ VoxCPM 2 API Server បានតភ្ជាប់ជោគជ័យ"
        elif status["local_installed"]:
            status["ready"] = True
            status["message"] = "✅ VoxCPM 2 Local Python Library រួចរាល់សម្រាប់ដំណើរការ"
        else:
            status["ready"] = False
            status["message"] = (
                "⚠️ VoxCPM 2 Server មិនទាន់បើកដំណើរការ (ប្រព័ន្ធនឹងប្រើ Edge-TTS ជាជំនួសដោយស្វ័យប្រវត្តិ)"
            )

        return status

    def _prepare_ref_audio_b64(self, ref_audio_path: str) -> Tuple[Optional[str], str]:
        """Trim & compress reference audio once (max 12s mono 24kHz MP3 ~60KB) and cache base64 in memory."""
        import base64
        ref_p = Path(ref_audio_path)
        if not ref_p.exists():
            return None, "wav"
        cache_key = f"{ref_p.resolve()}:{ref_p.stat().st_mtime_ns}:{ref_p.stat().st_size}"
        if cache_key in self._ref_audio_cache:
            return self._ref_audio_cache[cache_key]

        b64_data: Optional[str] = None
        ext = ref_p.suffix.lstrip(".") or "wav"
        tmp_mp3 = None
        try:
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            tmp_mp3 = Path(tempfile.mktemp(suffix=".mp3"))
            proc = subprocess.run(
                [ffmpeg_exe, "-y", "-i", str(ref_p), "-t", "12", "-ac", "1", "-ar", "24000", "-b:a", "48k", str(tmp_mp3)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20,
            )
            if proc.returncode == 0 and tmp_mp3.exists() and tmp_mp3.stat().st_size > 500:
                b64_data = base64.b64encode(tmp_mp3.read_bytes()).decode("ascii")
                ext = "mp3"
                self.log(f"Optimized reference voice clip: {ref_p.stat().st_size // 1024}KB -> {tmp_mp3.stat().st_size // 1024}KB (12s mono)")
        except Exception as opt_err:
            self.log(f"Reference audio optimize skipped ({opt_err}), using original file.")
        finally:
            if tmp_mp3 and tmp_mp3.exists():
                try:
                    tmp_mp3.unlink()
                except OSError:
                    pass

        if b64_data is None:
            b64_data = base64.b64encode(ref_p.read_bytes()).decode("ascii")

        self._ref_audio_cache[cache_key] = (b64_data, ext)
        return b64_data, ext

    def _generate_via_api(
        self,
        text: str,
        voice: str = "voxcpm-male",
        prompt: Optional[str] = None,
        ref_audio_path: Optional[str] = None,
        speed: float = 1.0,
        output_file: Optional[Path] = None,
        timeout: Union[int, float, Tuple[float, float]] = (5.0, 90.0),
    ) -> Tuple[bool, Optional[Path], str]:
        """
        Generate audio by calling an OpenAI-compatible speech endpoint or VoxCPM endpoint.
        """
        target_file = output_file or Path(tempfile.mktemp(suffix=".mp3"))
        
        voice_prompt = prompt or self.default_prompts.get(voice, self.default_prompts["voxcpm-male"])
        
        # Build payload following OpenAI audio/speech format & VoxCPM extensions
        payload = {
            "model": "openbmb/VoxCPM2",
            "input": text,
            "voice": voice,
            "speed": speed,
            "response_format": "mp3",
            "inference_timesteps": 6,
        }
        
        if voice_prompt:
            payload["prompt"] = voice_prompt
            payload["voice_prompt"] = voice_prompt

        if ref_audio_path and Path(ref_audio_path).exists():
            ref_p = Path(ref_audio_path)
            payload["reference_audio"] = str(ref_p)
            try:
                b64_data, ext = self._prepare_ref_audio_b64(str(ref_p))
                if b64_data:
                    payload["reference_audio_b64"] = b64_data
                    payload["reference_audio_ext"] = ext
            except Exception as b64_err:
                self.log(f"Warning encoding reference audio: {b64_err}")

        headers = {
            "Content-Type": "application/json",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            self.log(f"Calling API {self.endpoint} for text: '{text[:40]}...' (voice: {voice})")
            resp = self._session.post(self.endpoint, json=payload, headers=headers, timeout=(5.0, 90.0))
            
            if resp.status_code == 200 and len(resp.content) > 1000:
                target_file.parent.mkdir(parents=True, exist_ok=True)
                with open(target_file, "wb") as f:
                    f.write(resp.content)
                self.log(f"✅ Generated audio via API: {target_file} ({len(resp.content)} bytes)")
                return True, target_file, ""
            else:
                err_text = resp.text[:250] if resp.text else f"Status HTTP {resp.status_code}"
                return False, None, f"API Error ({resp.status_code}): {err_text}"
        except Exception as e:
            return False, None, f"API Connection failed: {str(e)}"

    def _generate_via_local(
        self,
        text: str,
        voice: str = "voxcpm-male",
        prompt: Optional[str] = None,
        ref_audio_path: Optional[str] = None,
        speed: float = 1.0,
        output_file: Optional[Path] = None,
    ) -> Tuple[bool, Optional[Path], str]:
        """
        Generate audio using local Python voxcpm package if installed.
        """
        try:
            from voxcpm import VoxCPM
            import soundfile as sf
        except ImportError:
            return False, None, "voxcpm package is not installed in current Python environment."

        try:
            target_file = output_file or Path(tempfile.mktemp(suffix=".wav"))
            target_file.parent.mkdir(parents=True, exist_ok=True)

            # Lazy load singleton model
            if VoxCPM2Engine._local_model_instance is None:
                self.log(f"Loading local VoxCPM2 model on device '{self.device}'...")
                device_target = self.device
                if device_target == "auto":
                    import torch
                    if torch.cuda.is_available():
                        device_target = "cuda"
                    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                        device_target = "mps"
                    else:
                        device_target = "cpu"

                VoxCPM2Engine._local_model_instance = VoxCPM.from_pretrained(
                    "openbmb/VoxCPM2",
                    load_denoiser=False,
                )

            model = VoxCPM2Engine._local_model_instance
            voice_prompt = prompt or self.default_prompts.get(voice, "")

            # Generate
            if ref_audio_path and Path(ref_audio_path).exists():
                wav = model.generate(text=text, prompt_wav=str(ref_audio_path))
            elif voice_prompt:
                wav = model.generate(text=text, prompt_text=voice_prompt)
            else:
                wav = model.generate(text=text)

            # Write WAV
            wav_tmp = target_file.with_suffix(".wav")
            sf.write(str(wav_tmp), wav, 48000)

            # Convert to final output if needed (MP3 / tempo adjustment)
            final_file = target_file
            if speed != 1.0 or str(target_file).endswith(".mp3"):
                converted = self._adjust_audio_speed_and_format(wav_tmp, target_file, speed=speed)
                if converted:
                    if wav_tmp != target_file and wav_tmp.exists():
                        wav_tmp.unlink()
                    return True, target_file, ""

            return True, wav_tmp, ""
        except Exception as e:
            return False, None, f"Local VoxCPM2 error: {str(e)}"

    def _fallback_edge_tts(
        self,
        text: str,
        voice: str = "female",
        speed: float = 1.0,
        emotion: str = "normal",
        output_file: Optional[Path] = None,
    ) -> Tuple[bool, Optional[Path], str]:
        """
        Graceful fallback using Microsoft Edge-TTS (Piseth / Sreymom) with emotion tuning.
        """
        target_file = output_file or Path(tempfile.mktemp(suffix=".mp3"))
        target_file.parent.mkdir(parents=True, exist_ok=True)

        voice_map = {
            "female": "km-KH-SreymomNeural",
            "female-narration": "km-KH-SreymomNeural",
            "voxcpm-female": "km-KH-SreymomNeural",
            "male": "km-KH-PisethNeural",
            "male-narration": "km-KH-PisethNeural",
            "voxcpm-male": "km-KH-PisethNeural",
            "voxcpm-narration": "km-KH-PisethNeural",
        }
        edge_voice = voice_map.get(voice, "km-KH-SreymomNeural")

        # Emotion modulation for rate and pitch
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

        self.log(f"Falling back to Edge-TTS ({edge_voice}, emotion={em_key}) for: '{text[:40]}...'")

        # 1. Try in-process edge_tts Communicate first
        try:
            import edge_tts

            async def _run_direct():
                communicate = edge_tts.Communicate(
                    text, edge_voice, rate=rate_str if rate_pct != 0 else "+0%", pitch=em_pitch_str
                )
                await communicate.save(str(target_file))

            asyncio.run(_run_direct())
            if target_file.exists() and target_file.stat().st_size > 500:
                return True, target_file, ""
        except Exception as py_err:
            self.log(f"Direct edge_tts Communicate note: {py_err}")

        # 2. Fallback to subprocess using current python virtualenv executable
        cmd = [
            sys.executable,
            "-m",
            "edge_tts",
            "--text", text,
            "--voice", edge_voice,
            "--pitch", em_pitch_str,
            "--write-media", str(target_file)
        ]
        if rate_pct != 0:
            cmd.extend(["--rate", rate_str])

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode == 0 and target_file.exists() and target_file.stat().st_size > 500:
                return True, target_file, ""
            return False, None, f"Edge TTS error: {result.stderr or result.stdout}"
        except Exception as e:
            return False, None, f"Edge TTS execution failed: {str(e)}"

    def _adjust_audio_speed_and_format(
        self,
        input_audio: Path,
        output_audio: Path,
        speed: float = 1.0,
    ) -> bool:
        """
        Adjust audio playback speed using ffmpeg's pitch-preserving 'atempo' filter
        and convert to destination format.
        """
        try:
            atempo_filters = []
            cur_speed = max(0.5, min(2.5, speed))
            if abs(cur_speed - 1.0) > 0.02:
                remaining = cur_speed
                while remaining > 2.0:
                    atempo_filters.append("atempo=2.0")
                    remaining /= 2.0
                while remaining < 0.5:
                    atempo_filters.append("atempo=0.5")
                    remaining /= 0.5
                atempo_filters.append(f"atempo={remaining:.4f}")

            cmd = ["ffmpeg", "-y", "-i", str(input_audio)]
            if atempo_filters:
                cmd.extend(["-filter:a", ",".join(atempo_filters)])

            if str(output_audio).endswith(".mp3"):
                cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k"])
            else:
                cmd.extend(["-c:a", "pcm_s16le", "-ar", "48000"])

            cmd.append(str(output_audio))
            res = subprocess.run(cmd, capture_output=True, text=True)
            return res.returncode == 0 and output_audio.exists() and output_audio.stat().st_size > 500
        except Exception as e:
            self.log(f"Audio formatting error: {e}")
            return False

    def generate(
        self,
        text: str,
        voice: str = "voxcpm-male",
        emotion: str = "normal",
        prompt: Optional[str] = None,
        ref_audio_path: Optional[str] = None,
        speed: float = 1.0,
        target_duration_sec: Optional[float] = None,
        output_file: Optional[Path] = None,
        allow_fallback: bool = True,
    ) -> Tuple[bool, Optional[Path], str]:
        """
        Synthesize speech from text with automatic mode selection, emotion design, and graceful fallback.
        """
        if not text or not text.strip():
            return False, None, "Text is empty."

        clean_text = text.strip()
        target_file = output_file or Path(tempfile.mktemp(suffix=".mp3"))

        # Build composite emotion prompt
        composite_prompt = self.get_prompt_with_emotion(voice, emotion=emotion, custom_prompt=prompt)

        # 1. Try Local Engine if requested or available
        if self.mode == "local":
            ok, out, err = self._generate_via_local(
                clean_text, voice=voice, prompt=composite_prompt, ref_audio_path=ref_audio_path,
                speed=speed, output_file=target_file
            )
            if ok:
                return True, out, ""
            self.log(f"Local VoxCPM2 failed: {err}")

        # 2. Try API Server Mode (Standard / Default)
        ok, out, err = self._generate_via_api(
            clean_text, voice=voice, prompt=composite_prompt, ref_audio_path=ref_audio_path,
            speed=speed, output_file=target_file
        )
        if ok:
            return True, out, ""

        # 3. Fallback to Edge-TTS if allowed
        if allow_fallback:
            self.log(f"⚠️ VoxCPM 2 unavailable ({err}). Automatically falling back to Edge-TTS...")
            return self._fallback_edge_tts(clean_text, voice=voice, speed=speed, emotion=emotion, output_file=target_file)

        return False, None, err
