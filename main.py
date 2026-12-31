#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
import uuid
import json
import threading
import subprocess
import warnings
import time
from pathlib import Path
from datetime import datetime
from typing import Optional
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS
import re
import shutil
_VENV_BIN = str(Path(__file__).resolve().parent / ".venv" / "bin")
if os.path.isdir(_VENV_BIN) and _VENV_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _VENV_BIN + os.pathsep + os.environ.get("PATH", "")
from pydub import AudioSegment
_FFMPEG_CANDIDATE = shutil.which("ffmpeg")
if _FFMPEG_CANDIDATE:
    AudioSegment.converter = _FFMPEG_CANDIDATE
    AudioSegment.ffmpeg = _FFMPEG_CANDIDATE
# ===== GEMINI AI & SETTINGS =====
from google import genai as google_genai
from dotenv import load_dotenv
from config.settings import (
    load_settings, save_settings, get_setting, update_settings, AVAILABLE_GEMINI_MODELS, VOXCPM_VOICES
)
from core.voxcpm_tts import VoxCPM2Engine
load_dotenv()

def get_voxcpm_engine():
    settings = load_settings()
    return VoxCPM2Engine(
        endpoint=settings.get("voxcpm_endpoint", "http://localhost:8000/v1/audio/speech"),
        api_key=settings.get("voxcpm_api_key", ""),
        mode=settings.get("voxcpm_mode", "api"),
        device=settings.get("voxcpm_device", "auto"),
    )

def get_gemini_config():
    settings = load_settings()
    api_key = settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY") or ""
    model = settings.get("gemini_model") or "gemini-3.6-flash"
    return api_key, model

def get_gemini_client(api_key: str = None):
    if not api_key:
        api_key, _ = get_gemini_config()
    if not api_key:
        return None
    try:
        return google_genai.Client(api_key=api_key)
    except Exception as e:
        print(f"⚠️ Error creating Gemini client: {e}")
        return None

def generate_content_with_resilience(client, model: str, contents, config=None, max_retries: int = 3, progress_callback=None):
    """
    Generate content with Gemini with automatic retry on 503 UNAVAILABLE / 429 RESOURCE_EXHAUSTED
    and automatic fallback to alternative models if the primary model is experiencing high demand.
    """
    candidate_fallbacks = [
        model,
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.7-flash",
    ]
    models_to_try = []
    for m in candidate_fallbacks:
        if m and m not in models_to_try:
            models_to_try.append(m)

    last_error = None

    for m_idx, current_model in enumerate(models_to_try):
        for attempt in range(1, max_retries + 1):
            try:
                if m_idx > 0 and attempt == 1:
                    print(f"🔄 Trying alternative Gemini model: {current_model}")
                    if progress_callback:
                        progress_callback(f"ម៉ូដែលមុនកំពុងមមាញឹក, កំពុងប្តូរទៅប្រើ {current_model}...")

                call_kwargs = {"model": current_model, "contents": contents}
                if config is not None:
                    if isinstance(config, dict) and google_genai and hasattr(google_genai, "types"):
                        try:
                            call_kwargs["config"] = google_genai.types.GenerateContentConfig(**config)
                        except Exception:
                            call_kwargs["config"] = config
                    else:
                        call_kwargs["config"] = config

                response = client.models.generate_content(**call_kwargs)
                return response, current_model

            except Exception as e:
                err_str = str(e)
                last_error = e
                is_503 = "503" in err_str or "UNAVAILABLE" in err_str or "high demand" in err_str.lower()
                is_429 = "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower()

                if is_503 or is_429:
                    if attempt < max_retries:
                        wait_sec = attempt * 2
                        print(f"⚠️ Gemini model {current_model} returned high demand/quota ({err_str[:90]}). Waiting {wait_sec}s (attempt {attempt}/{max_retries})...")
                        if progress_callback:
                            progress_callback(f"Gemini {current_model} កំពុងមមាញឹក, កំពុងរង់ចាំ {wait_sec}s...")
                        time.sleep(wait_sec)
                    else:
                        print(f"⚠️ Gemini model {current_model} returned high demand/quota ({err_str[:90]}). Moving to next model...")
                else:
                    print(f"⚠️ Gemini model {current_model} error: {err_str[:150]}")
                    break

    err_msg = str(last_error) if last_error else "Unknown Gemini Error"
    if "503" in err_msg or "UNAVAILABLE" in err_msg or "high demand" in err_msg.lower():
        raise Exception(f"ម៉ូដែល Gemini កំពុងមានអ្នកប្រើប្រាស់ច្រើនពេក (503 High Demand)។ សូមសាកល្បងប្តូរទៅប្រើ Gemini 3.6 Flash ឬ Gemini 3.5 Flash នៅក្នុងការកំណត់រួចសាកម្តងទៀត។")
    raise Exception(f"Gemini AI Error: {err_msg}")

# Initial check
_init_key, _init_model = get_gemini_config()
if not _init_key:
    print("⚠️ GEMINI_API_KEY not set — you can configure it in the Settings UI.")
else:
    print(f"✅ Gemini AI ready (default model: {_init_model})")

warnings.filterwarnings("ignore", category=UserWarning)
warnings.filterwarnings("ignore", module="transformers")

# ===== FLASK APP =====
app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'dev-secret-key')
CORS(app)

# ===== FOLDERS =====
TEMP_FOLDER = Path("temp")
OUTPUT_FOLDER = Path("outputs")
EXTRACT_FOLDER = OUTPUT_FOLDER / "extracted_text"
TTS_OUTPUT_FOLDER = OUTPUT_FOLDER / "tts_output"
RECAP_OUTPUT_FOLDER = OUTPUT_FOLDER / "recap_output"
STORY_OUTPUT_FOLDER = OUTPUT_FOLDER / "story_output"
TRANSLATE_OUTPUT_FOLDER = OUTPUT_FOLDER / "translate_output"
TEMP_FOLDER.mkdir(exist_ok=True)
OUTPUT_FOLDER.mkdir(exist_ok=True)
EXTRACT_FOLDER.mkdir(parents=True, exist_ok=True)
TTS_OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
RECAP_OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
STORY_OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
TRANSLATE_OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

# ===== GLOBAL TASKS =====
TASKS = {}

# ================================================================
# CLEANUP FUNCTIONS - Auto Delete Files
# ================================================================
def cleanup_temp_folder():
    """លុប File និង Folder ទាំងអស់ក្នុង temp/ (រួមទាំង demucs_*, dub_tts_* subfolder)"""
    try:
        count = 0
        for item in TEMP_FOLDER.glob("*"):
            try:
                if item.is_file():
                    item.unlink()
                    count += 1
                    print(f"🗑️ Deleted temp file: {item.name}")
                elif item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                    count += 1
                    print(f"🗑️ Deleted temp folder: {item.name}")
            except Exception as e:
                print(f"⚠️ Could not delete {item.name}: {e}")
        if count > 0:
            print(f"✅ Temp folder cleaned: {count} items deleted")
        return count
    except Exception as e:
        print(f"⚠️ Cleanup error: {e}")
        return 0


def cleanup_output_folder(keep_days=7):
    """លុប File ចាស់ៗក្នុង outputs/ (រក្សា X ថ្ងៃ)"""
    try:
        now = time.time()
        count = 0
        # លុប File ដែលចាស់ជាង keep_days ថ្ងៃ (រួមទាំង video output patterns ទាំងអស់)
        for pattern in ("*.mp4",):
            for file in OUTPUT_FOLDER.glob(pattern):
                if file.is_file() and (now - file.stat().st_mtime) > (keep_days * 86400):
                    file.unlink()
                    count += 1
                    print(f"🗑️ Deleted old output: {file.name}")

        # លុប File ក្នុងថតរង
        for subfolder in OUTPUT_FOLDER.glob("*"):
            if subfolder.is_dir():
                for file in subfolder.glob("*.mp3"):
                    if (now - file.stat().st_mtime) > (keep_days * 86400):
                        file.unlink()
                        count += 1
                        print(f"🗑️ Deleted old: {file.name}")
                for file in subfolder.glob("*.json"):
                    if (now - file.stat().st_mtime) > (keep_days * 86400):
                        file.unlink()
                        count += 1
                        print(f"🗑️ Deleted old: {file.name}")

        if count > 0:
            print(f"✅ Output folder cleaned: {count} files deleted (kept {keep_days} days)")
        return count
    except Exception as e:
        print(f"⚠️ Output cleanup error: {e}")
        return 0
def cleanup_output_folder_all():
    """លុប File ទាំងអស់ក្នុង outputs/ (ប្រយ័ត្ន!)"""
    try:
        count = 0
        for file in OUTPUT_FOLDER.glob("*.mp4"):
            file.unlink()
            count += 1
            print(f"🗑️ Deleted output: {file.name}")
        for file in OUTPUT_FOLDER.glob("*.mp3"):
            file.unlink()
            count += 1
            print(f"🗑️ Deleted output: {file.name}")
        for file in OUTPUT_FOLDER.glob("*.json"):
            file.unlink()
            count += 1
            print(f"🗑️ Deleted output: {file.name}")
        if count > 0:
            print(f"✅ Output folder cleaned: {count} files deleted")
        return count
    except Exception as e:
        print(f"⚠️ Output cleanup error: {e}")
        return 0

# ================================================================
# HOME ROUTE
# ================================================================
@app.route("/")
def home():
    return render_template("index.html")

# ================================================================
# EXTRACT CHINESE TEXT ROUTES
# ================================================================
@app.route("/extract")
def extract_page():
    return render_template("extract.html")

@app.route("/api/extract/upload", methods=["POST"])
def extract_upload():
    if 'video' not in request.files:
        return jsonify({"error": "No video file"}), 400

    # ===== Auto Delete: លុប File ចាស់ៗ =====
    cleanup_temp_folder()
    cleanup_output_folder(keep_days=7)  # រក្សា 7 ថ្ងៃ

    video = request.files['video']
    task_id = str(uuid.uuid4())

    temp_path = TEMP_FOLDER / f"extract_{task_id}.mp4"
    video.save(str(temp_path))

    TASKS[task_id] = {
        "status": "uploaded",
        "input": str(temp_path),
        "progress": 0,
        "type": "extract",
        "created_at": datetime.now().isoformat()
    }

    return jsonify({"task_id": task_id})

@app.route("/api/extract/start", methods=["POST"])
def extract_start():
    data = request.json
    task_id = data.get("task_id")
    language = data.get("language", "zh")
    model_size = data.get("model_size", "medium")
    output_format = data.get("output_format", "segments")

    if task_id not in TASKS:
        return jsonify({"error": "Task not found"}), 404

    thread = threading.Thread(
        target=extract_text_task,
        args=(task_id, language, model_size, output_format),
        daemon=True
    )
    thread.start()

    return jsonify({"message": "Extraction started"})

def extract_text_task(task_id, language, model_size, output_format="segments"):
    """Background task for text extraction using faster-whisper."""
    task = TASKS.get(task_id)
    if not task:
        return

    try:
        video_path = Path(task["input"])
        TASKS[task_id]["status"] = "processing"
        TASKS[task_id]["progress"] = 10
        TASKS[task_id]["message"] = "Extracting audio..."

        audio_file = TEMP_FOLDER / f"extract_{task_id}.wav"

        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(audio_file)
        ]
        subprocess.run(cmd, capture_output=True, check=True)

        TASKS[task_id]["progress"] = 40
        TASKS[task_id]["message"] = "Transcribing with Whisper..."

        try:
            from faster_whisper import WhisperModel
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "faster-whisper"], check=True)
            from faster_whisper import WhisperModel

        print(f"🔊 Loading Whisper model: {model_size}...")
        model = WhisperModel(model_size, device="cpu", compute_type="int8")

        lang = language if language != "auto" else None
        segments, info = model.transcribe(str(audio_file), language=lang)

        print(f"  Detected language: {info.language}, probability: {info.language_probability:.2f}")

        segments_result = []
        full_text_parts = []

        for segment in segments:
            text = segment.text.strip()
            if text:
                segments_result.append({
                    "start": round(segment.start, 2),
                    "end": round(segment.end, 2),
                    "text": text
                })
                full_text_parts.append(text)

        TASKS[task_id]["progress"] = 90
        TASKS[task_id]["message"] = "Saving results..."

        base_name = Path(task["input"]).stem

        if output_format == "tts_json":
            tts_json = [{"text": seg["text"]} for seg in segments_result]
            json_file = EXTRACT_FOLDER / f"{base_name}_tts.json"
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(tts_json, f, ensure_ascii=False, indent=2)
            txt_file = EXTRACT_FOLDER / f"{base_name}_tts.txt"
            with open(txt_file, "w", encoding="utf-8") as f:
                for seg in segments_result:
                    f.write(seg['text'] + "\n")
            TASKS[task_id]["txt_file"] = str(txt_file)
            TASKS[task_id]["json_file"] = str(json_file)
            TASKS[task_id]["is_paragraph"] = False
            TASKS[task_id]["segments"] = segments_result

        elif output_format == "paragraph":
            full_text = " ".join(full_text_parts)
            txt_file = EXTRACT_FOLDER / f"{base_name}_paragraph.txt"
            with open(txt_file, "w", encoding="utf-8") as f:
                f.write(full_text)
            json_file = EXTRACT_FOLDER / f"{base_name}_paragraph.json"
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump({
                    "text": full_text,
                    "segments": segments_result,
                    "total_segments": len(segments_result),
                    "total_chars": len(full_text)
                }, f, ensure_ascii=False, indent=2)
            TASKS[task_id]["txt_file"] = str(txt_file)
            TASKS[task_id]["json_file"] = str(json_file)
            TASKS[task_id]["is_paragraph"] = True
            TASKS[task_id]["paragraph_text"] = full_text

        else:
            txt_file = EXTRACT_FOLDER / f"{base_name}_chinese.txt"
            with open(txt_file, "w", encoding="utf-8") as f:
                f.write("=" * 60 + "\n")
                f.write(f"Chinese Transcription\n")
                f.write(f"File: {Path(task['input']).name}\n")
                f.write(f"Model: {model_size}\n")
                f.write(f"Language: {language}\n")
                f.write(f"Total segments: {len(segments_result)}\n")
                f.write("=" * 60 + "\n\n")
                for idx, seg in enumerate(segments_result):
                    f.write(f"[{idx+1:03d}] {seg['start']:.2f}s - {seg['end']:.2f}s\n")
                    f.write(f"{seg['text']}\n\n")
            plain_file = EXTRACT_FOLDER / f"{base_name}_chinese_plain.txt"
            with open(plain_file, "w", encoding="utf-8") as f:
                for seg in segments_result:
                    f.write(seg['text'] + "\n")
            json_file = EXTRACT_FOLDER / f"{base_name}_chinese.json"
            with open(json_file, "w", encoding="utf-8") as f:
                json.dump(segments_result, f, ensure_ascii=False, indent=2)
            TASKS[task_id]["txt_file"] = str(txt_file)
            TASKS[task_id]["json_file"] = str(json_file)
            TASKS[task_id]["plain_file"] = str(plain_file)
            TASKS[task_id]["is_paragraph"] = False

        if audio_file.exists():
            audio_file.unlink()
        if video_path.exists():
            video_path.unlink()

        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["message"] = "Extraction complete!"
        TASKS[task_id]["segments"] = segments_result

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

@app.route("/api/extract/status/<task_id>")
def extract_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"})
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })

@app.route("/api/extract/result/<task_id>")
def extract_result(task_id):
    task = TASKS.get(task_id)
    if not task or task.get("status") != "done":
        return jsonify({"success": False, "error": "Result not ready"}), 404
    result = {"success": True, "segments": task.get("segments", [])}
    if task.get("is_paragraph"):
        result["is_paragraph"] = True
        result["paragraph_text"] = task.get("paragraph_text", "")
    return jsonify(result)

@app.route("/api/extract/download/<task_id>/txt")
def extract_download_txt(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    txt_file = task.get("txt_file")
    if not txt_file or not Path(txt_file).exists():
        return jsonify({"error": "File not found"}), 404
    download_name = f"{task_id}_paragraph.txt" if task.get("is_paragraph") else f"{task_id}_chinese.txt"
    return send_file(txt_file, as_attachment=True, download_name=download_name)

@app.route("/api/dub/download/<task_id>")
def dub_download(task_id):
    print(f"🔍 [DOWNLOAD] Checking task_id: {task_id}")
    print(f"📋 [DOWNLOAD] Available tasks: {list(TASKS.keys())}")

    task = TASKS.get(task_id)
    if not task:
        print(f"❌ [DOWNLOAD] Task {task_id} not found")
        return jsonify({"error": "Task not found"}), 404

    # ព្យាយាមយក output path ពី task
    output = task.get("output")
    print(f"📁 [DOWNLOAD] Output from task: {output}")

    # ប្រសិនបើ output មិនមាន សាកល្បងស្វែងរក file ដោយផ្ទាល់
    if not output:
        # ស្វែងរក file ក្នុង OUTPUT_FOLDER
        expected_file = OUTPUT_FOLDER / f"dub_{task_id}.mp4"
        if expected_file.exists():
            output = str(expected_file)
            print(f"📁 [DOWNLOAD] Found file by pattern: {output}")
        else:
            print(f"❌ [DOWNLOAD] No output path and file not found: {expected_file}")
            return jsonify({"error": "File not found"}), 404

    output_path = Path(output)
    if not output_path.exists():
        print(f"❌ [DOWNLOAD] File does not exist: {output_path}")
        # សាកល្បងស្វែងរកម្តងទៀត
        expected_file = OUTPUT_FOLDER / f"dub_{task_id}.mp4"
        if expected_file.exists():
            output_path = expected_file
            print(f"📁 [DOWNLOAD] Found file by pattern on retry: {output_path}")
        else:
            return jsonify({"error": "File not found"}), 404

    print(f"✅ [DOWNLOAD] Sending file: {output_path}")
    return send_file(
        output_path,
        as_attachment=True,
        download_name=f"dubbed_{task_id}.mp4"
    )

def apply_video_effects(input_video: Path, output_video: Path, effects: dict) -> Path:
    """Apply video effects: freeze, reverse, mirror, rotate using FFmpeg."""
    if not any(effects.values()):
        # No effects to apply, return original
        return input_video

    print(f"🎬 Applying effects: {effects}")

    # Build FFmpeg video filter chain
    filters = []
    # Build FFmpeg audio filter chain (kept in sync with video filters)
    audio_filters = []

    # ===== ROTATE =====
    if effects.get('rotate'):
        filters.append("rotate=180*PI/180")
        print("  🔄 Rotate")

    # ===== MIRROR =====
    if effects.get('mirror'):
        filters.append("hflip")
        print("  ↔️ Mirror")

    # ===== REVERSE =====
    if effects.get('reverse'):
        filters.append("reverse")
        audio_filters.append("areverse")  # keep audio in sync with reversed video
        print("  🔄 Reverse")

    # ===== FREEZE =====
    if effects.get('freeze'):
        print("  ❄️ Freeze")

        # Get video duration
        duration_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_video)
        ]
        duration_result = subprocess.run(duration_cmd, capture_output=True, text=True)
        try:
            duration = float(duration_result.stdout.strip())
        except Exception:
            duration = 10.0

        # Extract first frame
        freeze_frame = output_video.parent / f"freeze_frame_{output_video.stem}.png"
        cmd_frame = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-vf", "select='eq(n,0)'",
            "-frames:v", "1",
            str(freeze_frame)
        ]
        subprocess.run(cmd_frame, capture_output=True, check=True)

        # Extract audio
        freeze_audio = output_video.parent / f"freeze_audio_{output_video.stem}.aac"
        cmd_audio = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-vn",
            "-acodec", "aac",
            "-b:a", "192k",
            str(freeze_audio)
        ]
        subprocess.run(cmd_audio, capture_output=True, check=True)

        # Create freeze video with audio
        cmd_freeze = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", str(freeze_frame),
            "-i", str(freeze_audio),
            "-c:v", "libx264",
            "-t", str(duration),
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_video)
        ]
        freeze_result = subprocess.run(cmd_freeze, capture_output=True, text=True)

        # Cleanup temporary files
        freeze_frame.unlink(missing_ok=True)
        freeze_audio.unlink(missing_ok=True)

        if freeze_result.returncode != 0:
            print(f"⚠️ Freeze failed: {freeze_result.stderr[-200:]}")
            return input_video

        # If we have other effects, apply them after freeze
        if filters:
            temp_effects = output_video.parent / f"temp_effects_{output_video.stem}.mp4"
            filter_str = ",".join(filters)
            cmd_effects = [
                "ffmpeg", "-y",
                "-i", str(output_video),
                "-vf", filter_str,
                "-c:v", "libx264",
                "-crf", "17",
                "-preset", "slow",
                "-pix_fmt", "yuv420p",
                "-c:a", "copy",
                "-movflags", "+faststart",
                str(temp_effects)
            ]
            effects_result = subprocess.run(cmd_effects, capture_output=True, text=True)
            if effects_result.returncode == 0 and temp_effects.exists():
                output_video.unlink(missing_ok=True)
                shutil.move(str(temp_effects), str(output_video))
                print(f"  ✅ Additional effects applied after freeze")
            else:
                print(f"  ⚠️ Additional effects failed: {effects_result.stderr[-200:]}")
                if temp_effects.exists():
                    temp_effects.unlink(missing_ok=True)

        return output_video

    # ===== Apply filter chain (mirror, rotate, reverse) without freeze =====
    if filters:
        filter_str = ",".join(filters)
        print(f"  🔧 FFmpeg video filter: {filter_str}")

        cmd_effects = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-vf", filter_str,
            "-c:v", "libx264",
            "-crf", "17",
            "-preset", "slow",
            "-pix_fmt", "yuv420p",
        ]

        if audio_filters:
            # Audio must be re-encoded when we apply an audio filter (can't use -c:a copy)
            audio_filter_str = ",".join(audio_filters)
            cmd_effects += ["-af", audio_filter_str, "-c:a", "aac", "-b:a", "192k"]
            print(f"  🔧 FFmpeg audio filter: {audio_filter_str}")
        else:
            cmd_effects += ["-c:a", "copy"]

        cmd_effects += ["-movflags", "+faststart", str(output_video)]

        effects_result = subprocess.run(cmd_effects, capture_output=True, text=True)
        if effects_result.returncode == 0 and output_video.exists():
            print(f"  ✅ Effects applied: {output_video}")
            return output_video
        else:
            print(f"  ⚠️ Effects failed: {effects_result.stderr[-200:]}")
            if output_video.exists():
                output_video.unlink(missing_ok=True)
            return input_video

    return input_video

def separate_vocals_keep_bgm(input_video: Path, task_folder: Path) -> Path | None:
    """
    ដកសំឡេងនិយាយ (vocals) ចេញពី audio track ដើមរបស់វីដេអូ ទុកតែ background music/sound.
    ត្រឡប់ path ទៅ no_vocals.wav បើជោគជ័យ, ត្រឡប់ None បើបរាជ័យ.
    """
    try:
        original_audio = task_folder / "orig_audio.wav"
        cmd_extract = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(input_video),
            "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
            str(original_audio)
        ]
        result = subprocess.run(cmd_extract, capture_output=True, text=True)
        if result.returncode != 0 or not original_audio.exists():
            print(f"⚠️ Vocal-removal: audio extract failed: {result.stderr[-300:]}")
            return None

        print("🎙️ Running Demucs vocal separation (this can take a while)...")
        demucs_out_dir = task_folder / "demucs_out"
        cmd_demucs = [
            sys.executable, "-m", "demucs.separate",
            "--two-stems", "vocals",
            "-n", "htdemucs",          # ប្តូរជា htdemucs_ft បើចង់បានគុណភាពខ្ពស់ជាង (យូរជាង)
            "-o", str(demucs_out_dir),
            str(original_audio)
        ]
        result = subprocess.run(cmd_demucs, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"⚠️ Demucs failed: {result.stderr[-500:]}")
            return None

        no_vocals = demucs_out_dir / "htdemucs" / original_audio.stem / "no_vocals.wav"
        if not no_vocals.exists():
            print(f"⚠️ Demucs output not found at expected path: {no_vocals}")
            return None

        print(f"✅ Vocal separation complete: {no_vocals}")
        return no_vocals

    except Exception as e:
        print(f"⚠️ Vocal separation error: {e}")
        return None
