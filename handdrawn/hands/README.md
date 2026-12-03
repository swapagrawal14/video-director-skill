# Drawing-hand library

Photographic hands (image-model photos, cut out with alpha) for the whiteboard packs. `hands.json` lists each one:
`tip` = tool point in px, `wrist` = wrist centre in px, `arm_angle_deg` = direction from tip to wrist, `kind`
(marker | pen | pencil | chalk | fountain), `tool`, `skin` (light | wheatish | dark), `sleeve`.

| id | tool | skin | sleeve |
|---|---|---|---|
| marker | black whiteboard marker | light | no |
| marker-wheatish | black whiteboard marker | wheatish | no |
| marker-dark | black whiteboard marker | dark | no |
| bluemarker-dark | blue whiteboard marker | dark | no |
| redmarker-wheatish-sleeve | red whiteboard marker | wheatish | light-blue shirt |
| pen | blue ballpoint | light | no |
| pen-wheatish | blue ballpoint | wheatish | no |
| pencil-dark-sleeve | yellow pencil | dark | navy sweater |
| chalk | white chalk | light | no |
| chalk-wheatish | white chalk | wheatish | no |
| fountain-light-sleeve | black fountain pen | light | white shirt |

Use: `Hand('pen-wheatish')`, `Hand('random', seed=7)`, `Hand('random:marker', seed=n)`, `Hand('/path/my_hand.png')`,
or `hand_for(S, hand=..., seed=...)`. The Hand sizes itself to the frame (tip-to-wrist = 0.34 x frame height) and
fades the forearm out ~0.75 hand-length past the wrist, so the arm never runs across the board.

Add your own: photograph or generate one hand holding the tool, tip up-left, arm leaving the picture at the lower
right, on chroma green or plain white, then
`python3 make_hand.py photo.png my-id --kind marker --tool "green marker" --skin wheatish [--sleeve] [--tip X Y]`.
It keys the background, finds tip and wrist (`hd.hand_anchors`) and adds the entry to `hands.json`.

Prepared for Dr. Swapnil Agrawal's video-director-skill.
