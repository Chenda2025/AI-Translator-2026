# Deploy AI Video Pro on Coolify + DigitalOcean

## 1. Push Code to GitHub (or GitLab)
Push this repository (including `Dockerfile`, `.dockerignore`, `requirements.txt`, `main.py`, `core/`, `templates/`, `static/`) to a private or public Git repo.

## 2. Create Resource in Coolify
1. In Coolify, go to your Project → **+ Add New Resource** → **Private/Public Repository**.
2. Select your repo and branch (`main`).
3. **Build Pack:** choose **Dockerfile** (Coolify automatically detects `/Dockerfile`).
4. **Ports Exposes:** set **`5001`**.
5. **Domain:** set your domain, e.g. `https://video.yourdomain.com` (Coolify handles Let's Encrypt HTTPS automatically).

## 3. Environment Variables (in Coolify → Environment Variables)
| Key | Value | Notes |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | `AIza...` | Required for AI transcription, translation & Movie Recap |
| `PORT` | `5001` | Matches Dockerfile exposed port |
| `OUTPUT_TTL_HOURS` | `24` | Auto-deletes rendered files older than 24h so droplet disk stays clean |
| `APP_USERNAME` | `admin` | Optional — used only if `APP_PASSWORD` is set |
| `APP_PASSWORD` | `your-strong-password` | Optional — locks your public URL with a login prompt so others can't spend your Gemini quota |

## 4. Persistent Storage (Optional, Recommended)
In Coolify → **Storages**, add persistent mounts:
- `/app/config` — keeps `settings.json` and optional `cookies.txt` across redeploys.
- `/app/outputs` — keeps recently rendered MP4s across restarts.

## 5. YouTube Downloads on DigitalOcean IPs (If Needed)
DigitalOcean datacenter IPs occasionally get a YouTube "Sign in to confirm you're not a bot" challenge.
- If that happens, export your YouTube `cookies.txt` (Netscape format) and place it at `/app/config/cookies.txt` inside the mounted storage — `core/youtube_downloader.py` detects and uses it automatically!
- Direct MP4 uploads work 100% with zero cookies needed.

## 6. Recommended DigitalOcean Droplet Size
- Minimum: **2 vCPU / 2 GB RAM** (4 GB RAM recommended if translating long 15–30 min videos or burning in 1080p subtitles).
- Click **Deploy** → open your domain → translate videos from any device and click **Download MP4** to save directly to your computer!