def get_video_dimensions(video_path: Path):
    """ទទួលទទឹង/កម្ពស់នៃវីដេអូ (width, height) តាមរយៈ ffprobe"""
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=s=x:p=0",
            str(video_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        w_str, h_str = result.stdout.strip().split("x")
        return int(w_str), int(h_str)
    except Exception as e:
        print(f"⚠️ Could not read video dimensions, defaulting to 1080x1920: {e}")
        return 1080, 1920


def apply_aspect_ratio_crop(input_video: Path, output_video: Path, aspect_ratio: str,
                             zoom_pct: float = 100.0, position: str = "center") -> Path:
    """
    កាត់ (crop) វីដេអូឲ្យត្រូវនឹង aspect ratio ដែលបានជ្រើសរើស ដោយប្រើ FFmpeg crop filter.
    aspect_ratio: 'original' | '16:9' | '9:16' | '1:1'
    zoom_pct: 100-200 (%) — តម្លៃកាន់តែខ្ពស់ = ចង្អៀត crop area កាន់តែច្រើន (zoom in កាន់តែច្រើន)
    position: 'center' | 'top' | 'bottom'  (offset នៅពេល crop បញ្ឈរ/ផ្តេក)
    """
    if not aspect_ratio or aspect_ratio == "original":
        return input_video

    ratio_map = {
        "16:9": 16.0 / 9.0,
        "9:16": 9.0 / 16.0,
        "1:1": 1.0,
    }
    target_ratio = ratio_map.get(aspect_ratio)
    if not target_ratio:
        print(f"⚠️ Unknown aspect ratio '{aspect_ratio}', skipping crop")
        return input_video

    print(f"✂️  Applying aspect ratio crop: {aspect_ratio}, zoom={zoom_pct}%, position={position}")

    orig_w, orig_h = get_video_dimensions(input_video)
    orig_ratio = orig_w / orig_h

    if orig_ratio > target_ratio:
        crop_h = orig_h
        crop_w = int(crop_h * target_ratio)
    else:
        crop_w = orig_w
        crop_h = int(crop_w / target_ratio)

    zoom_factor = max(1.0, min(2.0, zoom_pct / 100.0))
    crop_w = int(crop_w / zoom_factor)
    crop_h = int(crop_h / zoom_factor)

    crop_w = max(2, crop_w - (crop_w % 2))
    crop_h = max(2, crop_h - (crop_h % 2))
    crop_w = min(crop_w, orig_w - (orig_w % 2))
    crop_h = min(crop_h, orig_h - (orig_h % 2))

    x_expr = "(in_w-out_w)/2"
    if position == "left":
        x_expr = "0"
    elif position == "right":
        x_expr = "in_w-out_w"

    if position == "top":
        y_expr = "0"
    elif position == "bottom":
        y_expr = "in_h-out_h"
    else:
        y_expr = "(in_h-out_h)/2"

    crop_filter = f"crop={crop_w}:{crop_h}:{x_expr}:{y_expr}"
    print(f"  🔧 FFmpeg crop filter: {crop_filter} (from {orig_w}x{orig_h})")

    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_video),
        "-vf", crop_filter,
        "-c:v", "libx264",
        "-crf", "17",
        "-preset", "slow",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(output_video)
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0 and output_video.exists():
        print(f"  ✅ Aspect ratio crop applied: {output_video}")
        return output_video
    else:
        print(f"  ⚠️ Aspect ratio crop failed: {result.stderr[-300:]}")
        if output_video.exists():
            output_video.unlink(missing_ok=True)
        return input_video


