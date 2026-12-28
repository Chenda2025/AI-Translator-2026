# core/translator.py
import requests
import json
from typing import Optional

class KhmerTranslator:
    def __init__(self):
        self.session = requests.Session()
        
    def translate(self, text: str, source_lang: str = "auto") -> Optional[str]:
        """Translate text to Khmer using Google Translate"""
        if not text or not text.strip():
            return None
        
        # Map language codes
        lang_map = {
            "zh": "zh-CN",
            "en": "en",
            "auto": "auto",
            "chinese": "zh-CN",
            "english": "en"
        }
        
        src = lang_map.get(source_lang, "auto")
        
        try:
            # Use Google Translate API
            url = "https://translate.googleapis.com/translate_a/single"
            params = {
                "client": "gtx",
                "sl": src,
                "tl": "km",
                "dt": "t",
                "q": text
            }
            
            response = self.session.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                result = response.json()
                if result and result[0]:
                    translated = "".join([item[0] for item in result[0] if item[0]])
                    return translated.strip()
            
            return text
            
        except Exception as e:
            print(f"Translation error: {e}")
            return text
