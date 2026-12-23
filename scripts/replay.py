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


def goals_from_events(events, final):
    """점수판이 바뀐 순간을 골로 본다."""
    out, score = [], [0, 0]
    rows = [e for e in find(events, "event_type", "minute") if e.get("score_home") is not None and e.get("score_away") is not None]
    for e in sorted(rows, key=lambda e: (e["score_home"] + e["score_away"], W.clock(e["minute"], e.get("minute_added")))):
        now = [e["score_home"], e["score_away"]]
        if sum(now) == sum(score) + 1:
            out.append([e["minute"], e.get("minute_added") or 0, 0 if now[0] > score[0] else 1])
            score = now
    return out if score == final else None


def download(client, m, t):
    """경기 하나. 아직 기록이 없으면 None"""
    shots = []
    for s in find(client.get(f"/matches/{t['id']}/shots"), "event_type", "team_id", "minute"):
        if s.get("is_own_goal"):
            continue
        goal = s["event_type"] == "Goal"
        target = goal or (s["event_type"] == "AttemptSaved" and not s.get("is_blocked"))
        shots.append([s["minute"], s.get("minute_added") or 0, 0 if s["team_id"] == t["home_team"]["id"] else 1,
                      round((s.get("expected_goals") or 0) * 100), W.GOAL * goal + W.ON_TARGET * target])
    if not shots:
        return None
    shots.sort(key=lambda s: W.clock(s[0], s[1]))
    goals, final = [s[:3] for s in shots if s[4] & W.GOAL], [m["hg"], m["ag"]]
    if [sum(g[2] == i for g in goals) for i in (0, 1)] != final:       # 자책골처럼 슈팅에 없는 골
        goals = goals_from_events(client.get(f"/matches/{t['id']}/events"), final)
        if goals is None:
            return None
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
        problems = []

        def one(m):
            t = best.get(m["id"])
            try:
                got = download(client, m, t) if t else None
            except (PitchError, KeyError, TypeError) as e:
                problems.append(f"{type(e).__name__} {e}")
                return
            if got:
                have[str(m["id"])] = got
            elif best and now - M.when(m["date"]) > GIVE_UP:
                have[str(m["id"])] = None

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(one, todo))
        print(f"  {code}: 새 경기 {len(todo)}개 중 짝을 찾은 것 {sum(m['id'] in best for m in todo)}개, 문제 {len(problems)}개 {problems[:1] or ''}")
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
