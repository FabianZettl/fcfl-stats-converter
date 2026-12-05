import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv', 'lib'))
import playstyle as P
# 10 centre backs, heading 60..87; 3 of them have the Heading skill in the database -> the 3 best headers get it, whoever had it before
base = dict.fromkeys(P.AB, 60)
cbs = [(1, dict(base, Heading=60 + 3 * k, Jump=60 + 3 * k), {'Heading'} if k in (0, 1, 2) else set()) for k in range(10)]
bars = P.quantile_bars(cbs)
got = [k for k, (pos, a, _) in enumerate(cbs) if 'Heading' in P.quantile_traits(a, pos, bars)[0]]
assert got == [7, 8, 9], got
assert 'Captaincy' not in P.quantile_traits(cbs[9][1], 1, bars)[3]   # a skill of the person: left as it is
assert P.quantile_traits(cbs[9][1], 12, bars)[0] == set()            # a forward: other group, no bars there
print('ok')
