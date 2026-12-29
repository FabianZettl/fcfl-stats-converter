"""The conversion of an EA FC player (or of the page of FMInside) to the attributes of the game database - (formulas of the PES Stats Converter, scale of
the game, position balance, keeper model), but the overall of the player is the overall of the source (EA FC rating): the attributes are fitted to it, the current overall of the
game is not considered."""
import bisect
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'lib'))
import fcdb  # noqa: E402
import gkcal  # noqa: E402
import poscal  # noqa: E402
import sofifa  # noqa: E402
import plbin  # noqa: E402
import timeshift  # noqa: E402
import wertung  # noqa: E402

AB = plbin.AB
W = {int(k): v for k, v in json.load(open(os.path.join(HERE, 'lib', 'ovr_weights_fl27.json'))).items()}
FIT_CAP = 8   # the fit to the overall changes an attribute by at most this much


def wvec(pos):
    return W.get(pos) or W.get({6: 5, 7: 5, 11: 12}.get(pos, pos)) or W[5]


def ovr_model(att, pos):
    """the linear fit of the FL27 overall: only for matching players (the game's overall is about EA FC + 4)"""
    w = wvec(pos)
    return sum(w[i] * att[a] for i, a in enumerate(AB)) + w[25]


SCALE = 'calciom'   # the overall shown and fitted: 'calciom' (CalcioM's own, whole scale 1..99) | 'fl27' (the game's exact calculation); set from the settings


def ctx(pb, i):
    """what the overall needs beside the values: (weak foot accuracy 0..3, main position, position levels, left footed)"""
    if pb is None:   # no database record (tests): no weak foot, position levels or foot
        return 0, -1, [], None
    return pb.weak_foot_acc(i) - 1, pb.position(i), pb.positions(i), pb.foot(i) == 'Left'


def ovr(att, pos, c):
    """the overall on position pos; c: ctx() of the player"""
    if SCALE == 'fl27':
        return max(40, wertung.fl27(att, pos, c[0], c[1], c[2]))
    return wertung.calcio(att, pos, c[3])


def fit_overall(stats, pos, target, c, cap=FIT_CAP, lock=()):
    """round robin over the attributes that count for the position (most important first) until the overall is the target -> (new stats, changes)"""
    w = wertung.fl27_weights(pos) if SCALE == 'fl27' else wertung.best_type(stats, pos, c[3])[1]
    out = dict(stats)
    order = sorted((a for i, a in enumerate(AB) if w[i] > 0 and a not in lock), key=lambda a: -w[AB.index(a)])   # lock: attributes that must stay (PlayStyle bonuses)
    est = ovr(out, pos, c)
    sg = 1 if target > est else -1
    ch = {a: 0 for a in AB}
    i = 0
    while order and sg * (target - est) > 0.35 and i < len(order) * (cap + 2):
        a = order[i % len(order)]
        i += 1
        if 40 <= out[a] + sg <= 99 and abs(ch[a] + sg) <= cap:
            out[a] += sg
            ch[a] += sg
            est = ovr(out, pos, c)
    return out, ch


EAPOS = {'GK': 0, 'CB': 1, 'LB': 2, 'LWB': 2, 'RB': 3, 'RWB': 3, 'CDM': 4, 'DMF': 4, 'CM': 5, 'CMF': 5, 'LM': 6, 'LMF': 6, 'RM': 7, 'RMF': 7, 'CAM': 8, 'AMF': 8, 'LW': 9,
         'LWF': 9, 'RW': 10, 'RWF': 10, 'SS': 11, 'CF': 12, 'ST': 12}


def fm_samples(path):
    try:
        return json.load(open(path)).get('samples') or []
    except Exception:
        return []


def _lin(pts, mode):
    mx, my = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    if mode == 'none':
        return 1.0, 0.0
    if mode == 'shift':
        return 1.0, my - mx
    vx = sum((p[0] - mx) ** 2 for p in pts)
    b = max(0.5, min(1.3, sum((p[0] - mx) * (p[1] - my) for p in pts) / vx)) if vx > 1 else 1.0
    return b, my - b * mx


