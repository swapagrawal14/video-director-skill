"""Hand library strip: the same small doodle drawn by 6 different hands (3x2 grid, 3.5 s).
python3 hands_sheet.py [out.mp4] [sheet_t]   (sheet_t: also save a contact-sheet PNG at that time)"""
import sys, os
EX = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(EX, '..', '..'))
from hd import *
OUT = sys.argv[1] if len(sys.argv) > 1 else '/tmp/hands_sheet.mp4'
HANDS6 = ['marker-wheatish', 'marker-dark', 'redmarker-wheatish-sleeve', 'pen-wheatish', 'pencil-dark-sleeve', 'fountain-light-sleeve']
CW, CH, COLS, FPS, DUR = 640, 360, 3, 30, 3.5
W, H = CW * COLS, CH * 2
S = load_style('whiteboard-pro'); A = f'{EX}/assets'
BG = paper(CW, CH, S)
D = DrawOn(f'{A}/brush.png', scale=.36, ink=S.get('inkMode', 'dark'))
ox, oy = (CW - D.rgba.shape[1]) / 2 - 70, (CH - D.rgba.shape[0]) / 2 - 20
T0, T1 = .45, 3.0
cells = []
for k in HANDS6:
    h = Hand(k, frame_h=CH)
    def fn(t, h=h):
        _, tip = D.pro(min(1, max(0, (t - T0) / (T1 - T0))), .55); return None if tip is None else (ox + tip[0], oy + tip[1])
    cells.append((k, HandPath(h, [(T0, T1, fn)], enter=.4, exit=.45)))
LAB = {k: text_img(k, font(S, 'body', 26), hexc('#555555')) for k in HANDS6}


def frame(t):
    out = np.zeros((H, W, 3), np.uint8)
    im, _ = D.pro(min(1, max(0, (t - T0) / (T1 - T0))), .55)
    for i, (k, P) in enumerate(cells):
        f = BG.copy(); over(f, im, ox, oy); P.draw(f, t); over(f, LAB[k], 16, CH - 40)
        x, y = (i % COLS) * CW, (i // COLS) * CH; out[y:y + CH, x:x + CW] = f
    out[:, CW - 1:CW + 1] = out[:, 2 * CW - 1:2 * CW + 1] = out[CH - 1:CH + 1] = 200
    return out


if __name__ == '__main__':
    if len(sys.argv) > 2: Image.fromarray(frame(float(sys.argv[2]))).save(OUT.rsplit('.', 1)[0] + '.png')
    encode((frame(i / FPS) for i in range(int(DUR * FPS))), OUT, W, H, FPS); print('wrote', OUT)
