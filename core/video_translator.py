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
        cleaned.append({
            "id": len(cleaned) + 1,
            "start": round(start, 2),
            "end": round(end, 2),
            "speaker": speaker,
            "source_text": src_txt,
            "translated_text": tr_txt or src_txt,
        })

    cleaned.sort(key=lambda s: s["start"])
    for i, item in enumerate(cleaned):
        item["id"] = i + 1
    return cleaned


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
    Use Gemini multimodal audio understanding to transcribe with exact timestamps,
    detect speaker gender per segment, and produce culturally natural dubbing translations.
    """
    target_info = SUPPORTED_LANGUAGES.get(target_lang, SUPPORTED_LANGUAGES["km"])
    style_cfg = SPEAKING_STYLES.get(speaking_style, SPEAKING_STYLES["natural"])
    style_guidance = style_cfg["km_prompt"] if target_lang == "km" else style_cfg["general_prompt"]

    src_desc = (
        "auto-detect the spoken language"
        if source_lang == "auto"
        else f"the spoken language is {SUPPORTED_LANGUAGES.get(source_lang, {}).get('name', source_lang)}"
    )

    if progress_cb:
        progress_cb(25, "Preparing audio for fast AI transcription & translation...")

    uploaded = None
    try:
        audio_bytes = Path(audio_path).read_bytes()
        # Inline audio bytes (< 15 MB) skip Files API upload/processing round-trip completely!
        if len(audio_bytes) < 15 * 1024 * 1024:
            from google.genai import types as genai_types
            media_part = genai_types.Part.from_bytes(data=audio_bytes, mime_type="audio/mpeg")
        else:
            if progress_cb:
                progress_cb(27, "Uploading large audio to Gemini AI...")
            uploaded = client.files.upload(file=str(audio_path))
            media_part = uploaded

        prompt = f"""You are a professional film & video dubbing translator specializing in natural spoken voiceover.
Listen carefully to the entire audio track (duration ~{duration_sec:.1f} seconds).
Task:
1. Transcribe every spoken sentence with accurate start and end timestamps in seconds ({src_desc}).
2. Identify the speaker's voice gender ("male" or "female") for each segment by listening to the audio voice pitch and context.
3. Translate each segment naturally into {target_info['name']} ({target_info['native']}), keeping phrasing concise and natural for spoken voice dubbing so it fits comfortably within the start-to-end duration.

{style_guidance}