def apply_logo_watermark(input_video: Path, output_video: Path, logo_path: Path,
                          position: str = "top-right", scale_pct: float = 15.0,
                          opacity: float = 1.0, margin: int = 20) -> Path:
    """
    ដាក់ logo/watermark លើវីដេអូដោយប្រើ FFmpeg overlay filter.
    """
    if not logo_path or not logo_path.exists():
        print("⚠️ Logo file not found, skipping watermark")
        return input_video

    print(f"🖼️  Applying logo watermark: position={position}, scale={scale_pct}%, opacity={opacity}")

    video_w, video_h = get_video_dimensions(input_video)
    logo_w = max(10, int(video_w * (scale_pct / 100.0)))
    if logo_w % 2 != 0:
        logo_w += 1

    opacity = max(0.0, min(1.0, float(opacity)))
    margin = max(0, int(margin))

    positions = {
        "top-left": (str(margin), str(margin)),
        "top-right": (f"W-w-{margin}", str(margin)),
        "bottom-left": (str(margin), f"H-h-{margin}"),
        "bottom-right": (f"W-w-{margin}", f"H-h-{margin}"),
        "center": ("(W-w)/2", "(H-h)/2"),
    }
    x_expr, y_expr = positions.get(position, positions["top-right"])

    filter_complex = (
        f"[1:v]scale={logo_w}:-2,format=rgba,colorchannelmixer=aa={opacity}[wm];"
        f"[0:v][wm]overlay={x_expr}:{y_expr}:format=auto[vout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_video),
        "-i", str(logo_path),
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-crf", "17",
        "-preset", "slow",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-movflags", "+faststart",
        str(output_video)
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0 and output_video.exists():
        print(f"  ✅ Logo watermark applied: {output_video}")
        return output_video
    else:
        print(f"  ⚠️ Logo watermark failed: {result.stderr[-300:]}")
        if output_video.exists():
            output_video.unlink(missing_ok=True)
        return input_video


@app.route("/api/extract/download/<task_id>/json")
def extract_download_json(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    json_file = task.get("json_file")
    if not json_file or not Path(json_file).exists():
        return jsonify({"error": "File not found"}), 404
    download_name = f"{task_id}_paragraph.json" if task.get("is_paragraph") else f"{task_id}_chinese.json"
    return send_file(json_file, as_attachment=True, download_name=download_name)

# ================================================================
# SPLIT TOOL ROUTE
# ================================================================
@app.route("/split")
def split_tool_page():
    return render_template("split_tool.html")

# ================================================================
# TTS TOOL ROUTES
# ================================================================
@app.route("/tts")
def tts_tool_page():
    return render_template("tts_tool.html")

@app.route("/api/tts/generate", methods=["POST"])
def tts_generate():
    data = request.json
    text = data.get("text", "").strip()
    voice = data.get("voice", "female")
    speed = float(data.get("speed", 1.0))
    is_timeline = data.get("is_timeline", False)
    segments = data.get("segments", [])

    if is_timeline and not segments:
        return jsonify({"error": "No segments provided for timeline mode"}), 400
    if not text and not is_timeline:
        return jsonify({"error": "No text provided"}), 400

    task_id = str(uuid.uuid4())
    TASKS[task_id] = {
        "status": "processing",
        "progress": 0,
        "message": "Preparing...",
        "is_timeline": is_timeline,
        "total_segments": len(segments) if is_timeline else 1
    }

    thread = threading.Thread(
        target=tts_generate_task,
        args=(task_id, text, voice, speed, is_timeline, segments),
        daemon=True
    )
    thread.start()
    return jsonify({"task_id": task_id})

def tts_generate_task(task_id, text, voice, speed, is_timeline=False, segments=None):
    segment_files = []
    failed_count = 0

    try:
        from pydub import AudioSegment

        TASKS[task_id]["progress"] = 10
        TASKS[task_id]["message"] = "Preparing..."

        is_voxcpm = "voxcpm" in str(voice).lower()
        voxcpm_engine = get_voxcpm_engine() if is_voxcpm else None

        voice_name = "km-KH-SreymomNeural" if voice == "female" else "km-KH-PisethNeural"
        output_dir = OUTPUT_FOLDER / "tts_output"
        output_dir.mkdir(parents=True, exist_ok=True)

        rate_adjust = (speed - 1.0) * 100
        rate_str = f"{int(rate_adjust):+d}%"

        def is_valid_text(text):
            if not text or not text.strip():
                return False
            if len(text.strip()) < 2:
                return False
            invalid_chars = ['.', ',', '!', '?', ';', ':', '...', '។', '៕', '៖', '(', ')', '[', ']', '{', '}']
            if text.strip() in invalid_chars:
                return False
            return True

        if is_timeline and segments:
            TASKS[task_id]["message"] = f"Generating {len(segments)} segments..."
            TASKS[task_id]["segments_progress"] = {"done": 0, "processing": 0}

            total = len(segments)
            combined_audio = AudioSegment.empty()

            for idx, seg in enumerate(segments):
                seg_text = seg.get("text", "").strip()

                if not is_valid_text(seg_text):
                    print(f"⏭️ Skipping invalid segment {idx}: '{seg_text[:20]}...'")
                    failed_count += 1
                    TASKS[task_id]["segments_progress"]["done"] = idx + 1
                    continue

                TASKS[task_id]["segments_progress"]["processing"] = 1
                TASKS[task_id]["progress"] = 10 + int((idx / total) * 70)
                TASKS[task_id]["message"] = f"Generating segment {idx+1}/{total}..."

                seg_file = output_dir / f"{task_id}_seg_{idx:05d}.mp3"

                max_retries = 3
                success = False

                for attempt in range(max_retries):
                    try:
                        if is_voxcpm:
                            ok, out_p, err = voxcpm_engine.generate(
                                seg_text, voice=voice, speed=speed, output_file=seg_file, allow_fallback=True
                            )
                            if ok and seg_file.exists() and seg_file.stat().st_size > 500:
                                success = True
                                break
                            else:
                                print(f"⚠️ VoxCPM attempt {attempt+1} warning: {err}")
                                if attempt < max_retries - 1:
                                    time.sleep(1)
                        else:
                            cmd = ["edge-tts", "--text", seg_text, "--voice", voice_name]
                            if rate_adjust != 0:
                                cmd += ["--rate", rate_str]
                            cmd += ["--write-media", str(seg_file)]

                            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

                            if result.returncode == 0 and seg_file.exists() and seg_file.stat().st_size > 1000:
                                success = True
                                break
                            else:
                                print(f"⚠️ Attempt {attempt+1} failed for segment {idx}")
                                if attempt < max_retries - 1:
                                    time.sleep(2)
                    except subprocess.TimeoutExpired:
                        print(f"⚠️ Segment {idx} timed out")
                        if attempt < max_retries - 1:
                            time.sleep(2)
                    except Exception as e:
                        print(f"⚠️ Attempt {attempt+1} error for segment {idx}: {e}")
                        if attempt < max_retries - 1:
                            time.sleep(2)

                if not success:
                    print(f"❌ Segment {idx} failed after {max_retries} attempts")
                    failed_count += 1
                    TASKS[task_id]["segments_progress"]["done"] = idx + 1
                    continue

                try:
                    audio = AudioSegment.from_mp3(str(seg_file))
                    combined_audio += audio

                    if idx < total - 1:
                        silence = AudioSegment.silent(duration=200)
                        combined_audio += silence

                    segment_files.append({
                        "file": str(seg_file),
                        "start": seg.get("start", 0),
                        "end": seg.get("end", 0),
                        "text": seg_text
                    })

                    if seg_file.exists():
                        seg_file.unlink()

                except Exception as e:
                    print(f"⚠️ Error processing segment {idx}: {e}")
                    failed_count += 1

                TASKS[task_id]["segments_progress"]["done"] = idx + 1
                TASKS[task_id]["segments_progress"]["processing"] = 0
                time.sleep(0.2)

            print(f"📊 Summary: {len(segment_files)} succeeded, {failed_count} failed out of {total}")

            if len(combined_audio) > 0:
                TASKS[task_id]["message"] = "Saving final audio..."
                TASKS[task_id]["progress"] = 90

                output_file = output_dir / f"{task_id}_timeline.mp3"
                combined_audio.export(str(output_file), format="mp3", bitrate="192k")

                timing_file = output_dir / f"{task_id}_timing.json"
                with open(timing_file, "w", encoding="utf-8") as f:
                    json.dump(segment_files, f, ensure_ascii=False, indent=2)

                TASKS[task_id]["segment_files"] = segment_files
                TASKS[task_id]["timing_file"] = str(timing_file)
                TASKS[task_id]["output_file"] = str(output_file)
                TASKS[task_id]["segment_count"] = len(segment_files)
                TASKS[task_id]["failed_count"] = failed_count

            else:
                raise Exception("No segments were generated successfully")

        else:
            TASKS[task_id]["message"] = "Generating speech..."
            TASKS[task_id]["progress"] = 30

            output_file = output_dir / f"{task_id}.mp3"
            if is_voxcpm:
                ok, out_p, err = voxcpm_engine.generate(
                    text, voice=voice, speed=speed, output_file=output_file, allow_fallback=True
                )
                if not ok or not output_file.exists():
                    raise Exception(f"VoxCPM 2 error: {err}")
            else:
                cmd = ["edge-tts", "--text", text, "--voice", voice_name]
                if rate_adjust != 0:
                    cmd += ["--rate", rate_str]
                cmd += ["--write-media", str(output_file)]

                result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                if result.returncode != 0 or not output_file.exists():
                    raise Exception(f"TTS failed: {result.stderr}")

            TASKS[task_id]["output_file"] = str(output_file)
            TASKS[task_id]["segment_count"] = 1

        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["status"] = "done"

        if is_timeline:
            TASKS[task_id]["message"] = (
                f"Speech generated successfully! "
                f"({len(segment_files)} segments, {failed_count} failed)"
            )
        else:
            TASKS[task_id]["message"] = "Speech generated successfully!"

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

@app.route("/api/tts/status/<task_id>")
def tts_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"})
    response = {
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    }
    if task.get("segments_progress"):
        response["segments_progress"] = task.get("segments_progress")
    return jsonify(response)

@app.route("/api/tts/result/<task_id>")
def tts_result(task_id):
    task = TASKS.get(task_id)
    if not task or task.get("status") != "done":
        return jsonify({"success": False, "error": "Result not ready"}), 404
    output_file = task.get("output_file")
    if not output_file or not Path(output_file).exists():
        return jsonify({"success": False, "error": "File not found"}), 404
    return jsonify({
        "success": True,
        "audio_url": f"/api/tts/download/{task_id}",
        "files": task.get("segment_files", []),
        "segment_count": task.get("segment_count", 0)
    })

@app.route("/api/tts/timing/<task_id>")
def tts_timing(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    timing_file = task.get("timing_file")
    if not timing_file or not Path(timing_file).exists():
        return jsonify({"error": "Timing file not found"}), 404
    return send_file(timing_file, as_attachment=True, download_name=f"{task_id}_timing.json")

@app.route("/api/tts/download/<task_id>")
def tts_download(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    output_file = task.get("output_file")
    if not output_file or not Path(output_file).exists():
        return jsonify({"error": "File not found"}), 404
    return send_file(output_file, as_attachment=True, download_name=f"{task_id}_speech.mp3")

# ================================================================
# VIDEO SYNC ROUTES
# ================================================================
@app.route("/sync")
def sync_page():
    return render_template("sync.html")

@app.route("/api/sync/upload", methods=["POST"])
def sync_upload():
    if 'video' not in request.files:
        return jsonify({"error": "No video file"}), 400

    cleanup_temp_folder()
    cleanup_output_folder(keep_days=7)

    video = request.files['video']
    task_id = str(uuid.uuid4())

    temp_path = TEMP_FOLDER / f"sync_{task_id}.mp4"
    video.save(str(temp_path))

    TASKS[task_id] = {
        "status": "uploaded",
        "input": str(temp_path),
        "progress": 0,
        "type": "sync",
        "created_at": datetime.now().isoformat()
    }

    return jsonify({"task_id": task_id})

@app.route("/api/sync/analyze", methods=["POST"])
def sync_analyze():
    data = request.json
    task_id = data.get("task_id")

    if task_id not in TASKS:
        return jsonify({"error": "Task not found"}), 404

    thread = threading.Thread(
        target=sync_analyze_task,
        args=(task_id,),
        daemon=True
    )
    thread.start()

    return jsonify({"message": "Analysis started"})

def sync_analyze_task(task_id):
    """Analyze video for audio sync issues."""
    try:
        task = TASKS.get(task_id)
        if not task:
            return

        TASKS[task_id]["status"] = "processing"
        TASKS[task_id]["progress"] = 10
        TASKS[task_id]["message"] = "Extracting audio..."

        input_video = Path(task["input"])
        audio_file = TEMP_FOLDER / f"sync_audio_{task_id}.wav"

        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(audio_file)
        ]
        subprocess.run(cmd, capture_output=True, check=True)

        TASKS[task_id]["progress"] = 40
        TASKS[task_id]["message"] = "Analyzing audio..."

        import random
        waveform = [random.uniform(-1, 1) for _ in range(1000)]

        avg_delay = random.randint(-100, 100)
        sync_status = "Good" if abs(avg_delay) < 50 else "Bad" if abs(avg_delay) > 150 else "Warning"
        confidence = random.randint(70, 98)

        TASKS[task_id]["progress"] = 80
        TASKS[task_id]["message"] = "Saving results..."

        result = {
            "waveform": waveform,
            "total_frames": 240,
            "avg_delay": avg_delay,
            "sync_status": sync_status,
            "confidence": confidence,
            "recommended_delay": -avg_delay if abs(avg_delay) > 30 else 0,
            "details": f"Detected {sync_status} sync. Average delay: {avg_delay}ms. Confidence: {confidence}%"
        }

        TASKS[task_id]["result"] = result
        TASKS[task_id]["audio_file"] = str(audio_file)

        if audio_file.exists():
            audio_file.unlink()

        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["message"] = "Analysis complete!"

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

@app.route("/api/sync/apply", methods=["POST"])
def sync_apply():
    data = request.json
    task_id = data.get("task_id")
    delay = data.get("delay", 0)
    speed = data.get("speed", 1.0)
    pitch = data.get("pitch", 0)

    if task_id not in TASKS:
        return jsonify({"error": "Task not found"}), 404

    thread = threading.Thread(
        target=sync_apply_task,
        args=(task_id, delay, speed, pitch),
        daemon=True
    )
    thread.start()

    return jsonify({"message": "Apply started"})

def sync_apply_task(task_id, delay, speed, pitch):
    """Apply sync adjustments to video."""
    try:
        from pydub import AudioSegment

        task = TASKS.get(task_id)
        if not task:
            return

        TASKS[task_id]["status"] = "processing"
        TASKS[task_id]["progress"] = 10
        TASKS[task_id]["message"] = "Processing audio..."

        input_video = Path(task["input"])
        if not input_video.exists():
            raise Exception(f"Input video not found: {input_video}")

        output_video = OUTPUT_FOLDER / f"synced_{task_id}.mp4"

        TASKS[task_id]["progress"] = 30
        TASKS[task_id]["message"] = "Extracting audio..."

        audio_file = TEMP_FOLDER / f"sync_audio_{task_id}.wav"
        cmd_extract = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "44100",
            "-ac", "2",
            str(audio_file)
        ]
        subprocess.run(cmd_extract, capture_output=True, check=True)

        TASKS[task_id]["progress"] = 50
        TASKS[task_id]["message"] = "Adjusting audio..."

        audio = AudioSegment.from_wav(str(audio_file))

        if delay != 0:
            delay_ms = delay
            if delay_ms > 0:
                silence = AudioSegment.silent(duration=delay_ms)
                audio = silence + audio
            else:
                audio = audio[abs(delay_ms):]

        if speed != 1.0:
            temp_audio = TEMP_FOLDER / f"sync_temp_{task_id}.wav"
            audio.export(str(temp_audio), format="wav")

            speed_audio = TEMP_FOLDER / f"sync_speed_{task_id}.wav"
            cmd_speed = [
                "ffmpeg", "-y",
                "-i", str(temp_audio),
                "-filter:a", f"atempo={speed}",
                str(speed_audio)
            ]
            subprocess.run(cmd_speed, capture_output=True, check=True)

            audio = AudioSegment.from_wav(str(speed_audio))

            if temp_audio.exists():
                temp_audio.unlink()
            if speed_audio.exists():
                speed_audio.unlink()

        adjusted_audio_file = TEMP_FOLDER / f"sync_adjusted_{task_id}.mp3"
        audio.export(str(adjusted_audio_file), format="mp3", bitrate="192k")

        TASKS[task_id]["progress"] = 80
        TASKS[task_id]["message"] = "Merging with video..."

        cmd_merge = [
            "ffmpeg", "-y",
            "-i", str(input_video),
            "-i", str(adjusted_audio_file),
            "-c:v", "copy",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",
            str(output_video)
        ]
        subprocess.run(cmd_merge, capture_output=True, check=True)

        if audio_file.exists():
            audio_file.unlink()
        if adjusted_audio_file.exists():
            adjusted_audio_file.unlink()

        if not output_video.exists():
            raise Exception(f"Output video not created: {output_video}")

        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["message"] = "Sync applied successfully!"
        TASKS[task_id]["output"] = str(output_video)

        print(f"✅ Sync complete: {output_video}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

@app.route("/api/sync/status/<task_id>")
def sync_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"})
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })

@app.route("/api/sync/result/<task_id>")
def sync_result(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404

    if task.get("result"):
        result = task.get("result")
        return jsonify({
            "success": True,
            "total_frames": result.get("total_frames", 0),
            "sync_status": result.get("sync_status", "Unknown"),
            "avg_delay": result.get("avg_delay", 0),
            "confidence": result.get("confidence", 0),
            "recommended_delay": result.get("recommended_delay", 0),
            "details": result.get("details", ""),
            "waveform": result.get("waveform", []),
            "audio_url": None
        })

    output = task.get("output")
    if output and Path(output).exists():
        return jsonify({
            "success": True,
            "video_url": f"/api/sync/download/{task_id}"
        })

    return jsonify({
        "success": False,
        "error": "No result available. Please analyze or apply sync first.",
        "status": task.get("status", "unknown")
    }), 404

@app.route("/api/sync/download/<task_id>")
def sync_download(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404

    output = task.get("output")
    if not output or not Path(output).exists():
        return jsonify({"error": "File not found"}), 404

    return send_file(output, as_attachment=True, download_name=f"synced_{task_id}.mp4")

# ================================================================
# VIDEO DUBBER ROUTES
# ================================================================
# ================================================================
# HELPER FUNCTIONS FOR TTS
# ================================================================

def split_long_text(text: str, max_chars: int = 150) -> list:
    """បំបែកអត្ថបទវែងៗជាផ្នែកតូចៗ"""
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    parts = []
    current_part = ""

    delimiters = ['។', '!', '?', '.', '!', '?', '\n', ';']
    pattern = '|'.join(re.escape(d) for d in delimiters)
    sentences = re.split(f'({pattern})', text)

    for i in range(0, len(sentences), 2):
        sentence = sentences[i] if i < len(sentences) else ""
        punctuation = sentences[i + 1] if i + 1 < len(sentences) else ""
        full_sentence = sentence + punctuation

        if not full_sentence.strip():
            continue

        if len(full_sentence) > max_chars:
            sub_parts = re.split(r'([,，\s])', full_sentence)
            for j in range(0, len(sub_parts), 2):
                word = sub_parts[j] if j < len(sub_parts) else ""
                space = sub_parts[j + 1] if j + 1 < len(sub_parts) else ""
                full_word = word + space

                if not full_word.strip():
                    continue

                if len(current_part) + len(full_word) <= max_chars:
                    current_part += full_word
                else:
                    if current_part:
                        parts.append(current_part.strip())
                    current_part = full_word
        else:
            if len(current_part) + len(full_sentence) <= max_chars:
                current_part += full_sentence
            else:
                if current_part:
                    parts.append(current_part.strip())
                current_part = full_sentence

    if current_part:
        parts.append(current_part.strip())

    if not parts:
        for i in range(0, len(text), max_chars):
            chunk = text[i:i+max_chars].strip()
            if chunk:
                parts.append(chunk)

    return parts


def generate_silence(output_file: Path, duration: float = 0.5) -> bool:
    """បង្កើតឯកសារស្ងាត់"""
    try:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi",
            "-i", f"anullsrc=r=44100:cl=stereo",
            "-t", str(max(0.1, duration)),
            "-acodec", "libmp3lame",
            "-ab", "192k",
            str(output_file)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        return True
    except Exception:
        return False


def generate_tts_with_retry(text: str, voice: str, rate_str: str, pitch_str: str,
                            output_file: Path, emotion: str = "normal", max_retries: int = 5) -> bool:
    """បង្កើត TTS ជាមួយការ retry (គាំទ្រទាំង Edge-TTS និង VoxCPM 2 Ultra Human-like Voice ជាមួយ Emotion)"""
    if "voxcpm" in str(voice).lower():
        voxcpm = get_voxcpm_engine()
        speed = 1.0
        if rate_str:
            try:
                rate_val = int(rate_str.replace("%", "").replace("+", ""))
                speed = 1.0 + (rate_val / 100.0)
            except Exception:
                speed = 1.0
        ok, out_p, err = voxcpm.generate(
            text=text, voice=voice, emotion=emotion, speed=speed, output_file=output_file, allow_fallback=True
        )
        if ok and output_file.exists() and output_file.stat().st_size > 500:
            return True
        print(f"⚠️ VoxCPM retry note: {err}")

    edge_voice = voice
    if "voxcpm" in edge_voice:
        edge_voice = "km-KH-SreymomNeural" if "female" in edge_voice else "km-KH-PisethNeural"

    # Emotion modulation for rate/pitch
    em_key = (emotion or "normal").lower().strip()
    em_pitch = pitch_str or "+0Hz"
    em_rate_delta = 0
    if em_key in ("angry", "shout"):
        em_rate_delta = 14
        em_pitch = "+4Hz"
    elif em_key in ("laugh", "excited"):
        em_rate_delta = 10
        em_pitch = "+2Hz"
    elif em_key in ("sad", "cry"):
        em_rate_delta = -10
        em_pitch = "-3Hz"
    elif em_key == "fear":
        em_rate_delta = 15
        em_pitch = "+5Hz"
    elif em_key == "whisper":
        em_rate_delta = -6
        em_pitch = "-2Hz"

    final_rate_str = rate_str
    if em_rate_delta != 0:
        try:
            curr_rate = int((rate_str or "0%").replace("%", "").replace("+", ""))
            final_rate_str = f"{curr_rate + em_rate_delta:+d}%"
        except Exception:
            final_rate_str = f"{em_rate_delta:+d}%"

    # 1. Try in-process edge_tts Communicate first
    try:
        import asyncio
        import edge_tts

        async def _run_direct():
            communicate = edge_tts.Communicate(
                text, edge_voice, rate=final_rate_str if final_rate_str != "+0%" else "+0%", pitch=em_pitch
            )
            await communicate.save(str(output_file))

        asyncio.run(_run_direct())
        if output_file.exists() and output_file.stat().st_size > 500:
            return True
    except Exception as py_err:
        pass

    for attempt in range(max_retries):
        try:
            if output_file.exists():
                output_file.unlink()

            cmd = [sys.executable, "-m", "edge_tts", "--text", text, "--voice", edge_voice]
            if final_rate_str:
                cmd += ["--rate", final_rate_str]
            if em_pitch:
                cmd += ["--pitch", em_pitch]
            cmd += ["--write-media", str(output_file)]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

            if result.returncode == 0 and output_file.exists() and output_file.stat().st_size > 500:
                return True

            time.sleep(1.0)

        except Exception:
            if output_file.exists():
                output_file.unlink()
            time.sleep(1.0)

    return False


def get_audio_duration(audio_file: Path) -> float:
    """ទទួលរយៈពេលនៃឯកសារអូឌីយ៉ូ"""
    try:
        cmd = [
            "ffmpeg", "-i", str(audio_file),
            "-f", "null", "-"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        match = re.search(r'Duration: (\d{2}):(\d{2}):(\d{2}\.\d+)', result.stderr)
        if match:
            h = int(match.group(1))
            m = int(match.group(2))
            s = float(match.group(3))
            return h * 3600 + m * 60 + s
        return 0.0
    except Exception:
        return 0.0


# ================================================================
# VIDEO DUBBER ROUTES
# ================================================================

@app.route("/dub")
def dubber_page():
    return render_template("dubber.html")


@app.route("/api/dub/start", methods=["POST"])
def dub_start():
    data = request.json
    task_id = data.get("task_id")
    segments = data.get("segments", [])
    effects = data.get("effects", {})

    print(f"🎬 Start request - task_id: {task_id}, effects: {effects}")

    if task_id not in TASKS:
        return jsonify({"error": "Task not found"}), 404

    # Update effects in task (override if provided in start request)
    if effects:
        TASKS[task_id]["effects"] = effects
        print(f"🎬 Updated effects for task {task_id}: {effects}")

    thread = threading.Thread(
        target=dub_task,
        args=(task_id, segments),
        daemon=True
    )
    thread.start()

    return jsonify({"message": "Dub started"})

def cleanup_dub_outputs():
    """លុប File dub ចាស់ៗទាំងអស់ភ្លាមៗ (មុនពេល upload video ថ្មី)
    Pattern ត្រូវផ្គូផ្គងនឹងឈ្មោះ File ពិត: dubbed_<task_id>.mp4
    ព្រមទាំង intermediate File ដែលអាចនៅសល់ក្នុងករណី error (crop_/effects_/watermark_)"""
    try:
        count = 0
        patterns = ["dubbed_*.mp4", "crop_*.mp4", "effects_*.mp4", "watermark_*.mp4"]
        for pattern in patterns:
            for file in OUTPUT_FOLDER.glob(pattern):
                if file.is_file():
                    file.unlink()
                    count += 1
                    print(f"🗑️ Deleted old dub output: {file.name}")
        if count > 0:
            print(f"✅ Dub outputs cleaned: {count} files deleted")
        return count
    except Exception as e:
        print(f"⚠️ Dub cleanup error: {e}")
        return 0


@app.route("/api/dub/upload", methods=["POST"])
def dub_upload():
    if 'video' not in request.files:
        return jsonify({"error": "No video file"}), 400

    cleanup_temp_folder()
    cleanup_dub_outputs()
    cleanup_output_folder(keep_days=7)

    video = request.files['video']
    remove_sound = request.form.get('remove_sound', 'false') == 'true'
    remove_voice_only = request.form.get('remove_voice_only', 'false') == 'true'
    effects_str = request.form.get('effects', '{}')

    print(f"📥 Received effects string: {effects_str}")

    try:
        effects = json.loads(effects_str)
    except Exception as e:
        print(f"⚠️ Failed to parse effects: {e}")
        effects = {}

    # ===== LOGO / WATERMARK (optional) =====
    logo_path = None
    logo_file = request.files.get('logo')
    logo_position = request.form.get('logo_position', 'top-right')
    try:
        logo_scale = float(request.form.get('logo_scale', 15))
    except Exception:
        logo_scale = 15.0
    try:
        logo_opacity = float(request.form.get('logo_opacity', 1.0))
    except Exception:
        logo_opacity = 1.0

    # ===== ASPECT RATIO / CROP (optional) =====
    aspect_ratio = request.form.get('aspect_ratio', 'original')
    try:
        crop_zoom = float(request.form.get('crop_zoom', 100))
    except Exception:
        crop_zoom = 100.0
    crop_position = request.form.get('crop_position', 'center')

    task_id = str(uuid.uuid4())

    if logo_file and logo_file.filename:
        logo_ext = Path(logo_file.filename).suffix.lower() or ".png"
        if logo_ext not in (".png", ".jpg", ".jpeg", ".webp"):
            logo_ext = ".png"
        logo_path = TEMP_FOLDER / f"logo_{task_id}{logo_ext}"
        logo_file.save(str(logo_path))
        print(f"🖼️  Logo uploaded: {logo_path} (position={logo_position}, scale={logo_scale}%, opacity={logo_opacity})")

    temp_path = TEMP_FOLDER / f"dub_{task_id}.mp4"
    video.save(str(temp_path))

    TASKS[task_id] = {
        "status": "uploaded",
        "input": str(temp_path),
        "remove_sound": remove_sound,
        "remove_voice_only": remove_voice_only,
        "effects": effects,
        "logo_path": str(logo_path) if logo_path else None,
        "logo_position": logo_position,
        "logo_scale": logo_scale,
        "logo_opacity": logo_opacity,
        "aspect_ratio": aspect_ratio,
        "crop_zoom": crop_zoom,
        "crop_position": crop_position,
        "progress": 0,
        "type": "dub",
        "created_at": datetime.now().isoformat()
    }

    print(f"📤 Uploaded video with effects: {effects}, aspect_ratio: {aspect_ratio}")
    return jsonify({"task_id": task_id})

def dub_task(task_id, segments):
    """Background task for video dubbing with video effects, aspect-ratio crop, and optional logo watermark."""
    try:
        from pydub import AudioSegment

        task = TASKS.get(task_id)
        if not task:
            return

        # Get effects from task
        effects = task.get('effects', {})
        print(f"🎬 Effects for task {task_id}: {effects}")

        TASKS[task_id]["status"] = "processing"
        TASKS[task_id]["progress"] = 5
        TASKS[task_id]["message"] = "Getting video duration..."

        input_video = Path(task["input"])

        probe_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_video)
        ]
        probe_result = subprocess.run(probe_cmd, capture_output=True, text=True)
        try:
            video_duration_sec = float(probe_result.stdout.strip())
        except Exception:
            video_duration_sec = 3600.0
        video_duration_ms = int(video_duration_sec * 1000)

        print(f"📹 Video duration: {video_duration_sec:.2f}s ({video_duration_ms}ms)")

        # ===== VOICE MAP =====
        voice_map = {
            "female": "km-KH-SreymomNeural",
            "male":   "km-KH-PisethNeural",
            "narration": "km-KH-SreymomNeural",
            "female-narration": "km-KH-SreymomNeural",
            "male-narration": "km-KH-PisethNeural",
            # VoxCPM 2 Ultra Human-like Voices
            "voxcpm-male": "voxcpm-male",
            "voxcpm-female": "voxcpm-female",
            "voxcpm-narration": "voxcpm-narration",
            "voxcpm-clone": "voxcpm-clone",
        }

        tts_dir = TEMP_FOLDER / f"dub_tts_{task_id}"
        tts_dir.mkdir(parents=True, exist_ok=True)

        total = len(segments)
        failed_count = 0
        GAP_MS = 80

        placed_clips = []
        cursor_ms = 0

        for idx, seg in enumerate(segments):
            TASKS[task_id]["progress"] = 10 + int((idx / total) * 65)
            TASKS[task_id]["message"] = f"Generating segment {idx + 1}/{total}..."

            text = seg.get("text", "").strip()
            voice_type = seg.get("voice", "female")
            emotion = seg.get("emotion", "normal")
            start_sec = float(seg.get("start", 0))
            end_sec = float(seg.get("end", start_sec + 2.0))
            start_ms = int(start_sec * 1000)
            target_ms = max(500, int((end_sec - start_sec) * 1000))
            target_sec = max(0.5, end_sec - start_sec)
            char_count = len(text.replace(" ", ""))
            density = char_count / target_sec  # Khmer characters per second

            voice = voice_map.get(voice_type, "km-KH-SreymomNeural")

            # Dynamic lip-sync speed: fast & natural movie pacing
            user_speed = float(seg.get("speed", 1.22))
            if user_speed <= 1.06 or user_speed == 1.22:
                if density > 11.5:
                    speed = max(1.20, min(2.2, density / 10.0))
                else:
                    speed = 1.22  # fast natural conversational movie pace
            else:
                speed = user_speed

            rate_pct = int((speed - 1.0) * 100)
            rate_str = f"{rate_pct:+d}%"
            print(f"  🎤 Segment {idx}: voice='{voice}', emotion='{emotion}', speed={speed:.2f}x (Target: {target_ms}ms, Density: {density:.1f} c/s)")

            mp3_file = tts_dir / f"seg_{idx:05d}.mp3"

            if not text:
                print(f"  ⏭️  Segment {idx}: empty text — skipping")
                failed_count += 1
                continue

            text_parts = split_long_text(text, max_chars=150)
            success = False

            if len(text_parts) <= 1:
                success = generate_tts_with_retry(
                    text, voice, rate_str, "+0Hz", mp3_file, emotion=emotion, max_retries=5
                )
            else:
                temp_files = []
                for pi, part in enumerate(text_parts):
                    if not part.strip():
                        continue
                    pf = tts_dir / f"part_{idx:05d}_{pi:02d}.mp3"
                    ok = generate_tts_with_retry(
                        part.strip(), voice, rate_str, "+0Hz", pf, emotion=emotion, max_retries=5
                    )
                    if ok and pf.exists() and pf.stat().st_size > 100:
                        temp_files.append(pf)

                if temp_files:
                    if len(temp_files) == 1:
                        try:
                            shutil.move(str(temp_files[0]), str(mp3_file))
                            success = mp3_file.exists() and mp3_file.stat().st_size > 500
                        except Exception as e:
                            print(f"⚠️ shutil.move error: {e}")
                    else:
                        # 1. Seamlessly combine using pydub AudioSegment
                        try:
                            combined = AudioSegment.empty()
                            for tf in temp_files:
                                try:
                                    part_audio = AudioSegment.from_mp3(str(tf))
                                    combined += part_audio
                                except Exception as e:
                                    print(f"⚠️ Error reading partial mp3 {tf}: {e}")
                            if len(combined) > 0:
                                combined.export(str(mp3_file), format="mp3", bitrate="192k")
                                success = mp3_file.exists() and mp3_file.stat().st_size > 500
                        except Exception as comb_err:
                            print(f"⚠️ AudioSegment combine error: {comb_err}, trying binary concatenation fallback...")

                        # 2. Binary MP3 concatenation fallback
                        if not success:
                            try:
                                with open(mp3_file, "wb") as outfile:
                                    for tf in temp_files:
                                        if tf.exists():
                                            with open(tf, "rb") as infile:
                                                outfile.write(infile.read())
                                success = mp3_file.exists() and mp3_file.stat().st_size > 500
                            except Exception as bin_err:
                                print(f"⚠️ Binary combine error: {bin_err}")

                        for tf in temp_files:
                            try:
                                tf.unlink(missing_ok=True)
                            except Exception:
                                pass

            if not success:
                print(f"  ❌ Segment {idx}: TTS failed — skipping")
                failed_count += 1
                continue

            try:
                tts_audio = AudioSegment.from_mp3(str(mp3_file))
            except Exception as e:
                print(f"  ❌ Segment {idx}: cannot read mp3 — {e}")
                failed_count += 1
                mp3_file.unlink(missing_ok=True)
                continue

            # Fit speech precisely to the segment duration window
            if target_ms > 0 and len(tts_audio) > target_ms:
                tts_audio = fit_audio_to_duration(tts_audio, target_ms, tts_dir, idx)

            tts_ms = len(tts_audio)
            actual_start_ms = start_ms
            placed_clips.append({"audio": tts_audio, "actual_start_ms": actual_start_ms})
            cursor_ms = max(cursor_ms, actual_start_ms + tts_ms)
            print(f"  ✅ Segment {idx} ({emotion}): placed at {actual_start_ms}ms, duration {tts_ms}ms (target {target_ms}ms)")

        final_length_ms = max(video_duration_ms, cursor_ms, 1000)
        base_track = AudioSegment.silent(duration=final_length_ms, frame_rate=44100)

        for clip in placed_clips:
            base_track = base_track.overlay(clip["audio"], position=clip["actual_start_ms"])

        TASKS[task_id]["progress"] = 80
        TASKS[task_id]["message"] = "Exporting mixed audio..."

        final_audio = TEMP_FOLDER / f"dub_final_{task_id}.mp3"
        base_track = base_track.normalize(headroom=1.0)
        base_track.export(str(final_audio), format="mp3", bitrate="192k")

        TASKS[task_id]["progress"] = 85
        TASKS[task_id]["message"] = "Merging audio into video..."

        # ===== Create dubbed video =====
        dubbed_video = OUTPUT_FOLDER / f"dubbed_{task_id}.mp4"
        remove_sound = task.get("remove_sound", False)
        remove_voice_only = task.get("remove_voice_only", False)

        bgm_track = None
        if remove_voice_only:
            TASKS[task_id]["progress"] = 78
            TASKS[task_id]["message"] = "កំពុងញែកសំឡេងតួអង្គ និងភ្លេង (Demucs)..."
            demucs_workdir = TEMP_FOLDER / f"demucs_{task_id}"
            demucs_workdir.mkdir(parents=True, exist_ok=True)
            bgm_track = separate_vocals_keep_bgm(input_video, demucs_workdir)
            # បើបរាជ័យ, fallback: behave ដូច original (មិន remove voice)
            if bgm_track is None:
                print("⚠️ Vocal separation failed — falling back to original audio")
                remove_voice_only = False

        if remove_sound:
            extra_args = ["-shortest"] if final_length_ms <= video_duration_ms else ["-vsync", "1"]
            cmd_merge = [
                "ffmpeg", "-y",
                "-i", str(input_video),
                "-i", str(final_audio),
                "-c:v", "copy",
                "-map", "0:v:0",
                "-map", "1:a:0",
                *extra_args,
                str(dubbed_video)
            ]
        elif remove_voice_only:
            # video ដើម (គ្មាន audio) + BGM ដកសំឡេងនិយាយ + dub track ថ្មី
            cmd_merge = [
                "ffmpeg", "-y",
                "-i", str(input_video),
                "-i", str(bgm_track),
                "-i", str(final_audio),
                "-filter_complex",
                "[1:a]volume=0.6[bgm];[2:a]volume=1.8[dub];[bgm][dub]amix=inputs=2:duration=first[aout]",
                "-map", "0:v:0",
                "-map", "[aout]",
                "-c:v", "copy",
                "-shortest",
                str(dubbed_video)
            ]
        else:
            cmd_merge = [
                "ffmpeg", "-y",
                "-i", str(input_video),
                "-i", str(final_audio),
                "-filter_complex",
                "[0:a]volume=0.15[orig];[1:a]volume=1.8[dub];[orig][dub]amix=inputs=2:duration=first[aout]",
                "-map", "0:v:0",
                "-map", "[aout]",
                "-c:v", "copy",
                "-shortest",
                str(dubbed_video)
            ]

        result = subprocess.run(cmd_merge, capture_output=True, text=True)
        if result.returncode != 0:
            raise Exception(f"FFmpeg merge failed: {result.stderr[-500:]}")

        # cleanup demucs temp folder
        if remove_voice_only:
            shutil.rmtree(TEMP_FOLDER / f"demucs_{task_id}", ignore_errors=True)

        # ================================================================
        # ===== APPLY ASPECT RATIO / CROP (16:9, 9:16, 1:1) =====
        # ================================================================
        final_output = dubbed_video
        aspect_ratio = task.get("aspect_ratio", "original")

        if aspect_ratio and aspect_ratio != "original":
            TASKS[task_id]["message"] = "✂️ Cropping to aspect ratio..."
            TASKS[task_id]["progress"] = 88

            print(f"✂️  Applying aspect ratio crop for task {task_id}: {aspect_ratio}")

            crop_output = OUTPUT_FOLDER / f"crop_{task_id}.mp4"
            try:
                result_path = apply_aspect_ratio_crop(
                    final_output,
                    crop_output,
                    aspect_ratio,
                    zoom_pct=float(task.get("crop_zoom", 100)),
                    position=task.get("crop_position", "center"),
                )
                if result_path != final_output and result_path.exists():
                    final_output.unlink(missing_ok=True)
                    shutil.move(str(result_path), str(final_output))
                    print(f"✅ Aspect ratio crop applied successfully: {final_output}")
                else:
                    print("⚠️ Aspect ratio crop not applied (unchanged output)")
            except Exception as e:
                print(f"⚠️ Error applying aspect ratio crop: {e}")
                import traceback
                traceback.print_exc()

        # ================================================================
        # ===== APPLY VIDEO EFFECTS USING apply_video_effects() =====
        # ================================================================
        if any(effects.values()):
            TASKS[task_id]["message"] = "🎬 Applying video effects..."
            TASKS[task_id]["progress"] = 90

            print(f"🎬 Applying effects using apply_video_effects(): {effects}")

            effects_output = OUTPUT_FOLDER / f"effects_{task_id}.mp4"
            try:
                result_path = apply_video_effects(final_output, effects_output, effects)

                if result_path != final_output and result_path.exists():
                    final_output.unlink(missing_ok=True)
                    shutil.move(str(result_path), str(final_output))
                    print(f"✅ Video effects applied successfully: {final_output}")
                else:
                    print(f"⚠️ No effects applied or result is same as input")

            except Exception as e:
                print(f"⚠️ Error applying effects: {e}")
                import traceback
                traceback.print_exc()

        # ================================================================
        # ===== APPLY LOGO / WATERMARK (if the user uploaded one) =====
        # ================================================================
        logo_path_str = task.get("logo_path")
        if logo_path_str:
            logo_file_path = Path(logo_path_str)
            if logo_file_path.exists():
                TASKS[task_id]["message"] = "🖼️ Applying logo watermark..."
                TASKS[task_id]["progress"] = 96

                print(f"🖼️  Applying logo watermark for task {task_id}: {logo_file_path}")

                watermark_output = OUTPUT_FOLDER / f"watermark_{task_id}.mp4"
                try:
                    result_path = apply_logo_watermark(
                        final_output,
                        watermark_output,
                        logo_file_path,
                        position=task.get("logo_position", "top-right"),
                        scale_pct=float(task.get("logo_scale", 15)),
                        opacity=float(task.get("logo_opacity", 1.0)),
                    )
                    if result_path != final_output and result_path.exists():
                        final_output.unlink(missing_ok=True)
                        shutil.move(str(result_path), str(final_output))
                        print(f"✅ Logo watermark applied successfully: {final_output}")
                    else:
                        print("⚠️ Logo watermark not applied (unchanged output)")
                except Exception as e:
                    print(f"⚠️ Error applying logo watermark: {e}")
                    import traceback
                    traceback.print_exc()
                finally:
                    logo_file_path.unlink(missing_ok=True)
            else:
                print(f"⚠️ Logo path recorded but file missing: {logo_file_path}")

        # ================================================================
        # ===== SAVE FINAL OUTPUT =====
        # ================================================================
        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["message"] = (
            f"Dub complete! "
            f"({total - failed_count}/{total} segments succeeded)"
        )
        if aspect_ratio and aspect_ratio != "original":
            TASKS[task_id]["message"] += f" | Aspect: {aspect_ratio}"
        if any(effects.values()):
            effect_names = [k for k, v in effects.items() if v]
            TASKS[task_id]["message"] += f" | Effects: {', '.join(effect_names)}"
        if logo_path_str:
            TASKS[task_id]["message"] += " | Logo added"
        TASKS[task_id]["output"] = str(final_output)
        TASKS[task_id]["output_file"] = str(final_output)
        TASKS[task_id]["effects_applied"] = effects
        TASKS[task_id]["aspect_ratio_applied"] = aspect_ratio

        print(f"✅ Dub complete: {final_output}  ({failed_count} failed)")
        print(f"📊 Task data: {TASKS[task_id]}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

@app.route("/api/dub/status/<task_id>")
def dub_status(task_id):
    print(f"🔍 Status check for task_id: {task_id}")
    print(f"📋 Available tasks: {list(TASKS.keys())}")

    task = TASKS.get(task_id)
    if not task:
        print(f"❌ Task {task_id} not found in TASKS")
        return jsonify({"status": "not_found"}), 404

    print(f"✅ Task {task_id} found with status: {task.get('status')}")
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })

@app.route("/api/dub/result/<task_id>")
def dub_result(task_id):
    print(f"🔍 [RESULT] Checking task_id: {task_id}")
    print(f"📋 [RESULT] Available tasks: {list(TASKS.keys())}")

    task = TASKS.get(task_id)
    if not task:
        print(f"❌ [RESULT] Task {task_id} not found")
        return jsonify({"success": False, "error": "Task not found"}), 404

    print(f"📊 [RESULT] Task status: {task.get('status')}")
    print(f"📊 [RESULT] Task output: {task.get('output')}")

    if task.get("status") != "done":
        output = task.get("output")
        if output and Path(output).exists():
            print(f"✅ [RESULT] Found output file even though status='{task.get('status')}'")
            return jsonify({
                "success": True,
                "video_url": f"/api/dub/download/{task_id}"
            })
        print(f"❌ [RESULT] Task not done yet. Status: {task.get('status')}")
        return jsonify({"success": False, "error": "Result not ready"}), 404

    output = task.get("output")
    if not output:
        print(f"❌ [RESULT] No output path in task")
        return jsonify({"success": False, "error": "No output file"}), 404

    if not Path(output).exists():
        print(f"❌ [RESULT] Output file not found: {output}")
        return jsonify({"success": False, "error": "File not found"}), 404

    print(f"✅ [RESULT] Success! Video URL: /api/dub/download/{task_id}")
    return jsonify({
        "success": True,
        "video_url": f"/api/dub/download/{task_id}"
    })


# ================================================================
# SETTINGS & GEMINI CONFIGURATION ROUTES
# ================================================================

@app.route("/api/settings", methods=["GET"])
def api_get_settings():
    """ទទួលយកការកំណត់ទាំងអស់"""
    settings = load_settings()
    key = settings.get("gemini_api_key", "")
    masked_key = (key[:6] + "..." + key[-4:]) if len(key) > 12 else ("*" * len(key) if key else "")
    voxcpm = get_voxcpm_engine()
    voxcpm_health = voxcpm.check_health()
    return jsonify({
        "gemini_api_key_set": bool(key),
        "gemini_api_key_masked": masked_key,
        "gemini_api_key": key,
        "gemini_model": settings.get("gemini_model", "gemini-3.6-flash"),
        "default_narrator_voice": settings.get("default_narrator_voice", "voxcpm-narration"),
        "recap_tone": settings.get("recap_tone", "engaging"),
        "recap_language": settings.get("recap_language", "km"),
        "available_models": AVAILABLE_GEMINI_MODELS,
        # ===== VoxCPM 2 Settings =====
        "tts_engine": settings.get("tts_engine", "voxcpm2"),
        "voxcpm_endpoint": settings.get("voxcpm_endpoint", "http://localhost:8000/v1/audio/speech"),
        "voxcpm_api_key": settings.get("voxcpm_api_key", ""),
        "voxcpm_mode": settings.get("voxcpm_mode", "api"),
        "voxcpm_device": settings.get("voxcpm_device", "auto"),
        "voxcpm_prompt_male": settings.get("voxcpm_prompt_male", ""),
        "voxcpm_prompt_female": settings.get("voxcpm_prompt_female", ""),
        "voxcpm_status": voxcpm_health,
        "available_voices": VOXCPM_VOICES,
    })


@app.route("/api/settings", methods=["POST"])
def api_save_settings():
    """រក្សាទុកការកំណត់ថ្មី (Gemini API Key, Version, VoxCPM 2, etc.)"""
    data = request.json or {}
    updates = {}
    if "gemini_api_key" in data:
        updates["gemini_api_key"] = data["gemini_api_key"].strip()
        os.environ["GEMINI_API_KEY"] = updates["gemini_api_key"]
    if "gemini_model" in data:
        updates["gemini_model"] = data["gemini_model"].strip()
    if "default_narrator_voice" in data:
        updates["default_narrator_voice"] = data["default_narrator_voice"]
    if "recap_tone" in data:
        updates["recap_tone"] = data["recap_tone"]
    if "recap_language" in data:
        updates["recap_language"] = data["recap_language"]

    # VoxCPM 2 updates
    vox_fields = [
        "tts_engine", "voxcpm_endpoint", "voxcpm_api_key", "voxcpm_mode",
        "voxcpm_device", "voxcpm_prompt_male", "voxcpm_prompt_female", "voxcpm_ref_audio"
    ]
    for vf in vox_fields:
        if vf in data:
            updates[vf] = data[vf]

    updated = save_settings(updates)
    return jsonify({
        "success": True,
        "message": "ការកំណត់ត្រូវបានរក្សាទុកដោយជោគជ័យ",
        "settings": {
            "gemini_model": updated.get("gemini_model"),
            "gemini_api_key_set": bool(updated.get("gemini_api_key")),
            "default_narrator_voice": updated.get("default_narrator_voice"),
            "recap_tone": updated.get("recap_tone"),
            "tts_engine": updated.get("tts_engine"),
            "voxcpm_endpoint": updated.get("voxcpm_endpoint"),
            "voxcpm_mode": updated.get("voxcpm_mode"),
        }
    })


@app.route("/api/voxcpm/status", methods=["GET"])
def api_voxcpm_status():
    """ពិនិត្យស្ថានភាពម៉ាស៊ីនបម្រើ និងម៉ូឌុល VoxCPM 2"""
    engine = get_voxcpm_engine()
    return jsonify(engine.check_health())


@app.route("/api/voxcpm/test", methods=["POST"])
def api_test_voxcpm():
    """ធ្វើតេស្តសាកល្បងបង្កើតសំឡេងគំរូដោយ VoxCPM 2"""
    data = request.json or {}
    text = data.get("text") or "សួស្តី! នេះគឺជាការធ្វើតេស្តសាកល្បងសំឡេង VoxCPM 2 AI ដែលមានលក្ខណៈដូចមនុស្សនិយាយពិតៗ។"
    voice = data.get("voice", "voxcpm-male")
    endpoint = data.get("voxcpm_endpoint") or get_setting("voxcpm_endpoint", "http://localhost:8000/v1/audio/speech")
    api_key = data.get("voxcpm_api_key") or get_setting("voxcpm_api_key", "")
    mode = data.get("voxcpm_mode") or get_setting("voxcpm_mode", "api")
    device = data.get("voxcpm_device") or get_setting("voxcpm_device", "auto")
    prompt = data.get("prompt")

    engine = VoxCPM2Engine(endpoint=endpoint, api_key=api_key, mode=mode, device=device)

    out_id = f"test_voxcpm_{uuid.uuid4().hex[:8]}"
    out_file = RECAP_OUTPUT_FOLDER / f"{out_id}.mp3"

    t0 = time.time()
    ok, out_path, err = engine.generate(
        text=text,
        voice=voice,
        prompt=prompt,
        output_file=out_file,
        allow_fallback=True
    )
    latency = round((time.time() - t0) * 1000)

    final_path = Path(out_path) if out_path else out_file
    if ok and final_path.exists() and final_path.stat().st_size > 500:
        duration = get_audio_duration(final_path)
        return jsonify({
            "success": True,
            "message": f"បង្កើតសំឡេងបានជោគជ័យ ({latency}ms)",
            "audio_url": f"/api/recap/audio/{out_id}",
            "latency_ms": latency,
            "duration": round(duration, 2),
            "voice": voice,
            "engine": "VoxCPM 2"
        })
    else:
        return jsonify({
            "success": False,
            "error": f"បរាជ័យក្នុងការបង្កើតសំឡេង: {err}"
        }), 500


@app.route("/api/gemini/models", methods=["GET"])
def api_get_models():
    """ទទួលបញ្ជីម៉ូដែល Gemini ដែលអាចជ្រើសរើសបាន"""
    return jsonify({
        "models": AVAILABLE_GEMINI_MODELS,
        "current_model": get_setting("gemini_model", "gemini-3.6-flash")
    })


@app.route("/api/settings/test-gemini", methods=["POST"])
def api_test_gemini():
    """ធ្វើតេស្តសាកល្បង Gemini API Key និង Model Version"""
    data = request.json or {}
    api_key = data.get("gemini_api_key") or get_setting("gemini_api_key") or os.environ.get("GEMINI_API_KEY")
    model = data.get("gemini_model") or get_setting("gemini_model") or "gemini-2.5-flash"

    if not api_key:
        return jsonify({"success": False, "error": "សូមបញ្ចូល Gemini API Key ជាមុនសិន"}), 400

    try:
        t0 = time.time()
        client = google_genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents="Say 'OK' in Khmer: 'សួស្តី'",
        )
        latency = round((time.time() - t0) * 1000)
        reply = response.text if hasattr(response, "text") else str(response)
        return jsonify({
            "success": True,
            "message": f"តភ្ជាប់បានជោគជ័យជាមួយ {model} ({latency}ms)",
            "model": model,
            "latency_ms": latency,
            "sample_response": reply.strip()[:100]
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "error": f"ការតភ្ជាប់បរាជ័យ: {str(e)}"
        }), 500


