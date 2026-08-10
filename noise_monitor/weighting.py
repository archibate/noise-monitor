"""A-weighted sound level of a block of samples.

The IEC 61672 A-weighting curve is applied in the frequency domain, which
keeps the whole thing to numpy: no scipy, no filter state to carry between
blocks.
"""

import numpy as np

_EPS = 1e-30


def a_weight_gain(freqs: np.ndarray) -> np.ndarray:
    """Linear (not dB) A-weighting gain for each frequency in Hz."""
    f2 = np.asarray(freqs, dtype=np.float64) ** 2
    num = (12194.0**2) * f2 * f2
    den = (f2 + 20.6**2) * np.sqrt((f2 + 107.7**2) * (f2 + 737.9**2)) * (f2 + 12194.0**2)
    with np.errstate(divide="ignore", invalid="ignore"):
        ra = np.where(den > 0, num / den, 0.0)
    return ra * 10 ** (2.0 / 20.0)  # normalised to 0 dB at 1 kHz


_FULL_SCALE_SINE = 10.0 * np.log10(0.5)  # a 0 dBFS sine has mean square 1/2


def db_a(block: np.ndarray, sample_rate: int) -> float:
    """A-weighted RMS level of one block, in dBFS(A).

    Referenced to a full-scale sine, as AES17 and every mic sensitivity spec
    define 0 dBFS, so the number lines up with the datasheet directly.
    """
    x = np.asarray(block, dtype=np.float64).ravel()
    if x.size == 0:
        return -np.inf
    x = x - x.mean()  # drop the DC offset the codec adds
    window = np.hanning(x.size)
    spectrum = np.fft.rfft(x * window)
    freqs = np.fft.rfftfreq(x.size, 1.0 / sample_rate)
    spectrum = spectrum * a_weight_gain(freqs)
    # Parseval on the one-sided spectrum, undoing the window's power loss.
    power = 2.0 * np.sum(np.abs(spectrum) ** 2) / (x.size**2) / np.mean(window**2)
    return 10.0 * np.log10(max(power, _EPS)) - _FULL_SCALE_SINE
