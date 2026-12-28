# config/settings.py
import os
import json
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

CONFIG_FILE = Path("config.json")

DEFAULT_SETTINGS = {
    "gemini_api_key": os.environ.get("GEMINI_API_KEY", ""),
    "gemini_model": "gemini-3.6-flash",
    "default_narrator_voice": "female-narration",
    "recap_tone": "engaging",
    "recap_language": "km",
    # ===== VoxCPM 2 Settings =====
    "tts_engine": "voxcpm2",  # 'voxcpm2' or 'edge-tts'
    "voxcpm_endpoint": "http://localhost:8000/v1/audio/speech",
    "voxcpm_api_key": "",
    "voxcpm_mode": "api",  # 'api' or 'local'
    "voxcpm_device": "auto",  # 'auto', 'mps', 'cuda', 'cpu'
    "voxcpm_prompt_male": "A confident, warm, and natural Cambodian male storyteller with human-like breathing, expressive cadence, and crystal-clear pronunciation.",
    "voxcpm_prompt_female": "A sweet, gentle, and engaging Cambodian female narrator with lifelike intonation, clear diction, and smooth emotional expression.",
    "voxcpm_ref_audio": "",
}

AVAILABLE_GEMINI_MODELS = [
    {
        "id": "gemini-3.6-flash",
        "name": "Gemini 3.6 Flash",
        "description": "ល្បឿនលឿនបំផុត & ឆ្លាតវៃខ្ពស់ (Recommended)",
        "recommended": True,
    },
    {
        "id": "gemini-3.5-flash",
        "name": "Gemini 3.5 Flash",
        "description": "ល្បឿនលឿន & មានស្ថិរភាពខ្ពស់",
        "recommended": False,
    },
    {
        "id": "gemini-3.7-flash",
        "name": "Gemini 3.7 Flash",
        "description": "ជំនាន់ចុងក្រោយ Advanced Reasoning",
        "recommended": False,
    },
    {
        "id": "gemini-3.6-pro",
        "name": "Gemini 3.6 Pro",
        "description": "ការគិតស៊ីជម្រៅ វិភាគសាច់រឿងលម្អិត",
        "recommended": False,
    },
    {
        "id": "gemini-3.5-pro",
        "name": "Gemini 3.5 Pro",
        "description": "វិភាគស៊ីជម្រៅ និងសរសេរស្គ្រីបក្បោះក្បាយ",
        "recommended": False,
    },
    {
        "id": "gemini-2.5-flash",
        "name": "Gemini 2.5 Flash",
        "description": "ល្បឿនលឿន និងឆ្លាតវៃ",
        "recommended": False,
    },
    {
        "id": "gemini-2.5-pro",
        "name": "Gemini 2.5 Pro",
        "description": "ការគិតស៊ីជម្រៅ វិភាគលម្អិត",
        "recommended": False,
    },
    {
        "id": "gemini-2.0-flash",
        "name": "Gemini 2.0 Flash",
        "description": "ជំនាន់ថ្មី Multi-modal រហ័សទាន់ចិត្ត",
        "recommended": False,
    },
    {
        "id": "gemini-1.5-pro",
        "name": "Gemini 1.5 Pro",
        "description": "គាំទ្រឯកសារ/វីដេអូវែងៗ (Long Context)",
        "recommended": False,
    },
    {
        "id": "gemini-1.5-flash",
        "name": "Gemini 1.5 Flash",
        "description": "ស្រាល និងល្បឿនលឿន",
        "recommended": False,
    },
]

VOXCPM_VOICES = [
    {
        "id": "voxcpm-male",
        "name": "VoxCPM 2 - ប្រុសធម្មជាតិ (Ultra Male Pro)",
        "gender": "male",
        "tag": "Ultra Human-like AI",
        "engine": "voxcpm2",
        "description": "សំឡេងប្រុសបែបធម្មជាតិ ដូចមនុស្សពិត មានដង្ហើម និងទឹកដមច្បាស់"
    },
    {
        "id": "voxcpm-female",
        "name": "VoxCPM 2 - ស្រីស្រទន់ (Ultra Female Pro)",
        "gender": "female",
        "tag": "Ultra Human-like AI",
        "engine": "voxcpm2",
        "description": "សំឡេងស្រីស្រទន់ ពីរោះរណ្តំ សាកសមសម្រាប់ស្គ្រីបអារម្មណ៍"
    },
    {
        "id": "voxcpm-narration",
        "name": "VoxCPM 2 - សម្រាយរឿងបែបភាពយន្ត (Cinematic Narrator)",
        "gender": "male",
        "tag": "Cinematic Recap",
        "engine": "voxcpm2",
        "description": "សំឡេងអានសម្រាយរឿងក្បោះក្បាយ បង្កើនភាពជក់ចិត្ត"
    },
    {
        "id": "female-narration",
        "name": "Edge TTS - ស្រីសម្រាយរឿង (Sreymom)",
        "gender": "female",
        "tag": "Microsoft Neural",
        "engine": "edge-tts",
        "description": "សំឡេងស្រី Cloud Neural ល្បឿនលឿន"
    },
    {
        "id": "male-narration",
        "name": "Edge TTS - ប្រុសសម្រាយរឿង (Piseth)",
        "gender": "male",
        "tag": "Microsoft Neural",
        "engine": "edge-tts",
        "description": "សំឡេងប្រុស Cloud Neural ល្បឿនលឿន"
    },
]

def load_settings() -> dict:
    settings = dict(DEFAULT_SETTINGS)
    if CONFIG_FILE.exists():
        try:
            saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                settings.update(saved)
        except Exception as e:
            print(f"⚠️ Error loading settings: {e}")
    # Fallback to env variable if key is empty in json
    if not settings.get("gemini_api_key"):
        env_key = os.environ.get("GEMINI_API_KEY", "")
        if env_key:
            settings["gemini_api_key"] = env_key
    return settings

def save_settings(data: dict):
    current = load_settings()
    current.update(data)
    CONFIG_FILE.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current

def get_setting(key: str, default=None):
    settings = load_settings()
    return settings.get(key, default)

def update_settings(updates: dict):
    return save_settings(updates)