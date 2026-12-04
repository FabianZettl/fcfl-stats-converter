"""Without the fit to the overall: the converted values stay, the youth bonus still raises them, EA FC and FM are mixed per attribute, players without a source keep theirs."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv', 'lib'))
import convert  # noqa: E402
import fcdb  # noqa: E402
import fmdb  # noqa: E402
import sofifa  # noqa: E402

AB = convert.AB
db = fcdb.DB(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv', 'data', 'sofifa-base-2026-11-24.csv'))
row = next(r for r in db.rows if r['pos'] == 'CM' and r['rating'] >= 80 and not sofifa.missing(db.stats(r), False))
cur = {a: 60 for a in AB}
fit = convert.preview(None, 0, 5, db, row, cur=cur)
raw = convert.preview(None, 0, 5, db, row, cur=cur, fit=False)
assert raw['ovr_target'] is None and all(r['fit'] == 0 and r['final'] == r['conv'] for r in raw['rows'])   # nothing fitted
assert fit['ovr_target'] == row['rating'] and fit['final'] != raw['final']
yb = convert.preview(None, 0, 5, db, row, cur=cur, fit=False, bonus=2)
assert abs(convert.ovr_model(yb['final'], 5) - convert.ovr_model(raw['final'], 5) - 2) < 0.5   # the youth bonus still counts
fr = dict(UID='1', Name='X', Positions='MC', **{l: '14' for l in sofifa.FM_LABELS.values()})
txt = fmdb.page_text(fr)
fm = {r['attr']: r['conv'] for r in convert.preview(None, 0, 5, fm_text=txt, cur=cur)['rows']}
mix = convert.preview(None, 0, 5, db, row, cur=cur, fit=False, mix=txt)
ea = {r['attr']: r['conv'] for r in raw['rows']}
assert mix['mix'] and all(r['conv'] == (int(round((ea[r['attr']] + fm[r['attr']]) / 2.0)) if r['attr'] in AB[:20] else ea[r['attr']]) for r in mix['rows'])   # keeper values of a field player: EA FC only
assert convert.scale_player(None, 0, 5, 25, cur=cur, fit=False)['final'] == cur    # no source: the original values stay
assert convert.scale_player(None, 0, 5, 25, cur=cur)['final'] != cur                # with the fit: brought down to the EA level
print('ok')
