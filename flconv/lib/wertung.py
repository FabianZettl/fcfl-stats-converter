"""The two overalls CalcioM shows, ported from its wertung.rs / pesdb.rs: CalcioM's own (what the position asks for and the best player type, on the whole scale 1..99) and FL27's
exact integer calculation (read from FL_2027.exe). ctx = (weak foot accuracy 0..3, main position 0..12, position levels 0/1/2, left footed)."""
import json
import os

import plbin

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'wertung.json'), encoding='utf-8') as f:
    R = json.load(f)


def _norm(w):
    s = max(sum(w), 1e-6)
    return [x / s for x in w]


def _weights(k, t):
    p = _norm(R['position'][k])
    if 'w' not in t:
        return p
    a = R['share']
    return [a * x + (1 - a) * y for x, y in zip(p, _norm(t['w']))]


TYPES = [[(t, _weights(k, t)) for t in R['types'] if str(k) in t['on']] for k in range(13)]


def _between(ends, x):
    lo, hi = ends
    return lo + (hi - lo) * max(0.0, min(1.0, (x - 55.0) / 25.0))


def curve(x):
    pts = R['curve']
    i = next((i for i in range(1, len(pts) - 1) if x < pts[i][0]), len(pts) - 1)
    (a, b), (c, d) = pts[i - 1], pts[i]
    return max(1.0, min(99.0, b + (x - a) * (d - b) / (c - a)))


def best_type(att, pos, left=None):
    """-> (raw value before the position's correction, weights) of the type he fills best there"""
    v = [att[a] for a in plbin.AB]
    wing = {6: True, 9: True, 7: False, 10: False}.get(pos)   # a left wing position?
    same = None if wing is None or left is None else wing == left
    best = None
    for t, w in TYPES[pos]:
        if same is not None and t['foot'] and (t['foot'] == 'same') != same:
            continue
        m = sum(g * x for g, x in zip(w, v))
        x = m - R['weak'] * sum(g * max(m - y, 0.0) for g, y in zip(w, v))
        x += _between(t['on'][str(pos)], x)
        if best is None or x > best[0]:
            best = (x, w)
    return best


def calcio(att, pos, left=None):
    x = best_type(att, pos, left)[0]
    return curve(x + _between(R['balance'][pos], x))


# FL27: one row per value in the order of `row` in fl27(), then the weak foot's accuracy; columns = positions
FL27_W = [
    [0, 0, 6, 6, 7, 5, 7, 7, 14, 17, 17, 15, 31], [0, 0, 9, 9, 18, 23, 15, 15, 23, 19, 19, 19, 23], [0, 0, 9, 9, 10, 16, 17, 17, 17, 15, 15, 13, 9],
    [0, 0, 5, 5, 5, 8, 8, 8, 7, 7, 7, 6, 5], [0, 0, 0, 0, 18, 23, 7, 7, 21, 5, 5, 9, 0], [0, 0, 14, 14, 19, 21, 12, 12, 14, 9, 9, 9, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 17, 11, 11, 14, 36], [0] * 13, [0, 0, 0, 0, 12, 0, 4, 4, 0, 0, 0, 0, 0], [0, 22, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 3],
    [0, 25, 14, 14, 7, 3, 0, 0, 0, 0, 0, 0, 0], [0, 17, 8, 8, 3, 0, 0, 0, 0, 0, 0, 0, 0], [0, 8, 5, 5, 1, 0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0, 0, 5, 5, 6, 3], [0, 10, 16, 16, 3, 4, 24, 24, 5, 15, 15, 9, 5], [0, 0, 14, 14, 3, 6, 21, 21, 7, 15, 15, 21, 5],
    [11, 19, 8, 8, 9, 3, 0, 0, 2, 2, 2, 2, 8], [0, 0, 4, 4, 4, 2, 0, 0, 3, 4, 4, 5, 2], [11, 19, 11, 11, 5, 0, 0, 0, 0, 0, 0, 0, 3],
    [50, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], [48, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], [0, 9, 14, 14, 14, 17, 13, 13, 3, 6, 6, 4, 0],
    [0, 23, 56, 56, 23, 23, 56, 56, 37, 47, 47, 37, 38],
]
FL27_PLUS = {'main': [8, 8, 9, 9, 9, 8, 8, 8, 8, 10, 10, 9, 8], 2: [5, 5, 4, 4, 4, 5, 5, 5, 5, 4, 4, 5, 5], 1: [3, 3, 2, 2, 2, 3, 3, 3, 3, 2, 2, 3, 3]}
FL27_MEAN = [31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 56, 59, 62, 65, 67, 70, 73, 75,
             77, 79, 82, 83, 85, 87, 89, 90, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113]


FL27_ORDER = (0, 1, 2, 3, 4, 5, 6, 8, 9, 7, 17, 18, 19, 12, 10, 11, 14, 15, 13)   # the attributes (index in AB) in the order of the rows; then two keeper means and stamina


def fl27_weights(pos):
    """the weight of every attribute (order of AB) on the position"""
    rows = {k: r for r, k in enumerate(FL27_ORDER)}
    rows.update({20: 19, 24: 19, 21: 20, 22: 20, 23: 20, 16: 21})
    return [FL27_W[rows[k]][pos] for k in range(25)]


def fl27(att, pos, foot_acc, main, levels):
    """the number before the game cuts it off at 40"""
    a = [max(40, min(99, int(round(att[x])))) for x in plbin.AB]
    row = [a[i] for i in FL27_ORDER] + [(a[20] + a[24]) // 2, (a[21] + a[22] + a[23]) // 3, a[16]]
    points = sum((x - 25) * w[pos] for x, w in zip(row, FL27_W)) + min(foot_acc, 3) * FL27_W[22][pos]
    level = 'main' if pos == main else (levels[pos] if pos < len(levels) else 0)
    g = (points + 50) // 100 + (FL27_PLUS[level if level == 'main' else min(level, 2)][pos] if level else 0)
    if pos == main and pos != 0:
        g = (60 * g + 40 * FL27_MEAN[(sum(row) * 100 // 22 + 50) // 100 - 40] + 50) // 100
    return g
