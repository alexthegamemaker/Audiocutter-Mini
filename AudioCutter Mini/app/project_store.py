from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Tuple


PROJECTS_DIR_NAME = "AudioCutterMini/Projects"


def get_projects_dir() -> str:
    base = os.path.expanduser("~")
    proj_dir = os.path.join(base, PROJECTS_DIR_NAME)
    os.makedirs(proj_dir, exist_ok=True)
    return proj_dir


def _project_path(project_id: str) -> str:
    return os.path.join(get_projects_dir(), f"{project_id}.json")


def get_thumbs_dir() -> str:
    d = os.path.join(get_projects_dir(), "thumbs")
    os.makedirs(d, exist_ok=True)
    return d


def thumb_path(project_id: str) -> str:
    return os.path.join(get_thumbs_dir(), f"{project_id}.jpg")


def list_projects() -> List[Dict]:
    projects: List[Dict] = []
    for name in os.listdir(get_projects_dir()):
        if not name.endswith(".json"):
            continue
        path = os.path.join(get_projects_dir(), name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            projects.append({
                "id": data.get("id"),
                "name": data.get("name"),
                "updated_at": data.get("updated_at", 0),
                "duration_seconds": data.get("duration_seconds", 0.0),
                "total_size_bytes": data.get("total_size_bytes", 0),
                "path": path,
            })
        except Exception:
            continue
    projects.sort(key=lambda d: d.get("updated_at", 0), reverse=True)
    return projects


def load_project(project_id: str) -> Dict:
    with open(_project_path(project_id), "r", encoding="utf-8") as f:
        return json.load(f)


def save_project(project_id: str, data: Dict) -> None:
    data = dict(data)
    data["updated_at"] = int(time.time())
    with open(_project_path(project_id), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def create_project(name: str, video_paths: List[str]) -> Dict:
    pid = uuid.uuid4().hex
    proj = {
        "id": pid,
        "name": name or "Untitled",
        "created_at": int(time.time()),
        "updated_at": int(time.time()),
        "video_paths": video_paths or [],
        "current_video": video_paths[0] if video_paths else "",
        "keep_segments": [],  # list[[start,end]]
        "params": {
            "window_ms": 50,
            "threshold_mode": "percentile",
            "threshold_percentile": 30.0,
            "threshold_dbfs": -35.0,
            "min_keep_ms": 200,
            "min_cut_ms": 150,
            "padding_ms": 50,
        },
    }
    # compute initial stats best-effort
    try:
        d, sz = compute_project_stats(proj)
        proj["duration_seconds"] = d
        proj["total_size_bytes"] = sz
    except Exception:
        pass
    save_project(pid, proj)
    return proj


def delete_project(project_id: str) -> None:
    try:
        os.remove(_project_path(project_id))
    except FileNotFoundError:
        pass


def rename_project(project_id: str, new_name: str) -> None:
    data = load_project(project_id)
    data["name"] = new_name or data.get("name", "Untitled")
    save_project(project_id, data)


def ensure_project_thumbnail(project: Dict) -> Optional[str]:
    """Generate a thumbnail for the project if missing. Returns path or None."""
    try:
        tn = thumb_path(project["id"])
        if os.path.isfile(tn):
            return tn
        src = project.get("current_video") or (project.get("video_paths") or [None])[0]
        if not src or not os.path.isfile(src):
            return None
        # Lazy import to avoid heavy deps at import time
        from .ffmpeg_utils import find_ffmpeg_tools
        ffmpeg, _ = find_ffmpeg_tools()
        import subprocess
        cmd = [
            ffmpeg,
            "-y",
            "-ss",
            "1.0",
            "-i",
            src,
            "-vframes",
            "1",
            "-vf",
            "scale=320:-1",
            tn,
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return tn if os.path.isfile(tn) else None
    except Exception:
        return None


def compute_project_stats(project: Dict) -> Tuple[float, int]:
    """Return (duration_seconds, total_size_bytes) for project's current video list."""
    duration = 0.0
    total_size = 0
    paths = project.get("video_paths") or []
    # Duration: use current_video if set, else first path
    probe_path = project.get("current_video") or (paths[0] if paths else None)
    if probe_path and os.path.isfile(probe_path):
        try:
            from .ffmpeg_utils import probe_duration_seconds
            duration = float(probe_duration_seconds(probe_path))
        except Exception:
            duration = 0.0
    for p in paths:
        try:
            if os.path.isfile(p):
                total_size += os.path.getsize(p)
        except Exception:
            pass
    return duration, total_size