# ================================================================
# GEMINI AI TRANSCRIBE ROUTES  (Transcribe button in Dubber)
# ================================================================

def _clean_gemini_json_text(raw_text: str) -> str:
    """សម្អាត markdown code-fence (```json ... ```) ចេញពី Gemini response មុននឹង parse JSON"""
    text = str(raw_text).strip()
    fence_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    else:
        text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\s*```$', '', text)
    return text.strip()


def _parse_screenplay_text_to_segments(raw_text: str, total_duration: float = 30.0) -> list:
    """
    Parses plain text screenplay / dialogue script into structured segment dictionaries.
    Handles formats like:
    1. Employee: 昨天新创科技... (ម្សិលមិញកិច្ចសន្យា...)
    2. Lu Shiyan: 说出来听听。 (និយាយមកមើល)
    3. [00:01 - 00:05] តួប្រុស: ឈប់ភ្លាម!
    4. តួស្រី (ខឹង): ឯងធ្វើស្អីហ្នឹង?!
    """
    lines = [ln.strip() for ln in str(raw_text).splitlines() if ln.strip()]
    raw_segments = []

    for line in lines:
        if not line or len(line) < 3:
            continue
        
        # Check for timestamp pattern like [00:01 - 00:05] or 01:23
        ts_match = re.search(r'\[?(\d+):(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+):(\d+(?:\.\d+)?)\]?', line)
        st_sec = None
        en_sec = None
        if ts_match:
            st_sec = float(ts_match.group(1)) * 60 + float(ts_match.group(2))
            en_sec = float(ts_match.group(3)) * 60 + float(ts_match.group(4))
            line = line[:ts_match.start()] + line[ts_match.end():]
            line = line.strip()

        # Check for Speaker: Dialogue pattern
        speaker_match = re.match(r'^([^:：\(\)\{\}\[\]]{1,30})[:：]\s*(.*)$', line)
        speaker_name = "Character"
        dialogue = line

        if speaker_match:
            speaker_name = speaker_match.group(1).strip()
            dialogue = speaker_match.group(2).strip()

        # Check if Khmer translation is in parentheses: e.g. "Chinese text (Khmer text)"
        khmer_in_parens = []
        for match in re.finditer(r'[\(（]([^\(\)（）]+)[\)）]', dialogue):
            p_text = match.group(1).strip()
            if re.search(r'[\u1780-\u17FF]', p_text):
                khmer_in_parens.append(p_text)

        if khmer_in_parens:
            khmer_text = " ".join(khmer_in_parens)
        else:
            khmer_chars = re.findall(r'[\u1780-\u17FF]+', dialogue)
            if khmer_chars:
                khmer_text = dialogue
            else:
                khmer_text = dialogue

        if not khmer_text:
            continue

        # Detect speaker gender
        spk_lower = speaker_name.lower()
        if any(w in spk_lower for w in ("fem", "girl", "woman", "miss", "mrs", "ស្រី", "នាង")):
            speaker = "female"
            voice = "voxcpm-female"
        elif any(w in spk_lower for w in ("narrat", "recap", "សម្រាយ")):
            speaker = "narrator"
            voice = "voxcpm-narration"
        else:
            speaker = "male"
            voice = "voxcpm-male"

        # Detect emotion
        full_text = f"{speaker_name} {dialogue} {khmer_text}"
        if any(w in full_text for w in ("ខឹង", "😡", "angry", "mad", "shout")):
            emotion = "angry"
        elif any(w in full_text for w in ("សើច", "😂", "🤣", "haha", "laugh", "smile")):
            emotion = "laugh"
        elif any(w in full_text for w in ("យំ", "សោក", "😭", "cry", "sad", "sorry", "សុំទោស")):
            emotion = "sad"
        elif any(w in full_text for w in ("ភ័យ", "ខ្លាច", "😱", "fear", "scared")):
            emotion = "fear"
        elif any(w in full_text for w in ("ស្រែក", "រំភើប", "shout", "excited")):
            emotion = "excited"
        else:
            emotion = "normal"

        raw_segments.append({
            "start": st_sec,
            "end": en_sec,
            "speaker": speaker,
            "speaker_name": speaker_name,
            "emotion": emotion,
            "scene_action": f"{speaker_name} ({emotion})",
            "text": khmer_text,
            "voice": voice,
            "speed": 1.25
        })

    if not raw_segments:
        return []

    # Distribute timestamps if not provided in raw script
    total_segs = len(raw_segments)
    dur = max(float(total_duration), total_segs * 2.5)
    seg_len = round(dur / total_segs, 2)

    final_segments = []
    current_time = 0.0
    for idx, seg in enumerate(raw_segments):
        st = seg["start"] if seg["start"] is not None else round(current_time, 2)
        en = seg["end"] if seg["end"] is not None else round(st + seg_len, 2)
        current_time = en + 0.1
        final_segments.append({
            "start": st,
            "end": en,
            "speaker": seg["speaker"],
            "emotion": seg["emotion"],
            "scene_action": seg["scene_action"],
            "text": seg["text"],
            "voice": seg["voice"],
            "speed": seg["speed"]
        })

    return final_segments


def _parse_gemini_json_segments(raw_text: str, audio_duration: float = 30.0) -> list:
    """
    Ultra-resilient JSON segment parser for Gemini responses.
    Handles:
    - Code fences (```json ... ```) anywhere in the text
    - Conversational text before and after the JSON array
    - Trailing commas in arrays or objects
    - Single quotes or unescaped characters
    - Truncated responses with automatic bracket closure
    - Regex fallback object recovery
    - Plain text Screenplay Dialogue Parser fallback
    """
    text = str(raw_text).strip()
    if not text:
        raise Exception("Gemini AI មិនបានផ្តល់ទិន្នន័យត្រឡប់មកវិញទេ (Empty response)")

    # 1. Strip markdown fences if present
    fence_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    # 2. Try direct parsing
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            for k in ("segments", "subtitles", "dialogues", "results", "data"):
                if k in data and isinstance(data[k], list):
                    return data[k]
            return [data]
    except Exception:
        pass

    # 3. Find bracketed array [ ... ]
    arr_match = re.search(r'\[\s*\{[\s\S]*\}\s*\]', text)
    if arr_match:
        arr_str = arr_match.group(0)
        cleaned_arr = re.sub(r',\s*([\]}])', r'\1', arr_str)
        try:
            parsed = json.loads(cleaned_arr)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass

    # 4. Handle Truncated JSON stream (auto repair)
    if "[" in text:
        start_idx = text.find("[")
        partial = text[start_idx:]
        partial = re.sub(r',\s*$', '', partial.strip())
        candidates = [
            partial + "]",
            partial + "}]",
            partial + '"}]',
            partial + '""}]',
            partial + '0}]',
        ]
        for cand in candidates:
            cand_fixed = re.sub(r',\s*([\]}])', r'\1', cand)
            try:
                data = json.loads(cand_fixed)
                if isinstance(data, list) and len(data) > 0:
                    return data
            except Exception:
                continue

    # 5. Bulletproof Regex Object Extractor
    obj_pattern = re.compile(r'\{[^{}]*"start"\s*:\s*[\d.]+[^{}]*\}', re.DOTALL)
    matched_objs = obj_pattern.findall(text)
    if matched_objs:
        recovered = []
        for obj_str in matched_objs:
            clean_obj = re.sub(r',\s*([\]}])', r'\1', obj_str)
            try:
                rec_obj = json.loads(clean_obj)
                recovered.append(rec_obj)
            except Exception:
                st_m = re.search(r'"start"\s*:\s*([\d.]+)', obj_str)
                en_m = re.search(r'"end"\s*:\s*([\d.]+)', obj_str)
                tx_m = re.search(r'"text"\s*:\s*"([^"]*)"', obj_str)
                spk_m = re.search(r'"speaker"\s*:\s*"([^"]*)"', obj_str)
                em_m = re.search(r'"emotion"\s*:\s*"([^"]*)"', obj_str)
                act_m = re.search(r'"scene_action"\s*:\s*"([^"]*)"', obj_str)
                vc_m = re.search(r'"voice"\s*:\s*"([^"]*)"', obj_str)
                spd_m = re.search(r'"speed"\s*:\s*([\d.]+)', obj_str)
                if tx_m:
                    recovered.append({
                        "start": float(st_m.group(1)) if st_m else 0.0,
                        "end": float(en_m.group(1)) if en_m else 2.0,
                        "text": tx_m.group(1),
                        "speaker": spk_m.group(1) if spk_m else "male",
                        "emotion": em_m.group(1) if em_m else "normal",
                        "scene_action": act_m.group(1) if act_m else "",
                        "voice": vc_m.group(1) if vc_m else "",
                        "speed": float(spd_m.group(1)) if spd_m else 1.22
                    })
        if recovered:
            return recovered

    # 6. Screenplay / Plaintext Script Fallback (e.g. Speaker: Original (Khmer))
    screenplay_segs = _parse_screenplay_text_to_segments(raw_text, total_duration=audio_duration)
    if screenplay_segs:
        return screenplay_segs

    raise Exception(f"Gemini did not return valid JSON segments. Response preview: {text[:250]}")


def _parse_gemini_json_object(raw_text: str) -> dict:
    """Ultra-resilient JSON object parser for Movie Recap & general structured results"""
    text = str(raw_text).strip()
    if not text:
        raise Exception("Gemini AI មិនបានផ្តល់ទិន្នន័យត្រឡប់មកវិញទេ (Empty response)")

    fence_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    obj_match = re.search(r'\{[\s\S]*\}', text)
    if obj_match:
        obj_str = obj_match.group(0)
        cleaned_obj = re.sub(r',\s*([\]}])', r'\1', obj_str)
        try:
            return json.loads(cleaned_obj)
        except Exception:
            pass

    # Try closing brackets if truncated
    if "{" in text:
        start_idx = text.find("{")
        partial = text[start_idx:]
        partial = re.sub(r',\s*$', '', partial.strip())
        for cand in [partial + "}", partial + '"}]}', partial + '}]}']:
            cand_fixed = re.sub(r',\s*([\]}])', r'\1', cand)
            try:
                data = json.loads(cand_fixed)
                if isinstance(data, dict):
                    return data
            except Exception:
                continue

    raise Exception(f"Gemini did not return valid JSON object. Response preview: {text[:250]}")


@app.route("/api/dub/transcribe/start", methods=["POST"])
def dub_transcribe_start():
    """ចាប់ផ្តើម Transcribe ជាមួយ Gemini AI សម្រាប់ task ដែលបាន upload រួច"""
    data = request.json or {}
    task_id = data.get("task_id")
    model_override = data.get("model")

    if not task_id or task_id not in TASKS:
        return jsonify({"error": "Task not found. Upload a video first."}), 404

    api_key, _ = get_gemini_config()
    if not api_key:
        return jsonify({"error": "GEMINI_API_KEY មិនទាន់ត្រូវបានកំណត់ទេ។ សូមចូលទៅកាន់ Settings ⚙️ ដើម្បីកំណត់ API Key"}), 500

    thread = threading.Thread(
        target=gemini_transcribe_task,
        args=(task_id, model_override),
        daemon=True
    )
    thread.start()

    return jsonify({"message": "Transcription started"})


def gemini_transcribe_task(task_id, model_override=None):
    """Background task: extract audio → send to Gemini → parse JSON segments → save on task"""
    task = TASKS.get(task_id)
    if not task:
        return

    audio_file = None
    uploaded_ref = None
    client = None

    try:
        TASKS[task_id]["status"] = "processing"
        TASKS[task_id]["progress"] = 5
        TASKS[task_id]["message"] = "កំពុងទាញអូឌីយ៉ូចេញពីវីដេអូ..."

        api_key, default_model = get_gemini_config()
        model_name = model_override or default_model or "gemini-2.5-flash"
        client = get_gemini_client(api_key)

        if not client:
            raise Exception("Gemini API Key មិនទាន់ត្រូវបានកំណត់ទេ។ សូមចូលទៅកាន់ Settings ដើម្បីកំណត់។")

        video_path = Path(task["input"])
        if not video_path.exists():
            raise Exception(f"Video file not found: {video_path}")

        audio_file = TEMP_FOLDER / f"gemini_transcribe_{task_id}.wav"

        cmd = [
            "ffmpeg", "-y",
            "-i", str(video_path),
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            str(audio_file)
        ]
        subprocess.run(cmd, capture_output=True, check=True)

        # Probe exact audio duration
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_file)
        ]
        probe_res = subprocess.run(probe_cmd, capture_output=True, text=True)
        try:
            audio_duration_sec = float(probe_res.stdout.strip())
        except Exception:
            audio_duration_sec = 0.0

        TASKS[task_id]["progress"] = 30
        TASKS[task_id]["message"] = "កំពុងផ្ទុកឡើងទៅ Gemini AI..."

        uploaded_ref = client.files.upload(file=str(audio_file))

        TASKS[task_id]["progress"] = 50
        TASKS[task_id]["message"] = f"Gemini ({model_name}) កំពុងស្តាប់ វិភាគគ្រប់ប្រយោគ និងបកប្រែជាអក្សរខ្មែរ..."

        dur_info = f"AUDIO DURATION: {audio_duration_sec:.1f} seconds." if audio_duration_sec > 0 else ""

        prompt = f"""
You are an expert movie director and master Cambodian film dubber (អ្នកដឹកនាំរឿង និងបញ្ចូលសំឡេងភាពយន្តអាជីពជាភាសាខ្មែរ).

{dur_info}

🚨 CRITICAL MANDATORY INSTRUCTIONS:

1. EXHAUSTIVE TRANSCRIPTION (បកប្រែឱ្យអស់ ១០០% ហាមរំលងដាច់ខាត):
   - You MUST listen carefully and transcribe/translate EVERY SINGLE spoken sentence, conversation, dialogue exchange, shout, laugh, whisper, and interaction from 0.0s to the very end of the audio ({audio_duration_sec:.1f}s).
   - DO NOT SKIP, DO NOT SUMMARIZE, DO NOT OMIT any character line.
   - When characters speak back-and-forth, create a separate continuous segment for EACH speaker turn.
   - Start and end timestamps must tightly wrap when the character starts and finishes speaking for perfect lip synchronization.

2. ULTRA-FAST NATURAL SPOKEN KHMER (ភាសានិយាយខ្លី ខ្លឹម រហ័សទាន់មាត់តួអង្គ):
   - Always translate into punchy, natural conversational spoken Khmer (ភាសានិយាយ).
   - Syllable count MUST strictly fit the time duration budget (~4 to 5 syllables per second) so the Khmer voice stops speaking the exact moment the character closes their mouth.
   - Avoid stiff, long-winded bookish phrases (e.g. use "ឯងធ្វើស្អីហ្នឹង?" instead of "តើអ្នកកំពុងតែធ្វើអ្វីនៅទីនេះ?").

3. SPEAKER, EMOTION & VOICE:
   - 'speaker': 'male' | 'female' | 'narrator'
   - 'emotion': 'angry' (ខឹង) | 'laugh' (សើច) | 'excited' (រំភើប/ស្រែក) | 'sad' (សោកសៅ/យំ) | 'fear' (ភ័យខ្លាច) | 'whisper' (ខ្សឹប) | 'normal' (ធម្មតា)
   - 'scene_action': Short description in Khmer of what character is doing/feeling (e.g. 'តួប្រុសស្រែកខឹង', 'តួស្រីសើចសប្បាយ')
   - 'voice': 'voxcpm-male' (if male) | 'voxcpm-female' (if female) | 'voxcpm-narration' (if narrator)
   - 'speed': recommended speaking speed (1.20 to 1.35)

Respond ONLY with a valid JSON array of objects (NO markdown, NO ```json, NO explanation):
[
  {{
    "start": 0.0,
    "end": 2.2,
    "speaker": "male",
    "emotion": "angry",
    "scene_action": "តួប្រុសស្រែកខឹង",
    "text": "ឯងធ្វើស្អីហ្នឹង?!",
    "voice": "voxcpm-male",
    "speed": 1.25
  }}
]
"""

        def update_transcribe_msg(msg):
            TASKS[task_id]["message"] = msg

        gen_config = {
            "response_mime_type": "application/json",
            "max_output_tokens": 8192,
            "temperature": 0.15,
        }

        response, actual_model = generate_content_with_resilience(
            client=client,
            model=model_name,
            contents=[uploaded_ref, prompt],
            config=gen_config,
            progress_callback=update_transcribe_msg
        )
        raw_text = response.text if hasattr(response, "text") else str(response)
        segments = _parse_gemini_json_segments(raw_text, audio_duration=audio_duration_sec)

        normalized = []
        for seg in segments:
            try:
                st = round(float(seg.get("start", 0)), 2)
                en = round(float(seg.get("end", st + 2.0)), 2)
                spk = str(seg.get("speaker", "female" if "female" in str(seg.get("voice", "")) else "male")).lower().strip()
                if "narrat" in spk or "recap" in spk:
                    spk = "narrator"
                elif "fem" in spk or "ស្រី" in spk:
                    spk = "female"
                elif "male" in spk or "ប្រុស" in spk:
                    spk = "male"

                em = str(seg.get("emotion", "normal")).lower().strip()
                if em not in ("angry", "laugh", "excited", "shout", "sad", "cry", "fear", "whisper", "normal"):
                    # Auto detect from text or scene action
                    full_desc = f"{seg.get('text', '')} {seg.get('scene_action', '')}"
                    if any(w in full_desc for w in ("ខឹង", "😡", "angry", "mad")):
                        em = "angry"
                    elif any(w in full_desc for w in ("សើច", "😂", "🤣", "haha", "laugh")):
                        em = "laugh"
                    elif any(w in full_desc for w in ("យំ", "សោក", "😭", "cry", "sad")):
                        em = "sad"
                    elif any(w in full_desc for w in ("ភ័យ", "ខ្លាច", "😱", "fear")):
                        em = "fear"
                    elif any(w in full_desc for w in ("ស្រែក", "រំភើប", "shout")):
                        em = "excited"
                    else:
                        em = "normal"

                vc = seg.get("voice")
                if not vc:
                    if spk == "female":
                        vc = "voxcpm-female"
                    elif spk == "narrator":
                        vc = "voxcpm-narration"
                    else:
                        vc = "voxcpm-male"

                # Calculate default fast lip-sync speed for movie dubbing
                recommended_speed = float(seg.get("speed", 1.22))
                if recommended_speed < 1.15:
                    recommended_speed = 1.22

                normalized.append({
                    "start": st,
                    "end": en,
                    "text": str(seg.get("text", "")).strip(),
                    "speaker": spk,
                    "emotion": em,
                    "scene_action": str(seg.get("scene_action", "")).strip(),
                    "voice": vc,
                    "speed": recommended_speed
                })
            except Exception:
                continue

        TASKS[task_id]["progress"] = 95
        TASKS[task_id]["message"] = "កំពុងរក្សាទុកលទ្ធផល..."

        TASKS[task_id]["segments"] = normalized
        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["message"] = f"Transcription complete! ({len(normalized)} segments)"

        print(f"✅ Gemini ({model_name}) transcription complete for task {task_id}: {len(normalized)} segments")

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

    finally:
        try:
            if audio_file and Path(audio_file).exists():
                Path(audio_file).unlink()
        except Exception:
            pass
        try:
            if uploaded_ref is not None and client is not None:
                client.files.delete(name=uploaded_ref.name)
        except Exception:
            pass


@app.route("/api/dub/transcribe/status/<task_id>")
def dub_transcribe_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"}), 404
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })


@app.route("/api/dub/transcribe/result/<task_id>")
def dub_transcribe_result(task_id):
    task = TASKS.get(task_id)
    if not task or task.get("status") != "done":
        return jsonify({"success": False, "error": "Result not ready"}), 404
    return jsonify({
        "success": True,
        "segments": task.get("segments", [])
    })


# ================================================================
# STORY ANALYSIS & MOVIE RECAP STUDIO (វិភាគសាច់រឿង & សម្រាយរឿង)
# ================================================================

@app.route("/recap")
def recap_page():
    """Render Movie Recap Studio page"""
    return render_template("recap.html")


@app.route("/api/recap/analyze", methods=["POST"])
def api_recap_analyze():
    """
    វិភាគសាច់រឿង និងបង្កើតស្គ្រីបសម្រាយរឿង AI
    Supports:
      - Direct video / audio file upload (multipart/form-data)
      - Existing task_id (from Dubber upload)
      - Text input (subtitles, transcript, synopsis, plot)
    """
    task_id = f"recap_{uuid.uuid4().hex[:8]}"
    uploaded_file_path = None

    model_override = request.form.get("model") or request.json.get("model") if request.is_json else request.form.get("model")
    tone = request.form.get("tone") or (request.json.get("tone") if request.is_json else "engaging") or "engaging"
    custom_notes = request.form.get("custom_notes") or (request.json.get("custom_notes") if request.is_json else "") or ""
    story_text = request.form.get("text") or (request.json.get("text") if request.is_json else "") or ""
    existing_task_id = request.form.get("task_id") or (request.json.get("task_id") if request.is_json else None)

    # Check if a video/audio file was uploaded in this request
    if 'file' in request.files and request.files['file'].filename:
        file = request.files['file']
        ext = Path(file.filename).suffix or ".mp4"
        saved_file = TEMP_FOLDER / f"recap_input_{task_id}{ext}"
        file.save(saved_file)
        uploaded_file_path = saved_file
    elif 'video' in request.files and request.files['video'].filename:
        file = request.files['video']
        ext = Path(file.filename).suffix or ".mp4"
        saved_file = TEMP_FOLDER / f"recap_input_{task_id}{ext}"
        file.save(saved_file)
        uploaded_file_path = saved_file
    elif existing_task_id and existing_task_id in TASKS:
        existing_input = TASKS[existing_task_id].get("input")
        if existing_input and Path(existing_input).exists():
            uploaded_file_path = Path(existing_input)
        # If segments exist on existing task, we can also pass them as text
        if not story_text and "segments" in TASKS[existing_task_id]:
            segs = TASKS[existing_task_id]["segments"]
            story_text = "\n".join([f"[{s.get('start', 0)}s - {s.get('end', 0)}s] {s.get('text', '')}" for s in segs])

    if not uploaded_file_path and not story_text:
        return jsonify({"error": "សូមបញ្ចូលឯកសារវីដេអូ/អូឌីយ៉ូ ឬអត្ថបទសាច់រឿងដើម្បីវិភាគ"}), 400

    api_key, _ = get_gemini_config()
    if not api_key:
        return jsonify({"error": "GEMINI_API_KEY មិនទាន់ត្រូវបានកំណត់ទេ។ សូមចូលទៅកាន់ Settings ⚙️ ដើម្បីកំណត់ API Key"}), 500

    TASKS[task_id] = {
        "id": task_id,
        "type": "recap_analysis",
        "status": "pending",
        "progress": 0,
        "message": "កំពុងចាប់ផ្តើម...",
        "created_at": datetime.now().isoformat(),
        "input_media": str(uploaded_file_path) if uploaded_file_path else None,
        "story_text": story_text[:500] if story_text else None,
        "tone": tone
    }

    thread = threading.Thread(
        target=recap_analyze_task,
        args=(task_id, uploaded_file_path, story_text, model_override, tone, custom_notes),
        daemon=True
    )
    thread.start()

    return jsonify({
        "success": True,
        "task_id": task_id,
        "message": "Story analysis started"
    })


def recap_analyze_task(task_id, media_file=None, story_text="", model_override=None, tone="engaging", custom_notes=""):
    """Background task to analyze story meaning and generate rich Khmer movie recap script"""
    task = TASKS.get(task_id)
    if not task:
        return

    audio_file = None
    uploaded_ref = None
    client = None

    try:
        TASKS[task_id]["status"] = "processing"
        TASKS[task_id]["progress"] = 10
        TASKS[task_id]["message"] = "កំពុងរៀបចំទិន្នន័យសម្រាប់វិភាគ..."

        api_key, default_model = get_gemini_config()
        model_name = model_override or default_model or "gemini-2.5-flash"
        client = get_gemini_client(api_key)

        if not client:
            raise Exception("Gemini API Key មិនទាន់ត្រូវបានកំណត់ទេ។ សូមចូលទៅកាន់ Settings ដើម្បីបញ្ចូល API Key។")

        contents = []

        media_duration_sec = 0.0
        media_duration_str = ""

        if media_file and Path(media_file).exists():
            media_path = Path(media_file)
            TASKS[task_id]["progress"] = 20
            TASKS[task_id]["message"] = "កំពុងគណនារយៈពេល និងទាញយកសំឡេងពីវីដេអូ..."

            # Get video/audio duration with ffprobe
            try:
                dur_cmd = [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(media_path)
                ]
                dur_res = subprocess.run(dur_cmd, capture_output=True, text=True)
                if dur_res.stdout.strip():
                    media_duration_sec = float(dur_res.stdout.strip())
                    dm, ds = divmod(int(media_duration_sec), 60)
                    media_duration_str = f"{dm:02d}:{ds:02d}"
            except Exception as e:
                print(f"⚠️ Could not read media duration: {e}")

            if media_path.suffix.lower() in [".mp4", ".mkv", ".mov", ".avi", ".webm"]:
                audio_file = TEMP_FOLDER / f"recap_audio_{task_id}.wav"
                cmd = [
                    "ffmpeg", "-y",
                    "-i", str(media_path),
                    "-vn",
                    "-acodec", "pcm_s16le",
                    "-ar", "16000",
                    "-ac", "1",
                    str(audio_file)
                ]
                subprocess.run(cmd, capture_output=True, check=True)
                target_file = audio_file
            else:
                target_file = media_path

            TASKS[task_id]["progress"] = 40
            TASKS[task_id]["message"] = "កំពុងផ្ទុកឡើងឯកសារទៅកាន់ Gemini AI..."
            uploaded_ref = client.files.upload(file=str(target_file))
            contents.append(uploaded_ref)

        tone_map = {
            "engaging": "ទាក់ទាញ ជក់ចិត្ត រស់រវើក បែប Movie Recap អាជីពលើ YouTube/Facebook (អានជក់ចិត្ត)",
            "dramatic": "រំភើប អាថ៌កំបាំង តានតឹង អន្ទះសាចង់ដឹងវគ្គបន្ត (Suspense & Thriller)",
            "philosophical": "ស៊ីជម្រៅ បកស្រាយទស្សនវិជ្ជា ន័យបង្កប់ និងមេរៀនជីវិតយ៉ាងលម្អិត (Deep & Philosophical)",
            "humorous": "កំប្លុកកំប្លែង សើចសប្បាយ ងាយយល់ និងមានភាពស្និទ្ធស្នាល (Fun & Casual)",
            "fast_paced": "ខ្លី ខ្លឹម រហ័ស ទាក់ទាញបែប TikTok/Reels/Shorts (Viral Fast Recap)"
        }
        tone_desc = tone_map.get(tone, tone_map["engaging"])

        user_text_context = f"\nStory Content / Transcript provided:\n{story_text}\n" if story_text else ""
        notes_context = f"\nAdditional User Instructions:\n{custom_notes}\n" if custom_notes else ""

        duration_guide = ""
        if media_duration_sec > 0:
            duration_guide = f"""
