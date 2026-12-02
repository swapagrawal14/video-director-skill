import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '..', '..'))
import sys, json, subprocess, numpy as np, wave
sys.path.insert(0, REPO + '/motion2d')
import sfx
from timing import N, ST, LEAD, TOT, wt
SR = sfx.SR; L = int(TOT * SR) + SR
rd = lambda p: np.frombuffer(subprocess.run(['ffmpeg', '-v', 'error', '-i', p, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True).stdout, np.float32)
vo = np.zeros(L, np.float32)
for i in range(N):
    a = rd(f'vo/f{i:02d}.wav'); s = int((ST[i] + LEAD) * SR); vo[s:s + len(a)] += a
fx = np.zeros(L, np.float32)
def at(t, n, g=1.0):
    if t is None: return
    t = max(0.0, t)
    a = sfx.FX[n]() * g; s = int(t * SR); fx[s:s + len(a)] += a[:max(0, L - s)]
A = lambda i, w, k=0: ST[i] + wt(i, w, k)
for i in range(1, N): at(ST[i], 'whoosh', .6)
# hook: ball whoosh (slow-mo), impact thud + crack, scan sweep
th = A(0, 'gaal') - 0.05
at(th - 2.0, 'whoosh', .5); at(th - 0.9, 'whoosh', .7); at(th, 'thunder', 1.0); at(th, 'squish', .9); at(th + .02, 'tick', 1.0); at(A(0, 'haddi'), 'whoosh', .5)
for w, k in (('frontozygomatic', 0), ('infraorbital', 0), ('zygomaticomaxillary', 0), ('zygomatic', 1)): at(A(1, w, k), 'pop', .8)
for j in range(4): at(A(1, 'chot') + 0.25 * j, 'tick', 1.0)
at(A(1, 'andar', 1), 'squish', .8); at(A(1, 'zmc'), 'thunder', .6)
for w in ('gaal', 'sujan', 'neela', 'laal', 'step'): at(A(2, w), 'pop', .7)
for w in ('infraorbital', 'gaal', 'honth', 'naak', 'arch', 'coronoid', 'mooh', 'orbital', 'double', 'dhans'): at(A(3, w), 'pop', .65)
for w in ('waters', 'submentovertex', 'jug', 'gold'): at(A(4, w), 'ring', .4)
at(A(4, 'gold'), 'pop', .8)
for w in ('soft', 'pressure', 'review', 'gillies'): at(A(5, w), 'pop', .7)
at(A(5, 'soft') + 0.45, 'dab', .8); at(A(5, 'bahar'), 'boing', .6)
at(A(6, 'open'), 'squish', .7); at(A(6, 'open') + 1.0, 'tick', 1.0)
for w in ('frontozygomatic', 'infraorbital', 'buttress'):
    at(A(6, w) + 0.45, 'dab', .8)
    for j in range(4): at(A(6, w) + 0.5 + 0.2 * j, 'tick', .7)
at(A(6, 'orbital'), 'whoosh', .4); at(A(6, 'fixation', 1), 'pop', .8)
for w in ('chaar', 'signs', 'ct', 'fix'): at(A(7, w), 'pop', .8)
at(A(7, 'badhiya'), 'boing', .7)
bed = sfx.pluck_bed(L / SR, vol=.03, bpm=96)[:L]; bed = np.pad(bed, (0, L - len(bed)))
env = np.convolve((np.abs(vo) > .02).astype(np.float32), np.ones(SR // 5) / (SR // 5), 'same')
mix = vo + fx * .7 + bed * (1 - .6 * np.clip(env * 3, 0, 1)) * 1.6
mix = mix[:int(round(TOT * 24)) * SR // 24]; mix /= np.abs(mix).max() / .9
with wave.open('out/mix_raw.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
print(len(mix) / SR)
