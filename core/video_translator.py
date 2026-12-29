# core/video_translator.py
# -*- coding: utf-8 -*-
"""
AI Video Translation Engine for AI Video Pro
Full Auto Pipeline:
  Video / URL -> Extract Audio -> Transcribe & Translate (Gemini AI / Whisper Fallback)
  -> Multi-language Neural AI Dubbing (Edge TTS) -> Mute Original & Export MP4 + SRT/VTT
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("video_translator")

SUPPORTED_LANGUAGES: Dict[str, Dict[str, str]] = {
    "km": {"name": "Khmer", "native": "ខ្មែរ", "google_code": "km"},
    "en": {"name": "English", "native": "English", "google_code": "en"},
    "zh": {"name": "Chinese (Simplified)", "native": "中文", "google_code": "zh-CN"},
    "th": {"name": "Thai", "native": "ไทย", "google_code": "th"},
    "vi": {"name": "Vietnamese", "native": "Tiếng Việt", "google_code": "vi"},
}

EDGE_VOICES: Dict[str, Dict[str, str]] = {
    "km": {"female": "km-KH-SreymomNeural", "male": "km-KH-PisethNeural"},
    "en": {"female": "en-US-JennyNeural", "male": "en-US-ChristopherNeural"},
    "zh": {"female": "zh-CN-XiaoxiaoNeural", "male": "zh-CN-YunxiNeural"},
    "th": {"female": "th-TH-PremwadeeNeural", "male": "th-TH-NiwatNeural"},
    "vi": {"female": "vi-VN-HoaiMyNeural", "male": "vi-VN-NamMinhNeural"},
}

SPEAKING_STYLES: Dict[str, Dict[str, str]] = {
    "natural": {
        "label": "Casual Daily Khmer",
        "pitch": "+0Hz",
        "km_prompt": (
            "CAMBODIAN CULTURAL STYLE — CASUAL DAILY SPOKEN KHMER (សន្ទនាធម្មជាតិ):\n"
            "- Write like real Cambodian people speaking in everyday Phnom Penh conversation, NOT stiff textbook or newspaper Khmer.\n"
            "- Prefer natural spoken expressions (e.g., អត់ទេ, មែនហើយ, អញ្ចឹង, យ៉ាងម៉េចដែរ, ឡូយណាស់, ពិតមែនឬ?) over formal written forms (មិនមែនទេ, ដូច្នេះ, តើយ៉ាងណាដែរ).\n"
            "- Choose culturally natural Cambodian pronouns based on speaker relationship & tone (បង/អូន, គាត់, ឯង/គ្នា, ពូ/មីង) instead of repeating robotic អ្នក/ខ្ញុំ everywhere.\n"
            "- Sprinkle subtle natural Cambodian particles where appropriate (ណា, ហ្នឹង, ទៅ, ផង, តើ, ចាស/បាទ) so the speech sounds warm, human, and authentic.\n"
            "- Use natural short punctuation pauses (comma or ...) where a Cambodian speaker breathes."
        ),
        "general_prompt": "Use warm, natural everyday spoken phrasing suitable for real human conversation.",
    },
    "storytelling": {
        "label": "Storytelling / Movie Recap",
        "pitch": "-2Hz",
        "km_prompt": (
            "CAMBODIAN CULTURAL STYLE — EXPRESSIVE STORYTELLING / MOVIE RECAP (និទានរឿងជក់ចិត្ត):\n"
            "- Translate in the engaging, emotional rhythm of top Cambodian YouTube movie narrators and storytellers.\n"
            "- Use vivid, expressive Khmer phrasing and smooth narrative transitions (ស្រាប់តែ, មិននឹកស្មានដល់, ទីបំផុត, តាមពិតទៅ) while staying concise for dubbing timing.\n"
            "- Use natural pauses (comma or ...) before key reveals so the TTS voice delivers suspense and warmth."
        ),
        "general_prompt": "Use engaging, cinematic storytelling phrasing with dramatic pacing.",
    },
    "polite": {
        "label": "Polite / Respectful",
        "pitch": "+0Hz",
        "km_prompt": (
            "CAMBODIAN CULTURAL STYLE — POLITE & RESPECTFUL KHMER (សុភាពរាបសារ):\n"
            "- Use warm, courteous Cambodian speech (ជម្រាបសួរ, សូមអរគុណ, សូមអភ័យទោស, ចាស/បាទ, លោក/អ្នកស្រី/គាត់) appropriate for presentations, interviews, education, or respectful dialogue.\n"
            "- Keep sentences smooth, clear, and easy to listen to—polite yet still warm and spoken, not robotic."
        ),
        "general_prompt": "Use polite, clear, respectful spoken language suitable for presentations and interviews.",
    },
    "fun": {
        "label": "Fun / TikTok Energetic",
        "pitch": "+2Hz",
        "km_prompt": (
            "CAMBODIAN CULTURAL STYLE — FUN & ENERGETIC KHMER (កំប្លែង សប្បាយ / TikTok):\n"
            "- Use lively, punchy modern Cambodian youth/social-media expressions (អូយ, វ៉ោវ, ឡូយមែនទែន, ហាសហា, ពិតជាពិសេសមែន) where fitting.\n"
            "- Keep lines short, upbeat, and natural so the dubbed voice sounds fun and energetic."
        ),
        "general_prompt": "Use lively, upbeat, punchy spoken phrasing ideal for short-form social videos.",
    },
}

STUDIO_WARMTH_FILTER = (
    "highpass=f=80,"
    "equalizer=f=220:t=q:w=1.1:g=2.5,"
    "equalizer=f=3200:t=q:w=1.2:g=2.0,"
    "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=120:makeup=2,"
    "loudnorm=I=-16:TP=-1.5:LRA=11"
)

# Natural vocal age shaping (FFmpeg rubberband pitch + tempo + tonal EQ)
# Used for Edge-TTS age differentiation (Child / Adult / Elder)
VOICE_AGE_PROFILES: Dict[str, Dict[str, Any]] = {
    "child": {
        "pitch": 1.20,
        "tempo": 1.04,
        "eq": "equalizer=f=4000:t=q:w=1.0:g=2.0,highpass=f=120",
        "voxcpm_male": "A cheerful, bright young Cambodian boy speaking naturally with youthful energy and clear pronunciation.",
        "voxcpm_female": "A sweet, bright young Cambodian girl speaking naturally with lively youthful tone and clear pronunciation.",
    },
    "adult": {
        "pitch": 1.0,
        "tempo": 1.0,
        "eq": "",
        "voxcpm_male": "A warm, confident Cambodian adult man speaking naturally with lifelike breathing and smooth everyday cadence.",
        "voxcpm_female": "A warm, natural Cambodian adult woman speaking expressively with clear diction and lifelike cadence.",
    },
    "elder": {
        "pitch": 0.87,
        "tempo": 0.93,
        "eq": "equalizer=f=160:t=q:w=1.0:g=3.0,equalizer=f=5000:t=q:w=1.0:g=-2.5",
        "voxcpm_male": "A wise, gentle elderly Cambodian grandfather with a deep, warm, calm voice and natural unhurried pauses.",
        "voxcpm_female": "A kind, warm elderly Cambodian grandmother with a soft, calm, mature voice and gentle storytelling cadence.",
    },
}


def get_ffmpeg_exe() -> str:
    """Resolve a working ffmpeg executable from PATH, .venv, or imageio-ffmpeg."""
    env_bin = Path(__file__).resolve().parent.parent / ".venv" / "bin" / "ffmpeg"
    if env_bin.exists():
        return str(env_bin)

    found = shutil.which("ffmpeg")
    if found:
        return found

    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass

    for candidate in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if os.path.exists(candidate):
            return candidate

    return "ffmpeg"


def configure_pydub():
    """Ensure pydub uses our resolved ffmpeg binary."""
    from pydub import AudioSegment
    exe = get_ffmpeg_exe()
    AudioSegment.converter = exe
    AudioSegment.ffmpeg = exe
    return AudioSegment


def get_media_duration(media_path: str) -> float:
    """Read media duration in seconds using ffmpeg stderr (no ffprobe required)."""
    ffmpeg = get_ffmpeg_exe()
    try:
        proc = subprocess.run(
            [ffmpeg, "-i", str(media_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr or "")
        if m:
            h, mn, sec = int(m.group(1)), int(m.group(2)), float(m.group(3))
            return round(h * 3600 + mn * 60 + sec, 3)
    except Exception as e:
        logger.warning(f"Failed to probe duration for {media_path}: {e}")
    return 0.0


def format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds or 0)))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def format_srt_ts(seconds: float) -> str:
    sec = max(0.0, float(seconds or 0.0))
    ms_total = int(round(sec * 1000))
    h = ms_total // 3600000
    m = (ms_total % 3600000) // 60000
    s = (ms_total % 60000) // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_vtt_ts(seconds: float) -> str:
    return format_srt_ts(seconds).replace(",", ".")


def extract_audio_mp3(video_path: str, out_mp3_path: str) -> str:
    """Extract compact 16kHz mono 32kbps MP3 audio from video for fast AI transcription."""
    ffmpeg = get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-y",
        "-i", str(video_path),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-b:a", "32k",
        str(out_mp3_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300)
    if proc.returncode != 0 or not os.path.exists(out_mp3_path):
        raise RuntimeError(f"Audio extraction failed: {(proc.stderr or '')[-400:]}")
    return out_mp3_path


def _clean_json_text(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last != -1 and last > first:
        return text[first : last + 1]
    return text


def _normalize_segments(raw_segments: List[Dict[str, Any]], max_dur: float) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    for idx, seg in enumerate(raw_segments or []):
        try:
            start = max(0.0, float(seg.get("start", 0.0)))
            end = float(seg.get("end", start + 2.5))
        except Exception:
            start = idx * 3.0
            end = start + 2.5
        if end <= start + 0.15:
            end = start + 1.5
        if max_dur > 0 and start >= max_dur:
            continue
        if max_dur > 0 and end > max_dur:
            end = max_dur

        src_txt = str(seg.get("source_text") or seg.get("original_text") or "").strip()
        tr_txt = str(seg.get("translated_text") or seg.get("text") or src_txt).strip()
        if not tr_txt and not src_txt:
            continue
        raw_spk = str(seg.get("speaker") or seg.get("gender") or "").strip().lower()
        speaker = "male" if raw_spk in ("male", "m", "man", "boy") else ("female" if raw_spk in ("female", "f", "woman", "girl") else "female")
        raw_age = str(seg.get("age") or seg.get("voice_age") or "").strip().lower()
        if raw_age in ("child", "kid", "young", "boy", "girl"):
            age = "child"
        elif raw_age in ("elder", "old", "senior", "grandfather", "grandmother"):
            age = "elder"
        else:
            age = "adult"
        cleaned.append({
            "id": len(cleaned) + 1,
            "start": round(start, 2),
            "end": round(end, 2),
            "speaker": speaker,
            "age": age,
            "source_text": src_txt,
            "translated_text": tr_txt or src_txt,
        })

    cleaned.sort(key=lambda s: s["start"])
    for i, item in enumerate(cleaned):
        item["id"] = i + 1
    return cleaned


def _transcribe_chunk_gemini(
    chunk_bytes: bytes,
    chunk_dur: float,
    offset_sec: float,
    source_lang: str,
    target_lang: str,
    speaking_style: str,
    client: Any,
    model: str,
    generate_fn: Callable,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """Transcribe & translate a <=55s audio chunk with tight timestamps and exact speaker detection."""
    from google.genai import types as genai_types

    target_info = SUPPORTED_LANGUAGES.get(target_lang, SUPPORTED_LANGUAGES["km"])
    style_cfg = SPEAKING_STYLES.get(speaking_style, SPEAKING_STYLES["natural"])
    style_guidance = style_cfg["km_prompt"] if target_lang == "km" else style_cfg["general_prompt"]
    src_desc = (
        "auto-detect the spoken language"
        if source_lang == "auto"
        else f"the spoken language is {SUPPORTED_LANGUAGES.get(source_lang, {}).get('name', source_lang)}"
    )

    media_part = genai_types.Part.from_bytes(data=chunk_bytes, mime_type="audio/mpeg")
    prompt = f"""You are a precision film & video dubbing translator.
