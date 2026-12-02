"""Shared timeline: VO lines (Cartesia sonic-latest, word + phoneme timestamps, sped 1.12x) -> scene starts."""
import json, numpy as np
N = 8
VOJ = [json.load(open(f'vo/f{i:02d}.json')) for i in range(N)]
durs = [v['duration'] for v in VOJ]
LEAD = 0.25; TAIL = [0.4] * (N - 1) + [3.0]
SD = [LEAD + d + t for d, t in zip(durs, TAIL)]; ST = np.cumsum([0] + SD[:-1]).tolist(); TOT = sum(SD)
WORDS = [dict(w=w['w'], start=w['start'] + ST[i] + LEAD, end=w['end'] + ST[i] + LEAD, scene=i) for i in range(N) for w in VOJ[i]['words']]
PHON = [dict(p=p['p'], start=p['start'] + ST[i] + LEAD, end=p['end'] + ST[i] + LEAD) for i in range(N) for p in VOJ[i]['phonemes']]
norm = lambda s: ''.join(c for c in s.lower() if c.isalnum())
def wt(i, word, k=0, default=0.5):
    """local scene time of the k-th word in scene i starting with `word`"""
    h = [w['start'] for w in VOJ[i]['words'] if norm(w['w']).startswith(word.lower())]
    return LEAD + h[k] if len(h) > k else LEAD + default * durs[i]
def talking(t):
    return any(ST[i] + LEAD <= t < ST[i] + LEAD + durs[i] for i in range(N))
if __name__ == '__main__':
    print(round(TOT, 2), [round(x, 2) for x in ST])
    json.dump([dict(word=w['w'], start=round(w['start'], 3), end=round(w['end'], 3)) for w in WORDS], open('words.json', 'w'), indent=0)
