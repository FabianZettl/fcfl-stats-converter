"""Skills, COM playing styles and playing style of PES 21 from the PlayStyles of EA FC (mapping: data/playstyle_map.json, own proposal, see docs/PLAYSTYLE_MAPPING.md)."""
import collections
import json
import os
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, '..', 'data') if os.path.isdir(os.path.join(HERE, '..', 'data')) else os.path.join(HERE, 'data')   # PyInstaller puts lib/*.py next to data/
MAP = json.load(open(os.path.join(DATA, 'playstyle_map.json'), encoding='utf-8'))


def parse(text):
    """'Rapid|Technical+' -> {'Rapid': False, 'Technical': True} (True = PlayStyle+)"""
    out = {}
    for t in str(text or '').split('|'):
        t = t.strip()
        if t:
            out[t.rstrip('+')] = out.get(t.rstrip('+'), False) or t.endswith('+')
    return out


def derive(styles, pos, raw=None, pid=0):
    """-> dict(skills, com, style): what the PlayStyles of EA FC (dict from parse) give; style None = no rule applies (keep the current one)"""
    skills, com, direct, direct_com = set(), set(), set(), set()
    for st, plus in styles.items():
        m = MAP['skills'].get(st)
        if not m:
            continue
        if any((raw or {}).get(k) is not None and int((raw or {}).get(k)) < v for k, v in (m.get('min') or {}).items()):
            continue
        skills.update(m.get('skills') or [])
        com.update(m.get('com') or [])
        direct.update(m.get('direct') or [])
        direct_com.update(m.get('direct_com') or [])
        if plus:
            skills.update(m.get('plus') or [])
        if m.get('one_of'):   # one of several: the same one for the same player every time
            skills.add(m['one_of'][zlib.crc32(('%s%d' % (st, pid)).encode()) % len(m['one_of'])])
    style = None
    for r in MAP['styles']:
        if pos in r['pos'] and sum(1 for n in r['need'] if n in styles) >= r['min']:
            style = r['style']
            break
    return dict(skills=skills, com=com, style=style, direct=direct & skills, direct_com=direct_com & com)


def boosts(styles):
    """-> {attribute: bonus} from the PlayStyles (dict from parse): PlayStyle +1 / PlayStyle+ +2 for 'always', only PlayStyle+ (+1) for 'plus'; the biggest bonus per attribute"""
    out = {}
    for st, plus in styles.items():
        b = MAP['boost'].get(st)
        if not b:
            continue
        v = (2 if plus else 1) if b['mode'] == 'always' else (1 if plus else 0)
        for a in b['attrs']:
            if v > out.get(a, 0):
                out[a] = v
    return out


_MODEL = []
STYLE_MIN_AUC = 0.70   # a playing style is only given when the values tell it apart at least this well


def _model():
    if not _MODEL:
        try:
            _MODEL.append(json.load(open(os.path.join(DATA, 'skill_model.json'))))
        except OSError:
            _MODEL.append({})
    return _MODEL[0]


def _score(v, x):
    return sum(w * a for w, a in zip(v['w'], x)) + v['b']


def values_fit(raw, pos):
    """the skills and COM playing styles whose values make them SAFE for the player (cross-validated share of right ones at least 50 %, tools/fit_skills.py), whatever the PlayStyles say:
    -> (skills, com). A skill is only given when EA FC has the PlayStyle AND this test is passed."""
    m = _model()
    if not m:
        return set(), set()
    gk = pos == 0
    try:
        x = [float(raw[c]) for c in (m['gk_attrs'] if gk else m['attrs'])]
    except (KeyError, TypeError, ValueError):
        return set(), set()
    # 'thr_hi' = the values alone make the skill at least 50 % sure (cross-validated); skills for which the values never reach that are never given (they cannot be given safely)
    sk = {n for n, v in (m['gk_skills'] if gk else m['skills']).items() if 'thr_hi' in v and _score(v, x) >= v['thr_hi']}
    cm = {n for n, v in ({} if gk else m['com']).items() if 'thr_hi' in v and _score(v, x) >= v['thr_hi']}
    return sk, cm


def margins(raw, pos):
    """how far above the safe bar the values put each skill / COM style: {name: score - thr_hi}; used to choose when a player may only have 10 skills"""
    m = _model()
    if not m:
        return {}
    gk = pos == 0
    try:
        x = [float(raw[c]) for c in (m['gk_attrs'] if gk else m['attrs'])]
    except (KeyError, TypeError, ValueError):
        return {}
    grp = list((m['gk_skills'] if gk else m['skills']).items()) + ([] if gk else list(m['com'].items()))
    return {n: _score(v, x) - v['thr_hi'] for n, v in grp if 'thr_hi' in v}


