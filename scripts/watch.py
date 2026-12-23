"""끝난 경기가 '볼 만했는지' 점수를 매긴다. 점수표에는 결과가 드러나지 않는다.

  기회   두 팀의 기대 득점(xG) 합이 클수록 높다
  긴장   한 골 차 이내였던 시간이 길수록 높다
  드라마 동점 골, 역전 골, 막판 골이 나올수록 높다

세 가지를 더한 뒤, 모은 경기 전체에서 몇 번째쯤인지(0~100)로 바꾼다.
"""
from bisect import bisect_left, bisect_right
from math import exp

WEIGHT = {"chance": .4, "tension": .25, "drama": .35}
GOAL, ON_TARGET = 1, 2        # 슈팅 기록의 표시값

# 슈팅 기록 한 줄: [분, 추가시간, 0 홈 | 1 원정, xG×100, 표시값]


def clock(minute, added):
    """전반 추가시간이 후반 초반과 섞이지 않게 줄 세우는 값"""
    return minute + min(added or 0, 20) / 100


def raw(goals, shots):
    """goals: [[분, 추가시간, 0|1], ...]"""
    xg = sum(s[3] for s in shots) / 100
    score, last, close, drama = [0, 0], 0, 0, 0
    for minute, added, side in sorted(goals, key=lambda g: clock(g[0], g[1])):
        now = min(minute, 90)
        if abs(score[0] - score[1]) <= 1:
            close += max(0, now - last)
        last = max(last, now)
        before = score[side] - score[1 - side]
        score[side] += 1
        late = 1 + (minute >= 75) + (minute >= 88)          # 막판일수록 크게 본다
        if before == -1:
            drama += .3 * late                               # 동점 골
        elif before == 0:
            behind = sum(g[2] != side for g in goals if clock(g[0], g[1]) < clock(minute, added))
            drama += (.3 if behind else .1) * late           # 다시 앞서는 골 | 선제골
        elif before == -2:
            drama += .1 * late                               # 추격 골
    if abs(score[0] - score[1]) <= 1:
        close += 90 - last
    parts = {"chance": 1 - exp(-xg / 2.5), "tension": close / 90, "drama": 1 - exp(-drama)}
    return sum(WEIGHT[k] * v for k, v in parts.items())


def percentiles(values):
    """{경기: 점수}를 0~100 순위로 바꾼다. 가장 볼 만한 경기가 100에 가깝다."""
    order = sorted(values.values())
    return {k: round(100 * (bisect_left(order, v) + bisect_right(order, v)) / 2 / len(order)) for k, v in values.items()}
