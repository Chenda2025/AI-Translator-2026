# How to Run AI Video Pro Locally on Another Device

## Prerequisites on the New Computer
1. **Python 3.11 or 3.12** — download from https://www.python.org/downloads/ (on Windows, check **"Add Python to PATH"**).
2. **Node.js (LTS)** — download from https://nodejs.org/ *(required by `yt-dlp` for YouTube downloads)*.
3. *(FFmpeg is bundled automatically via `imageio-ffmpeg` — no manual FFmpeg install required!)*

## Option A — macOS (Double-Click)
1. Unzip `ai-video-pro.zip` anywhere on the Mac.
2. Open Terminal once in that folder and run:
   ```bash
   chmod +x start_mac.command && ./start_mac.command
   ```
   *(After the first run, you can simply double-click `start_mac.command`.)*
3. Your browser opens automatically at **http://127.0.0.1:5001**.

## Option B — Windows (Double-Click)
1. Extract `ai-video-pro.zip` to a folder (e.g., `C:\ai-video-pro`).
2. Double-click **`start_windows.bat`**.
3. First launch installs dependencies (~30–60s) and opens **http://127.0.0.1:5001** automatically.

## First-Time API Key Setup
- Click **Settings & Gemini** in the bottom-left sidebar and paste your **Gemini API Key**, then click **Save**.
- *(Or copy your existing `.env` / `config/settings.json` file to the new device.)*

## Option C — Access From Phone / Tablet on Same Wi-Fi
- While AI Video Pro is running on your computer, open **`http://<YOUR-COMPUTER-LAN-IP>:5001`** on any phone, tablet, or laptop connected to the same Wi-Fi network.
