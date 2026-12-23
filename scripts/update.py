"""football-data.org에서 데이터를 받아 분석하고 site/data 에 저장한다.

실행: python scripts/update.py
키는 환경 변수 FOOTBALL_DATA_KEY 또는 프로젝트 폴더의 .env 파일에서 읽는다.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import model as M
import replay
from names import korean

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"
LOG = ROOT / "records" / "predictions.json"
API = os.environ.get("FOOTBALL_API", "https://api.football-data.org/v4")
WAIT = float(os.environ.get("FOOTBALL_WAIT", "6.5"))   # 무료 플랜은 1분에 10번까지

# 보고 싶은 리그만 남겨도 된다.
LEAGUES = {"PL": "프리미어리그", "PD": "라리가", "BL1": "분데스리가", "SA": "세리에 A", "FL1": "리그 1"}
CUPS = {"CL": "챔피언스리그"}    # 일정과 결과만 보여주고 예측은 하지 않는다
LOG_DAYS = 7                      # 이 기간 안에 열릴 경기의 예측을 기록해 둔다


class ApiError(Exception):
    pass


def read_key(wanted="FOOTBALL_DATA_KEY"):
    key = os.environ.get(wanted, "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == wanted:
                key = value.strip().strip("\"'")
    return key


def get(path, key, tries=3):
    req = urllib.request.Request(API + path, headers={"X-Auth-Token": key, "User-Agent": "football-center"})
    for n in range(tries):
        time.sleep(WAIT)
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            if e.code in (400, 401):
                raise ApiError("API 키가 맞지 않아요. 키를 다시 복사해 넣어보세요.")
            if e.code in (403, 404):
                raise ApiError(f"{path} 데이터를 볼 권한이 없거나 주소가 없어요 ({e.code}).")
            problem = f"응답 {e.code}"
            pause = 61 if e.code == 429 else 10
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            problem, pause = str(e), 10
        if n < tries - 1:
            print(f"  {path}: {problem}. 잠시 뒤 다시 해볼게요.")
            time.sleep(pause if WAIT else 0)
    raise ApiError(f"{path}를 받지 못했어요: {problem}")


def team(t):
    short = t.get("shortName") or t.get("name") or "미정"
    return {"name": korean(t.get("name") or "", short), "en": short, "tla": t.get("tla") or short[:3].upper(),
            "crest": t.get("crest") or ""}


def clean(raw):
    """긴 응답에서 화면과 모델에 필요한 것만 남긴다."""
    teams, matches = {}, []
    for m in raw["matches"]:
        h, a = m["homeTeam"], m["awayTeam"]
        if not h.get("id") or not a.get("id"):      # 아직 상대가 정해지지 않은 토너먼트 경기
            continue
        for t in (h, a):
            teams[str(t["id"])] = team(t)
        row = {"id": m["id"], "date": m["utcDate"], "status": m["status"], "md": m.get("matchday"),
               "h": str(h["id"]), "a": str(a["id"])}
        score = m.get("score") or {}
        full = score.get("fullTime") or {}
        if m["status"] in ("FINISHED", "AWARDED") and full.get("home") is not None:
            row["hg"], row["ag"] = full["home"], full["away"]
            pens = score.get("penalties") or {}
            regular = score.get("regularTime") or {}
            if score.get("duration") == "PENALTY_SHOOTOUT" and regular.get("home") is not None:
                extra = score.get("extraTime") or {}
                row["hg"] = regular["home"] + (extra.get("home") or 0)
                row["ag"] = regular["away"] + (extra.get("away") or 0)
                if pens.get("home") is not None:
                    row["pens"] = [pens["home"], pens["away"]]
        matches.append(row)
    names = [t["name"] for t in teams.values()]
    for t in teams.values():                         # 한국어 이름이 겹치면 헷갈리지 않게 영어 이름을 쓴다
        if names.count(t["name"]) > 1:
            t["name"] = t["en"]
    matches.sort(key=lambda m: (m["date"], m["id"]))
    return teams, matches


def table(raw):
    for s in raw.get("standings", []):
        if s.get("type") == "TOTAL":
            return [{"pos": r["position"], "t": str(r["team"]["id"]), "pl": r["playedGames"], "w": r["won"],
                     "d": r["draw"], "l": r["lost"], "gf": r["goalsFor"], "ga": r["goalsAgainst"],
                     "pts": r["points"]} for r in s["table"]]
    return []


def scorers(raw):
    """득점 순위. 도움과 페널티킥은 없을 수 있다."""
    return [{"n": r["player"]["name"], "t": str(r["team"]["id"]), "g": r.get("goals") or 0,
             "a": r.get("assists") or 0, "pk": r.get("penalties") or 0} for r in raw.get("scorers", [])
            if r.get("player") and r.get("team")]


def get_scorers(code, key):
    try:
        return scorers(get(f"/competitions/{code}/scorers?limit=100", key))
    except (ApiError, KeyError, TypeError) as e:      # 득점 순위가 없어도 나머지는 보여준다
        print(f"  득점 순위는 건너뛸게요. {e}")
        return []


def analyse(code, matches, log, now):
    """예측을 붙이고, 경기 전 예측을 기록하고, 끝난 경기를 채점한다."""
    done = [m for m in matches if m["status"] == "FINISHED" and "hg" in m]
    fitted = M.fit(done, now)
    for m in matches:
        key, old = str(m["id"]), log.get(str(m["id"]))
        if "hg" in m:
            if old and m["status"] == "FINISHED":
                old["r"] = M.outcome(m)
                m["pre"] = old["p"]
        elif fitted and m["status"] in ("SCHEDULED", "TIMED") and M.when(m["date"]) > now:
            m["pred"] = M.predict(fitted, m["h"], m["a"])
            if M.when(m["date"]) - now <= timedelta(days=LOG_DAYS):
                # 경기 시작 전까지는 새 예측으로 바꾸고, 시작한 뒤에는 손대지 않는다
                log[key] = {"c": code, "date": m["date"], "p": m["pred"]["p"]}
    power = {}
    if fitted:
        power = {t: {"att": round(fitted["att"][t], 3), "def": round(fitted["def"][t], 3)} for t in fitted["att"]}
    live = M.grade([(v["p"], v["r"]) for v in log.values() if v["c"] == code and "r" in v])
    avg = {"home": round(fitted["home"], 2), "away": round(fitted["away"], 2)} if fitted else None
    return {"power": power, "avg": avg, "backtest": M.backtest(done), "live": live}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def save(leagues, cups, now, sample=False, records=None):
    """모두 준비된 다음 한꺼번에 저장한다. 중간에 실패하면 이전 데이터가 그대로 남는다."""
    if DATA.exists():
        for f in DATA.glob("*.json"):
            f.unlink()
    for code, value in {**leagues, **cups}.items():
        write(DATA / f"{code}.json", value)
    for code, value in (records or {}).items():      # 지난 경기를 누를 때만 받는 큰 파일
        write(DATA / f"{code}-replay.json", value)
    write(DATA / "index.json", {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sample": sample,
                                "leagues": [{"code": c, "name": v["name"]} for c, v in leagues.items()],
                                "cups": [{"code": c, "name": v["name"]} for c, v in cups.items()]})


def main():
    key = read_key()
    if not key:
        sys.exit("API 키가 없어요. .env 파일이나 GitHub Secrets에 FOOTBALL_DATA_KEY를 넣어주세요.")
    os.environ["PITCH_API_KEY"] = read_key("PITCH_API_KEY")
    now = datetime.now(timezone.utc)
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    leagues, cups = {}, {}
    try:
        for code, name in LEAGUES.items():
            print(f"{name} 받는 중")
            teams, matches = clean(get(f"/competitions/{code}/matches", key))
            rows = table(get(f"/competitions/{code}/standings", key))
            leagues[code] = {"name": name, "teams": teams, "matches": matches, "table": rows,
                             "scorers": get_scorers(code, key),
                             **analyse(code, matches, log, now)}
    except ApiError as e:
        sys.exit(f"멈췄어요. {e}")
    for code, name in CUPS.items():
        try:
            print(f"{name} 받는 중")
            teams, matches = clean(get(f"/competitions/{code}/matches", key))
            cups[code] = {"name": name, "teams": teams, "matches": matches}
        except ApiError as e:
            print(f"  {name}은 건너뛸게요. {e}")
    records = replay.add({**leagues, **cups}, ROOT / "records" / "replay", now)
    save(leagues, cups, now, records=records)
    write(LOG, dict(sorted(log.items(), key=lambda kv: (kv[1]["date"], kv[0]))))
    print(f"끝! 리그 {len(leagues)}개, 기록한 예측 {len(log)}개")


if __name__ == "__main__":
    main()
