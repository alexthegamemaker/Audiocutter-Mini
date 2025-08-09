AudioCutter Mini

Lightweight desktop app to remove quiet parts of a video's audio and export the result.

Features
- Analyze a video's audio and detect quiet regions relative to overall loudness
- Adjust sensitivity via percentile or absolute threshold in dBFS, window size, and minimum durations
- Review detected keep segments
- Export a new video with quiet parts removed using ffmpeg
 - Import a single video or manage a list of videos; analyze/export one at a time

Requirements
- Windows 10/11
- Python 3.10+
- ffmpeg available on PATH (recommended). If not installed, download from `https://www.gyan.dev/ffmpeg/builds/` and add to PATH.

Quick Start
1) Create and activate a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2) Install dependencies
```powershell
pip install -r requirements.txt
```

3) Run the app
```powershell
python app/main.py
```

One-click setup and run (Windows)
- Double-click `setup.bat` to install Python deps and ffmpeg (via winget if available)
- Double-click `run_app.bat` to launch the app

Build a Windows .exe
1) Optional: Place `ffmpeg.exe` and `ffprobe.exe` under `vendor/ffmpeg/bin` to bundle locally.
2) Build with PyInstaller using the provided script:
```powershell
./build.ps1
# Or produce a single-file executable (slower startup):
./build.ps1 -OneFile
```
Alternatively, double-click `build.bat` (or `build.bat --onefile`).
The output goes to `dist/`. If not bundling ffmpeg, ensure ffmpeg is on PATH on the target machine. The app will also search next to the executable and under `vendor/ffmpeg/bin`.

How it works
- The app extracts mono PCM audio from the selected video via ffmpeg
- It computes short-time RMS loudness and thresholds by either:
  - Percentile: keep windows above the chosen percentile of RMS
  - dBFS: keep windows whose RMS dBFS ≥ selected threshold (e.g. -35 dB)
- Windows below the threshold for long enough are considered quiet and removed
- Export uses an ffmpeg filter graph with per-segment trim + concat while preserving A/V sync

Notes
- Export is lossless for video when stream copy is safe; otherwise the app re-encodes with H.264 + AAC for broad compatibility.
- If you experience issues with ffmpeg detection, ensure `ffmpeg.exe` is on PATH or specify its location in the app settings.

License
MIT


