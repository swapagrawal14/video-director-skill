import os, sys, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'motion2d'))
from floor import Floor, OffFloorError

POLY = [(0, 1080), (1920, 1080), (1920, 700), (900, 640), (300, 640), (300, 900), (0, 900)]   # wall drops to 900 on the left

def test_wall_walk_is_caught():
    f = Floor(POLY, near_y=1080, far_y=640)
    f.path([(1500, 1000), (700, 900)])
    with pytest.raises(OffFloorError):
        f.path([(1500, 1000), (100, 860)])          # under the window, up the wall

def test_depth_scale():
    f = Floor(POLY, near_y=1080, far_y=640, near_scale=1.0, far_scale=0.6)
    assert f.scale_at(1080) == 1.0 and abs(f.scale_at(640) - 0.6) < 1e-9 and 0.6 < f.scale_at(860) < 1.0
