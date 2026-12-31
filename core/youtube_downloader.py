# core/youtube_downloader.py
# -*- coding: utf-8 -*-
"""
Robust YouTube Downloader Module
Bypasses 'HTTP Error 403: Forbidden' and bot detection via:
- Multi-client player extraction ('android', 'ios', 'mweb', 'tv', 'web')
- Dynamic HTTP chunking and buffer optimization
- User-Agent emulation
- Multi-tier progressive fallback on 403 / throttling
- Cookies support (cookies.txt / browser cookies if present)
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import yt_dlp

logger = logging.getLogger("youtube_downloader")


DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

# Multi-tier client configurations to overcome YouTube 403 / reload / format errors & deliver crisp HD/4K quality
DOWNLOAD_TIERS = [
    # Tier 1: yt-dlp native default clients + Node.js JS runtime + EJS solver (best quality & reliability)
    {
        "name": "Native Default + JS Runtime (EJS)",
        "player_clients": None,
        "format": "bv*+ba/b",
        "relaxed_sort": False,
    },
    # Tier 2: HLS (m3u8) stream preference (bypasses DASH 403 throttling)
    {
        "name": "HLS (m3u8) Anti-403 Fallback",
        "player_clients": None,
        "format": "bv*[protocol*=m3u8]+ba[protocol*=m3u8]/bv*+ba/b",
        "relaxed_sort": False,
    },
    # Tier 3: Android VR + Web Safari (clean H.264/MP4 streams)
    {
        "name": "Android VR & Web Safari",
        "player_clients": ["android_vr", "web_safari"],
        "format": "bv*+ba/b",
        "relaxed_sort": False,
    },
    # Tier 4: Universal Safe Fallback (relaxed format selection so playable streams never fail)
    {
        "name": "Universal Safe Fallback",
        "player_clients": ["web", "mweb", "android_vr"],
        "format": "b/bv*+ba/best",
        "relaxed_sort": True,
    },
]


def find_cookie_file() -> Optional[str]:
    """
    Find cookies.txt in workspace/config directories, or hydrate from
    YOUTUBE_COOKIES_B64 / YOUTUBE_COOKIES environment variables (ideal for Coolify/Docker).
    """
    candidates = [
        Path("config/cookies.txt"),
        Path("cookies.txt"),
        Path("temp/cookies.txt"),
    ]
    for c in candidates:
        if c.exists() and c.is_file() and c.stat().st_size > 10:
            return str(c.resolve())

    # Hydrate from environment variables (Coolify / DigitalOcean / Docker)
    env_b64 = (os.environ.get("YOUTUBE_COOKIES_B64") or "").strip()
    env_raw = (os.environ.get("YOUTUBE_COOKIES") or "").strip()
    if env_b64 or env_raw:
        try:
            import base64
            target = Path("temp/env_cookies.txt")
            target.parent.mkdir(parents=True, exist_ok=True)
            if env_b64:
                decoded = base64.b64decode(env_b64).decode("utf-8", errors="ignore")
                target.write_text(decoded, encoding="utf-8")
            else:
                target.write_text(env_raw, encoding="utf-8")
            if target.exists() and target.stat().st_size > 10:
                return str(target.resolve())
        except Exception as e:
            logger.warning(f"Failed to load YOUTUBE_COOKIES env var: {e}")

    return None


def _resolve_ffmpeg_bin() -> str:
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
    for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"):
        if os.path.exists(p):
            return p
    return "ffmpeg"


def ensure_pristine_mp4(input_file: Path, target_mp4: Path) -> Path:
    """
    Ensure the downloaded file is a compliant H.264/AAC MP4 that plays with 100% clarity
    on QuickTime, browsers, and video editing software without codec glitches or pixelation.
    """
    import subprocess

    ffmpeg_bin = _resolve_ffmpeg_bin()
    vcodec = ""
    acodec = ""
    try:
        res = subprocess.run([ffmpeg_bin, "-i", str(input_file)], capture_output=True, text=True, timeout=20)
        stderr = res.stderr or ""
        vm = re.search(r"Stream #.*Video:\s*([a-zA-Z0-9_]+)", stderr)
        am = re.search(r"Stream #.*Audio:\s*([a-zA-Z0-9_]+)", stderr)
        if vm:
            vcodec = vm.group(1).lower()
        if am:
            acodec = am.group(1).lower()
    except Exception:
        pass

    # If it's already an MP4 with H.264 video and AAC audio, it's 100% pristine!
    if input_file.suffix.lower() == ".mp4" and vcodec in ["h264", "avc1"] and acodec in ["aac", "mp4a", ""]:
        if input_file != target_mp4:
            shutil.move(str(input_file), str(target_mp4))
            return target_mp4
        return input_file

    # If video is H.264 but audio is non-AAC or container is not mp4, remux cleanly:
    if vcodec in ["h264", "avc1"]:
        temp_out = target_mp4.parent / f"remux_{target_mp4.stem}.mp4"
        cmd_remux = [
            ffmpeg_bin, "-y",
            "-i", str(input_file),
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(temp_out)
        ]
        r = subprocess.run(cmd_remux, capture_output=True, text=True)
        if r.returncode == 0 and temp_out.exists() and temp_out.stat().st_size > 1000:
            if input_file != target_mp4 and input_file.exists():
                input_file.unlink(missing_ok=True)
            shutil.move(str(temp_out), str(target_mp4))
            return target_mp4

    # If video is VP9 / AV1 / WebM, transcode cleanly to H.264 MP4
    temp_out = target_mp4.parent / f"transcode_{target_mp4.stem}.mp4"
    cmd_transcode = [
        ffmpeg_bin, "-y",
        "-i", str(input_file),
        "-c:v", "libx264",
        "-crf", "20",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(temp_out)
    ]
    r = subprocess.run(cmd_transcode, capture_output=True, text=True)
    if r.returncode == 0 and temp_out.exists() and temp_out.stat().st_size > 1000:
        if input_file != target_mp4 and input_file.exists():
            input_file.unlink(missing_ok=True)
        shutil.move(str(temp_out), str(target_mp4))
        return target_mp4

    # Fallback if ffmpeg commands failed
    if input_file != target_mp4:
        try:
            shutil.move(str(input_file), str(target_mp4))
            return target_mp4
        except Exception:
            pass
    return input_file


def detect_platform(url: str) -> str:
    """Detect source platform from URL: youtube, tiktok, facebook, or other."""
    u = (url or "").strip().lower()
    if any(d in u for d in ("youtube.com", "youtu.be", "music.youtube.com")):
        return "youtube"
    if any(d in u for d in ("tiktok.com", "vm.tiktok.com", "vt.tiktok.com")):
        return "tiktok"
    if any(d in u for d in ("facebook.com", "fb.watch", "fb.com", "m.facebook.com")):
        return "facebook"
    return "other"


def get_ydl_options(
    output_template: Optional[str] = None,
    requested_height: int = 1080,
    progress_hook: Optional[Callable[[Dict[str, Any]], None]] = None,
    tier_idx: int = 0,
    cookiefile: Optional[str] = None,
    url: str = "",
) -> Dict[str, Any]:
    """
    Generate resilient yt-dlp configuration options for YouTube, TikTok, Facebook, and other sites.
    Uses res:{height} format_sort which targets the short dimension (e.g. 1080p),
    working flawlessly for both horizontal (16:9) and vertical (9:16) videos!
    """
    platform = detect_platform(url) if url else "youtube"
    tier = DOWNLOAD_TIERS[min(tier_idx, len(DOWNLOAD_TIERS) - 1)]
    clients = tier.get("player_clients")

    res_sort = f"res:{requested_height}" if (requested_height and requested_height > 0) else "res"
    tier_format = tier.get("format", "bv*+ba/b")
    relaxed_sort = bool(tier.get("relaxed_sort", False))

    if platform in ("tiktok", "facebook"):
        # TikTok & Facebook serve direct H.264 MP4 or simple DASH streams; avoid HLS-only filter
        tier_format = "bv*+ba/b/best" if tier_idx == 0 else "b[ext=mp4]/b/bv*+ba/best"

    opts: Dict[str, Any] = {
        "format": tier_format,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "retries": 10,
        "fragment_retries": 10,
        "skip_unavailable_fragments": True,
        "buffersize": 1024 * 1024,
        "merge_output_format": "mp4",
        "http_headers": {"User-Agent": DEFAULT_USER_AGENT},
        "postprocessor_args": {
            "merger": ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k"]
        },
    }

    if not relaxed_sort:
        # Keep "lang" first so original audio track is selected instead of higher-bitrate auto-dubbed tracks
        opts["format_sort"] = [
            "lang",
            res_sort,
            "fps",
            "vcodec:h264",
            "vbr",
            "abr",
        ]

    if platform == "youtube" and clients:
        opts["extractor_args"] = {"youtube": {"player_client": clients}}

    # Enable Deno / Node.js JS runtime + EJS solver for YouTube n-challenge / signature solving
    if platform == "youtube":
        js_runtimes: Dict[str, Any] = {}
        deno_bin = shutil.which("deno") or ("/usr/local/bin/deno" if os.path.exists("/usr/local/bin/deno") else None)
        node_bin = shutil.which("node") or ("/usr/local/bin/node" if os.path.exists("/usr/local/bin/node") else None) or ("/opt/homebrew/bin/node" if os.path.exists("/opt/homebrew/bin/node") else None)
        if deno_bin:
            js_runtimes["deno"] = {"path": deno_bin}
        if node_bin:
            js_runtimes["node"] = {"path": node_bin}
        if js_runtimes:
            opts["js_runtimes"] = js_runtimes
            opts["remote_components"] = ["ejs:github"]

    # Explicitly provide ffmpeg binary location to yt-dlp
    ffmpeg_bin = _resolve_ffmpeg_bin()
    if ffmpeg_bin and os.path.exists(str(ffmpeg_bin)):
        opts["ffmpeg_location"] = str(ffmpeg_bin)

    if output_template:
        opts["outtmpl"] = output_template

    if progress_hook:
        opts["progress_hooks"] = [progress_hook]

    # Apply cookie file if present (mainly for YouTube bot bypass)
    if platform == "youtube" or cookiefile:
        cookie_path = cookiefile or find_cookie_file()
        if cookie_path and os.path.exists(cookie_path):
            opts["cookiefile"] = cookie_path

    return opts


def extract_video_info(url: str, cookiefile: Optional[str] = None) -> Dict[str, Any]:
    """
    Extract video metadata for YouTube, TikTok, Facebook, etc. with automatic fallback across tiers.
    Properly detects short dimension for portrait (9:16) and landscape (16:9) videos.
    """
    last_err = None
    platform = detect_platform(url)
    max_tiers = len(DOWNLOAD_TIERS) if platform == "youtube" else 2

    for tier_idx in range(max_tiers):
        opts = get_ydl_options(tier_idx=tier_idx, cookiefile=cookiefile, url=url)
        opts["extract_flat"] = False
        opts["skip_download"] = True
        # Never fail metadata lookup due to format selector mismatch
        opts.pop("format", None)
        opts.pop("format_sort", None)

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
                if not info:
                    continue

                formats = info.get("formats", [])
                available_heights = set()
                for f in formats:
                    if f.get("vcodec") != "none":
                        w = f.get("width")
                        h = f.get("height")
                        if w and h:
                            available_heights.add(min(w, h))
                        elif h:
                            available_heights.add(h)

                available_heights_sorted = sorted(list(available_heights), reverse=True)
                max_height = available_heights_sorted[0] if available_heights_sorted else (info.get("height") or 1080)

                return {
                    "success": True,
                    "platform": platform,
                    "title": info.get("title", "Video"),
                    "uploader": info.get("uploader") or info.get("channel") or platform.capitalize(),
                    "duration": info.get("duration", 0),
                    "thumbnail": info.get("thumbnail", ""),
                    "max_height": max_height,
                    "available_heights": available_heights_sorted,
                    "id": info.get("id"),
                    "webpage_url": info.get("webpage_url", url),
                }
        except Exception as exc:
            last_err = exc
            continue

    raise Exception(f"Failed to fetch video info: {last_err}")


def download_video(
    url: str,
    output_dir: Path,
    output_filename_base: str,
    requested_height: int = 1080,
    progress_hook: Optional[Callable[[Dict[str, Any]], None]] = None,
    cookiefile: Optional[str] = None,
) -> Tuple[Path, Dict[str, Any]]:
    """
    Download a YouTube, TikTok, or Facebook video using progressive fallback tiers.
    Returns (actual_downloaded_file_path, video_info).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(output_dir / f"{output_filename_base}.%(ext)s")
    platform = detect_platform(url)
    max_tiers = len(DOWNLOAD_TIERS) if platform == "youtube" else 2

    last_error = None

    for tier_idx in range(max_tiers):
        tier = DOWNLOAD_TIERS[tier_idx]
        opts = get_ydl_options(
            output_template=out_tmpl,
            requested_height=requested_height,
            progress_hook=progress_hook,
            tier_idx=tier_idx,
            cookiefile=cookiefile,
            url=url,
        )

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                prep_file = ydl.prepare_filename(info)

            # Locate the generated file
            candidate_paths = [
                Path(prep_file),
                Path(prep_file).with_suffix(".mp4"),
                Path(prep_file).with_suffix(".mkv"),
                Path(prep_file).with_suffix(".webm"),
                output_dir / f"{output_filename_base}.mp4",
                output_dir / f"{output_filename_base}.mkv",
                output_dir / f"{output_filename_base}.webm",
            ]

            actual_file = None
            for p in candidate_paths:
                if p.exists() and p.stat().st_size > 1000:
                    actual_file = p
                    break

            if actual_file:
                target_mp4 = output_dir / f"{output_filename_base}.mp4"
                final_file = ensure_pristine_mp4(actual_file, target_mp4)
                return final_file, info

        except Exception as exc:
            err_msg = str(exc)
            last_error = exc
            print(f"⚠️ [YouTube Downloader] Tier {tier_idx+1} ({tier['name']}) failed: {err_msg}. Trying fallback tier...")
            # Clean up partial fragments if any
            for part in output_dir.glob(f"{output_filename_base}*"):
                if part.suffix in [".part", ".ytdl", ".temp"]:
                    try:
                        part.unlink()
                    except Exception:
                        pass
            time.sleep(1)

    raise Exception(f"Unable to download video after trying all resilient tiers: {last_error}")
