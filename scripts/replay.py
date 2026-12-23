"""PitchAPI에서 끝난 경기의 슈팅과 압박 흐름을 받아 records/replay 에 쌓는다.

한 번 받은 경기는 다시 받지 않는다. 키(PITCH_API_KEY)가 없거나 오류가 나면 이 기능만 빠지고
나머지 화면은 그대로 나온다.
"""
import json
import os
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import model as M
import watch as W

API = os.environ.get("PITCH_API", "https://api.pitchapi.dev/v1")
GAP = float(os.environ.get("PITCH_GAP", "0.12"))       # 요청 사이 간격 (1분에 500번 정도)
GIVE_UP = timedelta(days=3)                             # 이만큼 지나도 기록이 없으면 포기한다
LEAGUES = {"PL": ["premier league"], "PD": ["laliga", "la liga"], "BL1": ["bundesliga"], "SA": ["serie a"],
           "FL1": ["ligue 1"], "CL": ["champions league"]}


class PitchError(Exception):
    pass


class Client:
    def __init__(self, key):
        self.key, self.lock, self.next = key, threading.Lock(), 0

    def get(self, path):
        for n in range(3):
            with self.lock:
                wait = self.next - time.monotonic()
                self.next = max(self.next, time.monotonic()) + GAP
            time.sleep(max(0, wait))
            req = urllib.request.Request(API + path, headers={"X-API-KEY": self.key, "User-Agent": "football-center"})
            try:
                with urllib.request.urlopen(req, timeout=30) as res:
                    body = json.load(res)
                    return body.get("data", body) if isinstance(body, dict) else body
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code in (401, 403):
                    raise PitchError(f"키가 맞지 않거나 권한이 없어요 ({e.code}).")
                problem, pause = f"응답 {e.code}", min(60, int(e.headers.get("Retry-After") or 5))
            except (OSError, ValueError) as e:
                problem, pause = str(e), 3
            if n < 2:
                time.sleep(pause if GAP else 0)
        raise PitchError(f"{path}: {problem}")


def plain(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s or "").lower() if not unicodedata.combining(c))


def find(tree, *keys):
    """응답 어디에 있든 keys를 모두 가진 항목을 꺼낸다."""
    if isinstance(tree, list):
        return [x for t in tree for x in find(t, *keys)]
    if isinstance(tree, dict):
        return [tree] if all(k in tree for k in keys) else find(list(tree.values()), *keys)
    return []


def prints(rows):
    """팀마다 (날짜, 홈·원정, 점수) 목록을 만든다. 이름 대신 이 '지문'으로 같은 팀을 찾는다."""
    out = {}
    for h, a, day, hg, ag in rows:
        out.setdefault(h, Counter())[(day, "H", hg, ag)] += 1
        out.setdefault(a, Counter())[(day, "A", hg, ag)] += 1
    return out


def pair_up(ours, theirs):
    """우리 경기 번호 → PitchAPI 경기"""
    theirs = [t for t in theirs if t.get("score_home") is not None and (t.get("time_utc") or t.get("date"))]
    day = lambda t: (t.get("time_utc") or t.get("date"))[:10]
    a = prints([(m["h"], m["a"], m["date"][:10], m["hg"], m["ag"]) for m in ours])
    b = prints([(t["home_team"]["id"], t["away_team"]["id"], day(t), t["score_home"], t["score_away"]) for t in theirs])
    same = {}
    for team, mine in a.items():
        best = max(b, key=lambda x: (mine & b[x]).total(), default=None)
        if best and (mine & b[best]).total() >= max(2, .5 * mine.total()):
            same[team] = best
    index = {(t["home_team"]["id"], t["away_team"]["id"], t["score_home"], t["score_away"]): t for t in theirs}
    out = {}
    for m in ours:
        t = index.get((same.get(m["h"]), same.get(m["a"]), m["hg"], m["ag"]))
        if t and abs((M.when(day(t) + "T12:00:00Z") - M.when(m["date"])).days) <= 2:
            out[m["id"]] = t
    return out


def goals_from_events(events, final, home=None):
    """골 시간표. 점수판이 바뀐 순간으로 먼저 찾고, 안 되면 골 기록을 하나씩 센다."""
    rows = find(events, "event_type", "minute")
    out, score = [], [0, 0]
    board = [e for e in rows if e.get("score_home") is not None and e.get("score_away") is not None]
    for e in sorted(board, key=lambda e: (e["score_home"] + e["score_away"], W.clock(e["minute"], e.get("minute_added")))):
        now = [e["score_home"], e["score_away"]]
        if sum(now) == sum(score) + 1:
            out.append([e["minute"], e.get("minute_added") or 0, 0 if now[0] > score[0] else 1])
            score = now
    if score == final:
        return out
    goals = [e for e in rows if "goal" in plain(e["event_type"]).replace(" ", "") and e.get("team_id")]
    return fit_goals([[e["minute"], e.get("minute_added") or 0, 0 if e["team_id"] == home else 1, bool(e.get("is_own_goal"))] for e in goals], final)


def fit_goals(goals, final):
    """자책골을 넣은 팀으로 적었는지 얻은 팀으로 적었는지 모르므로, 최종 점수와 맞는 쪽을 쓴다."""
    for flip in (True, False):
        rows = [[m, add, 1 - side if own and flip else side] for m, add, side, own in goals]
        if [sum(r[2] == i for r in rows) for i in (0, 1)] == final:
            return rows
    return None


