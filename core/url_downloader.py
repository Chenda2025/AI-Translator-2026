# core/url_downloader.py
import uuid
from pathlib import Path
from typing import Optional
from core.youtube_downloader import download_video, extract_video_info

class URLDownloader:
    def __init__(self, output_dir: Path = None):
        self.output_dir = output_dir or Path("outputs/downloads")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
    def download(self, url: str, callback=None) -> Optional[str]:
        try:
            if callback:
                callback("Fetching video metadata...")

            file_id = f"dl_{uuid.uuid4().hex[:8]}"

            def progress_hook(d):
                if callback and d.get("status") == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    downloaded = d.get("downloaded_bytes", 0)
                    pct = f"{int(downloaded * 100 / total)}%" if total else ""
                    callback(f"Downloading {pct}...")

            actual_file, info = download_video(
                url=url,
                output_dir=self.output_dir,
                output_filename_base=file_id,
                requested_height=1080,
                progress_hook=progress_hook,
            )

            title = info.get("title", "video")
            if callback:
                callback(f"Downloaded: {title}")

            return str(actual_file)

        except Exception as e:
            if callback:
                callback(f"Download error: {e}")
            return None
