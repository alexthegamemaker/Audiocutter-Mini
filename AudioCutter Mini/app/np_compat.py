from __future__ import annotations

import math
from array import array
from typing import Iterable, List, Sequence, Tuple


def rms_per_window(samples: Sequence[float], window_size: int) -> List[float]:
    if window_size <= 0:
        raise ValueError("window_size must be >= 1")
    n = len(samples)
    total = (n // window_size) * window_size
    if total <= 0:
        return []
    out: List[float] = []
    for i in range(0, total, window_size):
        acc = 0.0
        for j in range(i, i + window_size):
            v = float(samples[j])
            acc += v * v
        out.append(math.sqrt(acc / window_size))
    return out


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    p = max(0.0, min(100.0, float(p)))
    data = sorted(values)
    if len(data) == 1:
        return data[0]
    # nearest-rank interpolation
    k = (p / 100.0) * (len(data) - 1)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return data[int(k)]
    d0 = data[f] * (c - k)
    d1 = data[c] * (k - f)
    return d0 + d1


def int16_buffer_to_list(buf: bytes, channels: int) -> List[int]:
    a = array("h")
    a.frombytes(buf)
    if channels == 2:
        # average to mono
        out: List[int] = []
        it = iter(a)
        for l in it:
            try:
                r = next(it)
            except StopIteration:
                r = 0
            out.append(int((int(l) + int(r)) / 2))
        return out
    return list(a)


def int16_list_to_float(audio: Sequence[int]) -> List[float]:
    scale = 1.0 / 32768.0
    return [float(x) * scale for x in audio]


def downsample_min_max(samples: Sequence[float], samples_per_column: int) -> List[Tuple[float, float]]:
    if samples_per_column <= 0:
        raise ValueError("samples_per_column must be >=1")
    n = len(samples)
    total_cols = (n + samples_per_column - 1) // samples_per_column
    out: List[Tuple[float, float]] = []
    for col in range(total_cols):
        start = col * samples_per_column
        end = min(start + samples_per_column, n)
        col_slice = samples[start:end]
        if not col_slice:
            out.append((0.0, 0.0))
        else:
            mn = min(col_slice)
            mx = max(col_slice)
            out.append((mn, mx))
    return out


