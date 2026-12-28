# engine/Khmer_tts_engine.py
# -*- coding: utf-8 -*-
"""Khmer AI Video Dubber Ultra Pro V2 - Khmer TTS Engine"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import json
import os
import re
import subprocess
import tempfile
import time
import traceback

MODULE_NAME = "khmer_tts_engine"


@dataclass
class ModuleResult:
    ok: bool
    message: str = ""
    data: Dict[str, Any] = field(default_factory=dict)


class KhmerTtsEnginePart1:
    """Khmer TTS Engine - Part 1: Edge TTS Integration"""
    
    def __init__(self, work_dir: str | Path = "temp", logger: Optional[Callable[[str], None]] = None):
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.logger = logger or (lambda message: None)
        self.state: Dict[str, Any] = {}

    def log(self, message: str) -> None:
        self.logger(f"[{MODULE_NAME}] {message}")

    @staticmethod
    def _safe_int(value: Any, default: int) -> int:
        try:
            return int(value)
        except Exception:
            return default

    @staticmethod
    def _safe_float(value: Any, default: float = 0.0) -> float:
        try:
            return float(value)
        except Exception:
            return default

    @staticmethod
    def _clean_spaces(text: str) -> str:
        text = (text or "").replace("\r", " ").replace("\n", " ")
        while "  " in text:
            text = text.replace("  ", " ")
        return text.strip(" ,។")

    @staticmethod
    def _normalize_text_for_dupe(text: str) -> str:
        text = (text or "").strip()
        for ch in "។!?！？,.，… ":
            text = text.replace(ch, "")
        return text

    def _detect_emotion(self, text: str) -> str:
        raw = (text or "").strip()
        lower = raw.lower()
        if any(w in lower for w in ["ហាហា", "haha", "hahaha", "😂", "🤣", "សើច"]):
            return "laugh"
        if any(w in lower for w in ["យំ", "សោក", "😭", "😢", "cry", "sad"]):
            return "cry"
        if any(w in lower for w in ["ខឹង", "angry", "mad", "😡"]):
            return "angry"
        if any(w in lower for w in ["ភ័យ", "ខ្លាច", "scared", "fear", "😱"]):
            return "fear"
        if raw.endswith("!") or raw.endswith("！"):
            return "angry"
        return "normal"

    def _rate_text(self, base_rate: int, emotion: str, density_boost: int = 0) -> str:
        rate_percent = base_rate - 100 + density_boost
        if emotion in {"laugh", "fear"}:
            rate_percent += 4
        elif emotion == "cry":
            rate_percent -= 3
        elif emotion == "angry":
            rate_percent += 5
        rate_percent = max(-6, min(24, rate_percent))
        return f"{rate_percent:+d}%"

    @staticmethod
    def _volume_text() -> str:
        return "+0%"

    def _humanize_spoken_tts_text(self, text: str) -> str:
        """Convert stiff written Khmer into a shorter spoken Khmer line for TTS."""
        t = self._clean_spaces(text)
        if not t:
            return t

        replacements = [
            ("ពួកយើង", "យើង"),
            ("ពួកលោក", "លោក"),
            ("អ្នកទាំងពីរ", "ពុកម៉ែ"),
            ("ត្រឡប់មកវិញ", "យកមកវិញ"),
            ("ចាកចេញ", "ចេញទៅ"),
            ("ហេតុអ្វី", "ហេតុអី"),
            ("អ្វី", "អី"),
            ("មិនបាន", "អត់បាន"),
            ("មិនដឹង", "អត់ដឹង"),
            ("មិនចង់", "អត់ចង់"),
            ("មិនអាច", "អត់អាច"),
            ("មិនមាន", "អត់មាន"),
            ("មិនអីទេ", "អត់អីទេ"),
            ("ខ្ញុំសូមទោស", "ខ្ញុំសុំទោស"),
            ("សូមអភ័យទោស", "សុំទោស"),
            ("សូមជួយ", "ជួយ"),
            ("ប្រាកដជា", "ច្បាស់ជា"),
            ("គ្មានអ្នកណា", "អត់អ្នកណា"),
            ("នៅពេលនេះ", "ឥឡូវ"),
            ("ពេលនេះ", "ឥឡូវ"),
            ("ដូច្នេះ", "អញ្ចឹង"),
            ("យ៉ាងដូចម្តេច", "ម៉េច"),
            ("ធ្វើឱ្យ", "ធ្វើអោយ"),
            ("ឱ្យ", "អោយ"),
            ("នឹង", "នឹង"),
        ]
        for old, new in replacements:
            t = t.replace(old, new)

        fillers = ["សូម", "ដាច់ខាត", "ពិតជា", "ប្រាកដជា", "យ៉ាងខ្លាំង", "យ៉ាងណាក៏ដោយ"]
        for f in fillers:
            t = t.replace(f, "")
        t = t.replace("...", "…")
        t = self._clean_spaces(t)
        return t

    def _smart_short_line(self, text: str) -> Optional[str]:
        """Known drama sentence rewrites that sound more natural."""
        t = self._clean_spaces(text)
        pairs: List[Tuple[str, str]] = [
            ("តើអ្នកកំពុងធ្វើអ្វី", "ឯងធ្វើអីហ្នឹង"),
            ("ឯងមិនអីទេមែនទេ", "ឯងអត់អីទេហ្នឹង"),
            ("បងមិនអីទេមែនទេ", "បងអត់អីទេហ្នឹង"),
            ("ខ្ញុំមកជួយបងហើយ", "ខ្ញុំមកជួយហើយ"),
            ("កុំឱ្យលិច", "កុំលិចណា"),
            ("តោងទូកឱ្យជាប់", "តោងទូកអោយជាប់"),
            ("ខំប្រឹងឡើង", "ប្រឹងឡើង"),
            ("ផុតគ្រោះថ្នាក់ហើយ", "ផុតគ្រោះហើយ"),
            ("អរគុណឯងខ្លាំងណាស់", "អរគុណឯងណាស់"),
            ("ចងចាំអស់មួយជីវិត", "ចាំមួយជីវិត"),
        ]
        for key, value in pairs:
            if key in t:
                return value
        return None

    def _compact_for_mouth_window(self, text: str, available_sec: float) -> str:
        """Create a TTS line that fits the mouth window."""
        raw = self._humanize_spoken_tts_text(text)
        if not raw:
            return raw
        short = self._smart_short_line(raw)
        if short:
            raw = short

        try:
            available_sec = max(0.25, float(available_sec))
        except Exception:
            available_sec = 1.0
        budget = int(available_sec * 13.5 + 12)
        budget = max(12, min(120, budget))

        if len(raw) <= budget:
            return raw

        t = raw
        removable = ["ហ្មង", "ណាស់", "ណា", "ចុះ", "ហាស", "តើ", "ទេ", "ហើយ", "ឯង", "ខ្ញុំ"]
        for r in removable:
            if len(t) <= budget:
                break
            t = re.sub(r"\s*" + re.escape(r) + r"\s*", " ", t)
            t = self._clean_spaces(t)

        if len(t) <= budget:
            return t

        parts = re.split(r"[។!?！？,…]+", t)
        parts = [self._clean_spaces(p) for p in parts if self._clean_spaces(p)]
        if parts:
            out = ""
            for p in parts:
                cand = self._clean_spaces((out + " " + p).strip())
                if len(cand) <= budget:
                    out = cand
                else:
                    break
            if out:
                return out

        words = t.split()
        if len(words) > 1:
            out_words = []
            count = 0
            for w in words:
                add = len(w) + (1 if out_words else 0)
                if count + add > budget:
                    break
                out_words.append(w)
                count += add
            if out_words:
                return self._clean_spaces(" ".join(out_words))

        return self._clean_spaces(t[:budget])

    def _generate_edge_tts(self, voice: str, rate_text: str, volume_text: str, clean_text: str, mp3_file: Path, timeout: int) -> Tuple[bool, str]:
        """Generate TTS using edge-tts."""
        cmd = [
            "edge-tts",
            "--voice", voice,
            "--rate", rate_text,
            "--volume", volume_text,
            "--text", clean_text,
            "--write-media", str(mp3_file),
        ]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "edge-tts timeout"
        if result.returncode != 0:
            return False, (result.stderr or result.stdout or "edge-tts failed").strip()
        if mp3_file.exists() and mp3_file.stat().st_size > 1000:
            return True, ""
        return False, "MP3 file is empty or too small"

    def step_01(self, payload: Dict[str, Any]) -> ModuleResult:
        """Create Khmer TTS MP3 files."""
        try:
            self.log("Khmer TTS Engine starting...")
            
            text = payload.get("text", "")
            output_file = payload.get("output_file", "")
            output_dir = Path(payload.get("output_dir", "outputs"))
            output_dir.mkdir(parents=True, exist_ok=True)

            if not text:
                # Try to read from file
                text_file = payload.get("text_file", "")
                if text_file and Path(text_file).exists():
                    text = Path(text_file).read_text(encoding="utf-8").strip()
            
            if not text:
                return ModuleResult(False, "No text provided", payload)

            voice = payload.get("selected_voice", "km-KH-PisethNeural")
            base_rate = self._safe_int(payload.get("voice_speed", 105), 105)
            timeout = int(payload.get("tts_timeout", 120))
            
            emotion = self._detect_emotion(text)
            rate_text = self._rate_text(base_rate, emotion)
            volume_text = self._volume_text()
            
            if not output_file:
                output_file = output_dir / "tts_output.mp3"
            else:
                output_file = Path(output_file)
            
            self.log(f"Generating TTS: {text[:50]}...")
            
            if "voxcpm" in str(voice).lower() or payload.get("tts_engine") == "voxcpm2":
                try:
                    from core.voxcpm_tts import VoxCPM2Engine
                    voxcpm = VoxCPM2Engine(logger=self.logger)
                    speed_val = max(0.5, min(2.0, base_rate / 100.0))
                    ok, out_p, err = voxcpm.generate(
                        text=text,
                        voice=voice if "voxcpm" in str(voice) else "voxcpm-male",
                        emotion=emotion,
                        speed=speed_val,
                        output_file=output_file,
                        allow_fallback=True
                    )
                except Exception as ex:
                    ok = False
                    err = str(ex)
            else:
                ok, err = self._generate_edge_tts(voice, rate_text, volume_text, text, output_file, timeout)
            
            if ok:
                self.log(f"✅ TTS generated: {output_file}")
                payload["tts_file"] = str(output_file)
                payload["success"] = True
                return ModuleResult(True, "TTS generation complete", payload)
            else:
                self.log(f"❌ TTS failed: {err}")
                return ModuleResult(False, err, payload)

        except Exception as exc:
            return ModuleResult(False, str(exc), {"traceback": traceback.format_exc()})


class KhmerTtsEnginePart2(KhmerTtsEnginePart1):
    pass


class KhmerTtsEnginePart3(KhmerTtsEnginePart1):
    pass


# Simple test function
def test():
    """Test the Khmer TTS Engine"""
    engine = KhmerTtsEnginePart1()
    result = engine.step_01({"text": "សួស្តី"})
    print(result)


if __name__ == "__main__":
    test()