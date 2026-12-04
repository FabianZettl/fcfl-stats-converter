"""Compares the values of a database with the realistic values (FM first, rank mapping) and the earlier realistic values (EA FC and FM averaged); reads only.

python3 tools/compare_values.py --db DB_FOLDER --data-dir TEMP_DATA_DIR --out OUT_FOLDER [--weights spielideen.toml]

Writes CSV / MD into OUT_FOLDER: shift per attribute, position group and source; top 30 per position; the 30 biggest changes; distribution per attribute;
the fastest players by FM pace; the overall at the edge of the FM coverage; playing style from the FM roles; with --weights (role weights of a career
mode, TOML [spielstil.N].gewichte with the German attribute keys) a check of those weights against the FM role ratings."""
import argparse
import collections
import csv
import os
import statistics
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv'), os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'flconv', 'lib')]
import convert  # noqa: E402
import fmdb  # noqa: E402
import plbin  # noqa: E402
import server  # noqa: E402

AB, F = convert.AB, convert.AB[:20]
GROUPS = ('GK', 'CB', 'FB', 'DM', 'CM', 'AM', 'W', 'ST')
KEYS = ['offensivgeist', 'ballkontrolle', 'dribbling', 'enge_ballfuehrung', 'flachpass', 'steilpass', 'abschluss', 'kopfball', 'freistoss', 'effet', 'schnelligkeit',
        'antritt', 'schusskraft', 'sprungkraft', 'koerperkontakt', 'balance', 'ausdauer', 'defensivgeist', 'balleroberung', 'aggressivitaet', 'torwartgefuehl', 'fangen',
        'klaeren', 'reflexe', 'reichweite']   # the attributes of the game in the order of AB, as the weights file names them
NAMED = ('Saka', 'Kane', 'Hakimi', 'Bellingham', 'Rice', 'Rodri', 'Xhaka')


def ovr(a, pos):
    return convert.ovr_model(a, pos)


