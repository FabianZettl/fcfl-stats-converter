"""Rank mapping onto the database: the source orders, EA FC only orders within a source step, a player without EA FC sits mid-step; one mapping for all field
players, a group gets its own only when the shared one moves it (body values never)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv', 'lib'))
import convert  # noqa: E402

AB = convert.AB
F = AB[:20]
# 400 midfielders: source step k % 10 (10 steps), EA FC value k % 40, database values 50..89 in order of (step, EA)
S = []
for k in range(400):
    x = {a: float(k % 10) for a in F}
    e = {a: k % 40 for a in F}
    S.append((5, x, e, None))
order = sorted(range(400), key=lambda k: (k % 10, k % 40))
fl = {k: 50 + r // 10 for r, k in enumerate(order)}
S = [(p, x, e, {a: fl[k] for a in F}) for k, (p, x, e, _) in enumerate(S)]
rm = convert.rmap_fit(S)
lo = convert.rmap_apply(rm, 5, {a: 3.0 for a in F}, {a: 0 for a in F})['Speed']
hi = convert.rmap_apply(rm, 5, {a: 3.0 for a in F}, {a: 39 for a in F})['Speed']
mid = convert.rmap_apply(rm, 5, {a: 3.0 for a in F})['Speed']
up = convert.rmap_apply(rm, 5, {a: 4.0 for a in F}, {a: 0 for a in F})['Speed']
assert lo < mid < hi <= up, (lo, mid, hi, up)   # EA FC orders within the step, the step itself decides
assert 62 <= mid <= 65                         # step 3 holds the database values 62..65: the middle
assert rm['use'] == {}                         # one group: nothing of its own
# strikers that the shared mapping puts 10 too low on Heading get their own mapping; on Speed (a body value) never
S2 = S + [(12, x, e, {a: (f[a] + 10 if a in ('Heading', 'Speed') else f[a]) for a in F}) for p, x, e, f in S]
rm2 = convert.rmap_fit(S2)
assert 'Heading' in rm2['use'].get('ST', []) and 'Speed' not in rm2['use'].get('ST', [])
import fmdb  # noqa: E402
r = {'Roles (FMInside score)': 'Defensive Midfielder 82.8 | Deep-Lying Playmaker 82.0 | Box-To-Box Midfielder 79.6'}
assert fmdb.style_for(r, 4) == (8, 'Defensive Midfielder', 'fm_rolle')           # DMF: Anchor Man
assert fmdb.style_for(r, 4, cur=20) == (20, 'Deep-Lying Playmaker', 'fl_original')   # his Orchestrator is within 2.5 points: kept
assert fmdb.style_for(r, 4, cur=7)[0] == 8                                         # Box-to-Box is 3.2 points behind: FM decides
assert fmdb.style_for(r, 4, cur=7, norm={'Defensive Midfielder': 3.0})[0] == 7    # FM rates that role 3 higher for everybody: only 0.2 ahead, he keeps Box-to-Box
assert fmdb.style_for(r, 12) == (None, None, None)                                 # none of his roles is a style of a centre forward
k = {'Roles (FMInside score)': 'Poacher 86.1 | Target Forward 85.3 | Centre Forward 80.0'}
assert fmdb.style_for(k, 12, cur=3) == (3, 'Centre Forward', 'fl_original')       # a forward keeps his Fox in the Box although Poacher leads by 6
assert fmdb.style_for(k, 12, cur=2) == (2, None, 'fl_original')                  # Dummy Runner is none of his roles: stays as well
assert fmdb.style_for(k, 12)[0] == 1                                              # without a style of his own FM decides
print('ok')
