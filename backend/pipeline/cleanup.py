"""Clean up a real microphone take before pitch tracking.

Browsers are asked for raw audio (their noise suppression mangles humming), so
takes arrive with desk rumble, mains hum and fan noise. Pitch tracking locks on
to whatever is periodic, so those have to go first.
"""

from __future__ import annotations

import numpy as np

HIGHPASS_HZ = 65.0  # nobody hums below this; rumble, breath thumps and DC live there
FRAME = 1024
HOP = 256
MIN_CONTRAST_DB = 5.0  # quiet moments must be this far below the voice to count as background
OVERSUBTRACT = 3.0
GAIN_FLOOR = 0.03


def _highpass(x: np.ndarray, sr: int) -> np.ndarray:
    spectrum = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / sr)
    ramp = np.clip((f - 0.75 * HIGHPASS_HZ) / (0.25 * HIGHPASS_HZ), 0.0, 1.0)
    return np.fft.irfft(spectrum * ramp, len(x))


def clean_take(x: np.ndarray, sr: int) -> np.ndarray:
    """High-pass, then subtract the steady background heard between notes."""
    if len(x) < 4 * FRAME:
        return x
    x = _highpass(np.asarray(x, dtype=np.float64), sr)

    window = np.hanning(FRAME + 1)[:-1]
    padded = np.pad(x, (FRAME, 2 * FRAME))
    n = 1 + (len(padded) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    spectrum = np.fft.rfft(padded[idx] * window, axis=1)
    power = np.abs(spectrum) ** 2

    # frames wholly inside the recording, so the zero padding isn't mistaken for quiet
    inside = np.arange(n)[(idx[:, 0] >= FRAME) & (idx[:, -1] < FRAME + len(x))]
    level = power[inside].sum(axis=1)
    quiet = inside[np.argsort(level)[: max(4, len(inside) // 20)]]
    background = power[quiet].mean(axis=0)
    contrast = 10.0 * np.log10((np.percentile(level, 80) + 1e-20) / (background.sum() + 1e-20))
    if contrast < MIN_CONTRAST_DB:
        return x.astype(np.float32)  # no pauses to learn the background from

    gain = np.sqrt(np.clip(1.0 - OVERSUBTRACT * background / (power + 1e-20), GAIN_FLOOR**2, 1.0))
    frames = np.fft.irfft(spectrum * gain, FRAME, axis=1) * window
    out = np.zeros(len(padded))
    norm = np.zeros(len(padded))
    for i in range(n):  # overlap-add
        at = slice(i * HOP, i * HOP + FRAME)
        out[at] += frames[i]
        norm[at] += window**2
    out = out / np.maximum(norm, 1e-6)
    return out[FRAME : FRAME + len(x)].astype(np.float32)
