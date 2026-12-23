"""xG를 섞으면 예측이 나아지는지 비교하는 실험. 사이트에는 영향을 주지 않는다.

매 경기를 '그날까지의 기록만' 보고 예측하고, 같은 경기로 채점한다.
섞은 득점 = (1 - 비율) × 골 + 비율 × xG   (xG는 과거 골 평균에 맞게 크기를 조절한다)
"""
import json
import sys
from math import log, sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import model as M
import update as U

MIX = (0, .25, .5, .7, 1)


def fit(past, now, xg, mix):
    if not mix:
        return M.fit(past, now)
    known = [m for m in past if m["id"] in xg]
    scale = sum(m["hg"] + m["ag"] for m in known) / max(.1, sum(sum(xg[m["id"]]) for m in known))
    rows = []
    for m in past:
        x = xg.get(m["id"])
        rows.append(m if x is None else {**m, "hg": (1 - mix) * m["hg"] + mix * x[0] * scale,
                                         "ag": (1 - mix) * m["ag"] + mix * x[1] * scale})
    return M.fit(rows, now)


def walk(matches, xg):
    """[(결과, {비율: 확률})]"""
    matches, out, day, models = sorted(matches, key=lambda m: m["date"]), [], None, None
    for i, m in enumerate(matches):
        if m["date"][:10] != day:
            day, past = m["date"][:10], matches[:i]
            models = {k: fit(past, M.when(m["date"]), xg, k) for k in MIX} if past else None
        if not models or min(models[0]["games"].get(m["h"], 0), models[0]["games"].get(m["a"], 0)) < M.MIN_GAMES:
            continue
        out.append((M.outcome(m), {k: M.predict(models[k], m["h"], m["a"])["p"] for k in MIX}))
    return out


def report(name, rows):
    pick = lambda p: max(range(3), key=lambda i: p[i])
    print(f"== {name}: {len(rows)}경기")
    for k in MIX:
        hit = [pick(p[k]) == r for r, p in rows]
        br = [M.brier(p[k], r) for r, p in rows]
        d = [M.brier(p[k], r) - M.brier(p[0], r) for r, p in rows]
        mean = sum(d) / len(d)
        se = sqrt(sum((x - mean) ** 2 for x in d) / (len(d) - 1) / len(d))
        base = [pick(p[0]) == r for r, p in rows]
        gain, loss = sum(a and not b for a, b in zip(hit, base)), sum(b and not a for a, b in zip(hit, base))
        ll = -sum(log(max(1e-9, p[k][r])) for r, p in rows) / len(rows)
        print(f"RESULT {name} xG {k:.0%}: 적중 {sum(hit)}/{len(hit)} = {sum(hit) / len(hit):.1%} (새로 맞힘 {gain}, 새로 틀림 {loss}) "
              f"브라이어 {sum(br) / len(br):.4f} (차이 {mean:+.4f} ± {1.96 * se:.4f}) 로그손실 {ll:.4f}")


def main():
    key, total = U.read_key(), []
    for code, name in U.LEAGUES.items():
        _, matches = U.clean(U.get(f"/competitions/{code}/matches", key))
        done = [m for m in matches if m["status"] == "FINISHED" and "hg" in m]
        rec = json.loads((U.ROOT / "records" / "replay" / f"{code}.json").read_text(encoding="utf-8"))
        xg = {int(k): [sum(s[3] for s in v["s"] if s[2] == i) / 100 for i in (0, 1)] for k, v in rec.items() if v}
        print(code, "끝난 경기", len(done), "xG 있음", sum(m["id"] in xg for m in done))
        rows = walk(done, xg)
        report(name, rows)
        total += rows
    report("전체", total)


if __name__ == "__main__":
    main()
