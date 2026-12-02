import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from motion2d.acting import PhonemeFace


def test_phoneme_visemes():
    ph = [{'p': 'm', 'start': 0.0, 'end': 0.1}, {'p': 'ɑː', 'start': 0.125, 'end': 0.4},
          {'p': 'k', 'start': 0.5, 'end': 0.55}, {'p': 'uː', 'start': 0.55, 'end': 0.8}]
    f = PhonemeFace({}, ph)
    assert f.viseme(0.0) == 'm'
    assert f.viseme(0.25) == 'a'
    assert f.viseme(0.5) == 'o'      # k borrows next vowel
    assert f.viseme(2.0) == 'rest'