Listen carefully to this audio clip (exact duration: {chunk_dur:.2f} seconds, from 0.0 to {chunk_dur:.2f}).
Task:
1. Transcribe EVERY spoken utterance from 0.0s to {chunk_dur:.2f}s with tight, accurate start and end timestamps in seconds ({src_desc}). NEVER skip sentences and NEVER merge long 15s+ blocks — break speech into natural 1.5s–6.5s phrases matching each speaker turn and breath pause.
2. Identify BOTH the speaker's gender ("male" or "female") AND approximate age group ("child", "adult", or "elder") for EVERY segment by listening to the voice pitch and tone.
3. Translate each segment naturally into {target_info['name']} ({target_info['native']}), matching the exact spoken duration (end - start) so the dubbed voice speaks at a steady, natural pace — NOT too fast and NOT leaving long silence.

{style_guidance}

4. Return ONLY valid JSON with this exact schema:
{{
  "detected_language": "zh|en|km|th|vi|other",
  "title": "Short descriptive title in {target_info['name']}",
  "segments": [
    {{
      "start": 0.0,
      "end": 3.2,
      "speaker": "male|female",
      "age": "child|adult|elder",
      "source_text": "Original spoken text",
      "translated_text": "Duration-matched natural spoken translation in {target_info['name']}"
    }}
  ]
}}
Rules:
- All timestamps MUST be between 0.0 and {chunk_dur:.2f}, strictly ordered, non-overlapping.
- Never exceed 7.5 seconds per segment unless one continuous sentence truly lasts longer.
- Cover EVERY spoken word from start to finish; do not leave unexplained silent gaps during speech.
- Output strictly valid JSON only."""

    fast_model = model or "gemini-3.6-flash"
    # Gemini 3 uses thinking_level="MINIMAL" (huge 5x speedup); Gemini 2.5 uses thinking_budget=0
    think_cfg = {"thinking_level": "MINIMAL"} if "gemini-3" in fast_model else {"thinking_budget": 0}
    gen_config: Dict[str, Any] = {
        "response_mime_type": "application/json",
        "temperature": 0.15,
        "thinking_config": think_cfg,
    }
    last_exc = None
    for parse_try in range(2):
        try:
            try:
                response, _used_model = generate_fn(
                    client,
                    fast_model,
                    [media_part, prompt],
                    config=gen_config,
                    max_retries=1,
                    progress_callback=(lambda msg: progress_cb(42, msg)) if progress_cb else None,
                )
            except Exception as inner_exc:
                err_low = str(inner_exc).lower()
                # Only retry without thinking_config if the API specifically rejected thinking_config
                if "thinking" in err_low and "thinking_config" in gen_config:
                    gen_config.pop("thinking_config", None)
                    response, _used_model = generate_fn(
                        client,
                        fast_model,
                        [media_part, prompt],
                        config=gen_config,
                        max_retries=1,
                        progress_callback=(lambda msg: progress_cb(42, msg)) if progress_cb else None,
                    )
                else:
                    raise

            raw_text = getattr(response, "text", "") or ""
            parsed = json.loads(_clean_json_text(raw_text))
            detected = str(parsed.get("detected_language") or source_lang or "auto")
            title = str(parsed.get("title") or "Translated Video").strip()
            local_segs = _normalize_segments(parsed.get("segments", []), chunk_dur)

            shifted: List[Dict[str, Any]] = []
            for s in local_segs:
                item = dict(s)
                item["start"] = round(s["start"] + offset_sec, 2)
                item["end"] = round(s["end"] + offset_sec, 2)
                shifted.append(item)
            return detected, title, shifted
        except Exception as exc:
            last_exc = exc
            logger.warning(f"Chunk at {offset_sec:.1f}s attempt {parse_try + 1} failed: {exc}")
            # Fail fast on quota/429/404 instead of retrying the same chunk
            err_l = str(exc).lower()
            if any(k in err_l for k in ("429", "resource_exhausted", "quota", "404", "not_found")):
                break
    raise last_exc if last_exc else RuntimeError("Chunk transcription failed")


def transcribe_and_translate_with_gemini(
    audio_path: str,
    source_lang: str,
    target_lang: str,
    duration_sec: float,
    client: Any,
    model: str,
    generate_fn: Callable,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    speaking_style: str = "natural",
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """
    Use Gemini multimodal audio understanding in parallel <=50s chunks so timestamps stay
    millisecond-accurate (zero drift, zero missing speech gaps) and 3x-5x faster on long videos.
    """
    target_info = SUPPORTED_LANGUAGES.get(target_lang, SUPPORTED_LANGUAGES["km"])
    ffmpeg = get_ffmpeg_exe()

    if progress_cb:
        progress_cb(25, "Preparing audio chunks for precision AI sync & translation...")

    # Short clips (<= 55s): process in a single fast inline call
    if not duration_sec or duration_sec <= 55.0:
        audio_bytes = Path(audio_path).read_bytes()
        if progress_cb:
            progress_cb(35, f"AI is transcribing & translating to {target_info['name']}...")
        detected, title, segments = _transcribe_chunk_gemini(
            chunk_bytes=audio_bytes,
            chunk_dur=duration_sec or 55.0,
            offset_sec=0.0,
            source_lang=source_lang,
            target_lang=target_lang,
            speaking_style=speaking_style,
            client=client,
            model=model,
            generate_fn=generate_fn,
            progress_cb=progress_cb,
        )
        if not segments:
            raise ValueError("Gemini returned 0 speech segments")
        return detected, title, segments

    # Longer videos (> 65s): split into 60s chunks and process up to 4 in parallel!
    chunk_len = 60.0
    chunk_specs: List[Tuple[int, float, float]] = []
    pos = 0.0
    idx = 0
    while pos < duration_sec - 0.5:
        dur = min(chunk_len, duration_sec - pos)
        chunk_specs.append((idx, pos, dur))
        pos += chunk_len
        idx += 1

    total_chunks = len(chunk_specs)
    if progress_cb:
        progress_cb(30, f"Transcribing & translating {total_chunks} synced chunks to {target_info['name']}...")

    from concurrent.futures import ThreadPoolExecutor, as_completed

    with tempfile.TemporaryDirectory(prefix="vid_trans_chunks_") as tmpdir:
        tmp_path = Path(tmpdir)
        chunk_files: List[Tuple[int, float, float, bytes]] = []

        for c_idx, c_start, c_dur in chunk_specs:
            c_file = tmp_path / f"chunk_{c_idx:03d}.mp3"
            cmd = [
                ffmpeg, "-y",
                "-ss", f"{c_start:.3f}",
                "-t", f"{c_dur:.3f}",
                "-i", str(audio_path),
                "-ac", "1", "-ar", "16000", "-b:a", "32k",
                str(c_file),
            ]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
            if proc.returncode == 0 and c_file.exists() and c_file.stat().st_size > 200:
                chunk_files.append((c_idx, c_start, c_dur, c_file.read_bytes()))

        chunk_results: Dict[int, Tuple[str, str, List[Dict[str, Any]]]] = {}
        done_chunks = 0

        def _worker(spec):
            c_idx, c_start, c_dur, c_bytes = spec
            return c_idx, _transcribe_chunk_gemini(
                chunk_bytes=c_bytes,
                chunk_dur=c_dur,
                offset_sec=c_start,
                source_lang=source_lang,
                target_lang=target_lang,
                speaking_style=speaking_style,
                client=client,
                model=model,
                generate_fn=generate_fn,
                progress_cb=None,
            )

        with ThreadPoolExecutor(max_workers=min(4, len(chunk_files) or 1)) as pool:
            futures = [pool.submit(_worker, spec) for spec in chunk_files]
            for fut in as_completed(futures):
                c_idx, res_tuple = fut.result()
                chunk_results[c_idx] = res_tuple
                done_chunks += 1
                if progress_cb:
                    pct = 32 + int((done_chunks / max(1, total_chunks)) * 22)
                    progress_cb(pct, f"Translated synced chunk {done_chunks}/{total_chunks} to {target_info['name']}...")

    all_segments: List[Dict[str, Any]] = []
    detected_final = source_lang
    title_final = "Translated Video"
    for c_idx in sorted(chunk_results.keys()):
        det, ttl, segs = chunk_results[c_idx]
        if c_idx == 0:
            if det:
                detected_final = det
            if ttl:
                title_final = ttl
        all_segments.extend(segs)

    final_segments = _normalize_segments(all_segments, duration_sec)
    if not final_segments:
        raise ValueError("Gemini returned 0 speech segments across all chunks")
    return detected_final, title_final, final_segments


def _translate_texts_gtx_batch(texts: List[str], target_code: str, source_code: str = "auto") -> Optional[List[str]]:
    """Fast batched translation via translate.googleapis.com (10 lines per request, avoids deep-translator 429)."""
    import time as _time
    import requests

    out: List[str] = []
    batch_size = 10
    sep = "\n"
    for i in range(0, len(texts), batch_size):
        batch = [t.replace("\n", " ").strip() for t in texts[i : i + batch_size]]
        joined = sep.join(batch)
        try:
            r = requests.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": source_code or "auto", "tl": target_code, "dt": "t", "q": joined},
                timeout=15,
            )
            if r.status_code != 200:
                return None
            data = r.json()
            translated_full = "".join(part[0] for part in (data[0] or []) if part and part[0])
            lines = [ln.strip() for ln in translated_full.split("\n")]
            if len(lines) == len(batch):
                out.extend(lines)
            else:
                # Line count shifted; translate individually with light pacing
                for single in batch:
                    rs = requests.get(
                        "https://translate.googleapis.com/translate_a/single",
                        params={"client": "gtx", "sl": source_code or "auto", "tl": target_code, "dt": "t", "q": single},
                        timeout=12,
                    )
                    if rs.status_code == 200:
                        d2 = rs.json()
                        out.append("".join(p[0] for p in (d2[0] or []) if p and p[0]).strip() or single)
                    else:
                        return None
                    _time.sleep(0.15)
            _time.sleep(0.25)
        except Exception as e:
            logger.warning(f"GTX batch translate failed: {e}")
            return None
    return out


def _translate_text_mymemory(text: str, source_lang: str, target_code: str) -> Optional[str]:
    """Fallback free translation via MyMemory API when Google Translate is rate-limited."""
    import requests
    src = source_lang if (source_lang and source_lang != "auto") else "en"
    try:
        r = requests.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text[:490], "langpair": f"{src}|{target_code}"},
            timeout=12,
        )
        if r.status_code == 200:
            tr = (r.json().get("responseData") or {}).get("translatedText") or ""
            if tr and "MYMEMORY WARNING" not in tr.upper():
                return tr.strip()
    except Exception:
        pass
    return None


def _translate_items_resilient(
    raw_items: List[Dict[str, Any]],
    detected_lang: str,
    target_lang: str,
    speaking_style: str = "natural",
    client: Any = None,
    model: str = "gemini-3.6-flash",
    generate_fn: Optional[Callable] = None,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> List[Dict[str, Any]]:
    """
    Translate Whisper-transcribed segments using a 3-tier resilient cascade:
      1) Gemini text-only batch translation (fast, Cambodian cultural style)
      2) Google GTX batched HTTP API (10 lines/req, no 429)
      3) MyMemory API fallback
    """
    target_info = SUPPORTED_LANGUAGES.get(target_lang, SUPPORTED_LANGUAGES["km"])
    target_code = target_info["google_code"]
    texts = [item["source_text"] for item in raw_items]

    # Tier 1: Fast Gemini text-only batch translation (preserves Cambodian cultural style!)
    if client is not None and generate_fn is not None:
        try:
            if progress_cb:
                progress_cb(44, f"Translating {len(raw_items)} lines into natural {target_info['name']}...")
            style_cfg = SPEAKING_STYLES.get(speaking_style, SPEAKING_STYLES["natural"])
            style_guidance = style_cfg["km_prompt"] if target_lang == "km" else style_cfg["general_prompt"]
            numbered = [{"id": i + 1, "dur": round(it["end"] - it["start"], 1), "text": it["source_text"]} for i, it in enumerate(raw_items)]
            prompt = (
                f"Translate every item in this JSON array into natural spoken {target_info['name']} ({target_info['native']}).\n"
                f"{style_guidance}\n"
                f"Keep each translation concise to fit its 'dur' seconds. Return ONLY JSON: "
                f'{{"translations": ["translated line 1", "translated line 2", ...]}} with EXACTLY {len(raw_items)} strings.\n\n'
                f"{json.dumps(numbered, ensure_ascii=False)}"
            )
            think_cfg = {"thinking_level": "MINIMAL"} if "gemini-3" in (model or "") else {"thinking_budget": 0}
            resp, _ = generate_fn(
                client,
                model or "gemini-3.6-flash",
                prompt,
                config={"response_mime_type": "application/json", "temperature": 0.2, "thinking_config": think_cfg},
                max_retries=1,
            )
            parsed = json.loads(_clean_json_text(getattr(resp, "text", "") or ""))
            tr_list = parsed.get("translations") if isinstance(parsed, dict) else None
            if isinstance(tr_list, list) and len(tr_list) == len(raw_items):
                for item, tr_txt in zip(raw_items, tr_list):
                    item["translated_text"] = str(tr_txt or item["source_text"]).strip()
                return raw_items
        except Exception as e:
            logger.warning(f"Gemini text-only translation fallback note: {e}")

    # Tier 2: Fast batched Google GTX API
    if progress_cb:
        progress_cb(46, f"Translating {len(raw_items)} segments to {target_info['name']}...")
    gtx_res = _translate_texts_gtx_batch(texts, target_code=target_code, source_code=detected_lang or "auto")
    if gtx_res and len(gtx_res) == len(raw_items):
        for item, tr_txt in zip(raw_items, gtx_res):
            item["translated_text"] = tr_txt or item["source_text"]
        return raw_items

    # Tier 3: MyMemory API fallback
    for item in raw_items:
        tr = _translate_text_mymemory(item["source_text"], detected_lang, target_code)
        item["translated_text"] = tr or item["source_text"]
    return raw_items


_WHISPER_MODEL_CACHE: Dict[str, Any] = {}


def transcribe_and_translate_fallback(
    audio_path: str,
    source_lang: str,
    target_lang: str,
    duration_sec: float,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    speaking_style: str = "natural",
    client: Any = None,
    model: str = "gemini-3.6-flash",
    generate_fn: Optional[Callable] = None,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """Local faster-whisper transcription + fast batch translation (caches Whisper model in memory)."""
    import numpy as np
    from faster_whisper import WhisperModel

    if progress_cb:
        progress_cb(28, "Transcribing locally with Whisper AI...")

    # Decode audio via FFmpeg directly to 16kHz mono float32 numpy array (bypasses PyAV av.open metadata_errors bug)
    ffmpeg = get_ffmpeg_exe()
    proc = subprocess.run(
        [
            ffmpeg, "-y", "-i", str(audio_path),
            "-f", "f32le", "-acodec", "pcm_f32le",
            "-ac", "1", "-ar", "16000", "pipe:1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"Failed to decode audio for Whisper fallback: {(proc.stderr or b'').decode('utf-8', errors='ignore')[-250:]}")
    audio_np = np.frombuffer(proc.stdout, dtype=np.float32)

    whisper_model = _WHISPER_MODEL_CACHE.get("base_int8")
    if whisper_model is None:
        whisper_model = WhisperModel("base", device="cpu", compute_type="int8")
        _WHISPER_MODEL_CACHE["base_int8"] = whisper_model
    lang_arg = None if source_lang == "auto" else source_lang
    seg_iter, info = whisper_model.transcribe(audio_np, language=lang_arg, vad_filter=True, beam_size=1)
    detected = getattr(info, "language", source_lang) or "auto"

    raw_items = []
    for s in seg_iter:
        txt = (s.text or "").strip()
        if txt:
            raw_items.append({"start": s.start, "end": s.end, "source_text": txt})

    if not raw_items:
        raise RuntimeError("No speech detected in this video.")

    # Skip Gemini text-only tier here since fallback was triggered by Gemini unavailability/quota; go straight to fast GTX batch
    raw_items = _translate_items_resilient(
        raw_items=raw_items,
        detected_lang=detected,
        target_lang=target_lang,
        speaking_style=speaking_style,
        client=None,
        model=model,
        generate_fn=generate_fn,
        progress_cb=progress_cb,
    )

    segments = _normalize_segments(raw_items, duration_sec)
    return detected, "Translated Video", segments


def _rate_to_edge_str(speed: float) -> str:
    pct = int(round((float(speed) - 1.0) * 100))
    pct = max(-40, min(60, pct))
    return f"{pct:+d}%"


def _decode_to_wav_ffmpeg(
    in_path: str,
    out_wav_path: str,
    atempo: Optional[float] = None,
    trim_silence: bool = True,
    voice_age: str = "adult",
) -> str:
    """Decode audio (trimming leading silence, applying optional age pitch/formant shaping & atempo) to 44.1kHz stereo PCM WAV."""
    ffmpeg = get_ffmpeg_exe()
    cmd = [ffmpeg, "-y", "-i", str(in_path)]
    filters: List[str] = []
    if trim_silence:
        filters.append("silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB")

    age_cfg = VOICE_AGE_PROFILES.get(voice_age, VOICE_AGE_PROFILES["adult"])
    age_pitch = float(age_cfg.get("pitch", 1.0))
    age_tempo = float(age_cfg.get("tempo", 1.0))
    age_eq = age_cfg.get("eq", "")

    combined_tempo = age_tempo * (float(atempo) if atempo is not None else 1.0)
    combined_tempo = max(0.80, min(1.28, combined_tempo))

    if abs(age_pitch - 1.0) > 0.01:
        # Use librubberband for clean, natural pitch + tempo shaping
        filters.append(f"rubberband=pitch={age_pitch:.3f}:tempo={combined_tempo:.3f}")
    elif abs(combined_tempo - 1.0) > 0.01:
        filters.append(f"atempo={combined_tempo:.3f}")

    if age_eq:
        filters.append(age_eq)

    if filters:
        cmd += ["-filter:a", ",".join(filters)]
    cmd += ["-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav_path)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
    if proc.returncode != 0 or not os.path.exists(out_wav_path):
        # Fallback without rubberband in case a non-macOS FFmpeg build lacks librubberband
        fallback_filters = [f for f in filters if not f.startswith("rubberband=")]
        if abs(combined_tempo - 1.0) > 0.01:
            fallback_filters.append(f"atempo={combined_tempo:.3f}")
        cmd_fb = [ffmpeg, "-y", "-i", str(in_path)]
        if fallback_filters:
            cmd_fb += ["-filter:a", ",".join(fallback_filters)]
        cmd_fb += ["-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav_path)]
        proc2 = subprocess.run(cmd_fb, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
        if proc2.returncode != 0 or not os.path.exists(out_wav_path):
            raise RuntimeError(f"FFmpeg decode to WAV failed: {(proc2.stderr or '')[-300:]}")
    return out_wav_path


async def _generate_edge_clips_async(
    segments: List[Dict[str, Any]],
    lang_voices: Dict[str, str],
    voice_gender: str,
    rate_str: str,
    pitch_str: str,
    work_dir: Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> List[Optional[Path]]:
    import edge_tts

    # Concurrency 3 avoids Microsoft Edge TTS 1006 burst rate-limiting while staying fast
    sem = asyncio.Semaphore(3)
    total = len(segments)
    results: List[Optional[Path]] = [None] * total
    completed = 0

    async def synth_one(idx: int, seg: Dict[str, Any]):
        nonlocal completed
        text = (seg.get("translated_text") or "").strip()
        if not text:
            return
        if voice_gender == "auto":
            seg_spk = str(seg.get("speaker") or "female").strip().lower()
            primary_voice = lang_voices["male"] if seg_spk == "male" else lang_voices["female"]
            alt_voice = lang_voices["female"] if seg_spk == "male" else lang_voices["male"]
        else:
            primary_voice = lang_voices.get(voice_gender, lang_voices["female"])
            alt_voice = lang_voices["male"] if primary_voice == lang_voices["female"] else lang_voices["female"]

        out_path = work_dir / f"seg_{idx:04d}.mp3"
        # Tiny stagger prevents simultaneous burst handshakes that trigger Edge TTS 1006
        await asyncio.sleep((idx % 3) * 0.08)
        async with sem:
            for attempt in range(6):
                use_voice = primary_voice if attempt < 4 else alt_voice
                try:
                    comm = edge_tts.Communicate(text=text, voice=use_voice, rate=rate_str, pitch=pitch_str)
                    await asyncio.wait_for(comm.save(str(out_path)), timeout=20.0)
                    if out_path.exists() and out_path.stat().st_size > 200:
                        results[idx] = out_path
                        break
                except Exception as e:
                    logger.warning(f"Edge TTS segment {idx} attempt {attempt + 1} failed: {e}")
                    await asyncio.sleep(0.5 * (attempt + 1))
        completed += 1
        if progress_cb and total > 0:
            pct = 58 + int((completed / total) * 20)
            progress_cb(pct, f"Synthesizing AI voice ({completed}/{total})...")

    await asyncio.gather(*(synth_one(i, s) for i, s in enumerate(segments)))
    return results


def _group_segments_for_voxcpm(
    segments: List[Dict[str, Any]],
    voice_gender: str,
    voice_age: str,
    max_span_sec: float = 11.0,
    max_gap_sec: float = 0.65,
    max_chars: int = 220,
) -> List[Dict[str, Any]]:
    """
    Merge adjacent short segments from the same speaker/age into natural spoken turns
    so VoxCPM 2 makes ~3x fewer GPU calls while keeping accurate turn start/end timing.
    """
    groups: List[Dict[str, Any]] = []
    for seg in segments:
        text = (seg.get("translated_text") or "").strip()
        if not text:
            continue
        spk = (seg.get("speaker") or "female").lower() if voice_gender == "auto" else voice_gender
        age = (seg.get("age") or "adult").lower() if voice_age == "auto" else voice_age
        start = float(seg.get("start") or 0.0)
        end = float(seg.get("end") or start + 1.0)

        if groups:
            prev = groups[-1]
            gap = start - prev["end"]
            combined_span = end - prev["start"]
            combined_text = prev["translated_text"] + " " + text
            if (
                prev["speaker"] == spk
                and prev["age"] == age
                and gap <= max_gap_sec
                and combined_span <= max_span_sec
                and len(combined_text) <= max_chars
            ):
                prev["end"] = end
                prev["translated_text"] = combined_text
                continue

        groups.append({
            "start": start,
            "end": end,
            "speaker": spk,
            "age": age,
            "translated_text": text,
        })
    return groups


def _generate_voxcpm_clips(
    segments: List[Dict[str, Any]],
    voice_gender: str,
    voice_age: str,
    speed: float,
    work_dir: Path,
    voxcpm_engine: Any,
    ref_audio_path: Optional[str] = None,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Tuple[List[Optional[Path]], bool]:
    """
    Generate ultra-natural human-like Khmer/multilingual clips via VoxCPM 2 (Voice Design or Voice Cloning).
    Returns (clip_paths, used_voxcpm_flag). If VoxCPM 2 is unreachable, returns ([], False) so caller falls back cleanly.
    """
    health = voxcpm_engine.check_health()
    if not health.get("ready"):
        return [], False

    total = len(segments)
    results: List[Optional[Path]] = [None] * total
    succeeded = 0

    for idx, seg in enumerate(segments):
        text = (seg.get("translated_text") or "").strip()
        if not text:
            continue
        seg_spk = (seg.get("speaker") or "female").lower() if voice_gender == "auto" else voice_gender
        seg_age = (seg.get("age") or "adult").lower() if voice_age == "auto" else voice_age
        age_cfg = VOICE_AGE_PROFILES.get(seg_age, VOICE_AGE_PROFILES["adult"])
        v_key = "voxcpm-male" if seg_spk == "male" else "voxcpm-female"
        v_prompt = age_cfg["voxcpm_male"] if seg_spk == "male" else age_cfg["voxcpm_female"]

        out_path = work_dir / f"seg_{idx:04d}.mp3"
        ok, out_p, err = voxcpm_engine.generate(
            text=text,
            voice="voxcpm-clone" if (ref_audio_path and os.path.exists(ref_audio_path)) else v_key,
            prompt=v_prompt,
            ref_audio_path=ref_audio_path,
            speed=speed,
            output_file=out_path,
            allow_fallback=False,
        )
        if ok and out_p and Path(out_p).exists():
            results[idx] = Path(out_p)
            succeeded += 1
        elif idx == 0 and succeeded == 0:
            # First segment failed — abort VoxCPM immediately and let caller fall back to Edge TTS
            logger.warning(f"VoxCPM 2 first segment failed ({err}), falling back to Edge TTS.")
            return [], False

        if progress_cb and total > 0:
            pct = 58 + int(((idx + 1) / total) * 20)
            progress_cb(pct, f"VoxCPM 2 synthesizing human voice ({idx + 1}/{total})...")

    return results, succeeded > 0


def synthesize_dubbed_track(
    segments: List[Dict[str, Any]],
    total_duration_sec: float,
    target_lang: str,
    voice_gender: str,
    speed: float,
    out_mp3_path: str,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    speaking_style: str = "natural",
    studio_master: bool = True,
    voice_age: str = "auto",
    tts_engine: str = "edge-tts",
    voxcpm_engine: Any = None,
    ref_audio_path: Optional[str] = None,
) -> str:
    """
    Generate multi-language / multi-speaker / multi-age neural voiceover clips and assemble a synced master audio track.
    Supports Edge TTS (with rubberband Child/Adult/Elder vocal shaping) and VoxCPM 2 (Voice Design + Voice Cloning).
    """
    AudioSegment = configure_pydub()
    ffmpeg = get_ffmpeg_exe()
    lang_voices = EDGE_VOICES.get(target_lang, EDGE_VOICES["km"])
    style_cfg = SPEAKING_STYLES.get(speaking_style, SPEAKING_STYLES["natural"])
    pitch_str = style_cfg.get("pitch", "+0Hz")
    rate_str = _rate_to_edge_str(speed)

    with tempfile.TemporaryDirectory(prefix="vid_trans_tts_") as tmpdir:
        work_dir = Path(tmpdir)
        clip_paths: List[Optional[Path]] = []
        active_segments: List[Dict[str, Any]] = segments
        used_voxcpm = False

        # Option A: VoxCPM 2 (if user selected voxcpm2 and server/local engine is available)
        if tts_engine == "voxcpm2" and voxcpm_engine is not None:
            vox_groups = _group_segments_for_voxcpm(segments, voice_gender, voice_age)
            if progress_cb:
                progress_cb(
                    56,
                    f"Connecting to VoxCPM 2 ({len(vox_groups)} grouped turns from {len(segments)} lines)...",
                )
            clip_paths, used_voxcpm = _generate_voxcpm_clips(
                segments=vox_groups,
                voice_gender=voice_gender,
                voice_age=voice_age,
                speed=speed,
                work_dir=work_dir,
                voxcpm_engine=voxcpm_engine,
                ref_audio_path=ref_audio_path,
                progress_cb=progress_cb,
            )
            if used_voxcpm:
                active_segments = vox_groups

        # Option B: Edge TTS (default or automatic fallback when VoxCPM 2 is offline)
        if not used_voxcpm:
            # Group tiny adjacent same-speaker segments so Edge TTS makes ~3x fewer requests (avoids Microsoft 1006 rate-limit storms)
            active_segments = (
                _group_segments_for_voxcpm(segments, voice_gender, voice_age, max_span_sec=10.0, max_gap_sec=0.55, max_chars=200)
                if len(segments) > 20
                else segments
            )
            if progress_cb:
                if tts_engine == "voxcpm2":
                    progress_cb(56, f"VoxCPM 2 offline — using Edge TTS ({len(active_segments)} voice turns)...")
                elif voice_gender == "auto":
                    progress_cb(56, f"Generating multi-speaker AI voice ({len(active_segments)} turns)...")
                else:
                    voice_name = lang_voices.get(voice_gender, lang_voices["female"])
                    progress_cb(56, f"Generating AI dubbed voice ({voice_name}, {len(active_segments)} turns)...")

            loop = asyncio.new_event_loop()
            try:
                asyncio.set_event_loop(loop)
                clip_paths = loop.run_until_complete(
                    _generate_edge_clips_async(active_segments, lang_voices, voice_gender, rate_str, pitch_str, work_dir, progress_cb)
                )
            finally:
                loop.close()

        last_end = max((s["end"] for s in active_segments), default=0.0)
        canvas_sec = max(total_duration_sec or 0.0, last_end + 0.5, 1.0)
        canvas = AudioSegment.silent(duration=int(canvas_sec * 1000), frame_rate=44100).set_channels(2)

        # Parallel decode all synthesized clips to PCM WAV (with age pitch/EQ shaping when using Edge TTS)
        from concurrent.futures import ThreadPoolExecutor

        def _seg_age(seg: Dict[str, Any]) -> str:
            if used_voxcpm:
                return "adult"  # VoxCPM already generated the target age natively via voice prompt/clone
            return str(seg.get("age") or "adult").lower() if voice_age == "auto" else voice_age

        def _decode_job(item):
            idx_i, cp = item
            if not cp or not cp.exists():
                return idx_i, None
            wp = work_dir / f"seg_{idx_i:04d}.wav"
            try:
                _decode_to_wav_ffmpeg(str(cp), str(wp), voice_age=_seg_age(active_segments[idx_i]))
                return idx_i, wp
            except Exception as e:
                logger.warning(f"Failed to decode segment {idx_i}: {e}")
                return idx_i, None

        decoded_wavs: Dict[int, Optional[Path]] = {}
        with ThreadPoolExecutor(max_workers=4) as pool:
            for idx_i, wp in pool.map(_decode_job, enumerate(clip_paths)):
                decoded_wavs[idx_i] = wp

        cursor_ms = 0
        mixed_count = 0
        for idx, seg in enumerate(active_segments):
            clip_path = clip_paths[idx]
            wav_path = decoded_wavs.get(idx)
            if not clip_path or not wav_path or not wav_path.exists():
                continue

            start_ms = max(int(seg["start"] * 1000), cursor_ms)
            next_start_ms = (
                int(active_segments[idx + 1]["start"] * 1000)
                if idx + 1 < len(active_segments)
                else int(canvas_sec * 1000)
            )
            slot_ms = max(600, next_start_ms - start_ms - 60)

            try:
                audio = AudioSegment.from_wav(str(wav_path))
                # Gentle pacing fit (max 1.22x so voice stays natural, never chipmunk-fast)
                if len(audio) > slot_ms and slot_ms > 500:
                    ratio = min(1.22, len(audio) / float(slot_ms))
                    if ratio > 1.04:
                        fast_wav = work_dir / f"seg_{idx:04d}_fast.wav"
                        _decode_to_wav_ffmpeg(
                            str(clip_path), str(fast_wav), atempo=ratio, trim_silence=True, voice_age=_seg_age(seg)
                        )
                        audio = AudioSegment.from_wav(str(fast_wav))

                # Anchor tightly to the character's true start timestamp (never drift > 350ms late)
                target_start_ms = int(seg["start"] * 1000)
                if start_ms > target_start_ms + 350:
                    start_ms = target_start_ms + 120

                needed_len = start_ms + len(audio) + 150
                if needed_len > len(canvas):
                    canvas += AudioSegment.silent(duration=needed_len - len(canvas), frame_rate=44100).set_channels(2)

                canvas = canvas.overlay(audio, position=start_ms)
                cursor_ms = start_ms + len(audio) + 30
                mixed_count += 1
            except Exception as e:
                logger.warning(f"Failed to mix dubbed segment {idx}: {e}")

        if mixed_count == 0 and segments:
            raise RuntimeError("AI voice dubbing produced 0 audio clips. Please retry.")

        # Trim back to original video duration if slightly padded
        if total_duration_sec and len(canvas) > int((total_duration_sec + 1.5) * 1000):
            canvas = canvas[: int((total_duration_sec + 0.5) * 1000)]

        master_wav = work_dir / "master_dub.wav"
        canvas.export(str(master_wav), format="wav")

        if studio_master:
            if progress_cb:
                progress_cb(80, "Applying Studio Voice Warmth mastering...")
            cmd_encode = [
                ffmpeg, "-y",
                "-i", str(master_wav),
                "-af", STUDIO_WARMTH_FILTER,
                "-c:a", "libmp3lame",
                "-b:a", "192k",
                str(out_mp3_path),
            ]
            proc = subprocess.run(cmd_encode, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
            if proc.returncode == 0 and os.path.exists(out_mp3_path) and os.path.getsize(out_mp3_path) > 500:
                return out_mp3_path
            logger.warning(f"Studio warmth mastering failed, falling back to standard encode: {(proc.stderr or '')[-200:]}")

        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(master_wav), "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=180,
        )
        if proc.returncode != 0 or not os.path.exists(out_mp3_path):
            raise RuntimeError(f"Failed to encode dubbed MP3: {(proc.stderr or '')[-300:]}")

    return out_mp3_path


def write_subtitle_files(
    segments: List[Dict[str, Any]],
    srt_path: Path,
    vtt_path: Path,
    dual: bool = False,
) -> Tuple[Path, Path]:
    """Write SRT and WebVTT subtitle files."""
    srt_lines: List[str] = []
    vtt_lines: List[str] = ["WEBVTT\n"]

    for idx, seg in enumerate(segments, start=1):
        tr = (seg.get("translated_text") or "").strip()
        src = (seg.get("source_text") or "").strip()
        body = f"{tr}\n{src}" if (dual and src and src != tr) else (tr or src)

        srt_lines.append(
            f"{idx}\n{format_srt_ts(seg['start'])} --> {format_srt_ts(seg['end'])}\n{body}\n"
        )
        vtt_lines.append(
            f"{idx}\n{format_vtt_ts(seg['start'])} --> {format_vtt_ts(seg['end'])}\n{body}\n"
        )

    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    vtt_path.write_text("\n".join(vtt_lines), encoding="utf-8")
    return srt_path, vtt_path


def _probe_audio_info(video_path: str) -> Tuple[bool, bool]:
    """
    Check if source video has an audio stream and whether it contains stereo side-channel BGM/SFX.
    Returns (has_audio, has_stereo_bgm).
    """
    ffmpeg = get_ffmpeg_exe()
    try:
        res = subprocess.run([ffmpeg, "-i", str(video_path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
        err = res.stderr or ""
        am = re.search(r"Stream #0:\d+.*Audio:.*", err)
        if not am:
            return False, False
        is_stereo = "stereo" in am.group(0).lower() or "5.1" in am.group(0).lower()
        if not is_stereo:
            return True, False

        # Quick 20s sample of the stereo difference (L - R) to verify real stereo music/SFX exists
        vd = subprocess.run(
            [
                ffmpeg, "-t", "20", "-i", str(video_path),
                "-af", "pan=stereo|c0=c0-c1|c1=c1-c0,volumedetect",
                "-f", "null", "-",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", vd.stderr or "")
        if m and float(m.group(1)) > -35.0:
            return True, True
        return True, False
    except Exception:
        return True, False


def _build_audio_mix_filter(audio_mix_mode: str, has_audio: bool, has_stereo_bgm: bool) -> Optional[str]:
    """
    Build FFmpeg filter_complex to preserve background music/SFX while replacing only the speaker.
    Input 0 = source video, Input 1 = dubbed AI voice. Outputs [aout].
    """
    if not has_audio or audio_mix_mode == "mute_original":
        return None

    if audio_mix_mode == "duck_original":
        # Voiceover style: keep original ambience softly, duck cleanly when AI translator speaks
        return (
            "[0:a]volume=0.25[orig_soft];"
            "[1:a]asplit=2[dub_sc][dub_mix];"
            "[orig_soft][dub_sc]sidechaincompress=threshold=0.025:ratio=5:attack=25:release=320:makeup=1[bg_ducked];"
            "[bg_ducked][dub_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
        )

    # Default: "keep_bgm" — cancel center-panned original voice while preserving BGM, bass & SFX
    if has_stereo_bgm:
        return (
            "[0:a]asplit=2[orig_side][orig_bass];"
            "[orig_side]pan=stereo|c0=c0-c1|c1=c1-c0,highpass=f=150,volume=0.85[side];"
            "[orig_bass]lowpass=f=160,volume=0.55[bass];"
            "[side][bass]amix=inputs=2:duration=first:normalize=0,volume=0.78[bgm_raw];"
            "[1:a]asplit=2[dub_sc][dub_mix];"
            "[bgm_raw][dub_sc]sidechaincompress=threshold=0.03:ratio=6:attack=25:release=350:makeup=1[bgm_ducked];"
            "[bgm_ducked][dub_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
        )

    # Mono fallback: notch out human vocal band (300-3400Hz) + sidechain ducking under AI translator
    return (
        "[0:a]equalizer=f=1100:t=q:w=0.6:g=-14,equalizer=f=2400:t=q:w=0.8:g=-12,volume=0.45[bgm_raw];"
        "[1:a]asplit=2[dub_sc][dub_mix];"
        "[bgm_raw][dub_sc]sidechaincompress=threshold=0.025:ratio=7:attack=20:release=350:makeup=1[bgm_ducked];"
        "[bgm_ducked][dub_mix]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"
    )


def render_translated_video(
    source_video_path: str,
    dubbed_audio_path: str,
    out_mp4_path: str,
    srt_path: Optional[Path] = None,
    burn_subtitles: bool = False,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    audio_mix_mode: str = "keep_bgm",
) -> Tuple[str, bool]:
    """
    Mix AI dubbed voice with original video (keeping BGM/SFX by default via vocal cancellation + sidechain ducking,
    or muting original completely) and export crisp MP4.
    Optionally burns subtitles into video frames using libass with native Khmer font support.
    Returns (out_mp4_path, subtitles_burned).
    """
    ffmpeg = get_ffmpeg_exe()
    burned = False

    has_audio, has_stereo_bgm = _probe_audio_info(source_video_path)
    mix_filter = _build_audio_mix_filter(audio_mix_mode, has_audio, has_stereo_bgm)

    if mix_filter:
        audio_map_args = ["-filter_complex", mix_filter, "-map", "0:v:0", "-map", "[aout]"]
    else:
        audio_map_args = ["-map", "0:v:0", "-map", "1:a:0"]

    if burn_subtitles and srt_path and srt_path.exists():
        if progress_cb:
            progress_cb(86, "Rendering final MP4 with burned-in subtitles & BGM...")
        escaped_srt = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        # Pick native Khmer font per OS so Khmer consonant stacking renders crisply on both macOS and Windows
        import sys
        khmer_font = "Khmer Sangam MN" if sys.platform == "darwin" else ("Leelawadee UI" if sys.platform.startswith("win") else "Noto Sans Khmer")
        style = (
            f"FontName={khmer_font},FontSize=17,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BackColour=&H90000000,BorderStyle=3,Outline=1.5,Shadow=0,MarginV=24"
        )
        vf_filter = f"subtitles='{escaped_srt}':force_style='{style}'"

        # Try macOS hardware H.264 encoder first (6 Mbps High Profile), then visually-lossless CRF 19 libx264
        for v_args in (
            ["-c:v", "h264_videotoolbox", "-profile:v", "high", "-b:v", "6000k", "-pix_fmt", "yuv420p"],
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-profile:v", "high", "-pix_fmt", "yuv420p"],
        ):
            if mix_filter:
                full_fc = f"[0:v]{vf_filter}[vout];{mix_filter}"
                map_block = ["-filter_complex", full_fc, "-map", "[vout]", "-map", "[aout]"]
            else:
                map_block = ["-vf", vf_filter, "-map", "0:v:0", "-map", "1:a:0"]

            cmd_burn = [
                ffmpeg, "-y",
                "-i", str(source_video_path),
                "-i", str(dubbed_audio_path),
                *map_block,
                *v_args,
                "-c:a", "aac",
                "-ar", "48000",
                "-ac", "2",
                "-b:a", "192k",
                "-movflags", "+faststart",
                "-shortest",
                str(out_mp4_path),
            ]
            proc = subprocess.run(cmd_burn, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600)
            if proc.returncode == 0 and os.path.exists(out_mp4_path) and os.path.getsize(out_mp4_path) > 1000:
                burned = True
                return out_mp4_path, burned
        logger.warning(f"Burn-in subtitle render failed, falling back to stream copy: {(proc.stderr or '')[-300:]}")

    if progress_cb:
        msg = "Preserving BGM/SFX & exporting final MP4..." if mix_filter else "Muting original audio & exporting final MP4..."
        progress_cb(88, msg)

    # Fast lossless stream-copy video + 48kHz stereo AAC audio
    cmd_copy = [
        ffmpeg, "-y",
        "-i", str(source_video_path),
        "-i", str(dubbed_audio_path),
        *audio_map_args,
        "-c:v", "copy",
        "-c:a", "aac",
        "-ar", "48000",
        "-ac", "2",
        "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4_path),
    ]
    proc = subprocess.run(cmd_copy, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=300)
    if proc.returncode != 0 or not os.path.exists(out_mp4_path):
        # High-quality H.264 re-encode fallback if source container codec isn't MP4-copy compatible (e.g. WebM/VP9)
        cmd_reenc = [
            ffmpeg, "-y",
            "-i", str(source_video_path),
            "-i", str(dubbed_audio_path),
            *audio_map_args,
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "19",
            "-profile:v", "high",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-ar", "48000",
            "-ac", "2",
            "-b:a", "192k",
            "-movflags", "+faststart",
            "-shortest",
            str(out_mp4_path),
        ]
        proc2 = subprocess.run(cmd_reenc, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600)
        if proc2.returncode != 0 or not os.path.exists(out_mp4_path):
            raise RuntimeError(f"Video muxing failed: {(proc2.stderr or '')[-400:]}")

    return out_mp4_path, burned
