"""Compare deux enregistrements d'une même musique (ex. original X68000 et conversion Mega Drive)
sans les écouter : chromagramme (énergie par note de la gamme) puis corrélation après alignement.

Usage : python -I compare_audio.py <reference.wav> <test.wav> [durée_s]
Résultat : décalage trouvé et corrélation moyenne des chromagrammes (1.0 = mêmes notes au même moment).
"""
import sys
import wave

import numpy as np


def load(path, dur):
    w = wave.open(path, "rb")
    sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
    n = min(w.getnframes(), int(sr * dur) if dur else w.getnframes())
    a = np.frombuffer(w.readframes(n), dtype=np.int16 if sw == 2 else np.int32).astype(np.float64)
    a = a.reshape(-1, ch).mean(1)
    return a, sr


def chroma(a, sr, hop=0.05):
    win = 8192
    step = int(sr * hop)
    freqs = np.fft.rfftfreq(win, 1 / sr)
    valid = (freqs > 55) & (freqs < 4000)
    pc = (np.round(12 * np.log2(freqs[valid] / 440.0)) % 12).astype(int)
    frames, energy = [], []
    hann = np.hanning(win)
    for s in range(0, len(a) - win, step):
        spec = np.abs(np.fft.rfft(a[s:s + win] * hann))[valid] ** 2
        c = np.bincount(pc, weights=spec, minlength=12)
        energy.append(c.sum())
        frames.append(c / (np.linalg.norm(c) + 1e-9))
    return np.array(frames), np.array(energy)


def main(ref, test, dur=40):
    dur = float(dur)
    a, sra = load(ref, dur + 5)
    b, srb = load(test, dur + 5)
    ca, ea = chroma(a, sra)
    cb, eb = chroma(b, srb)
    best = (-2, 0)
    for lag in range(-60, 61):                      # ±3 s par pas de 50 ms
        if lag >= 0:
            x, y = ca[lag:], cb
        else:
            x, y = ca, cb[-lag:]
        n = min(len(x), len(y), int(dur / 0.05))
        if n < 50:
            continue
        m = (ea[max(lag, 0):max(lag, 0) + n] > ea.max() * 1e-4)
        corr = (x[:n] * y[:n]).sum(1)[m].mean() if m.any() else 0
        if corr > best[0]:
            best = (corr, lag)
    corr, lag = best
    silent_b = (eb < eb.max() * 1e-4).mean()
    print(f"décalage {lag * 0.05:+.2f} s, corrélation des notes {corr:.3f}, "
          f"part de silence dans le test {silent_b * 100:.0f} %")


if __name__ == "__main__":
    main(*sys.argv[1:4])