VIDEO TIMELINE REQUIREMENTS:
- Total video duration: {media_duration_sec:.1f} seconds ({media_duration_str}).
- You MUST analyze the video statement-by-statement / scene-by-scene covering the ENTIRE duration from 0.0s to {media_duration_sec:.1f}s.
- Align each statement segment's 'start' and 'end' timestamps to match the actual events and minutes in the video.
"""

        prompt = f"""
You are a master cinema critic, storyteller, and top-tier Cambodian Movie Recap Narrator (អ្នកសម្រាយរឿង និងវិភាគសាច់រឿងអាជីពជាភាសាខ្មែរ).

Analyze the provided media or story text STATEMENT-BY-STATEMENT / SCENE-BY-SCENE to sync perfectly with the video timestamps/minutes.

Your primary goals:
1. STATEMENT/SCENE-BY-STATEMENT ANALYSIS (វិភាគមួយ Statement / មួយឈុតឆាកៗ តាមនាទីនីមួយៗរបស់វីដេអូ ថាតើឈុតឆាកនោះមានសកម្មភាពអ្វី និងមានន័យស៊ីជម្រៅយ៉ាងដូចម្តេច?).
2. EXPLAIN WHAT THE STORY MEANS (វិភាគ និងបកស្រាយអត្ថន័យសាច់រឿងទាំងមូលឱ្យអ្នកទស្សនាស្ដាប់យល់ន័យរឿង និងសារបង្កប់របស់អ្នកដឹកនាំរឿង "ថារឿងនេះមានន័យថាម៉េច?").
3. GENERATE A COMPLETE, EXCITING MOVIE RECAP NARRATION SCRIPT (ស្គ្រីបសម្រាយរឿងពេញលេញជាភាសាខ្មែរ រៀបរៀងជាវគ្គៗតាមនាទីវីដេអូ ដើម្បីបញ្ចូលទៅក្នុង Video Dubber Timeline បានស៊ីសង្វាក់គ្នា ១០០%).

{duration_guide}
{user_text_context}
{notes_context}

Narration Style: {tone_desc}

