"""Beat times of a music track (numpy only): spectral onset strength, tempo, then the best evenly spaced chain."""
import numpy as np


def onset(x, sr=48000):
    """Onset strength every 10 ms."""
    m, h, n = x.mean(axis=1), sr // 100, 2048
    win = np.hanning(n).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(m, (n // 2, n // 2)), n)[::h]
    spec = np.concatenate([np.abs(np.fft.rfft(frames[i:i + 2000] * win, axis=1)).astype(np.float32)
                           for i in range(0, len(frames), 2000)])
    f, edges = np.fft.rfftfreq(n, 1 / sr), np.geomspace(40, 12000, 41)
    bands = np.stack([spec[:, (f >= a) & (f < max(b, a + 24))].sum(axis=1) for a, b in zip(edges, edges[1:])], axis=1)
    lev = np.log1p(bands / bands.max() * 1000)
    d = np.pad(np.maximum(0, lev[2:] - lev[:-2]).mean(axis=1), 1)
    d = (d - np.convolve(d, np.ones(100) / 100, "same")).clip(0)
    return d / (d.std() + 1e-9)


def period(o):
    """Beat length in 10 ms steps, favouring the 85-170 BPM range."""
    n = len(o)
    a = np.fft.irfft(np.abs(np.fft.rfft(o, 2 * n)) ** 2)[:400] / np.arange(n, n - 400, -1)
    lag = np.arange(400)
    k = int((a * np.where(lag > 25, np.exp(-.5 * (np.log2(np.maximum(lag, 1) / 50) / .7) ** 2), 0)).argmax())
    y = a[k - 1:k + 2]
    return k + .5 * (y[0] - y[2]) / (y[0] - 2 * y[1] + y[2])


def beats(x):
    """Beat times in seconds; [] for a track too short or without a pulse."""
    if len(x) < 48000 * 8:
        return np.array([])
    o = onset(x)
    p = period(o)
    s = np.convolve(o, np.exp(-.5 * (np.arange(-4, 5) / 2) ** 2), "same")
    lo, hi = int(p * .6), int(p * 1.6)
    back = np.arange(-hi, -lo + 1)
    cost = -24 * np.log(-back / p) ** 2 * s.std()
    best, prev = s.copy(), -np.ones(len(s), int)
    for t in range(hi, len(s)):
        c = best[t + back] + cost
        k = c.argmax()
        best[t], prev[t] = s[t] + c[k], t + back[k]
    t = len(s) - int(p) + int(best[-int(p):].argmax())
    out = []
    while t >= 0:
        out.append(t / 100)
        t = prev[t]
    return np.array(out[::-1])