def style_fits(style, raw, pos):
    """does the playing style fit the values? Only styles that the values tell apart (AUC >= STYLE_MIN_AUC) are given at all"""
    v = (_model().get('styles') or {}).get(style)
    if not v or v['auc'] < STYLE_MIN_AUC:
        return False
    try:
        x = [float(raw[c]) for c in (_model()['gk_attrs'] if pos == 0 else _model()['attrs'])]
    except (KeyError, TypeError, ValueError):
        return False
    return _score(v, x) >= v['thr']


# --- players that are not in the EA FC data: skills, COM styles, playing style and positions from their own values and their position, with the models fitted on the players of
# the game (tools/fit_pes_traits.py, tools/fit_positions.py)
AB = ['OffensiveAwareness', 'BallControl', 'Dribbling', 'TightPossession', 'LowPass', 'LoftedPass', 'Finishing', 'Heading', 'PlaceKicking', 'Curl', 'Speed', 'Acceleration', 'KickingPower',
      'Jump', 'PhysicalContact', 'Balance', 'Stamina', 'DefensiveAwareness', 'BallWinning', 'Aggression', 'GKAwareness', 'GKCatching', 'GKClearing', 'GKReflexes', 'GKReach']
_M = {}


def _load(name):
    if name not in _M:
        try:
            _M[name] = json.load(open(os.path.join(DATA, name)))
        except OSError:
            _M[name] = {}
    return _M[name]


def traits_from_values(attrs, pos):
    """-> dict(skills, com, style): what the values and the position make safe (a skill: the model is at least 50 % sure); style None = keep the current one"""
    m = _load('pes_traits_model.json')
    if not m:
        return dict(skills=set(), com=set(), style=None)
    x = [float(attrs[a]) for a in AB]
    if pos == 0:
        sk = {n for n, v in m['gk_skills'].items() if 'thr_hi' in v and sum(w * a for w, a in zip(v['w'], x)) + v['b'] >= v['thr_hi']}
        return dict(skills=sk, com=set(), style=None, margin={n: sum(w * a for w, a in zip(v['w'], x)) + v['b'] - v['thr_hi'] for n, v in m['gk_skills'].items() if 'thr_hi' in v})
    xf = x + [1.0 if pos == k else 0.0 for k in range(13)]
    mg = {n: sum(w * a for w, a in zip(v['w'], xf)) + v['b'] - v['thr_hi'] for n, v in list(m['skills'].items()) + list(m['com'].items()) if 'thr_hi' in v}
    sk = {n for n in m['skills'] if mg.get(n, -1) >= 0}
    cm = {n for n in m['com'] if mg.get(n, -1) >= 0}
    style = None
    for g, ps in m['style_groups'].items():
        v = m['styles'].get(g)
        if pos in ps and v and v['acc'] >= v['baseline'] + 0.05:   # only where the values tell more than the position alone
            W = v['W']
            z = [(a - mu) / sd for a, mu, sd in zip(xf, m['mu'], m['sd'])]
            S = [sum(zz * W[j][k] for j, zz in enumerate(z)) for k in range(len(m['style_names']))]
            mx = max(S); P = [pow(2.718281828, s_ - mx) for s_ in S]; t = sum(P)
            k = max(range(len(P)), key=lambda q: P[q])
            if P[k] / t >= 0.5:
                style = m['style_names'][k]
    return dict(skills=sk, com=cm, style=style, margin=mg)


_PNAMES = ['GK', 'CB', 'LB', 'RB', 'DMF', 'CMF', 'LMF', 'RMF', 'AMF', 'LWF', 'RWF', 'SS', 'CF']
_EAPOS = {'GK': 0, 'CB': 1, 'LB': 2, 'LWB': 2, 'RB': 3, 'RWB': 3, 'CDM': 4, 'CM': 5, 'LM': 6, 'RM': 7, 'CAM': 8, 'LW': 9, 'RW': 10, 'ST': 12, 'CF': 12}
RELAX = 1.5   # an alternative position of EA FC needs a model score only this far (logit units) under the safe bar