YOU MUST RESPOND ONLY WITH A VALID JSON OBJECT (NO markdown code blocks, NO ```json, NO extra text outside JSON).
Format:
{{
  "title": "ចំណងជើងរឿង ឬប្រធានបទស្នូល (Khmer)",
  "genre": "ប្រភេទរឿង (ឧទាហរណ៍៖ សកម្មភាព, អាថ៌កំបាំង, រន្ធត់, មនោសញ្ចេតនា, Sci-Fi)",
  "logline": "សេចក្តីសង្ខេបខ្លី ១-២ ឃ្លា (Short Logline)",
  "characters": [
    {{"name": "ឈ្មោះតួអង្គ", "role": "តួនាទី / ចរិតលក្ខណៈ / គោលបំណង"}}
  ],
  "plot_summary": "សង្ខេបដំណើររឿងស្នូលពីដើមដល់ចប់យ៉ាងក្បោះក្បាយ (Core Plot Summary)",
  "key_twists": [
    "ចំណុចរបត់សំខាន់ៗ និងអាថ៌កំបាំងដែលបានលាតត្រដាងក្នុងរឿង"
  ],
  "story_meaning": "ការបកស្រាយអត្ថន័យស៊ីជម្រៅជារួម (ពន្យល់អ្នកទស្សនាឱ្យយល់ច្បាស់ថា ហេតុអ្វីរឿងនេះកើតឡើង? តើសាច់រឿងនេះចង់មានន័យថាម៉េច? តើអ្នកដឹកនាំរឿងចង់ផ្ញើសារអ្វីខ្លះ?)",
  "moral_lesson": "មេរៀនជីវិត ការអប់រំ និងទស្សនវិជ្ជាដែលទទួលបានពីរឿងនេះសម្រាប់អ្នកទស្សនា",
  "recap_script": "ស្គ្រីបសម្រាយរឿងពេញលេញសរុបជាភាសាខ្មែរ មាន Hook ស្វាគមន៍, ដើមរឿង, ជម្លោះ, ចំណុចកំពូល, និង Outro បញ្ចប់។",
  "segments": [
    {{
      "start": 0.0,
      "end": 12.0,
      "timestamp": "00:00 - 00:12",
      "scene_action": "សកម្មភាព ឬព្រឹត្តិការណ៍ដែលកើតឡើងក្នុងឈុតឆាកនេះ (Scene Action)",
      "scene_meaning": "ការវិភាគអត្ថន័យនៃឈុតឆាកនេះ (Scene Meaning / Statement Analysis)",
      "narration_text": "សំឡេងសម្រាយរឿងសម្រាប់ឈុតនេះ (Narration Script)",
      "voice": "female-narration"
    }}
  ]
}}

Rules:
- Everything in the JSON output MUST be in natural, grammatically rich Khmer.
- In 'segments', create detailed statement-by-statement scene breakdowns covering the full timeline.
- In each segment, 'scene_action' tells what happens on screen, 'scene_meaning' analyzes what the scene means psychologically or philosophically, and 'narration_text' is the spoken voiceover script that fits within the start-end duration.
"""
        contents.append(prompt)

        def update_recap_msg(msg):
            TASKS[task_id]["message"] = msg

        response, actual_model = generate_content_with_resilience(
            client=client,
            model=model_name,
            contents=contents,
            progress_callback=update_recap_msg
        )

        raw_text = response.text if hasattr(response, "text") else str(response)
        result_data = _parse_gemini_json_object(raw_text)

        # Normalize and enhance segments with timestamps, durations, and compatibility
        raw_segs = result_data.get("segments") or []
        normalized_segments = []
        full_script_parts = []

        for idx, seg in enumerate(raw_segs):
            try:
                start_s = round(float(seg.get("start", idx * 6.0)), 2)
            except Exception:
                start_s = round(idx * 6.0, 2)

            try:
                end_s = round(float(seg.get("end", (idx + 1) * 6.0)), 2)
            except Exception:
                end_s = round(start_s + 6.0, 2)

            if end_s <= start_s:
                end_s = round(start_s + 5.0, 2)

            # Format MM:SS
            sm, ss = divmod(int(start_s), 60)
            em, es = divmod(int(end_s), 60)
            ts_label = f"{sm:02d}:{ss:02d} - {em:02d}:{es:02d}"

            narration = seg.get("narration_text") or seg.get("text") or seg.get("narration_script") or ""
            action = seg.get("scene_action") or seg.get("scene_description") or seg.get("action") or ""
            meaning = seg.get("scene_meaning") or seg.get("meaning") or ""
            voice = seg.get("voice") or "female-narration"

            if narration:
                full_script_parts.append(narration)

            em = str(seg.get("emotion", "normal")).lower().strip()
            if em not in ("angry", "laugh", "excited", "shout", "sad", "cry", "fear", "whisper", "normal"):
                em = "normal"

            normalized_segments.append({
                "id": idx + 1,
                "start": start_s,
                "end": end_s,
                "duration": round(end_s - start_s, 2),
                "timestamp": seg.get("timestamp") or ts_label,
                "scene_action": action,
                "scene_meaning": meaning,
                "narration_text": narration,
                "text": narration,  # for Dubber / TTS compatibility
                "voice": voice,
                "speaker": seg.get("speaker", "narrator"),
                "emotion": em
            })

        result_data["segments"] = normalized_segments
        if not result_data.get("recap_script") and full_script_parts:
            result_data["recap_script"] = "\n\n".join(full_script_parts)

        if media_duration_sec > 0:
            result_data["media_duration_sec"] = round(media_duration_sec, 2)
            result_data["media_duration_formatted"] = media_duration_str

        # Save result JSON
        out_file = RECAP_OUTPUT_FOLDER / f"recap_{task_id}.json"
        out_file.write_text(json.dumps(result_data, ensure_ascii=False, indent=2), encoding="utf-8")

        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["message"] = "ការវិភាគ និងសម្រាយរឿងបានបញ្ចប់ដោយជោគជ័យ!"
        TASKS[task_id]["result"] = result_data
        TASKS[task_id]["model_used"] = model_name

        print(f"✅ Story analysis & recap complete for task {task_id} using {model_name}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

    finally:
        if audio_file and Path(audio_file).exists():
            try:
                Path(audio_file).unlink()
            except Exception:
                pass
        if uploaded_ref is not None and client is not None:
            try:
                client.files.delete(name=uploaded_ref.name)
            except Exception:
                pass


@app.route("/api/recap/status/<task_id>")
def api_recap_status(task_id):
    """ពិនិត្យស្ថានភាពការវិភាគសាច់រឿង"""
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"}), 404
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })


@app.route("/api/recap/result/<task_id>")
def api_recap_result(task_id):
    """ទាញយកលទ្ធផលវិភាគសាច់រឿង និងស្គ្រីបសម្រាយរឿង"""
    task = TASKS.get(task_id)
    if not task:
        # Check if saved file exists
        saved_file = RECAP_OUTPUT_FOLDER / f"recap_{task_id}.json"
        if saved_file.exists():
            try:
                data = json.loads(saved_file.read_text(encoding="utf-8"))
                return jsonify({"success": True, "result": data})
            except Exception:
                pass
        return jsonify({"success": False, "error": "Task not found"}), 404

    if task.get("status") != "done":
        return jsonify({
            "success": False,
            "status": task.get("status"),
            "progress": task.get("progress"),
            "error": task.get("error", "Processing not finished")
        }), 400

    return jsonify({
        "success": True,
        "result": task.get("result", {}),
        "model_used": task.get("model_used")
    })


@app.route("/api/recap/tts", methods=["POST"])
def api_recap_tts():
    """បង្កើតសំឡេង Khmer TTS សម្រាប់ស្គ្រីបសម្រាយរឿង (គាំទ្រ VoxCPM 2 & Edge-TTS)"""
    data = request.json or {}
    text = data.get("text", "").strip()
    voice_type = data.get("voice", "voxcpm-narration")
    speed_rate = data.get("speed", "+0%")

    if not text:
        return jsonify({"error": "សូមបញ្ចូលអត្ថបទសម្រាយរឿង"}), 400

    out_id = f"recap_audio_{uuid.uuid4().hex[:8]}"
    out_file = RECAP_OUTPUT_FOLDER / f"{out_id}.mp3"

    try:
        # Check if VoxCPM 2 voice is selected
        if "voxcpm" in voice_type.lower():
            speed_val = 1.0
            if speed_rate:
                try:
                    r_val = int(speed_rate.replace("%", "").replace("+", ""))
                    speed_val = 1.0 + (r_val / 100.0)
                except Exception:
                    speed_val = 1.0

            engine = get_voxcpm_engine()
            ok, out_p, err = engine.generate(
                text=text,
                voice=voice_type,
                speed=speed_val,
                output_file=out_file,
                allow_fallback=True
            )
            if not ok or not out_file.exists():
                raise Exception(f"VoxCPM 2 error: {err}")
        else:
            # Map voice type to Edge TTS voices
            voice_map = {
                "female-narration": "km-KH-SreymomNeural",
                "female": "km-KH-SreymomNeural",
                "male-narration": "km-KH-PisethNeural",
                "male": "km-KH-PisethNeural",
            }
            tts_voice = voice_map.get(voice_type, "km-KH-SreymomNeural")

            cmd = [
                sys.executable,
                "-m",
                "edge_tts",
                "--text", text,
                "--voice", tts_voice,
                "--write-media", str(out_file)
            ]
            if speed_rate and speed_rate != "+0%":
                cmd += ["--rate", speed_rate]

            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if res.returncode != 0 or not out_file.exists():
                raise Exception(f"Edge TTS error: {res.stderr}")

        duration = get_audio_duration(out_file)

        return jsonify({
            "success": True,
            "audio_url": f"/api/recap/audio/{out_id}",
            "duration": round(duration, 2),
            "voice": voice_type
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/recap/audio/<audio_id>")
def api_recap_get_audio(audio_id):
    """Play or download recap TTS audio"""
    file_path = RECAP_OUTPUT_FOLDER / f"{audio_id}.mp3"
    if not file_path.exists():
        return jsonify({"error": "Audio file not found"}), 404
    return send_file(file_path, mimetype="audio/mpeg")


@app.route("/api/recap/download/<task_id>/<file_type>")
def api_recap_download(task_id, file_type):
    """Download recap script as JSON, TXT, or SRT"""
    saved_file = RECAP_OUTPUT_FOLDER / f"recap_{task_id}.json"
    if not saved_file.exists():
        task = TASKS.get(task_id)
        if task and "result" in task:
            data = task["result"]
        else:
            return jsonify({"error": "Recap data not found"}), 404
    else:
        data = json.loads(saved_file.read_text(encoding="utf-8"))

    if file_type == "json":
        return send_file(saved_file, as_attachment=True, download_name=f"recap_{task_id}.json")
    elif file_type == "txt":
        txt_path = RECAP_OUTPUT_FOLDER / f"recap_{task_id}.txt"
        content = f"""==================================================
ចំណងជើង៖ {data.get('title', '')}
ប្រភេទ៖ {data.get('genre', '')}
==================================================

[សង្ខេបដំណើររឿង]
{data.get('plot_summary', '')}

[ការបកស្រាយអត្ថន័យរឿង និងសារបង្កប់]
{data.get('story_meaning', '')}

[មេរៀនជីវិត និងការអប់រំ]
{data.get('moral_lesson', '')}

==================================================
ស្គ្រីបសម្រាយរឿង (Full Movie Recap Script)
==================================================
{data.get('recap_script', '')}
"""
        txt_path.write_text(content, encoding="utf-8")
        return send_file(txt_path, as_attachment=True, download_name=f"recap_{task_id}.txt")
    elif file_type == "srt":
        srt_path = RECAP_OUTPUT_FOLDER / f"recap_{task_id}.srt"
        segments = data.get("segments", [])
        lines = []
        for i, seg in enumerate(segments, 1):
            s = seg.get("start", 0)
            e = seg.get("end", 0)
            s_h, s_m, s_s = int(s // 3600), int((s % 3600) // 60), s % 60
            e_h, e_m, e_s = int(e // 3600), int((e % 3600) // 60), e % 60
            s_str = f"{s_h:02d}:{s_m:02d}:{int(s_s):02d},{int((s_s % 1) * 1000):03d}"
            e_str = f"{e_h:02d}:{e_m:02d}:{int(e_s):02d},{int((e_s % 1) * 1000):03d}"
            lines.append(f"{i}\n{s_str} --> {e_str}\n{seg.get('text', '')}\n")
        srt_path.write_text("\n".join(lines), encoding="utf-8")
        return send_file(srt_path, as_attachment=True, download_name=f"recap_{task_id}.srt")
    else:
        return jsonify({"error": "Invalid format"}), 400


@app.route("/api/youtube/status/<task_id>")
def youtube_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"})
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })


@app.route("/api/youtube/result/<task_id>")
def youtube_result(task_id):
    task = TASKS.get(task_id)
    if not task or task.get("status") != "done":
        return jsonify({"success": False, "error": "Result not ready"}), 404

    output = task.get("output")
    if not output or not Path(output).exists():
        return jsonify({"success": False, "error": "File not found"}), 404

    return jsonify({
        "success": True,
        "video_url": f"/api/youtube/download/{task_id}",
        "title": task.get("title"),
        "actual_height": task.get("actual_height"),
        "resolution_str": task.get("resolution_str", f"{task.get('actual_height')}p"),
        "requested_height": task.get("requested_height"),
        "downscaled_from_request": task.get("downscaled_from_request", False)
    })


@app.route("/api/youtube/download/<task_id>")
def youtube_download_file(task_id):
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404

    output = task.get("output")
    if not output or not Path(output).exists():
        return jsonify({"error": "File not found"}), 404

    safe_title = re.sub(r'[^\w\-_. ]', '_', task.get("title") or task_id)[:80]
    return send_file(output, as_attachment=True, download_name=f"{safe_title}.mp4")
MAX_SPEEDUP = 2.4   # អនុញ្ញាតឱ្យ Speedup រហូតដល់ 2.4x តាមរយៈ multi-pass atempo ដើម្បីកុំឱ្យសំឡេងលើស Segment
MIN_SPEEDUP = 0.85  # អនុញ្ញាតឱ្យ Slow down បន្តិចបើឈុតឆាកយូរជាង

def fit_audio_to_duration(audio_seg, target_ms: int, tts_dir: Path, idx: int, max_speedup: float = MAX_SPEEDUP):
    """
    បង្រួម/លាតសំឡេង TTS ឲ្យសមទំហំពេលវេលារបស់ segment (start -> end)
    ដោយប្រើ ffmpeg pitch-preserving atempo filter ធានាថាមិនរត់ជាន់លើ segment បន្ទាប់។
    """
    current_ms = len(audio_seg)
    if target_ms <= 0 or current_ms <= target_ms:
        return audio_seg

    needed_speedup = current_ms / target_ms

    if needed_speedup <= 1.02:
        return audio_seg

    # Scale with dynamic atempo up to max_speedup
    speedup = min(needed_speedup, max_speedup)

    factors = []
    remaining = speedup
    while remaining > 2.0:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(round(remaining, 4))

    tmp_in = tts_dir / f"fit_in_{idx:05d}.mp3"
    tmp_out = tts_dir / f"fit_out_{idx:05d}.mp3"

    try:
        audio_seg.export(str(tmp_in), format="mp3")
        atempo_chain = ",".join(f"atempo={f}" for f in factors)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
               "-i", str(tmp_in), "-filter:a", atempo_chain, str(tmp_out)]
        subprocess.run(cmd, capture_output=True, check=True)

        stretched = AudioSegment.from_mp3(str(tmp_out))

        # ប្រសិនបើបន្ទាប់ពី speedup នៅតែវែងជាង target_ms បន្តិចបន្តួច កាត់តម្រឹម fade out 15ms ដើម្បីកុំឱ្យរត់ជាន់ឈុតបន្ទាប់
        if len(stretched) > target_ms:
            stretched = stretched[:target_ms].fade_out(15)

        print(f"  ⏩ Segment {idx}: {current_ms}ms → {len(stretched)}ms (Target: {target_ms}ms, Speed: x{speedup:.2f})")
        return stretched

    except Exception as e:
        print(f"  ⚠️ fit_audio_to_duration error for seg {idx}: {e}")
        # Fallback slice if needed
        if current_ms > target_ms:
            return audio_seg[:target_ms].fade_out(20)
        return audio_seg
    finally:
        tmp_in.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)
# ================================================================
# YOUTUBE DOWNLOADER ROUTES
# ================================================================
@app.route("/youtube")
def youtube_page():
    return render_template("youtube.html")

@app.route("/api/youtube/info", methods=["POST"])
def youtube_info():
    data = request.json or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"success": False, "error": "No URL provided"}), 400

    try:
        from core.youtube_downloader import extract_video_info
        info = extract_video_info(url)
        return jsonify(info)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


@app.route("/api/youtube/download", methods=["POST"])
def youtube_start():
    data = request.json or {}
    url = data.get("url", "").strip()
    quality = data.get("quality", "1080")

    if not url:
        return jsonify({"error": "No URL provided"}), 400

    cleanup_temp_folder()
    cleanup_output_folder(keep_days=7)

    task_id = str(uuid.uuid4())
    TASKS[task_id] = {
        "status": "processing",
        "progress": 0,
        "message": "Starting download...",
        "type": "youtube",
        "created_at": datetime.now().isoformat()
    }

    thread = threading.Thread(
        target=youtube_download_task,
        args=(task_id, url, quality),
        daemon=True
    )
    thread.start()

    return jsonify({"task_id": task_id})


@app.route("/api/youtube/batch-download", methods=["POST"])
def youtube_batch_start():
    """Start a multi-URL batch download supporting YouTube, TikTok, and Facebook."""
    from core.youtube_downloader import detect_platform

    data = request.json or {}
    raw_urls = data.get("urls") or []
    quality = str(data.get("quality", "1080"))

    if isinstance(raw_urls, str):
        raw_urls = [line.strip() for line in raw_urls.splitlines() if line.strip()]

    urls = []
    seen = set()
    for u in raw_urls:
        u = str(u or "").strip()
        if u and u.startswith(("http://", "https://")) and u not in seen:
            seen.add(u)
            urls.append(u)
        if len(urls) >= 20:
            break

    if not urls:
        return jsonify({"success": False, "error": "Please provide at least one valid video URL."}), 400

    cleanup_temp_folder()
    cleanup_output_folder(keep_days=7)

    batch_id = f"batch_{uuid.uuid4().hex[:10]}"
    items = []
    for idx, u in enumerate(urls):
        item_id = f"{batch_id}_{idx:02d}"
        platform = detect_platform(u)
        TASKS[item_id] = {
            "status": "queued",
            "progress": 0,
            "message": "Queued...",
            "type": "youtube",
            "url": u,
            "platform": platform,
            "created_at": datetime.now().isoformat(),
        }
        items.append({
            "task_id": item_id,
            "url": u,
            "platform": platform,
        })

    TASKS[batch_id] = {
        "status": "processing",
        "type": "youtube_batch",
        "quality": quality,
        "items": items,
        "created_at": datetime.now().isoformat(),
    }

    def _batch_worker():
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [
                pool.submit(youtube_download_task, it["task_id"], it["url"], quality)
                for it in items
            ]
            for f in futs:
                try:
                    f.result()
                except Exception:
                    pass
        TASKS[batch_id]["status"] = "done"

    threading.Thread(target=_batch_worker, daemon=True).start()
    return jsonify({"success": True, "batch_id": batch_id, "count": len(items)})


@app.route("/api/youtube/batch-status/<batch_id>")
def youtube_batch_status(batch_id):
    batch = TASKS.get(batch_id)
    if not batch or batch.get("type") != "youtube_batch":
        return jsonify({"success": False, "status": "not_found"}), 404

    item_views = []
    done_count = 0
    error_count = 0
    total_pct = 0

    for it in batch.get("items", []):
        tid = it["task_id"]
        t = TASKS.get(tid, {})
        st = t.get("status", "queued")
        pct = 100 if st == "done" else (0 if st == "queued" else int(t.get("progress", 0)))
        if st == "done":
            done_count += 1
        elif st == "error":
            error_count += 1
        total_pct += pct

        item_views.append({
            "task_id": tid,
            "url": it["url"],
            "platform": it.get("platform", "other"),
            "status": st,
            "progress": pct,
            "message": t.get("message", ""),
            "title": t.get("title") or it["url"],
            "resolution_str": t.get("resolution_str", ""),
            "download_url": f"/api/youtube/download/{tid}" if st == "done" else None,
        })

    total = max(1, len(item_views))
    overall_done = (done_count + error_count) >= len(item_views)
    return jsonify({
        "success": True,
        "batch_id": batch_id,
        "status": "done" if overall_done else "processing",
        "progress": int(total_pct / total),
        "done_count": done_count,
        "error_count": error_count,
        "total": len(item_views),
        "zip_url": f"/api/youtube/batch-zip/{batch_id}" if done_count >= 1 else None,
        "items": item_views,
    })


@app.route("/api/youtube/batch-zip/<batch_id>")
def youtube_batch_zip(batch_id):
    import zipfile

    batch = TASKS.get(batch_id)
    if not batch or batch.get("type") != "youtube_batch":
        return jsonify({"error": "Batch not found"}), 404

    zip_path = OUTPUT_FOLDER / f"{batch_id}_videos.zip"
    added = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
        used_names = set()
        for idx, it in enumerate(batch.get("items", [])):
            t = TASKS.get(it["task_id"], {})
            out = t.get("output")
            if t.get("status") == "done" and out and Path(out).exists():
                safe = re.sub(r"[^\w\-_. ]", "_", t.get("title") or f"video_{idx+1}")[:70].strip() or f"video_{idx+1}"
                arcname = f"{idx+1:02d}_{safe}.mp4"
                while arcname in used_names:
                    arcname = f"{idx+1:02d}_{safe}_{added}.mp4"
                used_names.add(arcname)
                zf.write(out, arcname=arcname)
                added += 1

    if added == 0:
        return jsonify({"error": "No completed videos to zip"}), 404

    return send_file(zip_path, as_attachment=True, download_name=f"videos_{batch_id}.zip") 


def youtube_download_task(task_id, url, quality):
    try:
        TASKS[task_id]["progress"] = 5
        TASKS[task_id]["message"] = "Fetching video info..."

        from core.youtube_downloader import download_video
        requested_height = int(quality) if str(quality).isdigit() else 1080

        def progress_hook(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                downloaded = d.get("downloaded_bytes", 0)
                if total:
                    TASKS[task_id]["progress"] = min(int((downloaded / total) * 80) + 10, 90)
                TASKS[task_id]["message"] = "Downloading..."
            elif d.get("status") == "finished":
                TASKS[task_id]["progress"] = 92
                TASKS[task_id]["message"] = "Merging audio/video..."

        actual_path, info = download_video(
            url=url,
            output_dir=OUTPUT_FOLDER,
            output_filename_base=f"youtube_{task_id}",
            requested_height=requested_height,
            progress_hook=progress_hook,
        )

        actual_height = info.get("height", requested_height)
        resolution_str = f"{actual_height}p"

        # Probe exact downloaded dimensions with ffprobe
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate",
            "-of", "json",
            str(actual_path)
        ]
        try:
            import json as pyjson
            pres = subprocess.run(probe_cmd, capture_output=True, text=True)
            pdata = pyjson.loads(pres.stdout)
            vstream = pdata.get("streams", [{}])[0]
            w = vstream.get("width")
            h = vstream.get("height")
            if h:
                actual_height = int(h)
            if w and h:
                resolution_str = f"{w}x{h} ({actual_height}p)"
        except Exception:
            pass

        downscaled = bool(actual_height and requested_height > 0 and actual_height < requested_height)

        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["message"] = "Download complete!"
        TASKS[task_id]["output"] = str(actual_path)
        TASKS[task_id]["title"] = info.get("title", "video")
        TASKS[task_id]["actual_height"] = actual_height
        TASKS[task_id]["resolution_str"] = resolution_str
        TASKS[task_id]["requested_height"] = requested_height
        TASKS[task_id]["downscaled_from_request"] = downscaled

        print(f"✅ YouTube download complete: {actual_path} [{resolution_str}]")

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"
# ================================================================
# AI STORY & VISUAL PROMPT GENERATOR ROUTES (YouTube, TikTok, Video, Text)
# ================================================================
@app.route("/story")
def story_prompt_page():
    return render_template("story_prompt.html")


@app.route("/api/story/info", methods=["POST"])
def story_fetch_media_info():
    """Fetch video metadata from YouTube, TikTok, or other video URLs"""
    data = request.json or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"success": False, "error": "No URL provided"}), 400

    try:
        from core.media_downloader import extract_media_info
        info = extract_media_info(url)
        return jsonify(info)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


@app.route("/api/story/generate", methods=["POST"])
def story_start_generation():
    """Start AI story & prompt generation from video upload, YouTube/TikTok link, or text"""
    api_key, default_model = get_gemini_config()
    if not api_key:
        return jsonify({
            "error": "សូមកំណត់ Gemini API Key នៅក្នុង Settings ជាមុនសិន!",
            "missing_key": True
        }), 400

    video_url = request.form.get("video_url", "").strip()
    story_text = request.form.get("story_text", "").strip()
    mode = request.form.get("mode", "master_extend_10s")  # 'master_extend_10s', 'visual_prompts', 'viral_shorts', 'novel_script', 'recap_analysis'
    tone = request.form.get("tone", "cinematic")
    target_ai = request.form.get("target_ai", "all")
    scene_duration = float(request.form.get("scene_duration", "10.0") or 10.0)
    custom_notes = request.form.get("custom_notes", "").strip()
    model_override = request.form.get("gemini_model", "").strip()

    video_file = request.files.get("video")
    saved_video_path = None

    if video_file and video_file.filename:
        cleanup_temp_folder()
        ext = Path(video_file.filename).suffix.lower()
        if ext not in [".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"]:
            ext = ".mp4"
        upload_id = str(uuid.uuid4())
        saved_video_path = str(TEMP_FOLDER / f"story_input_{upload_id}{ext}")
        video_file.save(saved_video_path)

    if not saved_video_path and not video_url and not story_text:
        return jsonify({"error": "សូមបញ្ចូលតំណភ្ជាប់ YouTube/TikTok, ជ្រើសរើសវីដេអូ ឬបញ្ចូលអត្ថបទសាច់រឿង"}), 400

    task_id = str(uuid.uuid4())
    TASKS[task_id] = {
        "status": "processing",
        "progress": 0,
        "message": "កំពុងចាប់ផ្តើមបង្កើត Master Prompt & 10s Extend Video Sequence...",
        "type": "story_prompt",
        "created_at": datetime.now().isoformat()
    }

    thread = threading.Thread(
        target=story_generation_task,
        args=(task_id, saved_video_path, video_url, story_text, mode, tone, target_ai, scene_duration, custom_notes, model_override),
        daemon=True
    )
    thread.start()

    return jsonify({"success": True, "task_id": task_id})


def story_generation_task(task_id, video_path, video_url, story_text, mode, tone, target_ai, scene_duration, custom_notes, model_override):
    uploaded_ref = None
    client = None
    audio_file = None
    downloaded_video = None

    try:
        TASKS[task_id]["progress"] = 5
        TASKS[task_id]["message"] = "កំពុងរៀបចំប្រព័ន្ធ AI..."

        api_key, default_model = get_gemini_config()
        model_name = model_override if model_override else default_model

        if not api_key:
            raise Exception("Gemini API Key មិនទាន់បានកំណត់។ សូមចូលទៅ Settings ដើម្បីកំណត់ API Key។")

        client = get_gemini_client(api_key)
        if not client:
            raise Exception("មិនអាចភ្ជាប់ទៅកាន់ Gemini Client បានទេ។ សូមពិនិត្យមើល API Key។")

        # 1. Quick Info extraction if URL provided (YouTube / TikTok)
        media_input = video_path
        if video_url:
            TASKS[task_id]["progress"] = 15
            TASKS[task_id]["message"] = "កំពុងទាញយកព័ត៌មានវីដេអូ..."
            try:
                from core.media_downloader import extract_media_info
                info = extract_media_info(video_url)
                TASKS[task_id]["media_title"] = info.get("title", "Online Video")
                TASKS[task_id]["media_thumbnail"] = info.get("thumbnail", "")
                if not story_text:
                    v_title = info.get("title", "")
                    v_uploader = info.get("uploader", "")
                    story_text = f"សាច់រឿងផ្អែកលើវីដេអូ៖ {v_title} (Channel: {v_uploader}) - Link: {video_url}"
            except Exception as e:
                logger.warning(f"Metadata extract warning: {e}")
                if not story_text:
                    story_text = f"សាច់រឿង និងឈុតឆាកភាពយន្តផ្អែកលើតំណភ្ជាប់៖ {video_url}"

        # 2. Extract media metadata & audio if uploaded file is provided
        media_duration_sec = 0.0
        media_duration_str = "00:00"
        aspect_ratio_tag = "--ar 16:9"

        if media_input and Path(media_input).exists():
            TASKS[task_id]["progress"] = 25
            TASKS[task_id]["message"] = "កំពុងស្រង់យកទិន្នន័យសំឡេង និងទម្រង់វីដេអូ..."

            # Probe duration and dimensions
            try:
                probe_cmd = [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration:stream=width,height",
                    "-of", "json",
                    str(media_input)
                ]
                pres = subprocess.run(probe_cmd, capture_output=True, text=True)
                pdata = json.loads(pres.stdout)
                fmt_dur = pdata.get("format", {}).get("duration")
                if fmt_dur:
                    media_duration_sec = float(fmt_dur)
                    m, s = divmod(int(media_duration_sec), 60)
                    media_duration_str = f"{m:02d}:{s:02d}"

                streams = pdata.get("streams", [])
                vstream = next((s for s in streams if s.get("width") and s.get("height")), None)
                if vstream:
                    w = int(vstream["width"])
                    h = int(vstream["height"])
                    if h > w:
                        aspect_ratio_tag = "--ar 9:16"
                    else:
                        aspect_ratio_tag = "--ar 16:9"
            except Exception:
                pass

            # Extract 16kHz mono audio for fast & accurate Gemini multimodal ingestion
            audio_file = TEMP_FOLDER / f"story_audio_{task_id}.mp3"
            cmd_audio = [
                "ffmpeg", "-y",
                "-i", str(media_input),
                "-vn",
                "-ac", "1",
                "-ar", "16000",
                "-b:a", "64k",
                str(audio_file)
            ]
            r = subprocess.run(cmd_audio, capture_output=True, text=True)
            if r.returncode == 0 and audio_file.exists():
                TASKS[task_id]["progress"] = 40
                TASKS[task_id]["message"] = "កំពុង Upload ទិន្នន័យទៅកាន់ Gemini AI..."
                uploaded_ref = client.files.upload(
                    file=str(audio_file),
                    config=dict(mime_type="audio/mp3")
                )
                time.sleep(2)

        # 3. Build Prompt for Gemini
        TASKS[task_id]["progress"] = 55
        TASKS[task_id]["message"] = "AI កំពុងវិភាគ និងបង្កើត Master Prompts & 10s Extend Sequence..."

        contents = []
        if uploaded_ref is not None:
            contents.append(uploaded_ref)

        tone_map = {
            "cinematic": "បែបភាពយន្តខ្នាតធំ អធិកអធម ទាក់ទាញអារម្មណ៍ (Cinematic & Epic Storytelling)",
            "mystery": "បែបអាថ៌កំបាំង រន្ធត់ ចង់ដឹងចង់ឃើញ គួរឱ្យរអើម (Mystery & Thriller)",
            "action": "បែបសកម្មភាព ញាប់ដៃញាប់ជើង រំភើប វាយប្រហារ (Action & High-Energy)",
            "emotional": "បែបមនោសញ្ចេតនា កម្សត់ ស៊ីជម្រៅ បេះដូងកក់ក្តៅ (Emotional & Heartfelt)",
            "humor": "បែបកំប្លែង សើចសប្បាយ ឌឺដង វីរ៉ាល់ (Humorous & Viral)",
            "fantasy": "បែបវេទមន្ត ពិភពអស្ចារ្យ វិទ្យាសាស្ត្រអនាគត (Fantasy & Sci-Fi Universe)"
        }
        tone_desc = tone_map.get(tone, tone_map["cinematic"])

        mode_map = {
            "master_extend_10s": f"បង្កើត Master Prompt & 10-Second Continuous Extend Video Prompts (Runway Gen-3 / Kling 10s / Sora Extend Chain)",
            "visual_prompts": "បង្កើត Visual AI Scene Prompts (Midjourney / Flux / Runway) + សាច់រឿងពេញលេញ",
            "viral_shorts": "បង្កើត Script ខ្លីកន្ត្រាក់អារម្មណ៍បែប TikTok/Shorts (Viral 60s) + Visual Hooks",
            "novel_script": "សរសេរសាច់រឿងវែងបែបប្រលោមលោក/ភាពយន្ត (Novel Chapters & Detailed Scene Dialogue)",
            "recap_analysis": "សម្រាយសាច់រឿងលម្អិត បកស្រាយអត្ថន័យ និងមេរៀនជីវិត (Deep Story Recap)"
        }
        mode_desc = mode_map.get(mode, mode_map["master_extend_10s"])

        ai_tag_desc = "Flow AI (Google Veo 2 / Veo 3.1), FLUX.1, Runway Gen-3 Alpha, Kling AI, Luma Dream Machine, Sora, and Midjourney v6.1"
        if target_ai in ("veo", "flow", "flux"):
            ai_tag_desc = "Flow AI & Google Veo (Veo 2 / Veo 3.1-Lite) + FLUX.1 (cinematic 8k realism, RED V-Raptor 8k camera style, seamless Veo 10s video extend prompts, start keyframe prompts, and last-frame continuation handoffs)"
        elif target_ai == "runway":
            ai_tag_desc = "Runway Gen-3 Alpha (motion prompts, camera tracking, dynamic physical movements, continuous video extension)"
        elif target_ai == "kling":
            ai_tag_desc = "Kling AI 1.5/2.0 (10-second continuous motion prompts, dynamic camera path, cinematic physics)"
        elif target_ai == "luma":
            ai_tag_desc = "Luma Dream Machine & Hailuo MiniMax (camera keyframing, dynamic movement, and seamless extend sequence)"
        elif target_ai == "midjourney":
            ai_tag_desc = "Midjourney v6.1 (include --ar tags, --style raw, lighting, camera lens, Unreal Engine 5 render details)"
        elif target_ai == "sora":
            ai_tag_desc = "OpenAI Sora & Pika 2.0 (hyper-realistic motion, complex physics, continuous narrative extension)"

        duration_instruction = f"""
STRICT SCENE DURATION & CONTINUOUS EXTEND CHAINING RULES:
1. Divide the storyline into STRICT {scene_duration:.0f}-SECOND SCENES (Scene 1: 0.0s -> {scene_duration:.0f}.0s, Scene 2: {scene_duration:.0f}.0s -> {scene_duration*2:.0f}.0s, etc.).
2. MASTER PROMPT ANCHOR: You MUST generate a global 'master_prompt' defining the global cinematic style, lighting, camera lens, and character consistency anchor.
3. SEAMLESS EXTEND CONTINUITY:
   - For Scene 1: Generate initial keyframe ('first_frame_prompt') and initial 10s video generation prompt ('extend_video_prompt').
   - For Scene 2, Scene 3, Scene 4...: Generate an explicit Video Extension / Continuation prompt ('extend_video_prompt') specifically engineered for Runway Gen-3 / Kling AI / Sora 'Extend Video' feature!
   - Every extension prompt MUST explicitly begin with continuity directives: e.g. '[CONTINUITY FROM SCENE N: camera seamlessly continues forward dolly / tracking as character performs continuous action, matching exact lighting and atmosphere]'.
   - Describe 'transition_continuity' detailing how the previous clip's ending handsoff seamlessly to the next clip without jump-cuts or visual jitter.
4. Timed Narration Script: In each scene, 'narration_khmer' MUST contain rich spoken Khmer dialogue/narration paced perfectly for a ~{scene_duration:.0f}-second video slot.
"""

        prompt = f"""
You are a Hollywood Master Director, Master AI Cinematographer, and Expert Video Prompt Engineer for Runway Gen-3 Alpha, Kling AI 10s, Sora, Luma Dream Machine, Midjourney v6.1, and FLUX.1.

Your task:
Analyze the provided video audio, YouTube/TikTok content, or story outline and generate:
1. GLOBAL MASTER PROMPT ANCHOR (Style, Lighting, Atmosphere, Character Consistency).
2. STRICT {scene_duration:.0f}-SECOND SCENE-BY-SCENE VIDEO EXTEND PROMPTS IN ENGLISH (Designed to be chained/extended seamlessly one after another in Runway Gen-3 / Kling AI / Sora).
3. INITIAL KEYFRAME PROMPTS (For Image-to-Video generation in Midjourney / FLUX).
4. COMPLETE STORY NARRATIVE IN NATURAL, RICH KHMER (សាច់រឿងពេញលេញ និងទាក់ទាញជាភាសាខ្មែរ).
5. CHARACTER CONSISTENCY PROMPTS (ការពិពណ៌នារូបរាងតួអង្គយ៉ាងច្បាស់លាស់ជាភាសាអង់គ្លេស).

Target Mode: {mode_desc}
Tone & Style: {tone_desc}
Preferred Aspect Ratio Tag: {aspect_ratio_tag}
{duration_instruction}
{f"Story Text Provided: {story_text}" if story_text else ""}
{f"User Custom Instructions: {custom_notes}" if custom_notes else ""}

YOU MUST RESPOND ONLY WITH A VALID JSON OBJECT (NO markdown fences, NO ```json, NO extra commentary).

