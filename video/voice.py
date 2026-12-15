"""Local narration with Kokoro-82M (Apache-2.0). Writes <id>.wav, <id>.srt (sentence timing) and durations.json.
KOKORO_MODELS=<folder with the two model files> python video/voice.py video/narration.json video/audio
"""
import json, os, re, sys
from pathlib import Path
import soundfile as sf
from kokoro_onnx import Kokoro

cfg = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
models = Path(os.environ.get('KOKORO_MODELS', '../Codegeist-StreetDesk/video/models'))
k = Kokoro(str(models / 'kokoro-v1.0.onnx'), str(models / 'voices-v1.0.bin'))

def ts(t):
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h:02d}:{m:02d}:{t % 60:06.3f}".replace('.', ',')

durs = {}
for s in cfg['scenes']:
    sentences = [x.strip() for x in re.split(r'(?<=[.!?])\s+', s['text']) if x.strip()]
    audio, sr, cues, t = [], None, [], 0.0
    import numpy as np
    for sent in sentences:
        a, sr = k.create(sent, voice=cfg['voice'], speed=cfg.get('speed', 1.0), lang='en-us')
        gap = np.zeros(int(sr * s.get('gap', 0.35)), dtype=a.dtype)
        cues.append((t, t + len(a) / sr, sent))
        audio += [a, gap]
        t += (len(a) + len(gap)) / sr
    wav = np.concatenate(audio)
    sf.write(out / f"{s['id']}.wav", wav, sr)
    (out / f"{s['id']}.srt").write_text('\n'.join(f"{i + 1}\n{ts(a)} --> {ts(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(cues)), encoding='utf-8')
    durs[s['id']] = {'duration': round(t, 2), 'cues': [[round(a, 2), round(b, 2), txt] for a, b, txt in cues]}
    print(s['id'], round(t, 2))
(out / 'durations.json').write_text(json.dumps(durs, indent=1), encoding='utf-8')
print('total', round(sum(v['duration'] for v in durs.values()), 1))
