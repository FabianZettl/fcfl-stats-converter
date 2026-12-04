"""Checks role weights and values against what players did: appearances and goals of the last season (career column of the FM list) and, for the clubs of the
leagues given, the Sofascore rating since the date of the data. Reads only (Sofascore answers are cached, one call per second).

python3 tools/validate_roles.py --db DB_FOLDER --data-dir TEMP_DATA_DIR --weights spielideen.toml --out OUT_FOLDER [--sofa-leagues 9,39]

For every playing style: Spearman correlation of the value by the weights and of the FM role rating with the share of appearances (percentile within the
league) and with the rating (percentile within the league); for the attacking styles also with goals per appearance. Plus the overall of the database
and the new overall against the same outcomes."""
import argparse
import collections
import os
import re
import sys
import time
import tomllib

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv', 'lib')]
import convert  # noqa: E402
import fmdb  # noqa: E402
import plbin  # noqa: E402
import server  # noqa: E402
import sofa  # noqa: E402
import timeshift  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402

AB = convert.AB
KEYS = ['offensivgeist', 'ballkontrolle', 'dribbling', 'enge_ballfuehrung', 'flachpass', 'steilpass', 'abschluss', 'kopfball', 'freistoss', 'effet', 'schnelligkeit',
        'antritt', 'schusskraft', 'sprungkraft', 'koerperkontakt', 'balance', 'ausdauer', 'defensivgeist', 'balleroberung', 'aggressivitaet', 'torwartgefuehl', 'fangen',
        'klaeren', 'reflexe', 'reichweite']
ATTACK = (1, 2, 3, 4, 6, 13)


def season(fr):
    """(league, appearances, goals) of the newest season of the career column ('2025 Arsenal (Premier League) 36/4 | ...'), clubs of the same year added up"""
    by = collections.OrderedDict()
    for x in (fr.get('Career') or '').split('|'):
        m = re.match(r'\s*(\d{4})\s+(.*?)\s*\((.*?)\)\s+(\d+)/(\d+)', x)
        if m:
            y = by.setdefault(m.group(1), [m.group(3), 0, 0])
            y[1] += int(m.group(4))
            y[2] += int(m.group(5))
    if not by:
        return None
    return by[max(by)]


def pct_in(groups):
    """{key: value} per group -> {key: percentile 0..1 within its group}"""
    out = {}
    for L in groups.values():
        s = sorted(L, key=lambda t: t[1])
        for k, (key, _) in enumerate(s):
            out[key] = k / max(1, len(s) - 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True)
    ap.add_argument('--data-dir', required=True)
    ap.add_argument('--weights', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--sofa-leagues', default='')
    a = ap.parse_args()
    server.DATA = a.data_dir
    server.CFG['pesdb'] = server.resolve_pesdb(a.db)
    server.SET.update(values='real', ovr_fit=False, live=False)
    server.load()
    M = server.M
    T = tomllib.load(open(a.weights, 'rb'))['spielstil']
    wt = {int(k): [float(v['gewichte'].get(key, 0)) for key in KEYS] for k, v in T.items()}
    val = lambda att, s: sum(w * att[x] for w, x in zip(wt[s], AB)) / (sum(wt[s]) or 1)
    P = {}
    for pid in M.pb.ids:
        fr = server.fm_row(pid)
        if fr is None or not fmdb.complete(fr):
            continue
        pos = server.pos_of(pid)
        sfl = M.pb.playing_style(M.pb.index[pid])
        st, role, _ = fmdb.style_for(fr, pos, plbin.STYLES.index(sfl) if sfl in plbin.STYLES else None, norm=server.trait_cache()['norm'])
        if st is None:
            continue
        p = server.preview(dict(pid=pid, source='real', skills='off'))
        if not p.get('ok'):
            continue
        i = M.pb.index[pid]
        orig = M.base_attrs.get(pid) or M.pb.attrs(i)
        fms = max(x for r_, x in fmdb.roles(fr) if fmdb.ROLE_STYLE.get(r_) == st)   # the raw FM rating of his best role of that style
        P[pid] = dict(pos=pos, s=st, new=p['final'], v_cm=val(p['final'], st), v_fm=fms, o_fl=convert.ovr_model(orig, pos), o_new=convert.ovr_model(p['final'], pos), sea=season(fr))
    # outcome 1: share of appearances and goals per appearance in the last season, as a percentile within the league
    apps = pct_in(_group({pid: (d['sea'][0], d['sea'][1]) for pid, d in P.items() if d['sea'] and d['sea'][1] > 0}))
    gpa = pct_in(_group({pid: (d['sea'][0], d['sea'][2] / d['sea'][1]) for pid, d in P.items() if d['sea'] and d['sea'][1] >= 10}))
    # outcome 2: Sofascore rating since the date of the data (at least 450 minutes), percentile within the league
    rat = {}
    for lid in [int(x) for x in a.sofa_leagues.split(',') if x.strip()]:
        for tid in M.leagues[lid]['teams']:
            try:
                sid = server._sofa_team(tid)
                agg = sofa.team_form(int(sid), time.mktime(timeshift.BASE + (0, 0, 0, 0, 0, 0))) if sid else {}
            except OSError as ex:
                print('Sofascore:', ex)
                continue
            squad, used = M.players_of(tid), set()
            for nm, o in agg.items():
                q = server._find(squad, used, nm)
                if q is not None and o['minutes'] >= 450:
                    used.add(q)
                    rat[q] = (lid, o['rating'])
            print('team', tid, len(rat), flush=True)
    ratp = pct_in(_group(rat))
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'validierung.md'), 'w', encoding='utf-8') as f:
        f.write('Players with an FM role style: %d; with a season in the career column: %d; with a Sofascore rating: %d\n\n' % (len(P), len(apps), len(ratp)))
        f.write('## Overall against what the players did (Spearman)\n\n| Outcome | n | overall of the database | new overall |\n|---|---|---|---|\n')
        for name, out in (('appearances (percentile in the league)', apps), ('goals per appearance (percentile)', gpa), ('Sofascore rating (percentile)', ratp)):
            ks = [k for k in out if k in P]
            if len(ks) >= 30:
                f.write('| %s | %d | %.3f | %.3f |\n' % (name, len(ks), spearmanr([P[k]['o_fl'] for k in ks], [out[k] for k in ks])[0], spearmanr([P[k]['o_new'] for k in ks], [out[k] for k in ks])[0]))
        f.write('\n## Per playing style: value by the weights vs FM role rating (Spearman with the outcome)\n\n| Style | n apps | weights | FM rating | n rating | weights | FM rating | n goals | weights | FM rating |\n|---|---|---|---|---|---|---|---|---|---|\n')
        for s in sorted({d['s'] for d in P.values()}):
            cells = []
            for out, only in ((apps, False), (ratp, False), (gpa, True)):
                ks = [k for k in out if k in P and P[k]['s'] == s]
                if (only and s not in ATTACK) or len(ks) < 30:
                    cells += ['-', '-', '-']
                    continue
                y = [out[k] for k in ks]
                cells += [str(len(ks)), '%.3f' % spearmanr([P[k]['v_cm'] for k in ks], y)[0], '%.3f' % spearmanr([P[k]['v_fm'] for k in ks], y)[0]]
            f.write('| %s | %s |\n' % (plbin.STYLES[s], ' | '.join(cells)))
    print(open(os.path.join(a.out, 'validierung.md')).read())


def _group(d):
    g = collections.defaultdict(list)
    for k, (grp, v) in d.items():
        g[grp].append((k, v))
    return g


if __name__ == '__main__':
    main()