def positions_from_values(attrs, main, ea_alt=(), only_alt=False):
    """-> list of 13 levels (0 none, 1 competent, 2 natural) that the values and the main position make safe: the main position is natural; another position is added when the model is
    sure (precision 60 %), or when EA FC lists it as an alternative position and the model is not far under the bar (only_alt: only the second way). Natural (2) only where the
    'natural' model is sure."""
    m = _load('position_model.json')
    lv = [0] * 13
    lv[main] = 2
    if not m or main == 0:
        return lv
    xf = [float(attrs[a]) for a in AB] + [1.0 if main == k else 0.0 for k in range(1, 13)]
    alt = {_EAPOS[a] for a in ea_alt if a in _EAPOS}
    for p in range(1, 13):
        if p == main:
            continue
        v = m['plays'].get(_PNAMES[p])
        if not v:
            continue
        sc = sum(w * a for w, a in zip(v['w'], xf)) + v['b']
        if (not only_alt and 'thr_hi' in v and sc >= v['thr_hi']) or (p in alt and 'thr_hi' in v and sc >= v['thr_hi'] - RELAX):
            lv[p] = 1
            n = m['natural'].get(_PNAMES[p])
            if n and 'thr_hi' in n and sum(w * a for w, a in zip(n['w'], xf)) + n['b'] >= n['thr_hi']:
                lv[p] = 2
    return lv


MAX_SKILLS, MAX_COM = 10, 5   # what a player can have in the game (COM styles: the limit of the PES editor, not tested here)


def cap(cur, want, mode, limit, rank):
    """the skills (or COM styles) a player gets when he may only have `limit`. 'add' keeps what he has (as far as it fits) and fills up with the best of the wanted ones; 'replace' takes the best
    `limit` of ALL: what he has plus what is wanted (on equal rank what he has stays). rank(name) -> bigger = more important (PlayStyle that is the skill itself first, then how far the values
    are above the safe bar)"""
    if mode == 'add':
        keep = sorted(cur, key=lambda n: (-rank(n), n))[:limit]
        return set(keep) | set([n for n in sorted(want, key=lambda n: (-rank(n), n)) if n not in keep][:max(0, limit - len(keep))])
    return set(sorted(set(cur) | set(want), key=lambda n: (-rank(n), n not in cur, n))[:limit])


# --- 'Realistic values': skills and COM styles by rank within the position group. The bar of a skill is set so that as many players of a group reach it as have the
# skill in the database (quantile), on the score of the model of tools/fit_pes_traits.py. Skills that say something about the person, not the values, are left as they are.
Q_GROUPS = (0, 1, 2, 2, 3, 4, 5, 5, 6, 7, 7, 8, 8)   # GK, CB, FB, DMF, CMF, side MF, AMF, wingers, forwards
Q_PERSONAL = {'Captaincy', 'Fighting Spirit', 'Gamesmanship'}


def trait_scores(attrs, pos):
    """{skill or COM style: model score} for the values and the position (only names the values can tell)"""
    m = _load('pes_traits_model.json')
    if not m:
        return {}
    x = [float(attrs[a]) for a in AB]
    if pos == 0:
        grp, xf = m['gk_skills'].items(), x
    else:
        grp, xf = list(m['skills'].items()) + list(m['com'].items()), x + [1.0 if pos == k else 0.0 for k in range(13)]
    return {n: sum(w * a for w, a in zip(v['w'], xf)) + v['b'] for n, v in grp if n not in Q_PERSONAL}


def quantile_bars(players):
    """players: [(pos, attrs, names he has)] -> {group: {name: bar}}: the score of the k-th best of the group, k = how many of the group have the name"""
    by = collections.defaultdict(list)
    for pos, attrs, has in players:
        by[Q_GROUPS[pos]].append((trait_scores(attrs, pos), has))
    out = {}
    for g, L in by.items():
        bars = out.setdefault(g, {})
        for n in (L[0][0] if L else ()):
            k = sum(n in h for _, h in L)
            if k:
                bars[n] = sorted((sc[n] for sc, _ in L), reverse=True)[k - 1]
    return out


def quantile_traits(attrs, pos, bars):
    """-> (skills, com, margin, known): what reaches the bar of his position group; margin = score - bar; known = the names the bars decide (the others stay as they are)"""
    m = _load('pes_traits_model.json')
    sc = trait_scores(attrs, pos)
    b = bars.get(Q_GROUPS[pos], {})
    mg = {n: sc[n] - b[n] for n in sc if n in b}
    on = {n for n, v in mg.items() if v >= 0}
    return on - set(m.get('com', {})), on & set(m.get('com', {})), mg, set(sc)
