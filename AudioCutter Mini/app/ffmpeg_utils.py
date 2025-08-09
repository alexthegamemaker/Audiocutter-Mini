from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from typing import List, Optional, Tuple

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover
    np = None  # type: ignore


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def _search_local_tool(tool_basename: str) -> Optional[str]:
    # Prefer executable-suffixed names on Windows
    candidates = [tool_basename]
    if not tool_basename.lower().endswith(".exe") and os.name == "nt":
        candidates.insert(0, f"{tool_basename}.exe")

    # Directories to search
    search_dirs: List[str] = []

    # 1) Directory of the running executable (PyInstaller) or main script
    exe_dir = os.path.dirname(getattr(sys, "executable", sys.argv[0]))
    if exe_dir:
        search_dirs.append(exe_dir)

    # 2) PyInstaller temp unpack directory
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        search_dirs.append(meipass)

    # 3) vendor/ffmpeg/bin next to the executable
    if exe_dir:
        search_dirs.append(os.path.join(exe_dir, "vendor", "ffmpeg", "bin"))

    # 4) Current working directory and its vendor folder
    cwd = os.getcwd()
    search_dirs.append(cwd)
    search_dirs.append(os.path.join(cwd, "vendor", "ffmpeg", "bin"))

    for d in search_dirs:
        for name in candidates:
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return None


def find_ffmpeg_tools() -> Tuple[str, str]:
    ffmpeg = (
        _which("ffmpeg")
        or _which("ffmpeg.exe")
        or _search_local_tool("ffmpeg")
        or _search_local_tool("ffmpeg.exe")
    )
    ffprobe = (
        _which("ffprobe")
        or _which("ffprobe.exe")
        or _search_local_tool("ffprobe")
        or _search_local_tool("ffprobe.exe")
    )
    if not ffmpeg or not ffprobe:
        raise RuntimeError(
            "ffmpeg/ffprobe not found. Install ffmpeg and add to PATH, or place ffmpeg.exe and ffprobe.exe next to the app or under vendor/ffmpeg/bin."
        )
    return ffmpeg, ffprobe


def run_checked(command: List[str]) -> None:
    proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(command)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")


def probe_duration_seconds(input_path: str) -> float:
    _, ffprobe = find_ffmpeg_tools()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        input_path,
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr}")
    data = json.loads(proc.stdout or "{}")
    try:
        duration = float(data.get("format", {}).get("duration", 0.0))
    except Exception:
        duration = 0.0
    return max(0.0, duration)


def extract_mono_wav(input_path: str, target_sample_rate: int = 16000) -> Tuple[str, int, tempfile.TemporaryDirectory]:
    ffmpeg, _ = find_ffmpeg_tools()
    temp_dir = tempfile.TemporaryDirectory(prefix="audiocut_")
    wav_path = os.path.join(temp_dir.name, "audio.wav")
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        input_path,
        "-ac",
        "1",
        "-ar",
        str(target_sample_rate),
        "-vn",
        "-acodec",
        "pcm_s16le",
        wav_path,
    ]
    run_checked(cmd)
    return wav_path, target_sample_rate, temp_dir


def read_wav_mono_int16(wav_path: str):
    import wave

    with wave.open(wav_path, "rb") as wf:
        num_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        num_frames = wf.getnframes()
        if sampwidth != 2:
            raise RuntimeError("Expected 16-bit PCM WAV")
        raw = wf.readframes(num_frames)
    if np is not None:
        audio = np.frombuffer(raw, dtype=np.int16)
        if num_channels == 2:
            audio = audio.reshape(-1, 2)
            audio = audio.mean(axis=1).astype(np.int16)
        return audio
    else:
        from .np_compat import int16_buffer_to_list
        return int16_buffer_to_list(raw, num_channels)


def int16_to_float32(audio) -> "np.ndarray | list[float]":
    if np is not None and hasattr(audio, "astype"):
        return (audio.astype(np.float32)) / 32768.0
    else:
        from .np_compat import int16_list_to_float
        return int16_list_to_float(audio)


def build_filter_complex_for_segments(segments: List[Tuple[float, float]]) -> Tuple[str, List[str]]:
    parts: List[str] = []
    concat_inputs: List[str] = []
    for idx, (start, end) in enumerate(segments):
        v_label = f"v{idx}"
        a_label = f"a{idx}"
        # Generate per-segment trimmed streams
        parts.append(
            f"[0:v]trim=start={start:.6f}:end={end:.6f},setpts=PTS-STARTPTS[{v_label}]"
        )
        parts.append(
            f"[0:a]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS[{a_label}]"
        )
        # Concat expects inputs interleaved per segment: [v0][a0][v1][a1]...
        concat_inputs.append(f"[{v_label}][{a_label}]")
    concat = f"{''.join(concat_inputs)}concat=n={len(segments)}:v=1:a=1[v][a]"
    parts.append(concat)
    filter_complex = ";".join(parts)
    outputs = ["[v]", "[a]"]
    return filter_complex, outputs


def export_video_with_cuts(
    input_path: str,
    output_path: str,
    segments: List[Tuple[float, float]],
    reencode: bool = True,
) -> None:
    if not segments:
        # No segments to keep -> copy empty? Instead, keep entire video
        segments = [(0.0, probe_duration_seconds(input_path))]

    ffmpeg, _ = find_ffmpeg_tools()

    # If there is exactly one segment that covers the whole duration, try to stream copy
    duration = probe_duration_seconds(input_path)
    if len(segments) == 1:
        start, end = segments[0]
        if start <= 0.01 and (duration == 0 or (end >= (duration - 0.01))):
            cmd = [
                ffmpeg,
                "-y",
                "-i",
                input_path,
                "-c",
                "copy",
                output_path,
            ]
            run_checked(cmd)
            return

    # Ensure segments are strictly increasing and valid
    norm_segments: List[Tuple[float, float]] = []
    last_end = 0.0
    for s, e in segments:
        s2 = max(0.0, float(s))
        e2 = max(s2, float(e))
        if e2 - s2 < 1e-3:
            continue
        if s2 < last_end:
            s2 = last_end
        norm_segments.append((s2, e2))
        last_end = e2

    if not norm_segments:
        norm_segments = [(0.0, duration if duration > 0 else 1e9)]

    filter_complex, outputs = build_filter_complex_for_segments(norm_segments)

    # To avoid Windows command-line length limits when there are many segments,
    # write the filter graph to a temporary script and pass via -filter_complex_script
    filter_file = tempfile.NamedTemporaryFile("w", delete=False, suffix=".ffilters")
    try:
        filter_file.write(filter_complex)
        filter_file.flush()
        filter_file.close()

        cmd: List[str] = [
            ffmpeg,
            "-y",
            "-i",
            input_path,
            "-filter_complex_script",
            filter_file.name,
            "-map",
            outputs[0],
            "-map",
            outputs[1],
        ]

        if reencode:
            cmd += [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
            ]
        else:
            # Stream copy can fail with complex filter graphs; keep re-encode by default
            cmd += ["-c", "copy"]

        cmd.append(output_path)
        run_checked(cmd)
    finally:
        try:
            os.unlink(filter_file.name)
        except Exception:
            pass


