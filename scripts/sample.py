"""키가 없을 때 화면을 볼 수 있게 가상의 리그를 만든다. 팀과 결과는 모두 지어낸 것이다."""
import random
import sys
from datetime import datetime, timedelta, timezone
from math import exp
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import replay
import update

TEAMS = "한빛 유나이티드,파도 시티,솔숲 FC,은하 로버스,노을 애슬레틱,북극성 FC,여울 타운,바람 원더러스,돌담 유나이티드,새벽 시티,안개 로버스,반딧불 FC".split(",")


def goals(rng, mean):
    k, p, limit = 0, rng.random(), exp(-mean)
    while p > limit:
        k, p = k + 1, p * rng.random()
    return k


def main(now=None):
    now = now or datetime.now(timezone.utc)
    rng = random.Random(11)
    ids = [str(i + 1) for i in range(len(TEAMS))]
    power = {t: (1.5 - 0.075 * i, 0.7 + 0.055 * i) for i, t in enumerate(ids)}
    ring, rounds = ids[:], []
    for r in range(len(ids) - 1):                       # 모든 팀이 한 번씩 만나는 대진
        pairs = [(ring[i], ring[-1 - i]) for i in range(len(ids) // 2)]
        rounds.append([(b, a) if (r + i) % 2 else (a, b) for i, (a, b) in enumerate(pairs)])
        ring = [ring[0], ring[-1], *ring[1:-1]]
    rounds += [[(b, a) for a, b in r] for r in rounds]
    start = (now - timedelta(days=7 * 15 - 3)).replace(minute=0, second=0, microsecond=0)
    matches = []
    for n, games in enumerate(rounds):
        for i, (h, a) in enumerate(games):
            date = (start + timedelta(days=7 * n + i // 4)).replace(hour=(12, 14, 14, 17, 15, 19)[i])
            m = {"id": len(matches) + 1, "date": date.strftime("%Y-%m-%dT%H:%M:%SZ"), "md": n + 1, "h": h, "a": a,
                 "status": "TIMED" if n < 19 else "SCHEDULED"}
            if date < now - timedelta(hours=2):
                m.update(status="FINISHED", hg=goals(rng, 1.5 * power[h][0] * power[a][1]),
                         ag=goals(rng, 1.15 * power[a][0] * power[h][1]))
            matches.append(m)
    rows = {t: dict(t=t, pl=0, w=0, d=0, l=0, gf=0, ga=0, pts=0) for t in ids}
    for m in matches:
        if "hg" not in m:
            continue
        for t, f, g in ((m["h"], m["hg"], m["ag"]), (m["a"], m["ag"], m["hg"])):
            r = rows[t]
            r["pl"] += 1; r["gf"] += f; r["ga"] += g
            r["w"] += f > g; r["d"] += f == g; r["l"] += f < g
            r["pts"] += 3 if f > g else f == g
    order = sorted(rows.values(), key=lambda r: (-r["pts"], r["ga"] - r["gf"], -r["gf"]))
    table = [{"pos": i + 1, **r} for i, r in enumerate(order)]
    teams = {t: {"name": n, "en": n, "tla": n[:2], "crest": ""} for t, n in zip(ids, TEAMS)}
    matches.sort(key=lambda m: (m["date"], m["id"]))
    league = {"name": "가상 리그", "teams": teams, "matches": matches, "table": table,
              "scorers": [{"n": f"가상 선수 {i + 1}", "t": ids[i * 5 % 12], "g": 13 - i, "a": i % 4, "pk": i % 3} for i in range(12)],
              **update.analyse("DEMO", matches, {}, now)}
    records = {}
    for m in matches:
        if "hg" not in m:
            continue
        shots, flow, level = [], [], 0
        for side, n in ((0, m["hg"]), (1, m["ag"])):
            for i in range(n + rng.randint(5, 13)):
                goal = i < n
                shots.append([rng.randint(2, 90), 0, side, rng.randint(12, 60) if goal else rng.randint(2, 22), 3 if goal else rng.choice((0, 0, 2))])
        for minute in range(91):
            push = sum((12 + s[3]) * (1 if s[2] == 0 else -1) for s in shots if 0 <= s[0] - minute <= 4)
            level = max(-100, min(100, .7 * level + .5 * push + rng.randint(-14, 14)))
            flow.append([minute, round(level)])
        shots.sort()
        records[str(m["id"])] = {"s": shots, "g": [s[:3] for s in shots if s[4] == 3], "m": flow}
    replay.attach({"DEMO": league}, {"DEMO": records})
    update.save({"DEMO": league}, {}, now, sample=True, records={"DEMO": records})


if __name__ == "__main__":
    main()
    print("예시 데이터를 만들었어요.")
