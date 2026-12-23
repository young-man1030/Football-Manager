# 내 팀 경기 센터

유럽 축구 팀을 하나 고르면 일정, 결과, 순위와 다음 경기 예측을 보여주는 웹앱이에요.

- **대회:** 프리미어리그, 라리가, 분데스리가, 세리에 A, 리그 1, 챔피언스리그(일정과 결과만)
- **예측:** 경기 결과로 팀별 공격력과 수비력을 구하고, 포아송 분포로 승·무·패 확률을 계산해요
- **비교:** 다음 상대와 순위, 최근 5경기, 득실점을 나란히 보여주고 득점 순위도 볼 수 있어요
- **다시보기:** 지난 경기마다 볼 가치 점수, 경기 흐름, 슈팅을 보여주고 최근 결과를 숨길 수 있어요 (PitchAPI)
- **검증:** 과거 경기로 돌려본 성적과, 경기 전에 저장해 둔 예측의 실제 적중률을 함께 보여줘요

## 어떻게 돌아가나

```
GitHub Actions (3시간마다)
  → scripts/update.py  football-data.org에서 데이터 받기
  → scripts/model.py   예측 계산
  → records/           경기 전 예측을 저장하고, 끝나면 채점
  → GitHub Pages       site/ 를 웹으로 공개
```

서버도, 설치할 패키지도 없어요. Python 기본 기능과 HTML, CSS, JavaScript만 써요.

## GitHub에 올리기

1. **공개(Public)** 저장소를 만들어요. 무료 계정에서 Pages를 쓰려면 공개여야 해요.
2. **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `FOOTBALL_DATA_KEY`
   - Secret: football-data.org에서 받은 키
   - 경기 흐름을 보려면 `PITCH_API_KEY`(pitchapi.dev)도 넣어요. 없으면 이 기능만 빠져요
3. **Settings → Pages → Source**를 **GitHub Actions**로 바꿔요.
4. 이 폴더의 파일을 `main` 브랜치에 올려요. 숨김 폴더 `.github`도 꼭 포함해야 해요.
5. **Actions** 탭에서 초록색 체크가 뜨면 `https://내아이디.github.io/저장소이름/` 으로 열어요.

## 내 컴퓨터에서 보기

```
python run.py
```

키가 없으면 지어낸 예시 데이터로 열려요. 실제 데이터를 보려면 `.env.example`을 복사해 이름을 `.env`로 바꾸고 키를 넣으세요.

## 고치고 싶을 때

| 바꿀 것 | 파일 |
|---|---|
| 보여줄 리그 | `scripts/update.py`의 `LEAGUES` |
| 팀 한국어 이름 | `scripts/names.py` |
| 최근 경기를 얼마나 중요하게 볼지 | `scripts/model.py`의 `HALF_LIFE` |
| 색과 글꼴 | `site/style.css` |

모델을 고친 뒤에는 `python -m unittest discover tests`로 확인하세요.

## 주의

- **API 키를 코드나 채팅, GitHub에 적지 마세요.** 키는 GitHub Secrets나 `.env`에만 넣어요.
- 무료 플랜은 1분에 10번까지 부를 수 있고, 점수가 늦게 반영돼요.
- 부상, 선발 명단, 감독 교체는 예측에 들어가지 않아요.

Football data provided by the Football-Data.org API.