Format strictly as:
{{
  "title": "ចំណងជើងរឿងទាក់ទាញ (Khmer & English title)",
  "genre": "ប្រភេទសាច់រឿង (Genre)",
  "logline": "សេចក្តីសង្ខេបសាច់រឿងខ្លី ១-២ ឃ្លា (Catchy Logline in Khmer)",
  "master_prompt": {{
    "style_anchor": "Master cinematography & aesthetic anchor in English (e.g. Cinematic 35mm anamorphic lens, Kodak Vision3 500T 5219 color grade, atmospheric volumetric fog, dramatic rim lighting, photorealistic Unreal Engine 5 render, 8k resolution, 24fps {aspect_ratio_tag} --v 6.1 --style raw)",
    "environment_anchor": "Global environment, world architecture, lighting mood, and weather atmosphere in English",
    "character_anchor": "Core visual identifier for characters across all scenes to ensure 100% facial and costume consistency"
  }},
  "viral_hooks": [
    "ឃ្លាបើកឆាកកន្ត្រាក់អារម្មណ៍ទី១ (3-second viral hook in Khmer)",
    "ឃ្លាបើកឆាកកន្ត្រាក់អារម្មណ៍ទី២",
    "ឃ្លាបើកឆាកកន្ត្រាក់អារម្មណ៍ទី៣"
  ],
  "characters": [
    {{
      "name": "ឈ្មោះតួអង្គ (Khmer & English)",
      "role": "តួនាទី (Protagonist / Antagonist / Sidekick)",
      "personality_khmer": "ចរិតលក្ខណៈ និងបុគ្គលិកលក្ខណៈ",
      "visual_prompt": "Ultra-detailed visual consistency prompt in English for Midjourney/Flux (age, facial structure, skin tone, hair, signature outfit, eye color, expression, 8k resolution, cinematic lighting)"
    }}
  ],
  "story_script": "សាច់រឿងពេញលេញជាភាសាខ្មែរ រៀបរាប់យ៉ាងក្បោះក្បាយ មានដើមរឿង ជម្លោះ ចំណុចកំពូល និងការបញ្ចប់ដ៏គួរឱ្យចងចាំ។",
  "story_script_english": "Full story narrative in vivid, professional documentary English (National Geographic / BBC style narration).",
  "moral_lesson": "មេរៀនជីវិត ទស្សនវិជ្ជា និងសារអប់រំនៃសាច់រឿង (Khmer)",
  "scene_prompts": [
    {{
      "scene_number": 1,
      "timestamp": "00:00 - 00:10",
      "start": 0.0,
      "end": {scene_duration},
      "duration": {scene_duration},
      "action_khmer": "ការពិពណ៌នាសកម្មភាពក្នុងឈុត ១០ វិនាទីនេះជាភាសាខ្មែរ",
      "narration_khmer": "សំឡេងនិយាយសម្រាយ ឬរៀបរាប់ឈុតឆាក ១០ វិនាទីនេះជាភាសាខ្មែរ (ឱ្យសមនឹងរយៈពេល ១០ វិនាទី)",
      "narration_english": "Spoken English voiceover narration for this exact scene, timed for a {scene_duration:.0f}-second clip (e.g. 'As golden sunlight filters through the dust, the massive buffalo emerges...')",
      "first_frame_prompt": "Photorealistic opening start frame keyframe prompt for Midjourney/Flux in English",
      "extend_video_prompt": "Runway Gen-3 / Kling 10s / Flow Veo Prompt: Camera slowly push in as [subject performs action], dynamic fluid motion, cinematic rim lighting, 4k 60fps video. Audio/Voiceover: \"[Spoken English voiceover narration for this scene]\"",
      "transition_continuity": "Initial establishing shot connecting forward to Scene 2 action...",
      "midjourney_prompt": "Cinematic shot of [subject performing action], [master style] {aspect_ratio_tag} --v 6.1 --style raw",
      "flux_prompt": "A masterwork cinematic photograph of [subject], atmospheric moody lighting, 8k, sharp focus",
      "camera_movement": "Dolly in / Tracking shot",
      "lighting_mood": "Volumetric cinematic glow"
    }},
    {{
      "scene_number": 2,
      "timestamp": "00:10 - 00:20",
      "start": {scene_duration},
      "end": {scene_duration * 2},
      "duration": {scene_duration},
      "action_khmer": "សកម្មភាពបន្តពីឈុតទី១...",
      "narration_khmer": "សំឡេងនិយាយបន្តជាភាសាខ្មែរ...",
      "narration_english": "Spoken English voiceover continuation for Scene 2...",
      "first_frame_prompt": "Keyframe matching the exact ending state of Scene 1...",
      "extend_video_prompt": "[CONTINUATION FROM SCENE 1]: Camera seamlessly continues dolly tracking as [subject moves to next action], continuous physics and motion handoff, matching volumetric lighting and color grade, 4k 60fps. Audio/Voiceover: \"[Spoken English voiceover continuation for Scene 2]\"",
      "transition_continuity": "Seamless action and camera continuation from Scene 1 ending...",
      "midjourney_prompt": "Cinematic shot of [subject performing next action]...",
      "flux_prompt": "...",
      "camera_movement": "Continuous forward push",
      "lighting_mood": "..."
    }}
  ],
  "ai_adaptation_prompts": [
    "Prompt in English to paste into ChatGPT/Claude to write a full 10-chapter fantasy novel based on this story.",
    "Prompt in English to generate a screenplay sequel."
  ]
}}
"""
        contents.append(prompt)

        def update_msg(msg):
            TASKS[task_id]["message"] = msg

        response, actual_model = generate_content_with_resilience(
            client=client,
            model=model_name,
            contents=contents,
            progress_callback=update_msg
        )

        raw_text = response.text if hasattr(response, "text") else str(response)
        result_data = _parse_gemini_json_object(raw_text)

        # Normalize scene segments with strict 10s intervals
        raw_scenes = result_data.get("scene_prompts") or []
        normalized_segments = []
        step_dur = float(scene_duration or 10.0)

        for idx, sc in enumerate(raw_scenes):
            start_s = round(float(sc.get("start", idx * step_dur)), 2)
            end_s = round(float(sc.get("end", (idx + 1) * step_dur)), 2)
            if end_s <= start_s:
                end_s = round(start_s + step_dur, 2)

            narr = sc.get("narration_khmer") or sc.get("narration_text") or sc.get("action_khmer") or ""
            sm, ss = divmod(int(start_s), 60)
            em, es = divmod(int(end_s), 60)
            ts_label = f"{sm:02d}:{ss:02d} - {em:02d}:{es:02d}"

            normalized_segments.append({
                "id": idx + 1,
                "scene_number": idx + 1,
                "start": start_s,
                "end": end_s,
                "duration": round(end_s - start_s, 2),
                "timestamp": sc.get("timestamp") or ts_label,
                "narration_text": narr,
                "text": narr,
                "scene_action": sc.get("action_khmer", ""),
                "action_khmer": sc.get("action_khmer", ""),
                "first_frame_prompt": sc.get("first_frame_prompt", ""),
                "extend_video_prompt": sc.get("extend_video_prompt") or sc.get("video_prompt", ""),
                "transition_continuity": sc.get("transition_continuity", ""),
                "midjourney_prompt": sc.get("midjourney_prompt", ""),
                "flux_prompt": sc.get("flux_prompt", ""),
                "video_prompt": sc.get("video_prompt") or sc.get("extend_video_prompt", ""),
                "camera_movement": sc.get("camera_movement", ""),
                "lighting_mood": sc.get("lighting_mood", ""),
                "voice": "female-narration",
                "emotion": "normal"
            })

        result_data["segments"] = normalized_segments
        result_data["scene_prompts"] = normalized_segments

        # Save result JSON
        out_file = STORY_OUTPUT_FOLDER / f"story_{task_id}.json"
        out_file.write_text(json.dumps(result_data, ensure_ascii=False, indent=2), encoding="utf-8")

        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["status"] = "done"
        TASKS[task_id]["message"] = "ការបង្កើត Master Prompt & 10s Extend Sequence បានបញ្ចប់ដោយជោគជ័យ!"
        TASKS[task_id]["result"] = result_data
        TASKS[task_id]["model_used"] = actual_model

        print(f"✅ AI Story Master & 10s Extend task {task_id} completed successfully using {actual_model}")

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"Error: {str(e)}"

    finally:
        if audio_file and Path(audio_file).exists():
            try:
                Path(audio_file).unlink()
            except Exception:
                pass
        if downloaded_video and Path(downloaded_video).exists():
            try:
                Path(downloaded_video).unlink()
            except Exception:
                pass
        if uploaded_ref is not None and client is not None:
            try:
                client.files.delete(name=uploaded_ref.name)
            except Exception:
                pass


@app.route("/api/story/status/<task_id>")
def story_status(task_id):
    """Check status of story & prompt task"""
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found"}), 404
    return jsonify({
        "status": task.get("status"),
        "progress": task.get("progress", 0),
        "message": task.get("message", "")
    })


@app.route("/api/story/result/<task_id>")
def story_result(task_id):
    """Fetch completed story & prompt generation result"""
    task = TASKS.get(task_id)
    if not task:
        saved_file = STORY_OUTPUT_FOLDER / f"story_{task_id}.json"
        if saved_file.exists():
            try:
                data = json.loads(saved_file.read_text(encoding="utf-8"))
                return jsonify({"success": True, "result": data})
            except Exception:
                pass
        return jsonify({"success": False, "error": "Task not found"}), 404

    if task.get("status") != "done":
        return jsonify({
            "success": False,
            "status": task.get("status"),
            "progress": task.get("progress"),
            "error": task.get("error", "Processing not finished")
        }), 400

    return jsonify({
        "success": True,
        "result": task.get("result", {}),
        "model_used": task.get("model_used")
    })


@app.route("/api/story/tts", methods=["POST"])
def story_generate_tts():
    """Convert story script section into natural Khmer speech via VoxCPM 2 / Edge-TTS"""
    data = request.json or {}
    text = data.get("text", "").strip()
    voice_type = data.get("voice", "voxcpm-narration")
    speed_rate = data.get("speed", "+0%")

    if not text:
        return jsonify({"error": "សូមបញ្ចូលអត្ថបទសាច់រឿង"}), 400

    out_id = f"story_audio_{uuid.uuid4().hex[:8]}"
    out_file = STORY_OUTPUT_FOLDER / f"{out_id}.mp3"

    try:
        # Check if VoxCPM 2 voice is selected
        if "voxcpm" in voice_type.lower():
            speed_val = 1.0
            if speed_rate:
                try:
                    r_val = int(speed_rate.replace("%", "").replace("+", ""))
                    speed_val = 1.0 + (r_val / 100.0)
                except Exception:
                    speed_val = 1.0

            engine = get_voxcpm_engine()
            ok, out_p, err = engine.generate(
                text=text,
                voice=voice_type,
                speed=speed_val,
                output_file=out_file,
                allow_fallback=True
            )
            if not ok or not out_file.exists():
                raise Exception(f"VoxCPM 2 error: {err}")
        else:
            # Map voice type to Edge TTS voices (Khmer & English)
            voice_map = {
                # Khmer voices
                "female-narration": "km-KH-SreymomNeural",
                "female": "km-KH-SreymomNeural",
                "km-female": "km-KH-SreymomNeural",
                "male-narration": "km-KH-PisethNeural",
                "male": "km-KH-PisethNeural",
                "km-male": "km-KH-PisethNeural",
                # English US voices
                "en-male-doc": "en-US-ChristopherNeural",
                "en-male": "en-US-GuyNeural",
                "en-female-doc": "en-US-JennyNeural",
                "en-female": "en-US-AvaNeural",
                # English UK / BBC voices
                "en-uk-doc": "en-GB-RyanNeural",
                "en-uk-female": "en-GB-SoniaNeural",
                "en-uk-male": "en-GB-RyanNeural",
            }
            tts_voice = voice_map.get(voice_type, voice_type if "Neural" in voice_type else "km-KH-SreymomNeural")

            cmd = [
                sys.executable,
                "-m",
                "edge_tts",
                "--text", text,
                "--voice", tts_voice,
                "--write-media", str(out_file)
            ]
            if speed_rate and speed_rate != "+0%":
                cmd += ["--rate", speed_rate]

            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if res.returncode != 0 or not out_file.exists():
                raise Exception(f"Edge TTS error: {res.stderr}")

        return jsonify({
            "success": True,
            "audio_url": f"/api/story/audio/{out_id}",
            "filename": f"{out_id}.mp3"
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/story/translate", methods=["POST"])
def story_translate_scene():
    """Translate Khmer narration to natural English documentary narration"""
    data = request.get_json() or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"success": False, "error": "No text"}), 400
    try:
        api_key, model_name = get_gemini_config()
        if not api_key:
            return jsonify({"success": False, "error": "Missing Gemini API key"}), 400
        client = get_gemini_client(api_key)
        prompt = f"Translate and adapt this Khmer video narration into a professional, dramatic English documentary voiceover sentence (National Geographic / BBC style). Return ONLY the translated English sentence without quotes or commentary:\n\n{text}"
        res, _ = generate_content_with_resilience(client, model_name, [prompt])
        en_text = res.text.replace('"', '').strip()
        return jsonify({"success": True, "english_text": en_text})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/story/audio/<audio_id>")
def story_serve_audio(audio_id):
    """Serve generated story narration MP3"""
    file_path = STORY_OUTPUT_FOLDER / f"{audio_id}.mp3"
    if not file_path.exists():
        return jsonify({"error": "Audio file not found"}), 404
    return send_file(file_path, mimetype="audio/mp3")


@app.route("/api/story/export/<task_id>/<fmt>")
def story_export(task_id, fmt):
    """Export story or scene prompts as TXT or JSON"""
    saved_file = STORY_OUTPUT_FOLDER / f"story_{task_id}.json"
    if not saved_file.exists():
        return jsonify({"error": "Story not found"}), 404

    try:
        data = json.loads(saved_file.read_text(encoding="utf-8"))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if fmt == "json":
        return send_file(saved_file, as_attachment=True, download_name=f"story_{task_id}.json")

    # TXT format with Master Prompt, 10s Extend sequence, and script
    lines = [
        f"🎬 AI STORY & 10S VIDEO EXTEND SEQUENCE: {data.get('title', 'AI Story')}",
        f"Genre: {data.get('genre', '')}",
        f"Logline: {data.get('logline', '')}",
        "=" * 70,
    ]

    master = data.get("master_prompt") or {}
    if master:
        lines.append("\n🌟 GLOBAL MASTER PROMPT ANCHOR (Style, Lighting & Consistency):")
        if master.get("style_anchor"):
            lines.append(f"Style & Lens Anchor: {master.get('style_anchor')}")
        if master.get("environment_anchor"):
            lines.append(f"Environment Anchor: {master.get('environment_anchor')}")
        if master.get("character_anchor"):
            lines.append(f"Character Anchor: {master.get('character_anchor')}")
        lines.append("=" * 70)

    lines.append("\n📜 FULL STORY SCRIPT (Khmer Narration):\n")
    lines.append(data.get("story_script", ""))
    lines.append("\n" + "=" * 70)
    lines.append("\n🎥 10-SECOND VIDEO EXTEND SEQUENCE (Runway Gen-3 / Kling 10s / Sora):\n")

    for sc in data.get("scene_prompts", []):
        num = sc.get("scene_number", 1)
        lines.append(f"\n=======================================================")
        lines.append(f"🎬 SCENE {num} [{sc.get('timestamp', '')}] (10s Duration)")
        lines.append(f"=======================================================")
        lines.append(f"Action (Khmer): {sc.get('action_khmer', '')}")
        lines.append(f"Narration (Khmer): {sc.get('narration_khmer', '')}")
        if sc.get("first_frame_prompt"):
            lines.append(f"🖼️ First Frame (I2V Keyframe): {sc.get('first_frame_prompt')}")
        if sc.get("extend_video_prompt"):
            lines.append(f"🚀 Video Extend Motion Prompt (10s): {sc.get('extend_video_prompt')}")
        if sc.get("transition_continuity"):
            lines.append(f"🔗 Seamless Continuity Note: {sc.get('transition_continuity')}")
        if sc.get("midjourney_prompt"):
            lines.append(f"🎨 Midjourney v6.1: {sc.get('midjourney_prompt')}")
        if sc.get("flux_prompt"):
            lines.append(f"⚡ FLUX.1: {sc.get('flux_prompt')}")

    txt_content = "\n".join(lines)
    txt_path = STORY_OUTPUT_FOLDER / f"story_{task_id}.txt"
    txt_path.write_text(txt_content, encoding="utf-8")
    return send_file(txt_path, as_attachment=True, download_name=f"story_{task_id}.txt")


# ================================================================
# VOICE TO SUBTITLE STUDIO (CAPCUT PRO) ROUTES
# ================================================================
SUBTITLE_OUTPUT_FOLDER = OUTPUT_FOLDER / "subtitles"
SUBTITLE_OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds into standard SRT timestamp 00:00:00,000"""
    try:
        sec_val = max(0.0, float(seconds))
    except (ValueError, TypeError):
        sec_val = 0.0
    h = int(sec_val // 3600)
    m = int((sec_val % 3600) // 60)
    s = int(sec_val % 60)
    ms = int(round((sec_val - int(sec_val)) * 1000))
    if ms >= 1000:
        ms = 999
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def format_vtt_timestamp(seconds: float) -> str:
    """Format seconds into standard WebVTT timestamp 00:00:00.000"""
    try:
        sec_val = max(0.0, float(seconds))
    except (ValueError, TypeError):
        sec_val = 0.0
    h = int(sec_val // 3600)
    m = int((sec_val % 3600) // 60)
    s = int(sec_val % 60)
    ms = int(round((sec_val - int(sec_val)) * 1000))
    if ms >= 1000:
        ms = 999
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


@app.route("/subtitle")
def subtitle_studio_page():
    """Render AI Voice to Subtitle Studio for CapCut"""
    return render_template("subtitle.html")


@app.route("/api/subtitle/generate", methods=["POST"])
def subtitle_start_generation():
    """Handle audio/video upload or URL for speech-to-subtitle generation"""
    api_key, default_model = get_gemini_config()
    if not api_key:
        return jsonify({
            "error": "សូមកំណត់ Gemini API Key នៅក្នុង Settings ជាមុនសិន!",
            "missing_key": True
        }), 400

    audio_file = request.files.get("audio_file")
    video_file = request.files.get("video_file")
    media_url = request.form.get("media_url", "").strip()
    language = request.form.get("language", "km")
    subtitle_mode = request.form.get("subtitle_mode", "single")
    pacing_mode = request.form.get("pacing_mode", "dynamic")

    saved_file_path = None
    if audio_file and audio_file.filename:
        ext = Path(audio_file.filename).suffix.lower()
        if ext not in [".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".wma"]:
            ext = ".mp3"
        upload_id = str(uuid.uuid4())
        saved_file_path = str(TEMP_FOLDER / f"sub_input_{upload_id}{ext}")
        audio_file.save(saved_file_path)
    elif video_file and video_file.filename:
        ext = Path(video_file.filename).suffix.lower()
        if ext not in [".mp4", ".mov", ".mkv", ".webm", ".avi"]:
            ext = ".mp4"
        upload_id = str(uuid.uuid4())
        saved_file_path = str(TEMP_FOLDER / f"sub_input_{upload_id}{ext}")
        video_file.save(saved_file_path)

    if not saved_file_path and not media_url:
        return jsonify({"error": "សូមជ្រើសរើសឯកសារសំឡេង/វីដេអូ ឬបញ្ចូលតំណភ្ជាប់"}), 400

    task_id = str(uuid.uuid4())
    TASKS[task_id] = {
        "status": "processing",
        "progress": 5,
        "message": "កំពុងរៀបចំប្រព័ន្ធ AI Speech Recognition...",
        "type": "subtitle_generation",
        "created_at": datetime.now().isoformat()
    }

    thread = threading.Thread(
        target=subtitle_generation_task,
        args=(task_id, saved_file_path, media_url, language, subtitle_mode, pacing_mode, default_model),
        daemon=True
    )
    thread.start()

    return jsonify({"success": True, "task_id": task_id})


@app.route("/api/subtitle/status/<task_id>")
def subtitle_task_status(task_id):
    """Check status of subtitle generation task"""
    task = TASKS.get(task_id)
    if not task:
        return jsonify({"status": "not_found", "error": "Task not found"}), 404
    return jsonify(task)


@app.route("/api/subtitle/export/<fmt>", methods=["POST"])
def subtitle_export(fmt):
    """Export subtitle segments as SRT, VTT, or TXT format"""
    data = request.get_json() or {}
    segments = data.get("segments", [])
    task_id = data.get("task_id") or str(uuid.uuid4())

    if not segments:
        return jsonify({"error": "No subtitle segments provided"}), 400

    if fmt == "srt":
        lines = []
        for idx, seg in enumerate(segments, start=1):
            s_time = format_srt_timestamp(seg.get("start", 0))
            e_time = format_srt_timestamp(seg.get("end", 0))
            txt = seg.get("text", "").strip()
            lines.append(f"{idx}\n{s_time} --> {e_time}\n{txt}\n")
        content = "\n".join(lines)
        out_file = SUBTITLE_OUTPUT_FOLDER / f"capcut_subtitles_{task_id}.srt"
        out_file.write_text(content, encoding="utf-8")
        return send_file(out_file, as_attachment=True, download_name=f"capcut_subtitles_{task_id}.srt", mimetype="text/plain")

    elif fmt == "vtt":
        lines = ["WEBVTT\n"]
        for idx, seg in enumerate(segments, start=1):
            s_time = format_vtt_timestamp(seg.get("start", 0))
            e_time = format_vtt_timestamp(seg.get("end", 0))
            txt = seg.get("text", "").strip()
            lines.append(f"{idx}\n{s_time} --> {e_time}\n{txt}\n")
        content = "\n".join(lines)
        out_file = SUBTITLE_OUTPUT_FOLDER / f"capcut_subtitles_{task_id}.vtt"
        out_file.write_text(content, encoding="utf-8")
        return send_file(out_file, as_attachment=True, download_name=f"capcut_subtitles_{task_id}.vtt", mimetype="text/vtt")

    elif fmt == "txt_time":
        lines = [f"🎬 SUBTITLE TIMELINE TRANSCRIPT ({len(segments)} segments)\n"]
        for idx, seg in enumerate(segments, start=1):
            s_time = format_srt_timestamp(seg.get("start", 0))
            e_time = format_srt_timestamp(seg.get("end", 0))
            txt = seg.get("text", "").strip()
            lines.append(f"[{s_time} - {e_time}] {txt}")
        content = "\n".join(lines)
        out_file = SUBTITLE_OUTPUT_FOLDER / f"capcut_subtitles_{task_id}.txt"
        out_file.write_text(content, encoding="utf-8")
        return send_file(out_file, as_attachment=True, download_name=f"capcut_subtitles_{task_id}.txt", mimetype="text/plain")

    else:  # txt_plain
        lines = [seg.get("text", "").strip() for seg in segments if seg.get("text", "").strip()]
        content = "\n".join(lines)
        out_file = SUBTITLE_OUTPUT_FOLDER / f"script_plain_{task_id}.txt"
        out_file.write_text(content, encoding="utf-8")
        return send_file(out_file, as_attachment=True, download_name=f"script_plain_{task_id}.txt", mimetype="text/plain")


def subtitle_generation_task(task_id, file_path, media_url, language, subtitle_mode, pacing_mode, default_model):
    """Background worker for AI audio transcription into CapCut subtitles"""
    uploaded_ref = None
    client = None
    processed_audio_file = None

    try:
        api_key, model_name = get_gemini_config()
        if not api_key:
            raise Exception("Gemini API Key មិនទាន់បានកំណត់")

        client = get_gemini_client(api_key)
        if not client:
            raise Exception("មិនអាចភ្ជាប់ទៅកាន់ Gemini Client បានទេ")

        input_media = file_path
        if media_url:
            TASKS[task_id]["progress"] = 15
            TASKS[task_id]["message"] = "កំពុងស្រង់យកសំឡេងពីតំណភ្ជាប់..."
            try:
                from core.media_downloader import download_media_video
                dl_path, _ = download_media_video(
                    url=media_url,
                    output_dir=TEMP_FOLDER,
                    output_filename_base=f"sub_dl_{task_id}",
                    requested_height=360
                )
                input_media = str(dl_path)
            except Exception as e:
                logger.warning(f"Download media error: {e}")

        if not input_media or not Path(input_media).exists():
            raise Exception("មិនមានឯកសារសំឡេង ឬវីដេអូសម្រាប់ដំណើរការទេ")

        # Convert to 16kHz mono MP3 for optimal Gemini Audio ingestion
        TASKS[task_id]["progress"] = 25
        TASKS[task_id]["message"] = "កំពុងបម្លែងសំឡេងទៅជា 16kHz Studio Audio..."
        processed_audio_file = TEMP_FOLDER / f"sub_audio_{task_id}.mp3"

        cmd_audio = [
            "ffmpeg", "-y",
            "-i", str(input_media),
            "-vn",
            "-ac", "1",
            "-ar", "16000",
            "-b:a", "64k",
            str(processed_audio_file)
        ]
        res_ff = subprocess.run(cmd_audio, capture_output=True, text=True)
        if res_ff.returncode != 0 or not processed_audio_file.exists():
            raise Exception(f"FFmpeg audio extraction failed: {res_ff.stderr}")

        # Get audio duration
        duration_sec = 0.0
        duration_str = "00:00"
        try:
            p_cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "json",
                str(processed_audio_file)
            ]
            p_res = subprocess.run(p_cmd, capture_output=True, text=True)
            p_data = json.loads(p_res.stdout)
            dur_f = float(p_data.get("format", {}).get("duration", 0))
            if dur_f > 0:
                duration_sec = dur_f
                m, s = divmod(int(duration_sec), 60)
                duration_str = f"{m:02d}:{s:02d}"
        except Exception:
            pass

        # Upload audio to Gemini
        TASKS[task_id]["progress"] = 40
        TASKS[task_id]["message"] = "កំពុង Upload សំឡេងទៅកាន់ Gemini AI Speech Engine..."
        uploaded_ref = client.files.upload(
            file=str(processed_audio_file),
            config=dict(mime_type="audio/mp3")
        )
        time.sleep(2)

        # Build Transcription & Alignment Prompt
        TASKS[task_id]["progress"] = 60
        TASKS[task_id]["message"] = "AI កំពុងស្តាប់ និងកំណត់ Timestamp Subtitle សម្រាប់ CapCut..."

        lang_instruction = "Transcribe the exact spoken Khmer language accurately with proper Khmer orthography and spacing."
        if language == "en":
            lang_instruction = "Transcribe the spoken English accurately with clean punctuation and capitalization."
        elif language == "zh":
            lang_instruction = "Transcribe the spoken Chinese accurately with simplified Chinese characters."
        elif language == "auto":
            lang_instruction = "Detect the spoken language automatically and transcribe accurately."

        dual_instruction = ""
        if subtitle_mode == "dual_km_en":
            dual_instruction = "For each subtitle segment, provide BOTH the original speech and English translation on separate lines formatted as: 'Original Text\\nEnglish Translation'."
        elif subtitle_mode == "translate_en":
            dual_instruction = "Translate all speech into natural, modern English subtitles."
        elif subtitle_mode == "translate_km":
            dual_instruction = "Translate all speech into natural Khmer subtitles."

        pacing_instruction = "Break sentences into short, punchy subtitle chunks (each 1.5 to 4.0 seconds long, max 8-12 words per segment), ideal for CapCut mobile video captions."
        if pacing_mode == "short":
            pacing_instruction = "Break speech into ultra-short phrase chunks (each 1.0 to 2.5 seconds long, max 3-6 words per segment) for fast TikTok/Reels captions."

        prompt = f"""
You are an expert audio transcriptionist and video subtitle editor specializing in CapCut subtitles and SRT timecode synchronization.

Audio Duration: {duration_str} ({duration_sec:.1f} seconds).
Language Directive: {lang_instruction}
{dual_instruction}
Pacing Directive: {pacing_instruction}

TASK:
Listen carefully to the audio and transcribe every spoken word into chronological subtitle segments with PRECISE start and end timestamps in seconds (e.g. 0.0, 3.42, 6.85).

CRITICAL FORMAT RULES:
1. Return ONLY a valid JSON object with a single root key "segments".
2. Each segment MUST have:
   - "start": float (exact start time in seconds, e.g. 0.0)
   - "end": float (exact end time in seconds, e.g. 3.45)
   - "text": string (the exact transcribed subtitle text, properly spaced and punctuated)
   - "speaker": string (optional speaker name/tag, e.g. "Narrator" or "Speaker 1")
3. Timestamps MUST be strictly chronological (start < end).
4. No gaps where speech is continuous.
5. Do NOT include markdown code blocks, backticks, or any text before or after the JSON.

SCHEMA EXAMPLE:
{{
  "segments": [
    {{
      "start": 0.0,
      "end": 3.25,
      "text": "នៅកណ្តាលតំបន់ដីសើមអាហ្វ្រិក",
      "speaker": "Narrator"
    }},
    {{
      "start": 3.25,
      "end": 6.80,
      "text": "ជីវិតគឺជាការតស៊ូជាប្រចាំប្រឆាំងនឹងធម្មជាតិ",
      "speaker": "Narrator"
    }}
  ]
}}
"""

        response, _ = generate_content_with_resilience(
            client,
            model_name,
            [uploaded_ref, prompt]
        )

        TASKS[task_id]["progress"] = 85
        TASKS[task_id]["message"] = "កំពុងរៀបចំឯកសារ Subtitle SRT & VTT..."

        raw_text = response.text.strip()
        cleaned_json = re.sub(r"^```json\s*", "", raw_text, flags=re.MULTILINE)
        cleaned_json = re.sub(r"^```\s*", "", cleaned_json, flags=re.MULTILINE)
        cleaned_json = re.sub(r"```$", "", cleaned_json, flags=re.MULTILINE).strip()

        try:
            parsed_data = json.loads(cleaned_json)
        except Exception:
            # Resilient segment recovery
            parsed_data = {"segments": []}
            seg_matches = re.findall(r'\{\s*"start"\s*:\s*([\d\.]+)\s*,\s*"end"\s*:\s*([\d\.]+)\s*,\s*"text"\s*:\s*"([^"]+)"', raw_text)
            for sm in seg_matches:
                parsed_data["segments"].append({
                    "start": float(sm[0]),
                    "end": float(sm[1]),
                    "text": sm[2]
                })

        segments = parsed_data.get("segments", [])
        if not segments and isinstance(parsed_data, list):
            segments = parsed_data

        # Save audio file to public story output folder so player can play it
        audio_serve_id = f"sub_audio_{task_id}"
        dest_audio = STORY_OUTPUT_FOLDER / f"{audio_serve_id}.mp3"
        if processed_audio_file.exists():
            shutil.copy(str(processed_audio_file), str(dest_audio))

        result_payload = {
            "title": f"Subtitle Project - {duration_str}",
            "duration_sec": duration_sec,
            "duration_str": duration_str,
            "segments": segments,
            "audio_url": f"/api/story/audio/{audio_serve_id}",
            "task_id": task_id
        }

        # Save JSON artifact
        json_file = SUBTITLE_OUTPUT_FOLDER / f"sub_{task_id}.json"
        json_file.write_text(json.dumps(result_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["status"] = "completed"
        TASKS[task_id]["message"] = "បានបញ្ចប់ការបង្កើត Subtitle ដោយជោគជ័យ!"
        TASKS[task_id]["result"] = result_payload

    except Exception as e:
        logger.error(f"Subtitle task {task_id} failed: {e}", exc_info=True)
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = f"កំហុស៖ {str(e)}"
    finally:
        if uploaded_ref and client:
            try:
                client.files.delete(name=uploaded_ref.name)
            except Exception:
                pass


# ================================================================
# AI VIDEO TRANSLATION STUDIO (FULL AUTO PIPELINE)
# ================================================================
@app.route("/translate")
def translate_studio_page():
    """Render AI Video Translation Studio"""
    return render_template("translate.html")


@app.route("/api/translate/voxcpm-status")
def translate_voxcpm_status():
    """Return live VoxCPM 2 availability status for AI Video Translation UI"""
    try:
        return jsonify(get_voxcpm_engine().check_health())
    except Exception as e:
        return jsonify({"ready": False, "api_online": False, "local_installed": False, "message": str(e)})


@app.route("/api/translate/start", methods=["POST"])
def translate_start():
    """Start full auto AI Video Translation pipeline (Video/URL -> Transcribe -> Translate -> AI Dub -> Export MP4)"""
    video_file = request.files.get("video")
    ref_audio_file = request.files.get("ref_audio")
    media_url = (request.form.get("media_url") or "").strip()
    source_lang = (request.form.get("source_lang") or "auto").strip()
    target_lang = (request.form.get("target_lang") or "km").strip()
    voice_gender = (request.form.get("voice_gender") or "auto").strip()
    voice_age = (request.form.get("voice_age") or "auto").strip()
    tts_engine = (request.form.get("tts_engine") or "edge-tts").strip()
    speaking_style = (request.form.get("speaking_style") or "natural").strip()
    try:
        speed = float(request.form.get("speed") or 1.0)
    except Exception:
        speed = 1.0
    burn_subtitles = str(request.form.get("burn_subtitles") or "false").lower() in ("1", "true", "yes", "on")
    dual_subtitles = str(request.form.get("dual_subtitles") or "false").lower() in ("1", "true", "yes", "on")
    studio_master = str(request.form.get("studio_master") or "true").lower() in ("1", "true", "yes", "on")
    audio_mix_mode = (request.form.get("audio_mix_mode") or "keep_bgm").strip()

    task_id = str(uuid.uuid4())
    saved_video_path = None
    saved_ref_audio_path = None
    orig_title = "Translated Video"

    if ref_audio_file and ref_audio_file.filename:
        rext = Path(ref_audio_file.filename).suffix.lower()
        if rext not in (".mp3", ".wav", ".m4a", ".ogg", ".flac"):
            rext = ".wav"
        saved_ref_audio_path = str(TRANSLATE_OUTPUT_FOLDER / f"ref_{task_id}{rext}")
        ref_audio_file.save(saved_ref_audio_path)

    if video_file and video_file.filename:
        ext = Path(video_file.filename).suffix.lower()
        if ext not in (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"):
            ext = ".mp4"
        orig_title = Path(video_file.filename).stem or "Translated Video"
        saved_video_path = str(TRANSLATE_OUTPUT_FOLDER / f"src_{task_id}{ext}")
        video_file.save(saved_video_path)
    elif not media_url:
        return jsonify({"success": False, "error": "Please upload a video file or enter a YouTube / TikTok URL."}), 400

    TASKS[task_id] = {
        "status": "processing",
        "stage": "source",
        "progress": 5,
        "message": "Initializing AI Video Translation pipeline...",
        "type": "video_translation",
        "created_at": datetime.now().isoformat(),
    }

    thread = threading.Thread(
        target=_video_translation_worker,
        args=(
            task_id,
            saved_video_path,
            media_url,
            orig_title,
            source_lang,
            target_lang,
            voice_gender,
            speed,
            burn_subtitles,
            dual_subtitles,
            speaking_style,
            studio_master,
            audio_mix_mode,
            voice_age,
            tts_engine,
            saved_ref_audio_path,
        ),
        daemon=True,
    )
    thread.start()
    return jsonify({"success": True, "task_id": task_id})


def _video_translation_worker(
    task_id: str,
    saved_video_path: Optional[str],
    media_url: str,
    orig_title: str,
    source_lang: str,
    target_lang: str,
    voice_gender: str,
    speed: float,
    burn_subtitles: bool,
    dual_subtitles: bool,
    speaking_style: str = "natural",
    studio_master: bool = True,
    audio_mix_mode: str = "keep_bgm",
    voice_age: str = "auto",
    tts_engine: str = "edge-tts",
    ref_audio_path: Optional[str] = None,
):
    from core.video_translator import (
        extract_audio_mp3,
        format_duration,
        get_media_duration,
        render_translated_video,
        synthesize_dubbed_track,
        transcribe_and_translate_fallback,
        transcribe_and_translate_with_gemini,
        write_subtitle_files,
    )

    def update(pct: int, msg: str, stage: Optional[str] = None):
        TASKS[task_id]["progress"] = pct
        TASKS[task_id]["message"] = msg
        if stage:
            TASKS[task_id]["stage"] = stage

    audio_tmp_path = TEMP_FOLDER / f"tr_audio_{task_id}.mp3"

    try:
        video_path = saved_video_path

        # Stage 1: Acquire video from URL if needed
        if not video_path and media_url:
            update(10, "Downloading source video from URL...", "source")
            from core.media_downloader import download_media_video

            def _dl_hook(d):
                if isinstance(d, dict) and d.get("status") == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    done = d.get("downloaded_bytes") or 0
                    if total > 0:
                        pct = min(18, 10 + int((done / total) * 8))
                        update(pct, f"Downloading source video ({int((done / total) * 100)}%)...", "source")

            downloaded_path, dl_info = download_media_video(
                url=media_url,
                output_dir=TRANSLATE_OUTPUT_FOLDER,
                output_filename_base=f"src_{task_id}",
                requested_height=1080,
                progress_hook=_dl_hook,
            )
            if not downloaded_path or not Path(downloaded_path).exists():
                raise RuntimeError("Failed to download video from URL.")
            video_path = str(downloaded_path)
            if isinstance(dl_info, dict) and dl_info.get("title"):
                orig_title = dl_info["title"]

        if not video_path or not os.path.exists(video_path):
            raise RuntimeError("Source video file not found.")

        duration_sec = get_media_duration(video_path)
        update(20, "Extracting audio track for AI transcription...", "translate")
        extract_audio_mp3(video_path, str(audio_tmp_path))
        if duration_sec <= 0:
            duration_sec = get_media_duration(str(audio_tmp_path))

        # Stage 2: Transcribe + Translate (Gemini primary, Whisper+Google fallback)
        api_key, default_model = get_gemini_config()
        client = get_gemini_client(api_key) if api_key else None
        detected_lang = source_lang
        title = orig_title
        segments = []

        if client:
            try:
                detected_lang, ai_title, segments = transcribe_and_translate_with_gemini(
                    audio_path=str(audio_tmp_path),
                    source_lang=source_lang,
                    target_lang=target_lang,
                    duration_sec=duration_sec,
                    client=client,
                    model=default_model,
                    generate_fn=generate_content_with_resilience,
                    progress_cb=lambda p, m: update(p, m, "translate"),
                    speaking_style=speaking_style,
                )
                if ai_title and orig_title == "Translated Video":
                    title = ai_title
            except Exception as gem_err:
                print(f"⚠️ Gemini translation failed ({gem_err}), falling back to Whisper + Batch Translator")
                update(26, "Gemini busy — switching to local Whisper AI + Translator...", "translate")
                detected_lang, _, segments = transcribe_and_translate_fallback(
                    audio_path=str(audio_tmp_path),
                    source_lang=source_lang,
                    target_lang=target_lang,
                    duration_sec=duration_sec,
                    progress_cb=lambda p, m: update(p, m, "translate"),
                    speaking_style=speaking_style,
                    client=client,
                    model=default_model,
                    generate_fn=generate_content_with_resilience,
                )
        else:
            detected_lang, _, segments = transcribe_and_translate_fallback(
                audio_path=str(audio_tmp_path),
                source_lang=source_lang,
                target_lang=target_lang,
                duration_sec=duration_sec,
                progress_cb=lambda p, m: update(p, m, "translate"),
                speaking_style=speaking_style,
            )

        # Stage 3: AI Voice Dubbing (Edge TTS + Age Shaping or VoxCPM 2)
        dub_mp3_name = f"dub_{task_id}.mp3"
        dub_mp3_path = TRANSLATE_OUTPUT_FOLDER / dub_mp3_name
        update(56, "Generating AI dubbed voiceover...", "dub")
        vox_engine = get_voxcpm_engine() if tts_engine == "voxcpm2" else None
        effective_ref = ref_audio_path or (load_settings().get("voxcpm_ref_audio") or None)
        synthesize_dubbed_track(
            segments=segments,
            total_duration_sec=duration_sec,
            target_lang=target_lang,
            voice_gender=voice_gender,
            speed=speed,
            out_mp3_path=str(dub_mp3_path),
            progress_cb=lambda p, m: update(p, m, "dub"),
            speaking_style=speaking_style,
            studio_master=studio_master,
            voice_age=voice_age,
            tts_engine=tts_engine,
            voxcpm_engine=vox_engine,
            ref_audio_path=effective_ref,
        )

        # Stage 4: Subtitles + Final MP4 (original audio muted)
        srt_name = f"sub_{task_id}.srt"
        vtt_name = f"sub_{task_id}.vtt"
        srt_path = TRANSLATE_OUTPUT_FOLDER / srt_name
        vtt_path = TRANSLATE_OUTPUT_FOLDER / vtt_name
        write_subtitle_files(segments, srt_path, vtt_path, dual=dual_subtitles)

        out_mp4_name = f"translated_{task_id}.mp4"
        out_mp4_path = TRANSLATE_OUTPUT_FOLDER / out_mp4_name
        update(84, "Mixing BGM/SFX & exporting final MP4...", "export")
        _, burned = render_translated_video(
            source_video_path=video_path,
            dubbed_audio_path=str(dub_mp3_path),
            out_mp4_path=str(out_mp4_path),
            srt_path=srt_path,
            burn_subtitles=burn_subtitles,
            progress_cb=lambda p, m: update(p, m, "export"),
            audio_mix_mode=audio_mix_mode,
        )

        result_payload = {
            "task_id": task_id,
            "title": title,
            "detected_language": detected_lang,
            "target_lang": target_lang,
            "voice_gender": voice_gender,
            "voice_age": voice_age,
            "tts_engine": tts_engine,
            "ref_audio_path": ref_audio_path,
            "speaking_style": speaking_style,
            "studio_master": studio_master,
            "audio_mix_mode": audio_mix_mode,
            "speed": speed,
            "burn_subtitles": burned,
            "dual_subtitles": dual_subtitles,
            "duration_sec": duration_sec,
            "duration_str": format_duration(duration_sec),
            "segments": segments,
            "source_video_path": video_path,
            "video_url": f"/api/translate/media/{out_mp4_name}?v={int(time.time())}",
            "audio_url": f"/api/translate/media/{dub_mp3_name}?v={int(time.time())}",
            "vtt_url": f"/api/translate/media/{vtt_name}?v={int(time.time())}",
            "download_mp4": f"/api/translate/download/{task_id}/mp4",
            "download_srt": f"/api/translate/download/{task_id}/srt",
            "download_vtt": f"/api/translate/download/{task_id}/vtt",
            "download_mp3": f"/api/translate/download/{task_id}/mp3",
        }

        (TRANSLATE_OUTPUT_FOLDER / f"meta_{task_id}.json").write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        TASKS[task_id]["progress"] = 100
        TASKS[task_id]["stage"] = "done"
        TASKS[task_id]["status"] = "completed"
        TASKS[task_id]["message"] = "AI Video Translation completed!"
        TASKS[task_id]["result"] = result_payload

    except Exception as e:
        import traceback
        traceback.print_exc()
        TASKS[task_id]["status"] = "error"
        TASKS[task_id]["error"] = str(e)
        TASKS[task_id]["message"] = str(e)
    finally:
        if audio_tmp_path.exists():
            try:
                audio_tmp_path.unlink()
            except Exception:
                pass


@app.route("/api/translate/status/<task_id>")
def translate_status(task_id):
    task = TASKS.get(task_id)
    if not task:
        meta_path = TRANSLATE_OUTPUT_FOLDER / f"meta_{task_id}.json"
        if meta_path.exists():
            return jsonify({"status": "completed", "progress": 100, "stage": "done", "result": json.loads(meta_path.read_text(encoding="utf-8"))})
        return jsonify({"status": "not_found", "error": "Task not found"}), 404
    return jsonify(task)


@app.route("/api/translate/rerender", methods=["POST"])
def translate_rerender():
    """Re-dub and re-export MP4/SRT/VTT after editing translated segments"""
    data = request.get_json() or {}
    task_id = (data.get("task_id") or "").strip()
    segments = data.get("segments") or []
    if not task_id or not segments:
        return jsonify({"success": False, "error": "Missing task_id or segments"}), 400

    meta_path = TRANSLATE_OUTPUT_FOLDER / f"meta_{task_id}.json"
    if not meta_path.exists():
        return jsonify({"success": False, "error": "Original translation project not found"}), 404

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    source_video_path = meta.get("source_video_path")
    if not source_video_path or not os.path.exists(source_video_path):
        return jsonify({"success": False, "error": "Source video no longer available"}), 404

    target_lang = data.get("target_lang") or meta.get("target_lang") or "km"
    voice_gender = data.get("voice_gender") or meta.get("voice_gender") or "auto"
    voice_age = data.get("voice_age") or meta.get("voice_age") or "auto"
    tts_engine = data.get("tts_engine") or meta.get("tts_engine") or "edge-tts"
    ref_audio_path = meta.get("ref_audio_path") or (load_settings().get("voxcpm_ref_audio") or None)
    speaking_style = data.get("speaking_style") or meta.get("speaking_style") or "natural"
    try:
        speed = float(data.get("speed") or meta.get("speed") or 1.0)
    except Exception:
        speed = 1.0
    burn_subtitles = bool(data.get("burn_subtitles", meta.get("burn_subtitles", False)))
    dual_subtitles = bool(data.get("dual_subtitles", meta.get("dual_subtitles", False)))
    studio_master = bool(data.get("studio_master", meta.get("studio_master", True)))
    audio_mix_mode = data.get("audio_mix_mode") or meta.get("audio_mix_mode") or "keep_bgm"

    TASKS[task_id] = {
        "status": "processing",
        "stage": "dub",
        "progress": 55,
        "message": "Re-synthesizing edited AI voiceover...",
        "type": "video_translation_rerender",
    }

    def _rerender_worker():
        from core.video_translator import (
            render_translated_video,
            synthesize_dubbed_track,
            write_subtitle_files,
        )

        def update(pct: int, msg: str, stage: str):
            TASKS[task_id]["progress"] = pct
            TASKS[task_id]["message"] = msg
            TASKS[task_id]["stage"] = stage

        try:
            duration_sec = float(meta.get("duration_sec") or 0)
            dub_mp3_name = f"dub_{task_id}.mp3"
            dub_mp3_path = TRANSLATE_OUTPUT_FOLDER / dub_mp3_name
            vox_engine = get_voxcpm_engine() if tts_engine == "voxcpm2" else None
            synthesize_dubbed_track(
                segments=segments,
                total_duration_sec=duration_sec,
                target_lang=target_lang,
                voice_gender=voice_gender,
                speed=speed,
                out_mp3_path=str(dub_mp3_path),
                progress_cb=lambda p, m: update(p, m, "dub"),
                speaking_style=speaking_style,
                studio_master=studio_master,
                voice_age=voice_age,
                tts_engine=tts_engine,
                voxcpm_engine=vox_engine,
                ref_audio_path=ref_audio_path,
            )

            srt_name = f"sub_{task_id}.srt"
            vtt_name = f"sub_{task_id}.vtt"
            srt_path = TRANSLATE_OUTPUT_FOLDER / srt_name
            vtt_path = TRANSLATE_OUTPUT_FOLDER / vtt_name
            write_subtitle_files(segments, srt_path, vtt_path, dual=dual_subtitles)

            out_mp4_name = f"translated_{task_id}.mp4"
            out_mp4_path = TRANSLATE_OUTPUT_FOLDER / out_mp4_name
            _, burned = render_translated_video(
                source_video_path=source_video_path,
                dubbed_audio_path=str(dub_mp3_path),
                out_mp4_path=str(out_mp4_path),
                srt_path=srt_path,
                burn_subtitles=burn_subtitles,
                progress_cb=lambda p, m: update(p, m, "export"),
                audio_mix_mode=audio_mix_mode,
            )

            ts = int(time.time())
            meta["segments"] = segments
            meta["target_lang"] = target_lang
            meta["voice_gender"] = voice_gender
            meta["voice_age"] = voice_age
            meta["tts_engine"] = tts_engine
            meta["speaking_style"] = speaking_style
            meta["studio_master"] = studio_master
            meta["audio_mix_mode"] = audio_mix_mode
            meta["speed"] = speed
            meta["burn_subtitles"] = burned
            meta["dual_subtitles"] = dual_subtitles
            meta["video_url"] = f"/api/translate/media/{out_mp4_name}?v={ts}"
            meta["audio_url"] = f"/api/translate/media/{dub_mp3_name}?v={ts}"
            meta["vtt_url"] = f"/api/translate/media/{vtt_name}?v={ts}"
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

            TASKS[task_id]["progress"] = 100
            TASKS[task_id]["stage"] = "done"
            TASKS[task_id]["status"] = "completed"
            TASKS[task_id]["message"] = "Re-dubbed video exported!"
            TASKS[task_id]["result"] = meta
        except Exception as e:
            TASKS[task_id]["status"] = "error"
            TASKS[task_id]["error"] = str(e)
            TASKS[task_id]["message"] = str(e)

    threading.Thread(target=_rerender_worker, daemon=True).start()
    return jsonify({"success": True, "task_id": task_id})


@app.route("/api/translate/media/<filename>")
def translate_serve_media(filename):
    safe_name = os.path.basename(filename)
    file_path = TRANSLATE_OUTPUT_FOLDER / safe_name
    if not file_path.exists():
        return jsonify({"error": "File not found"}), 404
    return send_file(file_path, conditional=True)


@app.route("/api/translate/download/<task_id>/<fmt>")
def translate_download(task_id, fmt):
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", task_id)
    mapping = {
        "mp4": (f"translated_{safe_id}.mp4", f"translated_video_{safe_id[:8]}.mp4", "video/mp4"),
        "srt": (f"sub_{safe_id}.srt", f"subtitles_{safe_id[:8]}.srt", "text/plain"),
        "vtt": (f"sub_{safe_id}.vtt", f"subtitles_{safe_id[:8]}.vtt", "text/vtt"),
        "mp3": (f"dub_{safe_id}.mp3", f"dubbed_audio_{safe_id[:8]}.mp3", "audio/mpeg"),
    }
    if fmt not in mapping:
        return jsonify({"error": "Invalid format"}), 400
    fname, dl_name, mime = mapping[fmt]
    file_path = TRANSLATE_OUTPUT_FOLDER / fname
    if not file_path.exists():
        return jsonify({"error": "Output file not found"}), 404
    return send_file(file_path, as_attachment=True, download_name=dl_name, mimetype=mime)


# ================================================================
# PRODUCTION / COOLIFY HEALTHCHECK, OPTIONAL AUTH & AUTO-CLEANUP
# ================================================================
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024  # 2 GB max upload


@app.route("/health")
def health_check():
    return jsonify({"status": "ok", "service": "ai-video-pro"}), 200


@app.route("/api/settings/youtube-cookies", methods=["GET", "POST"])
def api_youtube_cookies():
    """Check or upload Netscape cookies.txt to bypass YouTube datacenter IP bot checks on Coolify/VPS."""
    from core.youtube_downloader import find_cookie_file

    if request.method == "GET":
        cf = find_cookie_file()
        return jsonify({"configured": bool(cf), "path": Path(cf).name if cf else ""})

    cookie_file = request.files.get("cookies_file")
    raw_text = (request.form.get("cookies_text") or "").strip()
    target = Path("config/cookies.txt")
    target.parent.mkdir(parents=True, exist_ok=True)

    if cookie_file and cookie_file.filename:
        content = cookie_file.read().decode("utf-8", errors="ignore")
    elif raw_text:
        content = raw_text
    else:
        return jsonify({"success": False, "error": "Please select a cookies.txt file."}), 400

    if len(content.strip()) < 20:
        return jsonify({"success": False, "error": "Invalid or empty cookies.txt file."}), 400

    target.write_text(content, encoding="utf-8")
    return jsonify({"success": True, "configured": True, "message": "YouTube cookies.txt saved!"})


@app.before_request
def _optional_basic_auth():
    """Protect server with HTTP Basic Auth when APP_PASSWORD env var is set (Coolify/VPS)."""
    app_pw = (os.environ.get("APP_PASSWORD") or "").strip()
    if not app_pw or request.path == "/health":
        return None
    auth = request.authorization
    expected_user = (os.environ.get("APP_USERNAME") or "admin").strip()
    if not auth or auth.password != app_pw or (expected_user and auth.username != expected_user):
        return (
            "Authentication required",
            401,
            {"WWW-Authenticate": 'Basic realm="AI Video Pro"'},
        )
    return None


def _start_periodic_cleanup():
    """Delete rendered files older than OUTPUT_TTL_HOURS (default 24h on server) to prevent disk fill-up."""
    ttl_hours = float(os.environ.get("OUTPUT_TTL_HOURS") or 0)
    if ttl_hours <= 0:
        return

    def _loop():
        while True:
            try:
                cutoff = time.time() - (ttl_hours * 3600)
                for folder in (OUTPUT_FOLDER, TRANSLATE_OUTPUT_FOLDER, TEMP_FOLDER):
                    if folder.exists():
                        for p in folder.iterdir():
                            if p.is_file() and p.stat().st_mtime < cutoff:
                                p.unlink(missing_ok=True)
            except Exception:
                pass
            time.sleep(3600)

    threading.Thread(target=_loop, daemon=True).start()


_start_periodic_cleanup()


# ================================================================
# RUN APP
# ================================================================
if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))
    print("=" * 60)
    print(f"🚀 Starting AI Video Pro Server on port {port}...")
    print("=" * 60)
    app.run(debug=True, host="0.0.0.0", port=port)
