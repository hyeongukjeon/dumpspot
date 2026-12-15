"""Original synth score for the DumpSpot demo video, synthesised from scratch with numpy
(no samples, no third-party audio).

python video/score.py <seconds> <out.wav> [--marks a,b,c]
88 BPM, C - G - Am - F. Sections follow the film: an airy intro, a pulse that
enters with the app, a lift for the results, and a long outro.
--marks: times (s) where the drums enter, the lift starts and the outro starts.
"""
import sys, wave
import numpy as np

SR = 44100
BPM = 88
BEAT = 60 / BPM
rng = np.random.default_rng(11)

def note_hz(n):          # MIDI note -> Hz
    return 440.0 * 2 ** ((n - 69) / 12)

def env_adsr(n, a, d, s, r):
    A, D, R = int(a * SR), int(d * SR), int(r * SR)
    S = max(0, n - A - D - R)
    e = np.concatenate([np.linspace(0, 1, A, False), np.linspace(1, s, D, False), np.full(S, s), np.linspace(s, 0, R)])
    return e[:n] if len(e) >= n else np.pad(e, (0, n - len(e)))

def saw(f, n, phase=0.0):
    t = np.arange(n) / SR
    return 2 * ((t * f + phase) % 1.0) - 1

def lowpass(x, cutoff):
    """One-pole low-pass; cutoff may be an array (sweeps)."""
    a = np.exp(-2 * np.pi * np.broadcast_to(cutoff, x.shape) / SR)
    y = np.empty_like(x); acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y

def lp_fast(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)

try:
    import scipy  # noqa
    LP = lp_fast
except Exception:
    LP = lambda x, c: lowpass(x, c)

CHORDS = [(60, 64, 67), (55, 59, 62), (57, 60, 64), (53, 57, 60)]   # C G Am F (MIDI)

def render(total, marks):
    drums_in, lift, outro = marks
    n = int(total * SR)
    L = np.zeros(n); R = np.zeros(n)
    bar = 4 * BEAT
    nbars = int(total / bar) + 1
    for b in range(nbars):
        t0 = b * bar
        if t0 >= total:
            break
        chord = CHORDS[b % 4]
        i0 = int(t0 * SR); m = min(int(bar * SR), n - i0)
        # pad: detuned saws, slow attack, filtered; brighter during the lift
        bright = 1400 if lift <= t0 < outro else 900
        pad = np.zeros(m)
        for k, note in enumerate(chord):
            for det in (-0.08, 0.0, 0.07):
                pad += saw(note_hz(note + 12) * (1 + det / 100 * 5), m, rng.random())
        pad = LP(pad / 9, bright) * env_adsr(m, 0.9, 0.5, 0.8, 0.9)
        gain_pad = 0.30 if t0 < outro else 0.30 * max(0.0, 1 - (t0 - outro) / max(1.0, total - outro))
        L[i0:i0 + m] += pad * gain_pad * 1.0
        R[i0:i0 + m] += pad * gain_pad * 0.92
        # sub bass on each beat after the intro
        if t0 >= drums_in - bar and t0 < total - bar:
            for beat in range(4):
                j0 = i0 + int(beat * BEAT * SR); bm = min(int(BEAT * SR * 0.9), n - j0)
                if bm <= 0:
                    continue
                tt = np.arange(bm) / SR
                bass = np.sin(2 * np.pi * note_hz(chord[0] - 24) * tt) * env_adsr(bm, 0.01, 0.2, 0.5, 0.15)
                L[j0:j0 + bm] += bass * 0.12; R[j0:j0 + bm] += bass * 0.12
        # arpeggio: 16th-note plucks over the chord, ping-pong panned
        if t0 >= 2 * bar:
            seq = [chord[0] + 24, chord[1] + 24, chord[2] + 24, chord[1] + 36, chord[2] + 24, chord[1] + 24]
            step = BEAT / 4
            for s_ in range(16):
                j0 = i0 + int(s_ * step * SR); sm = min(int(step * SR * 1.6), n - j0)
                if sm <= 0:
                    continue
                f = note_hz(seq[s_ % len(seq)])
                tt = np.arange(sm) / SR
                pl = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt)) * np.exp(-tt * 14)
                g = 0.10 if t0 < lift else 0.13
                if t0 >= outro:
                    g *= max(0.0, 1 - (t0 - outro) / max(1.0, total - outro))
                pan = 0.5 + 0.35 * np.sin(s_ * 0.9)
                L[j0:j0 + sm] += pl * g * (1 - pan) * 2; R[j0:j0 + sm] += pl * g * pan * 2
        # drums: soft kick on 1 and 3, closed hat on off-beats
        if drums_in <= t0 < outro:
            for beat in range(4):
                j0 = i0 + int(beat * BEAT * SR)
                if beat in (0, 2):
                    km = min(int(0.35 * SR), n - j0)
                    tt = np.arange(km) / SR
                    kick = np.sin(2 * np.pi * (48 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 9)
                    L[j0:j0 + km] += kick * 0.16; R[j0:j0 + km] += kick * 0.16
                h0 = j0 + int(BEAT / 2 * SR); hm = min(int(0.06 * SR), n - h0)
                if hm > 0:
                    hat = np.diff(np.concatenate([[0], rng.normal(0, 1, hm)])) * np.exp(-np.arange(hm) / SR * 70)
                    g = 0.035 if t0 < lift else 0.05
                    L[h0:h0 + hm] += hat * g; R[h0:h0 + hm] += hat * g * 0.9
    # riser into the lift
    rm = int(3.0 * SR); r0 = max(0, int(lift * SR) - rm)
    noise = rng.normal(0, 1, rm) * np.linspace(0, 1, rm) ** 2
    noise = LP(noise, 3000) * 0.08
    L[r0:r0 + rm] += noise[: n - r0]; R[r0:r0 + rm] += noise[: n - r0]
    # simple stereo delay for space
    d = int(BEAT * 0.75 * SR)
    L[d:] += 0.22 * R[:-d]; R[d:] += 0.22 * L[:-d]
    # fades and normalise
    fade_in = np.linspace(0, 1, int(2.0 * SR)); L[:len(fade_in)] *= fade_in; R[:len(fade_in)] *= fade_in
    fo = int(3.0 * SR); L[-fo:] *= np.linspace(1, 0, fo); R[-fo:] *= np.linspace(1, 0, fo)
    peak = max(np.abs(L).max(), np.abs(R).max(), 1e-9)
    return np.stack([L, R], 1) / peak * 0.89

if __name__ == '__main__':
    total = float(sys.argv[1]); out = sys.argv[2]
    marks = (12.0, total * 0.6, total - 14.0)
    if '--marks' in sys.argv:
        marks = tuple(float(x) for x in sys.argv[sys.argv.index('--marks') + 1].split(','))
    st = render(total, marks)
    with wave.open(out, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())
    print('wrote', out, round(total, 1), 's, marks', marks)
