"""Whiteboard-pro demo (10 s, 16:9, silent): a real hand draws each picture live - ink outline first, then it
colours in the flat fills with marker strokes - and hand-letters the title. python3 render.py [style] [out.mp4] [still_t ...]
[--hand ID|random|random:pen|my_hand.png] [--seed N]: per-video hand (default: the pack's, picked by a seed from the
output name, so different videos get different hands).
Assets were made with the pack's imageStylePrompt (white background keyed to alpha)."""
import sys, os, zlib
ARGS = sys.argv[1:]; OPT = {}
for k in ('--hand', '--seed'):
    if k in ARGS: i = ARGS.index(k); OPT[k] = ARGS[i + 1]; del ARGS[i:i + 2]
sys.argv = sys.argv[:1] + ARGS
EX = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(EX, '..', '..'))
from hd import *
STYLE = sys.argv[1] if len(sys.argv) > 1 else 'whiteboard-pro'; OUT = sys.argv[2] if len(sys.argv) > 2 else '/tmp/whiteboard_pro.mp4'
W, H, FPS, DUR = 1280, 720, 30, 10.0
S = load_style(STYLE); C = S['colors']; A = f'{EX}/assets'
BG = paper(W, H, S)
INK = S.get('inkMode', 'dark')
# (DrawOn, x, y, t0, t1): each picture is drawn by the hand between t0 and t1
thinker = (DrawOn(f'{A}/thinker.png', scale=.64, ink=INK), 130, 250, .55, 3.45)
ACC = accent_from(f'{A}/brush.png', C['accent'])        # no fixed palette: the accent comes from the content
title_im = text_img('BRUSH FOR', font(S, 'title', 76), hexc(C['ink']))
title2_im = text_img('2 MINUTES', font(S, 'title', 92), ACC)
title = (DrawOn(Image.fromarray(title_im.astype(np.uint8)), ink='alpha', order='ltr'), 600, 70, 3.75, 4.65)
title2 = (DrawOn(Image.fromarray(title2_im.astype(np.uint8)), ink='alpha', order='ltr'), 590, 140, 4.75, 5.65)
timer = (DrawOn(f'{A}/timer.png', scale=.5, ink=INK), 585, 300, 5.85, 7.85)
brush = (DrawOn(f'{A}/brush.png', scale=.52, ink=INK), 880, 370, 8.0, 9.3)
ITEMS = [thinker, title, title2, timer, brush]
LINE = {id(thinker): .55, id(title): 1.0, id(title2): 1.0, id(timer): .55, id(brush): .55}
q_im = text_img('?', font(S, 'caption', 150), ACC)
sw = (title2_im.shape[1] + 24, int(title2_im.shape[0] * .55))


def prog(it, t): return min(1, max(0, (t - it[3]) / (it[4] - it[3])))


def tip_fn(it):
    D, x, y, t0, t1 = it
    def f(t):
        _, tip = D.pro(prog(it, t), LINE[id(it)]); return None if tip is None else (x + tip[0], y + tip[1])
    return f


SEED = int(OPT['--seed']) if '--seed' in OPT else zlib.crc32(os.path.basename(OUT).encode()) % 1000
HAND = hand_for(S, hand=OPT.get('--hand'), seed=SEED, frame_h=H)
PATH = HandPath(HAND, [(it[3], it[4], tip_fn(it)) for it in ITEMS], glide=.5) if HAND else None


def frame(t):
    f = BG.copy()
    # highlighter swipe behind the second title line, after it is written
    if t > 5.7: over(f, marker_swipe(sw[0], sw[1], ACC[:3] + (60,), ease((t - 5.7) / .35)), 578, 172)
    for it in ITEMS:
        if t >= it[3]:
            im, _ = it[0].pro(prog(it, t), LINE[id(it)]); over(f, im, it[1], it[2])
    if t > 3.5:   # ? pops beside the thinker, small boil
        k = 1 + .25 * math.exp(-(t - 3.5) * 9) * math.cos((t - 3.5) * 30)
        q = cv2.resize(q_im, None, fx=k, fy=k); over(f, boil(q, t, .9, seed=7), 345 - q.shape[1] / 2, 215 - q.shape[0] / 2, ease((t - 3.5) / .12))
    if t > 9.35:
        cr = text_img('Dr. Swapnil Agrawal', font(S, 'body', 30), hexc(C['ink'], 200)); over(f, cr, W - cr.shape[1] - 28, H - 52, ease((t - 9.35) / .4))
    if PATH: PATH.draw(f, t)
    return f


if __name__ == '__main__':
    if len(sys.argv) > 3:
        for ts in sys.argv[3:]: Image.fromarray(frame(float(ts))).save(f'{OUT}_{ts}.png'); print('still', ts)
    else:
        encode((frame(i / FPS) for i in range(int(DUR * FPS))), OUT, W, H, FPS); print('wrote', OUT)