def download(client, m, t):
    """경기 하나. 아직 기록이 없으면 이유를 글로 돌려준다."""
    shots, goals, home, final = [], [], t["home_team"]["id"], [m["hg"], m["ag"]]
    for s in find(client.get(f"/matches/{t['id']}/shots"), "event_type", "team_id", "minute"):
        side, goal, own = 0 if s["team_id"] == home else 1, s["event_type"] == "Goal", bool(s.get("is_own_goal"))
        if goal or own:
            goals.append([s["minute"], s.get("minute_added") or 0, side, own])
        if own:
            continue
        target = goal or (s["event_type"] == "AttemptSaved" and not s.get("is_blocked"))
        shots.append([s["minute"], s.get("minute_added") or 0, side, round((s.get("expected_goals") or 0) * 100),
                      W.GOAL * goal + W.ON_TARGET * target])
    if not shots:
        return "슈팅 기록 없음"
    shots.sort(key=lambda s: W.clock(s[0], s[1]))
    goals = fit_goals(goals, final)
    if goals is None:                                     # 슈팅 목록에 자책골이 빠진 경기
        events = client.get(f"/matches/{t['id']}/events")
        goals = goals_from_events(events, final, home)
        if goals is None:
            kinds = Counter(e["event_type"] for e in find(events, "event_type", "minute"))
            return f"골 기록이 최종 점수와 다름 {final} {dict(kinds)}"
    goals.sort(key=lambda g: W.clock(g[0], g[1]))
    flow = [[round(p["minute"], 1), round(p["value"])] for p in find(client.get(f"/matches/{t['id']}/momentum"), "minute", "value")]
    return {"s": shots, "g": goals, "m": flow}


def collect(client, folder, code, matches, leagues, now):
    path = folder / f"{code}.json"
    have = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    done = [m for m in matches if m["status"] == "FINISHED" and "hg" in m]
    have = {k: v for k, v in have.items() if k in {str(m["id"]) for m in done}}      # 지난 시즌은 지운다
    todo = [m for m in done if str(m["id"]) not in have]
    if todo:
        best = {}
        for l in leagues:
            if any(n in plain(l["name"]) for n in LEAGUES[code]):
                pairs = pair_up(done, find(client.get(f"/leagues/{l['id']}/matches"), "id", "home_team", "away_team"))
                best = max(best, pairs, key=len)          # 이름이 같은 다른 나라 리그는 겹치는 경기가 없다
        problems, missing = [], []

        def one(m):
            t = best.get(m["id"])
            try:
                got = download(client, m, t) if t else "짝을 못 찾음"
            except (PitchError, KeyError, TypeError) as e:
                problems.append(f"{type(e).__name__} {e}")
                return
            if isinstance(got, dict):
                have[str(m["id"])] = got
            else:
                missing.append(got)
            if isinstance(got, str) and best and now - M.when(m["date"]) > GIVE_UP:
                have[str(m["id"])] = None

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(one, todo))
        print(f"  {code}: 새 경기 {len(todo)}개 중 짝을 찾은 것 {sum(m['id'] in best for m in todo)}개, 문제 {len(problems)}개 {problems[:1] or ''}, 기록 없음 {len(missing)}개 {missing[:2] or ''}")
        folder.mkdir(parents=True, exist_ok=True)
        lines = [f"{json.dumps(k)}:{json.dumps(have[k], separators=(',', ':'))}" for k in sorted(have, key=int)]
        path.write_text("{" + ",\n".join(lines) + "}\n", encoding="utf-8")
    return {k: v for k, v in have.items() if v}


def add(groups, folder, now):
    """groups: {대회: 대회 데이터}. 경기마다 볼 가치 점수(w)를 붙이고 상세 기록을 돌려준다."""
    key = os.environ.get("PITCH_API_KEY", "").strip()
    records = {}
    try:
        client = Client(key)
        leagues = find(client.get("/leagues"), "id", "name") if key else []
        print("경기 흐름 받는 중" if key else "PITCH_API_KEY가 없어서 경기 흐름은 건너뛸게요.")
    except PitchError as e:
        leagues = []
        print(f"경기 흐름은 건너뛸게요. {e}")
    for code, g in groups.items():
        path = folder / f"{code}.json"
        try:
            if leagues:
                records[code] = collect(client, folder, code, g["matches"], leagues, now)
                continue
        except (PitchError, KeyError, TypeError, ValueError) as e:
            print(f"  {code}: 건너뛸게요. {type(e).__name__} {e}")
        records[code] = {k: v for k, v in json.loads(path.read_text(encoding="utf-8")).items() if v} if path.exists() else {}
    attach(groups, records)
    return records


def attach(groups, records):
    values = {(c, k): W.raw(v["g"], v["s"]) for c, r in records.items() for k, v in r.items()}
    if len(values) < 30:                                   # 비교할 경기가 적으면 순위가 의미 없다
        return
    rank = W.percentiles(values)
    for c, g in groups.items():
        for m in g["matches"]:
            if (c, str(m["id"])) in rank:
                m["w"] = rank[c, str(m["id"])]