def old_real(pid, row, fmr, orig):
    """the realistic values before: EA FC and FM averaged per attribute, no fit, no youth bonus, no development"""
    M, i, pos = server.M, server.M.pb.index[pid], server.pos_of(pid)
    fm_ok = fmr is not None and fmdb.complete(fmr)
    if row is not None:
        p = convert.preview(M.pb, i, pos, server.EA, row, cur=orig, fit=False, mix=fmdb.page_text(fmr) if fm_ok else None, fm_calib=server.CFG['fmcal'])
    elif fm_ok:
        p = convert.preview(M.pb, i, pos, fm_text=fmdb.page_text(fmr), cur=orig, fit=False, fm_calib=server.CFG['fmcal'])
    else:
        return None
    return p['final'] if p.get('ok') else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True)
    ap.add_argument('--data-dir', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--weights')
    a = ap.parse_args()
    server.DATA = a.data_dir
    server.CFG['pesdb'] = server.resolve_pesdb(a.db)
    server.SET.update(values='real', ovr_fit=False, live=False)
    server.load()
    os.makedirs(a.out, exist_ok=True)
    M = server.M
    R = []
    for pid in M.pb.ids:
        i, pos = M.pb.index[pid], server.pos_of(pid)
        orig = M.base_attrs.get(pid) or M.pb.attrs(i)
        m = server.match(pid)
        row = m['row'] if m['status'] == 'ok' else None
        fmr = server.fm_row(pid)
        fm_ok = fmr is not None and fmdb.complete(fmr)
        src = 'FM+FC' if (fm_ok and row is not None) else 'FM' if fm_ok else 'FC' if row is not None else 'FL'
        new = None
        if src != 'FL':
            p = server.preview(dict(pid=pid, source='real', skills='off', youth=False))
            new = p['final'] if p.get('ok') else None
        sfl = M.pb.playing_style(i)
        st, role, ssrc = fmdb.style_for(fmr, pos, plbin.STYLES.index(sfl) if sfl in plbin.STYLES else None, norm=server.trait_cache()['norm']) if fm_ok else (None, None, None)
        R.append(dict(pid=pid, name=M.name.get(pid, ''), club=server.club_name(pid), pos=pos, grp=convert.QGROUP.get(pos), src=src, fl=orig, old=old_real(pid, row, fmr, orig),
                      new=new, fmr=fmr if fm_ok else None, style_fl=sfl, style_fm=plbin.STYLES[st] if st is not None else None, role=role, ssrc=ssrc or 'profil'))
    # players without a source: the quantile mapping of the whole-database run (learned from the converted players)
    qm = convert.qmap_fit([(r['pos'], r['fl'], r['new']) for r in R if r['new']])
    for r in R:
        if r['src'] == 'FL':
            r['new'] = convert.qmap_apply(qm, r['pos'], r['fl'])
        r['new'] = r['new'] or r['fl']
        r['old'] = r['old'] or r['fl']
        r['o_fl'], r['o_old'], r['o_new'] = ovr(r['fl'], r['pos']), ovr(r['old'], r['pos']), ovr(r['new'], r['pos'])
    W = lambda name: open(os.path.join(a.out, name), 'w', newline='', encoding='utf-8')

    # 1 shift per attribute, position group and source
    with W('verschiebung.csv') as f:
        w = csv.writer(f)
        w.writerow(['source', 'group', 'n', 'attribute', 'new - database', 'before - database'])
        for s in ('FM+FC', 'FM', 'FC', 'FL'):
            for g in GROUPS:
                L = [r for r in R if r['src'] == s and r['grp'] == g]
                if len(L) < 20:
                    continue
                for at in (AB if g == 'GK' else F):
                    w.writerow([s, g, len(L), at, round(statistics.mean(r['new'][at] - r['fl'][at] for r in L), 2), round(statistics.mean(r['old'][at] - r['fl'][at] for r in L), 2)])
    # 2 top 30 per position group
    with W('top30.md') as f:
        for g in GROUPS:
            L = sorted((r for r in R if r['grp'] == g), key=lambda r: -r['o_new'])[:30]
            f.write('\n## %s\n\n| # | Player | Club | Source | Database | Before | New | Style (database -> FM role) |\n|---|---|---|---|---|---|---|---|\n' % g)
            for k, r in enumerate(L, 1):
                f.write('| %d | %s | %s | %s | %.1f | %.1f | %.1f | %s -> %s |\n' % (k, r['name'], r['club'], r['src'], r['o_fl'], r['o_old'], r['o_new'], r['style_fl'], r['style_fm'] or '-'))
    # 3 biggest changes
    with W('groesste_aenderungen.csv') as f:
        w = csv.writer(f)
        w.writerow(['player', 'club', 'pos', 'source', 'database', 'before', 'new', 'change', 'biggest attribute changes'])
        for r in sorted(R, key=lambda r: -abs(r['o_new'] - r['o_fl']))[:30]:
            d = sorted(((r['new'][x] - r['fl'][x], x) for x in F), key=lambda t: -abs(t[0]))[:4]
            w.writerow([r['name'], r['club'], plbin.POS[r['pos']] if hasattr(plbin, 'POS') else r['pos'], r['src'], round(r['o_fl'], 1), round(r['o_old'], 1), round(r['o_new'], 1),
                        round(r['o_new'] - r['o_fl'], 1), ', '.join('%s %+d' % (x, v) for v, x in d)])
    # 4 distribution per attribute (field players)
    with W('verteilung.csv') as f:
        w = csv.writer(f)
        w.writerow(['attribute', 'database P10', 'P50', 'P90', 'P99', 'new P10', 'P50', 'P90', 'P99'])
        fp = [r for r in R if r['pos'] != 0]
        for at in F:
            q = lambda key: [sorted(r[key][at] for r in fp)[int(k * (len(fp) - 1))] for k in (.1, .5, .9, .99)]
            w.writerow([at] + q('fl') + q('new'))
    # 5 sprinters: the fastest by FM pace, every position
    with W('sprinter.md') as f:
        f.write('| Player | Pos | Source | FM Pace | FM Acceleration | Speed database | before | new | Acceleration database | new |\n|---|---|---|---|---|---|---|---|---|---|\n')
        L = sorted((r for r in R if r['fmr'] and r['pos'] != 0), key=lambda r: (-int(r['fmr'].get('Pace') or 0), -int(r['fmr'].get('Acceleration') or 0)))[:40]
        for r in L:
            f.write('| %s | %s | %s | %s | %s | %d | %d | %d | %d | %d |\n' % (r['name'], r['grp'], r['src'], r['fmr'].get('Pace'), r['fmr'].get('Acceleration'), r['fl']['Speed'], r['old']['Speed'],
                                                                         r['new']['Speed'], r['fl']['Acceleration'], r['new']['Acceleration']))
    # 6 edge of the FM coverage: mean change of the overall per band of the database overall
    with W('uebergang.md') as f:
        f.write('| Database overall | FM+FC | FM | FC | FL (quantile mapping) |\n|---|---|---|---|---|\n')
        for lo in range(45, 95, 5):
            cells = []
            for s in ('FM+FC', 'FM', 'FC', 'FL'):
                L = [r['o_new'] - r['o_fl'] for r in R if r['src'] == s and lo <= r['o_fl'] < lo + 5]
                cells.append('%+.2f (%d)' % (statistics.mean(L), len(L)) if L else '-')
            f.write('| %d-%d | %s |\n' % (lo, lo + 4, ' | '.join(cells)))
    # 7 playing style from the FM roles
    have = [r for r in R if r['fmr']]
    got = [r for r in have if r['style_fm']]
    same = sum(r['style_fm'] == r['style_fl'] for r in got)
    with W('stil.md') as f:
        f.write('Players with FM roles: %d; a style the position allows: %d; the same as in the database: %d (%.0f %%)\n\n' % (len(have), len(got), same, 100.0 * same / max(1, len(got))))
        f.write('Source of the style: %s\n\n' % dict(collections.Counter(r['ssrc'] for r in R if r['pos'] is not None)))
        c = collections.Counter((r['style_fl'], r['style_fm']) for r in got if r['style_fm'] != r['style_fl'])
        f.write('| Database | FM role | Players |\n|---|---|---|\n' + ''.join('| %s | %s | %d |\n' % (x, y, n) for (x, y), n in c.most_common(25)))
    if a.weights:
        roles_check(R, a.weights, a.out)
    with W('summary.md') as f:
        f.write('Players: %d (FM+FC %d, FM %d, FC %d, FL %d). Rank mappings learned from %s.\n' % (len(R), *[sum(r['src'] == s for r in R) for s in ('FM+FC', 'FM', 'FC', 'FL')], server.rmaps()['n']))
        f.write('Use of own group mappings (FM): %s\n' % server.rmaps()['fm']['use'])
        for s in ('FM+FC', 'FM', 'FC', 'FL'):
            L = [r for r in R if r['src'] == s]
            if L:
                f.write('%s: overall database %.2f, before %.2f, new %.2f\n' % (s, statistics.mean(r['o_fl'] for r in L), statistics.mean(r['o_old'] for r in L), statistics.mean(r['o_new'] for r in L)))
    print(open(os.path.join(a.out, 'summary.md')).read())


def roles_check(R, path, out):
    """role weights of a career mode against the FM role ratings: for every style the Spearman correlation of the weighted value with the best FM rating of the roles
    that are this style, a weight proposal (non-negative least squares on the new values), agreement of the best style, and the named players"""
    import tomllib
    import numpy as np
    from scipy.optimize import nnls
    from scipy.stats import spearmanr
    T = tomllib.load(open(path, 'rb'))['spielstil']
    wt = {int(k): [float(v['gewichte'].get(key, 0)) for key in KEYS] for k, v in T.items()}
    val = lambda r, s: sum(w * r['new'][at] for w, at in zip(wt[s], AB)) / (sum(wt[s]) or 1)
    by_style = collections.defaultdict(list)
    for r in R:
        if not r['fmr']:
            continue
        sc = {}
        for role, x in fmdb.roles(r['fmr']):
            s = fmdb.ROLE_STYLE.get(role)
            if s is not None and s in fmdb.STYLES_AT[r['pos']]:
                sc[s] = max(sc.get(s, 0), x)
        r['fmsc'] = sc
        for s, x in sc.items():
            by_style[s].append((r, x))
    with open(os.path.join(out, 'rollengewichte.md'), 'w', encoding='utf-8') as f:
        f.write('| Style | Players | Spearman (weights vs FM rating) | weights now (top) | proposal from the FM ratings (top, scaled to 4) |\n|---|---|---|---|---|\n')
        for s in sorted(by_style):
            L = by_style[s]
            if len(L) < 50 or s not in wt:
                continue
            rho = spearmanr([val(r, s) for r, _ in L], [x for _, x in L])[0]
            idx = list(range(25)) if s in (16, 17) else list(range(20))
            A = np.array([[r['new'][AB[j]] for j in idx] for r, _ in L], float)
            y = np.array([x for _, x in L], float)
            A = A - A.mean(0)
            coef, _ = nnls(A, y - y.mean())
            top = sorted(((c, KEYS[j]) for c, j in zip(coef, idx) if c > 0), reverse=True)[:7]
            mx = top[0][0] if top else 1
            now = sorted(((w, k) for w, k in zip(wt[s], KEYS) if w > 0), reverse=True)[:7]
            f.write('| %s | %d | %.2f | %s | %s |\n' % (plbin.STYLES[s], len(L), rho, ', '.join('%s %g' % (k, w) for w, k in now), ', '.join('%s %.0f' % (k, max(1, round(4 * c / mx))) for c, k in top)))
        agree = [r for r in R if r.get('fmsc')]
        best = lambda r: max(fmdb.STYLES_AT[r['pos']], key=lambda s: val(r, s))
        ok = sum(best(r) == max(r['fmsc'], key=r['fmsc'].get) for r in agree)
        f.write('\nBest style by the weights = best style by the FM roles: %d of %d (%.0f %%)\n\n' % (ok, len(agree), 100.0 * ok / max(1, len(agree))))
        f.write('| Player | Pos | FM roles (best 3) | style by FM | style by the weights | values by the weights (allowed styles) |\n|---|---|---|---|---|---|\n')
        for nm in NAMED:
            for r in [r for r in agree if nm in r['name'].split() or r['name'] == nm][:2]:
                f.write('| %s | %s | %s | %s | %s | %s |\n' % (r['name'], r['grp'], ', '.join('%s %.1f' % t for t in fmdb.roles(r['fmr'])[:3]), plbin.STYLES[max(r['fmsc'], key=r['fmsc'].get)],
                                                         plbin.STYLES[best(r)], ', '.join('%s %.1f' % (plbin.STYLES[s], val(r, s)) for s in fmdb.STYLES_AT[r['pos']])))


if __name__ == '__main__':
    main()
