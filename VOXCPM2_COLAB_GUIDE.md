# Run VoxCPM 2 Voice Cloning on Free Google Colab T4 GPU

## Step 1: Open the Notebook in Google Colab
1. Go to https://colab.research.google.com
2. Click **File → Upload notebook** and upload **`voxcpm2_colab_server.ipynb`** from this project folder.
3. Click **Runtime → Change runtime type → T4 GPU → Save**.

## Step 2: Start the GPU Voice Server
1. Run **Cell 1** (installs VoxCPM 2 + Cloudflare Tunnel, ~1 min).
2. Run **Cell 2** (downloads & loads `openbmb/VoxCPM2` onto the T4 GPU, ~1–2 min).
3. Run **Cell 3** (starts the API server and prints your public URL):
   ```text
   https://xxxx-xxxx.trycloudflare.com/v1/audio/speech
   ```
   *(Keep Cell 3 running while you translate videos!)*

## Step 3: Connect in AI Video Pro (Local Mac OR Coolify!)
1. Open AI Video Pro (`http://127.0.0.1:5001` or your Coolify URL).
2. Click **Settings & Gemini** (bottom-left sidebar).
3. Under **VoxCPM 2**:
   - Paste the `https://xxxx.trycloudflare.com/v1/audio/speech` URL into **VoxCPM 2 Endpoint**.
   - Set **Mode** = `API Server`.
   - Click **Save Settings**.
4. Go to **AI Video Translation**:
   - Set **Voice Engine** = **`VoxCPM 2 (Human-like / Voice Clone)`** — the status pill will turn green **`VoxCPM 2 Online`**!
   - Upload your **15–30 second clean Cambodian voice recording** (`.mp3` or `.wav`) in the **Voice Clone Sample** box.
   - Click **Translate Video** — your own voice will now be cloned in real time on the T4 GPU!
