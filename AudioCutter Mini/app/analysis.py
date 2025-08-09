from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Tuple

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover
    np = None  # type: ignore
from .np_compat import rms_per_window, percentile


@dataclass
class AnalysisParams:
    window_ms: int = 50
    # Threshold mode: 'percentile' or 'dbfs'
    threshold_mode: str = "percentile"
    threshold_percentile: float = 30.0
    threshold_dbfs: float = -35.0
    min_keep_ms: int = 200
    min_cut_ms: int = 150
    padding_ms: int = 50


def compute_window_rms(audio_samples: np.ndarray, window_size_samples: int) -> np.ndarray:
    if window_size_samples <= 0:
        raise ValueError("window_size_samples must be >= 1")
    total_samples = (audio_samples.shape[0] // window_size_samples) * window_size_samples
    if total_samples <= 0:
        return np.zeros(0, dtype=np.float32)
    trimmed = audio_samples[:total_samples]
    frames = trimmed.reshape((-1, window_size_samples))
    rms = np.sqrt(np.mean(frames.astype(np.float32) ** 2, axis=1))
    return rms


def merge_intervals(intervals: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    if not intervals:
        return []
    intervals_sorted = sorted(intervals, key=lambda x: x[0])
    merged: List[Tuple[float, float]] = []
    cur_start, cur_end = intervals_sorted[0]
    for start, end in intervals_sorted[1:]:
        if start <= cur_end + 1e-6:
            cur_end = max(cur_end, end)
        else:
            merged.append((cur_start, cur_end))
            cur_start, cur_end = start, end
    merged.append((cur_start, cur_end))
    return merged


def expand_intervals(intervals: List[Tuple[float, float]], padding: float, total_duration: float) -> List[Tuple[float, float]]:
    if padding <= 0:
        return intervals
    expanded = []
    for start, end in intervals:
        expanded_start = max(0.0, start - padding)
        expanded_end = min(total_duration, end + padding)
        expanded.append((expanded_start, expanded_end))
    return merge_intervals(expanded)


def join_across_small_cuts(keep_intervals: List[Tuple[float, float]], min_cut: float) -> List[Tuple[float, float]]:
    if not keep_intervals:
        return []
    if min_cut <= 0:
        return keep_intervals
    joined: List[Tuple[float, float]] = [keep_intervals[0]]
    for start, end in keep_intervals[1:]:
        prev_start, prev_end = joined[-1]
        gap = max(0.0, start - prev_end)
        if gap < min_cut + 1e-9:
            joined[-1] = (prev_start, end)
        else:
            joined.append((start, end))
    return joined


def drop_short_intervals(intervals: List[Tuple[float, float]], min_len: float) -> List[Tuple[float, float]]:
    if min_len <= 0:
        return intervals
    return [(s, e) for (s, e) in intervals if (e - s) >= (min_len - 1e-9)]


def detect_keep_segments(
    audio_samples,
    sample_rate_hz: int,
    params: AnalysisParams,
) -> List[Tuple[float, float]]:
    # Accept either numpy arrays or Python lists of floats
    if np is not None and hasattr(audio_samples, "ndim"):
        if audio_samples.ndim != 1:
            raise ValueError("audio_samples must be mono 1-D array")
        total_samples = int(audio_samples.shape[0])
    else:
        # Treat as generic sequence
        try:
            total_samples = len(audio_samples)
        except Exception:
            raise ValueError("audio_samples must be a 1-D sequence")
    if sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive")

    total_duration = (total_samples / float(sample_rate_hz)) if sample_rate_hz > 0 else 0.0
    window_size_samples = max(1, int(sample_rate_hz * (params.window_ms / 1000.0)))

    if np is not None and hasattr(audio_samples, "shape"):
        try:
            rms = compute_window_rms(audio_samples, window_size_samples)
        except Exception:
            # Fallback to pure Python on failure
            samples_list = audio_samples.tolist() if hasattr(audio_samples, "tolist") else list(audio_samples)
            rms = np.array(rms_per_window(samples_list, window_size_samples), dtype=np.float32)
    else:
        samples_list = audio_samples if isinstance(audio_samples, list) else list(audio_samples)
        rms_list = rms_per_window(samples_list, window_size_samples)
        # Create a minimal numpy-like array replacement using Python lists is fine; downstream uses .size and comparisons
        # For simplicity, convert to list and handle via Python logic below
        # But we still need a uniform path; build a list and later convert comparisons using list comprehensions
        import array as _array
        class _ListArray(list):
            @property
            def size(self):
                return len(self)
            def tolist(self):
                return list(self)
        rms = _ListArray(rms_list)
    if (len(rms) if np is None else rms.size) == 0:
        return [(0.0, total_duration)] if total_duration > 0 else []

    if (params.threshold_mode or "percentile").lower() == "dbfs":
        eps = 1e-9
        if np is not None:
            try:
                rms_dbfs = 20.0 * np.log10(np.maximum(rms, eps))
                keep_mask = rms_dbfs >= float(params.threshold_dbfs)
            except Exception:
                rms_list = rms.tolist()
                rms_db = [20.0 * math.log10(max(float(x), eps)) for x in rms_list]
                keep_mask = np.array([v >= float(params.threshold_dbfs) for v in rms_db], dtype=bool)
        else:
            rms_db = [20.0 * math.log10(max(float(x), eps)) for x in rms]
            keep_mask = [v >= float(params.threshold_dbfs) for v in rms_db]
    else:
        if np is not None:
            try:
                threshold = float(np.percentile(rms, params.threshold_percentile))
            except Exception:
                threshold = float(percentile(rms.tolist(), params.threshold_percentile))
            keep_mask = rms >= threshold
        else:
            threshold = float(percentile(rms, params.threshold_percentile))
            keep_mask = [x >= threshold for x in rms]

    keep_intervals: List[Tuple[float, float]] = []
    current_start_window = None
    mask_iter = keep_mask if np is None else keep_mask.tolist()
    for idx, is_keep in enumerate(mask_iter):
        if is_keep and current_start_window is None:
            current_start_window = idx
        if (not is_keep) and (current_start_window is not None):
            start_time = (current_start_window * window_size_samples) / float(sample_rate_hz)
            end_time = (idx * window_size_samples) / float(sample_rate_hz)
            keep_intervals.append((start_time, end_time))
            current_start_window = None
    if current_start_window is not None:
        start_time = (current_start_window * window_size_samples) / float(sample_rate_hz)
        end_time = total_duration
        keep_intervals.append((start_time, end_time))

    keep_intervals = merge_intervals(keep_intervals)
    keep_intervals = join_across_small_cuts(keep_intervals, params.min_cut_ms / 1000.0)
    keep_intervals = expand_intervals(keep_intervals, params.padding_ms / 1000.0, total_duration)
    keep_intervals = drop_short_intervals(keep_intervals, params.min_keep_ms / 1000.0)
    keep_intervals = merge_intervals(keep_intervals)

    if not keep_intervals:
        return [(0.0, total_duration)] if total_duration > 0 else []
    return keep_intervals


