"""경기 결과만으로 승·무·패 확률을 계산하는 포아송 모델.

생각은 단순해요.
  1. 팀마다 '공격력'과 '수비 약점' 숫자를 구한다. 1.0이 리그 평균.
  2. 홈팀 예상 득점 = 리그 홈 평균 득점 × 홈팀 공격력 × 원정팀 수비 약점
  3. 득점이 포아송 분포를 따른다고 보고 0:0부터 10:10까지 확률을 모두 구해 더한다.
"""
from datetime import datetime
from math import exp, factorial

HALF_LIFE = 180   # 이 날짜만큼 지난 경기는 절반만 반영한다
PRIOR = 5         # 평균적인 경기를 5번 했다고 치고 시작한다 (시즌 초에 숫자가 튀지 않게)
ROUNDS = 25       # 공격력과 수비 약점을 번갈아 고치는 횟수
MAX_GOALS = 10
MIN_GAMES = 5     # 두 팀 모두 이만큼은 치러야 '참고용' 표시를 뗀다


def when(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def fit(matches, now):
    """끝난 경기 목록으로 팀별 공격력과 수비 약점을 구한다."""
    rows = [(m["h"], m["a"], m["hg"], m["ag"], 0.5 ** (max(0, (now - when(m["date"])).days) / HALF_LIFE))
            for m in matches]
    if not rows:
        return None
    total = sum(r[4] for r in rows)
    home = max(0.2, sum(r[2] * r[4] for r in rows) / total)
    away = max(0.2, sum(r[3] * r[4] for r in rows) / total)
    teams = {t for r in rows for t in r[:2]}
    att, dfn, games = dict.fromkeys(teams, 1.0), dict.fromkeys(teams, 1.0), dict.fromkeys(teams, 0)
    for r in rows:
        games[r[0]] += 1
        games[r[1]] += 1
    base = PRIOR * (home + away) / 2
    for _ in range(ROUNDS):
        for mine, other, side in ((att, dfn, 0), (dfn, att, 1)):
            real, expected = dict.fromkeys(teams, base), dict.fromkeys(teams, base)
            for h, a, hg, ag, w in rows:
                scorer_h, scorer_a = (h, a) if side == 0 else (a, h)
                real[scorer_h] += hg * w
                expected[scorer_h] += home * other[a if side == 0 else h] * w
                real[scorer_a] += ag * w
                expected[scorer_a] += away * other[h if side == 0 else a] * w
            for t in teams:
                mine[t] = real[t] / expected[t]
    return {"home": home, "away": away, "att": att, "def": dfn, "games": games}


def predict(model, h, a):
    """홈 승·무·원정 승 확률, 예상 득점, 가장 그럴듯한 점수 3개"""
    lh = model["home"] * model["att"].get(h, 1) * model["def"].get(a, 1)
    la = model["away"] * model["att"].get(a, 1) * model["def"].get(h, 1)
    ph = [exp(-lh) * lh ** k / factorial(k) for k in range(MAX_GOALS + 1)]
    pa = [exp(-la) * la ** k / factorial(k) for k in range(MAX_GOALS + 1)]
    grid = [(i, j, x * y) for i, x in enumerate(ph) for j, y in enumerate(pa)]
    total = sum(p for *_, p in grid)
    win = sum(p for i, j, p in grid if i > j) / total
    draw = sum(p for i, j, p in grid if i == j) / total
    top = sorted(grid, key=lambda g: -g[2])[:3]
    few = min(model["games"].get(h, 0), model["games"].get(a, 0)) < MIN_GAMES
    return {
        "p": [round(win, 4), round(draw, 4), round(1 - win - draw, 4)],
        "xg": [round(lh, 2), round(la, 2)],
        "top": [[i, j, round(p / total, 4)] for i, j, p in top],
        "few": few,
    }


def outcome(m):
    """0 홈 승, 1 무승부, 2 원정 승"""
    return 0 if m["hg"] > m["ag"] else 1 if m["hg"] == m["ag"] else 2


def brier(p, result):
    """확률이 얼마나 빗나갔는지. 0이면 완벽하고 낮을수록 좋다."""
    return sum((x - (i == result)) ** 2 for i, x in enumerate(p))


def grade(pairs):
    """(확률, 실제 결과) 목록의 적중률과 브라이어 점수"""
    if not pairs:
        return {"n": 0}
    hits = sum(max(range(3), key=lambda i: p[i]) == r for p, r in pairs)
    return {"n": len(pairs), "hit": round(hits / len(pairs), 4),
            "brier": round(sum(brier(p, r) for p, r in pairs) / len(pairs), 4)}


def backtest(matches):
    """과거로 돌아가, 그날까지의 결과만 보고 예측했다면 얼마나 맞혔을지 확인한다."""
    matches = sorted(matches, key=lambda m: m["date"])
    ours, always_home, plain = [], [], []
    model, day = None, None
    for i, m in enumerate(matches):
        if m["date"][:10] != day:          # 같은 날 경기는 서로의 결과를 모른 채 예측한다
            day = m["date"][:10]
            past = matches[:i]
            model = fit(past, when(m["date"])) if past else None
        if not model or min(model["games"].get(m["h"], 0), model["games"].get(m["a"], 0)) < MIN_GAMES:
            continue
        r = outcome(m)
        ours.append((predict(model, m["h"], m["a"])["p"], r))
        always_home.append(([1, 0, 0], r))
        freq = [sum(outcome(x) == k for x in past) / len(past) for k in range(3)]
        plain.append((freq, r))
    return {"model": grade(ours), "home": grade(always_home), "plain": grade(plain)}