def fm_fit(samples, gk=False):
    """FM conversion -> EA FC conversion per attribute from players that are on both sides. For every attribute the method (nothing / shift / shift + slope) is chosen by
    leave-one-out cross validation: it is only used when it makes the error against the EA FC values clearly smaller on players it was not fitted on.
    -> {attribute: dict(n, mean, b, a, method, before, after)}"""
    out = {}
    samples = [x for x in samples if bool(x.get('gk')) == gk]   # keepers have their own fit (all 25 attributes), field players the 20 field attributes
    if len(samples) < 6:
        return out
    for a in (AB if gk else AB[:20]):
        pts = [(x['fm'][a], x['ea'][a]) for x in samples if a in x['fm'] and a in x['ea']]
        n = len(pts)
        if n < 6:
            continue
        err = {}
        cv = pts if n <= 400 else pts[::-(-n // 400)]   # the cross validation is quadratic: at most 400 players of an even spread, the fit itself uses all
        for mode in ('none', 'shift', 'affine'):
            if mode == 'affine' and n < 12:
                continue
            e = []
            for i in range(len(cv)):
                b, c = _lin(cv[:i] + cv[i + 1:], mode)
                e.append(cv[i][1] - (b * cv[i][0] + c))
            err[mode] = (sum(x * x for x in e) / len(e)) ** 0.5
        best = min(err, key=lambda m: err[m] + (0.2 if m != 'none' else 0))   # a method has to be at least 0.2 better than doing nothing
        b, c = _lin(pts, best)
        k = n / (n + 4.0)
        out[a] = dict(n=n, mean=round(sum(p[1] - p[0] for p in pts) / n, 2), b=round(1 + (b - 1) * k, 3), a=round(c * k, 2) if best == 'shift' else round((sum(p[1] for p in pts) / n - (1 + (b - 1) * k) * sum(p[0] for p in pts) / n) * (k if best != 'none' else 0), 2),
                      method=best, before=round(err['none'], 2), after=round(err[best], 2))
    return out


_CAL = {}


def fm_cal(path, gk=False):
    """-> (number of samples, fit) of the calibration file, worked out once per version of the file (a preview must not fit thousands of players again)"""
    try:
        key = (path, os.path.getmtime(path), gk)
    except OSError:
        return 0, {}
    if key not in _CAL:
        for k in [k for k in _CAL if k[:2] != key[:2]]:   # an older version of the file
            del _CAL[k]
        smp = fm_samples(path)
        _CAL[key] = (len(smp), fm_fit(smp, gk))
    return _CAL[key]


def fm_apply(cal, attr, v):
    c = cal.get(attr)
    if not c:
        return v
    return max(40, min(99, int(round(c['b'] * v + c['a'] + (1 - c['b']) * 0))))


def finish(fitted, pos, age, rating, months, pid, edits, form=None, devf=1.0):
    """development to the date of the write, then the values the user typed"""
    sh = timeshift.shift(fitted, pos, age if age is not None else 25.0, rating, months * devf, pid, tw=sum(x for x in wvec(pos)[:25] if x > 0) or 1.7) if months else dict(fitted)
    for a, v in (form or {}).items():   # performance since the date of the data (Sofascore)
        if a in sh:
            sh[a] = max(40, min(99, sh[a] + int(v)))
    for a, v in (edits or {}).items():
        if a in sh and v not in (None, ''):
            sh[a] = max(40, min(99, int(v)))
    return sh


def preview(pb, i, pos, ea_db=None, row=None, fm_text=None, target=None, fm_calib=None, cur=None, months=0, age=None, pid=None, edits=None, boost=None, form=None, devf=1.0, fit=True, bonus=0, mix=None, vals=None):
    """-> dict(ok, rows, steps, ...) for the record i of Player.bin; cur: current values (default: Player.bin), months: development to the date of the write.
    fit=False: the attributes are not fitted to the overall of the source (only a typed target or the youth bonus moves them); mix: FM page text, every attribute is the mean of the
    EA FC and the FM conversion; vals: {attr: value} already on the scale of the database (rank mapping, rmap_apply): they replace the conversion (no position
    correction, no FM calibration)"""
    gk = pos == 0
    cur = cur or pb.attrs(i)
    c = ctx(pb, i)
    d = dict(ok=True, pos=pos, ovr_cur=int(round(ovr(cur, pos, c))))
    xraw = None
    src_ovr = None
    if fm_text and not sofifa.is_fm(fm_text):   # page of SoFIFA (EA FC values of the page)
        raw = sofifa.parse_page(fm_text)
        miss = sofifa.missing(raw, gk)
        if miss:
            return dict(ok=False, msg='This is neither a FMInside nor a complete SoFIFA player page. Missing: %s' % ', '.join(miss[:6]))
        m = re.search(r'(\d{3}) ?cm', fm_text)
        stats = gkcal.convert_gk(raw, int(m.group(1)) if m else None) if gk else sofifa.convert(raw, False)
        xraw = raw
        sh = {}
        src_ovr = raw.get('overall')
        d['source'] = 'SoFIFA'
        d['src_ovr'] = src_ovr
        d['sofifa'] = dict(overall=raw.get('overall'), potential=raw.get('potential'))
    elif fm_text:
        raw = sofifa.parse_fm(fm_text)
        miss = sofifa.missing_fm(raw, gk)
        if miss:
            i = fm_text.find('Crossing')
            return dict(ok=False, msg='The FM page lacks: %s. Text around "Crossing" (for the bug report): %s' % (', '.join(miss[:6]), repr(fm_text[max(0, i - 10):i + 40]) if i >= 0 else 'not in the text'))
        stats = sofifa.convert_fm(raw, gk, pos, raw.get('overall'))
        nsmp, sh = fm_cal(fm_calib, gk) if (fm_calib and not vals) else (0, {})
        d['fm'] = dict(n=nsmp, active=bool(sh))
        d['fm_est'] = raw.get('_est') or []
        d['source'] = 'FMInside'
        d['src_ovr'] = None
    elif row is not None:
        raw = ea_db.stats(row, gk)
        miss = sofifa.missing(raw, gk)
        if miss:
            return dict(ok=False, msg='The database entry lacks: %s' % ', '.join(miss[:6]))
        stats = gkcal.convert_gk(raw, row['height']) if gk else sofifa.convert(raw, False)
        xraw = raw
        sh = {}
        src_ovr = row['rating']
        d['source'] = 'EA FC'
        d['src_ovr'] = src_ovr
        d['db'] = dict(id=row['id'], name=row['name'], club=row['club'], rating=row['rating'], pos=row['pos'], nation=row['nation'], upd=row.get('upd'), upd_date=row.get('upd_date'))
    else:
        return dict(ok=False, msg='No source.')
    ex = (sofifa.explain_gk(xraw) if gk else sofifa.explain(xraw)) if xraw is not None else {}
    if vals:
        stats = dict(stats, **vals)
        d['ranked'] = True
    fmc = {}
    if mix and xraw is not None:   # the FM conversion of the same player (calibrated, keepers apart); field players: only the 20 field attributes (FM has no keeper values for them)
        q = preview(pb, i, pos, fm_text=mix, fm_calib=fm_calib, cur=cur)
        fmc = {r['attr']: r['conv'] for r in q.get('rows', []) if gk or r['attr'] in AB[:20]}
        d['mix'] = bool(fmc)
    rows = []
    sc, fin0 = {}, {}
    for a in AB:
        v0 = stats.get(a, cur[a])
        v, pcd, pbd = poscal.correct(pos, a, v0) if (xraw is not None and not gk and not vals) else (v0, 0, 0)
        if sh.get(a):
            v2 = fm_apply(sh, a, v)
            pcd += v2 - v
            v = v2
        if a in fmc:
            v = int(round((v + fmc[a]) / 2.0))
        e = ex.get(a) or {}
        sc[a] = max(40, min(99, v0 + pcd))
        bo = (boost or {}).get(a, 0)
        fin0[a] = min(99, v + bo) if bo else v   # bonus of the PlayStyles: the overall is fitted afterwards, the other attributes give way
        rows.append(dict(attr=a, cur=cur[a], sofifa=v0, pc=pcd, pb=pbd, conv=v, fm=fmc.get(a), base=e.get('base'), adj=(v0 - e['base']) if e.get('base') is not None else None,
                         src=e.get('src'), rule=e.get('rule'), model=bool(e.get('model'))))
    tgt = target if target is not None else (src_ovr if fit else None)
    shown = tgt
    if tgt is None and bonus:   # no fit to the overall, but the youth bonus still raises it
        tgt = ovr(fin0, pos, c) + bonus
    fitted0, ch = (fit_overall(fin0, pos, tgt, c, lock=set(boost or ())) if tgt is not None else (fin0, {a: 0 for a in AB}))
    fitted = finish(fitted0, pos, age, tgt if tgt is not None else ovr(fitted0, pos, c), months, pid or 0, edits, form, devf)
    w = wvec(pos)
    for r in rows:
        r['fit'] = ch[r['attr']]
        r['ps'] = (boost or {}).get(r['attr'], 0)
        r['ts'] = fitted[r['attr']] - fitted0[r['attr']]
        r['edited'] = bool(edits and edits.get(r['attr']) not in (None, '')) 
        r['final'] = fitted[r['attr']]
        r['oe'] = round(w[AB.index(r['attr'])] * (r['final'] - r['cur']), 2)
    addon = {a: stats.get(a, cur[a]) for a in AB}
    d.update(rows=rows, ovr_target=shown, ovr_new=int(round(ovr(fitted, pos, c))),
             steps=dict(cur=d['ovr_cur'], addon=int(round(ovr(addon, pos, c))), scale=int(round(ovr(sc, pos, c))), pos=int(round(ovr(fin0, pos, c))), fit=int(round(ovr(fitted0, pos, c))), final=int(round(ovr(fitted, pos, c)))),
             final={a: fitted[a] for a in AB})
    return d


QGROUP = {0: 'GK', 1: 'CB', 2: 'FB', 3: 'FB', 4: 'DM', 5: 'CM', 6: 'AM', 7: 'AM', 8: 'AM', 9: 'W', 10: 'W', 11: 'ST', 12: 'ST'}


def _q(v, k):
    return v[int(round(k * (len(v) - 1) / 100.0))]


PHYS = ('Speed', 'Acceleration', 'Stamina', 'Jump', 'PhysicalContact')   # body values: one scale for all field players, never per position group


def rmap_fit(samples, nmin=200, tol=2.0):
    """rank mapping onto the scale of the game's database, learned on the players that are in the source AND in the database (the same players on both sides).
    samples: [(pos, x {attr: value of the source}, e {attr: EA FC conversion} or None, fl {attr: original value of the database})].
    The players are ranked by (x, percentile of e): the source decides the order, EA FC only orders players with the same source value (FM steps), without EA FC
    a player sits in the middle of his step. The rank is then read off the database values of the same players. One mapping for all field players (and one
    for keepers); a position group gets its own for an attribute only when the shared one moves the group's mean by more than tol (body values never).
    -> {'GK'|'F'|group: {attr: dict(ep=[101 quantiles of e], k=[[x, p]...] sorted, y=[...] sorted)}, 'use': {group: [attrs that take the group mapping]}}"""
    def fit(L, a):
        es = sorted(e[a] for _, _, e, _ in L if e and e.get(a) is not None)
        ep = [_q(es, k) for k in range(101)] if es else []
        return dict(ep=ep, k=sorted([x[a], _pct(ep, e.get(a) if e else None)] for _, x, e, _ in L), y=sorted(f[a] for _, _, _, f in L))
    by = {}
    for sm in samples:
        by.setdefault('GK' if sm[0] == 0 else 'F', []).append(sm)
        by.setdefault(QGROUP.get(sm[0], 'CM'), []).append(sm)
    out, use = {}, {}
    for g in ('F', 'GK'):
        if len(by.get(g, ())) >= nmin:
            out[g] = {a: fit(by[g], a) for a in (AB if g == 'GK' else AB[:20])}
    for g, L in by.items():
        if g in ('F', 'GK') or g == 'GK' or len(L) < nmin or 'F' not in out:
            continue
        for a in AB[:20]:
            if a in PHYS:
                continue
            moved = sum(_rget(out['F'][a], x[a], _pct(out['F'][a]['ep'], e.get(a) if e else None)) - f[a] for _, x, e, f in L) / len(L)
            if abs(moved) > tol:
                out.setdefault(g, {})[a] = fit(L, a)
                use.setdefault(g, []).append(a)
    out['use'] = use
    return out


def _pct(ep, v):
    """percentile (0..1) of v among the quantiles ep; None (no EA FC value): the middle"""
    if v is None or not ep:
        return 0.5
    lo, hi = bisect.bisect_left(ep, v), bisect.bisect_right(ep, v)
    return (lo + hi) / 2.0 / len(ep)


def _rget(m, x, p):
    k, y = m['k'], m['y']
    j = bisect.bisect_left(k, [x, p])
    return y[int(round(j * (len(y) - 1) / float(len(k))))] if y else x


def rmap_apply(rm, pos, x, e=None):
    """{attr: value on the scale of the database} for a player with source values x (and EA FC conversion e, or None); attributes the mapping lacks: not in the result"""
    gk = pos == 0
    base = rm.get('GK' if gk else 'F')
    if not base:
        return {}
    g = QGROUP.get(pos, 'CM')
    own = set(rm.get('use', {}).get(g, ())) if not gk else set()
    out = {}
    for a in (AB if gk else AB[:20]):
        m = rm[g][a] if a in own else base[a]
        if a in x:
            out[a] = max(40, min(99, int(_rget(m, x[a], _pct(m['ep'], e.get(a) if e else None)))))
    return out


def qmap_fit(pairs, nmin=200):
    """quantile mapping per attribute and position group (field players also all together as 'F'): the original values of the players that have a source
    -> their converted values. pairs: [(pos, original attrs, converted attrs)] -> {group: {attribute: [original quantiles, converted quantiles]}}"""
    by = {}
    for pos, o, n in pairs:
        for g in {QGROUP.get(pos, 'CM'), 'GK' if pos == 0 else 'F'}:
            by.setdefault(g, []).append((o, n))
    out = {}
    for g, L in by.items():
        if len(L) >= nmin:
            out[g] = {a: [[_q(sorted(o[a] for o, _ in L), k) for k in range(101)], [_q(sorted(n[a] for _, n in L), k) for k in range(101)]] for a in AB}
    return out


def qmap_apply(qm, pos, att):
    """the values of a player without a source, put on the scale of the converted players (monotone; beyond the ends the step at the end goes on)"""
    m = qm.get(QGROUP.get(pos, 'CM')) or qm.get('GK' if pos == 0 else 'F')
    if not m:
        return dict(att)
    out = {}
    for a in AB:
        xs, ys = m[a]
        pts = {}
        for x, y in zip(xs, ys):   # equal original values (whole numbers): the mean of their converted values
            pts.setdefault(x, []).append(y)
        px = sorted(pts)
        py = [sum(pts[x]) / len(pts[x]) for x in px]
        for i in range(1, len(py)):
            py[i] = max(py[i], py[i - 1])
        v = att[a]
        if v <= px[0]:
            r = v - px[0] + py[0]
        elif v >= px[-1]:
            r = v - px[-1] + py[-1]
        else:
            j = next(i for i in range(1, len(px)) if px[i] >= v)
            r = py[j - 1] + (py[j] - py[j - 1]) * (v - px[j - 1]) / (px[j] - px[j - 1])
        out[a] = max(40, min(99, int(round(r))))
    return out


# the game rates players about this much higher than EA FC (mean over the players that are in both, by age): used to bring players that are not in the EA FC export to the EA level
AGE_OFF = [(18, 2.3), (19, 3.5), (20, 3.9), (21, 4.1), (22, 4.2), (23, 4.4), (25, 4.2), (28, 3.9), (31, 3.6), (99, 3.3)]


def age_offset(age):
    for lim, v in AGE_OFF:
        if (age or 26) <= lim:
            return v
    return 3.3


def scale_player(pb, i, pos, age, cur=None, months=0, pid=None, edits=None, form=None, devf=1.0, fit=True, qmap=None):
    """a player that is not in the EA FC export: the profile stays, the level goes down by the usual difference of the game to EA FC (fit to the overall of the model;
    fit=False: the values are mapped by qmap (quantile mapping, see qmap_fit), without one they stay; the development is added) -> dict like preview()"""
    cur = cur or pb.attrs(i)
    c = ctx(pb, i)
    o0 = ovr(cur, pos, c)
    tgt = max(40, int(round(ovr_model(cur, pos) - age_offset(age)))) if fit else int(round(o0))   # the EA FC level of a player without an entry
    if fit:
        fitted0, ch = fit_overall(cur, pos, tgt, c)
    else:   # no fit: the quantile mapping (when there is one) puts him on the scale of the converted players
        fitted0 = qmap_apply(qmap or {}, pos, cur)
        ch = {a: fitted0[a] - cur[a] for a in AB}
        tgt = int(round(ovr(fitted0, pos, c)))
    fitted = finish(fitted0, pos, age, tgt, months, pid or 0, edits, form, devf)
    w = wvec(pos)
    rows = [dict(attr=a, cur=cur[a], final=fitted[a], fit=ch[a], oe=round(w[AB.index(a)] * (fitted[a] - cur[a]), 2)) for a in AB]
    return dict(ok=True, rows=rows, final={a: fitted[a] for a in AB}, ovr_cur=int(round(o0)), ovr_new=int(round(ovr(fitted, pos, c))), ovr_target=tgt, source='scaled',
                steps=dict(cur=int(round(o0)), fit=int(round(ovr(fitted0, pos, c))), final=int(round(ovr(fitted, pos, c)))))