4. Return ONLY valid JSON with this exact schema (no markdown, no commentary):
{{
  "detected_language": "zh|en|km|th|vi|other",
  "title": "Short descriptive title in {target_info['name']}",
  "segments": [
    {{
      "start": 0.0,
      "end": 3.4,
      "speaker": "male|female",
      "source_text": "Original spoken text",
      "translated_text": "Natural spoken translation in {target_info['name']}"
    }}
  ]
}}
Rules:
- Keep segments well-paced (typically 2s to 7s each, never overlapping).
- Every spoken part of the audio must be covered accurately from start to finish.
- Set "speaker" accurately to "male" or "female" for every segment so multi-speaker conversations get matching voices.
- Output strictly valid JSON only."""

        if progress_cb:
            progress_cb(35, f"AI is transcribing & translating to {target_info['name']}...")

        # Use configured Gemini Flash model with thinking_budget=0 for fast low-latency transcription+translation
        fast_model = model or "gemini-3.6-flash"
        gen_config: Dict[str, Any] = {
            "response_mime_type": "application/json",
            "temperature": 0.2,
            "thinking_config": {"thinking_budget": 0},
        }
        try:
            response, _used_model = generate_fn(
                client,
                fast_model,
                [media_part, prompt],
                config=gen_config,
                progress_callback=(lambda msg: progress_cb(42, msg)) if progress_cb else None,
            )
        except Exception:
            # Retry without thinking_config if an older fallback model doesn't support it
            gen_config.pop("thinking_config", None)
            response, _used_model = generate_fn(
                client,
                fast_model,
                [media_part, prompt],
                config=gen_config,
                progress_callback=(lambda msg: progress_cb(42, msg)) if progress_cb else None,
            )

        raw_text = getattr(response, "text", "") or ""
        parsed = json.loads(_clean_json_text(raw_text))
        detected = str(parsed.get("detected_language") or source_lang or "auto")
        title = str(parsed.get("title") or "Translated Video").strip()
        segments = _normalize_segments(parsed.get("segments", []), duration_sec)
        if not segments:
            raise ValueError("Gemini returned 0 speech segments")
        return detected, title, segments
    finally:
        if uploaded is not None:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass


def transcribe_and_translate_fallback(
    audio_path: str,
    source_lang: str,
    target_lang: str,
    duration_sec: float,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> Tuple[str, str, List[Dict[str, Any]]]:
    """Local faster-whisper transcription + deep-translator fallback."""
    from faster_whisper import WhisperModel
    from deep_translator import GoogleTranslator

    if progress_cb:
        progress_cb(28, "Transcribing locally with Whisper AI...")

    whisper_model = WhisperModel("base", device="cpu", compute_type="int8")
    lang_arg = None if source_lang == "auto" else source_lang
    seg_iter, info = whisper_model.transcribe(str(audio_path), language=lang_arg, vad_filter=True)
    detected = getattr(info, "language", source_lang) or "auto"

    raw_items = []
    for s in seg_iter:
        txt = (s.text or "").strip()
        if txt:
            raw_items.append({"start": s.start, "end": s.end, "source_text": txt})

    if not raw_items:
        raise RuntimeError("No speech detected in this video.")

    target_code = SUPPORTED_LANGUAGES.get(target_lang, SUPPORTED_LANGUAGES["km"])["google_code"]
    translator = GoogleTranslator(source="auto", target=target_code)

    if progress_cb:
        progress_cb(45, f"Translating {len(raw_items)} segments...")

    for item in raw_items:
        try:
            item["translated_text"] = translator.translate(item["source_text"]) or item["source_text"]
        except Exception:
            item["translated_text"] = item["source_text"]

    segments = _normalize_segments(raw_items, duration_sec)
    return detected, "Translated Video", segments


def _rate_to_edge_str(speed: float) -> str:
    pct = int(round((float(speed) - 1.0) * 100))
    pct = max(-40, min(60, pct))
    return f"{pct:+d}%"


def _decode_to_wav_ffmpeg(in_path: str, out_wav_path: str, atempo: Optional[float] = None) -> str:
    """Decode any audio file (with optional atempo speed-up) to 44.1kHz stereo PCM WAV using ffmpeg (no ffprobe needed)."""
    ffmpeg = get_ffmpeg_exe()
    cmd = [ffmpeg, "-y", "-i", str(in_path)]
    if atempo is not None and abs(float(atempo) - 1.0) > 0.01:
        factor = max(0.5, min(1.45, float(atempo)))
        cmd += ["-filter:a", f"atempo={factor:.3f}"]
    cmd += ["-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav_path)]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
    if proc.returncode != 0 or not os.path.exists(out_wav_path):
        raise RuntimeError(f"FFmpeg decode to WAV failed: {(proc.stderr or '')[-300:]}")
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

    # Concurrency 5 with short jittered backoff gives 3x faster synthesis while staying under Edge TTS rate limits
    sem = asyncio.Semaphore(5)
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
            seg_voice = lang_voices["male"] if seg_spk == "male" else lang_voices["female"]
        else:
            seg_voice = lang_voices.get(voice_gender, lang_voices["female"])

        out_path = work_dir / f"seg_{idx:04d}.mp3"
        async with sem:
            for attempt in range(4):
                try:
                    comm = edge_tts.Communicate(text=text, voice=seg_voice, rate=rate_str, pitch=pitch_str)
                    await asyncio.wait_for(comm.save(str(out_path)), timeout=20.0)
                    if out_path.exists() and out_path.stat().st_size > 200:
                        results[idx] = out_path
                        break
                except Exception as e:
                    logger.warning(f"Edge TTS segment {idx} attempt {attempt + 1} failed: {e}")
                    await asyncio.sleep(0.35 * (attempt + 1))
        completed += 1
        if progress_cb and total > 0:
            pct = 58 + int((completed / total) * 20)
            progress_cb(pct, f"Synthesizing AI voice ({completed}/{total})...")

    await asyncio.gather(*(synth_one(i, s) for i, s in enumerate(segments)))
    return results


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
) -> str:
    """
    Generate multi-language / multi-speaker neural voiceover clips and assemble a synced master audio track.
    Uses FFmpeg PCM WAV decoding + pure Python WAV loading (zero ffprobe dependency) + optional studio warmth mastering.
    """
    AudioSegment = configure_pydub()
    ffmpeg = get_ffmpeg_exe()
    lang_voices = EDGE_VOICES.get(target_lang, EDGE_VOICES["km"])
    style_cfg = SPEAKING_STYLES.get(speaking_style, SPEAKING_STYLES["natural"])
    pitch_str = style_cfg.get("pitch", "+0Hz")
    rate_str = _rate_to_edge_str(speed)

    if progress_cb:
        if voice_gender == "auto":
            progress_cb(56, f"Generating multi-speaker AI voice ({lang_voices['female']} + {lang_voices['male']})...")
        else:
            voice_name = lang_voices.get(voice_gender, lang_voices["female"])
            progress_cb(56, f"Generating AI dubbed voice ({voice_name})...")

    with tempfile.TemporaryDirectory(prefix="vid_trans_tts_") as tmpdir:
        work_dir = Path(tmpdir)
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            clip_paths = loop.run_until_complete(
                _generate_edge_clips_async(segments, lang_voices, voice_gender, rate_str, pitch_str, work_dir, progress_cb)
            )
        finally:
            loop.close()

        last_end = max((s["end"] for s in segments), default=0.0)
        canvas_sec = max(total_duration_sec or 0.0, last_end + 0.5, 1.0)
        canvas = AudioSegment.silent(duration=int(canvas_sec * 1000), frame_rate=44100).set_channels(2)

        # Parallel decode all synthesized MP3 clips to PCM WAV (4x faster than sequential FFmpeg)
        from concurrent.futures import ThreadPoolExecutor

        def _decode_job(item):
            idx_i, cp = item
            if not cp or not cp.exists():
                return idx_i, None
            wp = work_dir / f"seg_{idx_i:04d}.wav"
            try:
                _decode_to_wav_ffmpeg(str(cp), str(wp))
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
        for idx, seg in enumerate(segments):
            clip_path = clip_paths[idx]
            wav_path = decoded_wavs.get(idx)
            if not clip_path or not wav_path or not wav_path.exists():
                continue

            start_ms = max(int(seg["start"] * 1000), cursor_ms)
            next_start_ms = (
                int(segments[idx + 1]["start"] * 1000)
                if idx + 1 < len(segments)
                else int(canvas_sec * 1000)
            )
            slot_ms = max(600, next_start_ms - start_ms - 60)

            try:
                audio = AudioSegment.from_wav(str(wav_path))
                if len(audio) > slot_ms and slot_ms > 500:
                    ratio = min(1.38, len(audio) / float(slot_ms))
                    if ratio > 1.04:
                        fast_wav = work_dir / f"seg_{idx:04d}_fast.wav"
                        _decode_to_wav_ffmpeg(str(clip_path), str(fast_wav), atempo=ratio)
                        audio = AudioSegment.from_wav(str(fast_wav))

                needed_len = start_ms + len(audio) + 150
                if needed_len > len(canvas):
                    canvas += AudioSegment.silent(duration=needed_len - len(canvas), frame_rate=44100).set_channels(2)

                canvas = canvas.overlay(audio, position=start_ms)
                cursor_ms = start_ms + len(audio) + 40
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
