"""Add a drawing hand to the library: cut it out (chroma green or plain white background), find its tool tip and
wrist automatically, write <id>.png and its hands.json entry.

    python3 make_hand.py SRC.png ID --kind marker --tool "black whiteboard marker" --skin wheatish [--sleeve] [--tip X Y] [--wrist X Y]

The photo should show one hand holding the tool, tool tip towards one side, arm leaving the picture at an edge
(as in all library hands: tip up-left, arm to the lower right). A PNG that already has alpha is used as is.
Tip / wrist are found by hd.hand_anchors(); pass --tip / --wrist to override."""
import sys, os, json, argparse
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))


def cutout(src):
    """RGBA cut-out of the largest subject: keys chroma green anywhere and near-white connected to the border."""
    im = Image.open(src).convert('RGBA'); a = np.array(im).astype(np.float32)
    if a[..., 3].min() < 250: return Image.fromarray(a.astype(np.uint8)).crop(im.getbbox())
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    bg = g > np.maximum(r, b) * 1.08 + 10                                          # green screen + its shadows
    white = (np.minimum(np.minimum(r, g), b) > 225).astype(np.uint8)              # white studio background
    h, w = white.shape; ff = white.copy(); msk = np.zeros((h + 2, w + 2), np.uint8)
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if ff[y, x] == 1: cv2.floodFill(ff, msk, (x, y), 2)
    bg |= ff == 2
    m = (~bg).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    m = (lab == 1 + np.argmax(st[1:, 4])).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    ff = m.copy(); msk = np.zeros((h + 2, w + 2), np.uint8); cv2.floodFill(ff, msk, (0, 0), 1); m = m | (1 - ff)
    m = cv2.erode(m, np.ones((3, 3), np.uint8))                                   # drop the green fringe
    soft = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.0); soft = np.clip((soft - .5) * 2.2 + .5, 0, 1)
    g2 = np.minimum(g, np.maximum(r, b) * 1.02)                                   # despill
    out = Image.fromarray(np.dstack([r, g2, b, soft * 255]).clip(0, 255).astype(np.uint8))
    return out.crop(out.getbbox())


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('id')
    ap.add_argument('--tool', default='black whiteboard marker'); ap.add_argument('--kind', default='marker'); ap.add_argument('--skin', default=''); ap.add_argument('--sleeve', action='store_true')
    ap.add_argument('--tip', nargs=2, type=float); ap.add_argument('--wrist', nargs=2, type=float)
    o = ap.parse_args()
    import hd
    im = cutout(o.src); im.save(f'{HERE}/{o.id}.png')
    A = hd.hand_anchors(np.array(im), tip=o.tip, wrist=o.wrist)
    J = json.load(open(f'{HERE}/hands.json'))
    J[o.id] = {'file': f'{o.id}.png', 'tip': [round(v, 1) for v in A['tip']], 'wrist': [round(v, 1) for v in A['wrist']],
               'arm_angle_deg': round(A['arm_angle_deg'], 1), 'kind': o.kind, 'tool': o.tool, 'skin': o.skin, 'sleeve': o.sleeve}
    json.dump(J, open(f'{HERE}/hands.json', 'w'), indent=1); print(o.id, im.size, J[o.id])
