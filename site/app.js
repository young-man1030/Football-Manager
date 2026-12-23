// site/data 의 JSON을 읽어 화면을 그린다. API 키는 여기에 절대 넣지 않는다 (누구나 볼 수 있는 파일이다).
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const pct = x => Math.round(x * 100) + '%';
const load = f => fetch(`data/${f}.json`, { cache: 'no-cache' }).then(r => { if (!r.ok) throw Error(f); return r.json(); });
const memory = {
  get(k) { try { return localStorage.getItem('fc-' + k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem('fc-' + k, v); } catch { /* 저장이 막힌 브라우저 */ } },
};
const fmt = o => new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', ...o });
const day = fmt({ month: 'long', day: 'numeric', weekday: 'short' }), clock = fmt({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const ymd = d => fmt({ year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);
const daysLeft = d => Math.round((Date.parse(ymd(d).replace(/\. ?/g, '-').slice(0, 10)) - Date.parse(ymd(new Date()).replace(/\. ?/g, '-').slice(0, 10))) / 864e5);
const STATUS = { IN_PLAY: '진행 중', PAUSED: '하프타임', SUSPENDED: '중단', POSTPONED: '연기', CANCELLED: '취소' };

let index, L, cups = [], me, games = [], picked = null, tab = 'next', count = 5, allRows = false, goalTab = 'all', turn = 0;

const T = id => L.teams[id] || cups.map(c => c.teams[id]).find(Boolean) || { name: '미정', tla: '-' };
const crest = id => { const u = T(id).crest; return /^https:\/\//.test(u || '') ? `<img class="crest" src="${esc(u)}" alt="" loading="lazy" onerror="this.remove()">` : ''; };
const logo = id => `<div class="logo">${crest(id) || `<span>${esc(T(id).tla)}</span>`}</div>`;
const done = g => 'hg' in g;
const mine = g => g.h === me ? [g.hg, g.ag] : [g.ag, g.hg];
const result = g => { const [f, a] = mine(g); return f > a ? 'W' : f < a ? 'L' : 'D'; };
const WDL = { W: '승', D: '무', L: '패' };
const time = g => g.status === 'SCHEDULED' ? '시간 미정' : clock.format(new Date(g.date));
const level = x => { const d = Math.round((x - 1) * 100); return Math.abs(d) < 5 ? '리그 평균 수준' : `리그 평균보다 ${Math.abs(d)}% ${d > 0 ? '강함' : '약함'}`; };

// 순위표 구역. 유럽 대항전 자리는 대회 성적에 따라 늘 수 있어서 기본 배정만 표시한다.
const ZONES = { PL: [4, 0, 3], PD: [4, 0, 3], SA: [4, 0, 3], BL1: [4, 1, 2], FL1: [3, 1, 2] };
const zone = (pos, n) => { const z = ZONES[L.code]; if (!z) return ''; return pos <= z[0] ? 'ucl' : pos > n - z[2] ? 'down' : pos > n - z[2] - z[1] ? 'po' : ''; };

// 두 팀을 나란히 비교한다. 같은 리그 팀끼리만 가능하다.
function compare(g) {
  const row = id => L.table.find(r => r.t === id), A = row(g.h), B = row(g.a);
  if (g.cup || !A || !B || !A.pl || !B.pl) return '';
  const last = id => `<span class="dots">${L.matches.filter(m => done(m) && (m.h === id || m.a === id)).slice(-5).map(m => {
    const d = (m.hg - m.ag) * (m.h === id ? 1 : -1), r = d > 0 ? 'W' : d < 0 ? 'L' : 'D'; return `<i class="${r}">${WDL[r]}</i>`; }).join('')}</span>`;
  const line = (a, t, b) => `<p><b>${a}</b><span>${t}</span><b>${b}</b></p>`, per = (r, k) => (r[k] / r.pl).toFixed(1);
  const met = L.matches.filter(m => done(m) && [m.h, m.a].includes(g.h) && [m.h, m.a].includes(g.a)).pop();
  return `<div class="cmp">${line(`${A.pos}위`, '순위', `${B.pos}위`)}<p>${last(g.h)}<span>리그 최근 5경기</span>${last(g.a)}</p>
    ${line(per(A, 'gf'), '경기당 득점', per(B, 'gf'))}${line(per(A, 'ga'), '경기당 실점', per(B, 'ga'))}
    ${met ? line(met.h === g.h ? met.hg : met.ag, '지난 맞대결', met.h === g.h ? met.ag : met.hg) : ''}</div>`;
}

function hero() {
  const g = picked;
  if (!g) { $('hero').innerHTML = '<p class="empty">예정된 경기가 아직 없어요.<br>새 일정이 나오면 여기에 보여줄게요.</p>'; return; }
  const d = new Date(g.date), n = daysLeft(d);
  const left = STATUS[g.status] || (n > 0 ? `D-${n}` : n === 0 ? '오늘' : '');
  let html = `<p class="meta">${esc(g.cup || L.name)}${g.md ? ` ${g.md}라운드` : ''}</p>
    <div class="duel"><div>${logo(g.h)}<h2>${esc(T(g.h).name)}</h2></div>
    <div class="mid"><b>${time(g)}</b><span class="soft">${day.format(d)}${left ? `<br>${left}` : ''}</span></div>
    <div>${logo(g.a)}<h2>${esc(T(g.a).name)}</h2></div></div>`;
  const p = g.pred;
  if (!p) html += `<p class="empty">${g.cup ? '컵 대회는 리그가 다른 팀끼리 만나서 예측하지 않아요.' : '아직 예측할 수 없는 경기예요.'}</p>`;
  else {
    const side = i => i === 1 ? '' : (i === 0) === (g.h === me) ? 'me' : 'opp';
    const why = (id, o) => `<p><b>${esc(T(id).name)}</b> 공격은 ${level(L.power[id]?.att ?? 1)}, 상대 수비는 ${level(2 - (L.power[o]?.def ?? 1))}</p>`;
    html += `<div class="odds">${p.p.map((x, i) => `<p class="${side(i)}"><b>${pct(x)}</b>${['홈 승', '무승부', '원정 승'][i]}</p>`).join('')}</div>
      <div class="split" aria-hidden="true">${p.p.map((x, i) => `<i class="${side(i)}" style="flex:${x} 0 0"></i>`).join('')}</div>
      <div class="facts"><p><span>예상 득점</span><b>${p.xg.map(x => x.toFixed(1)).join(' : ')}</b></p><p><span>유력한 점수</span><b>${p.top.map(t => `${t[0]}:${t[1]}`).join(', ')}</b></p></div>
      ${compare(g)}
      <details><summary>왜 이렇게 예측했나요?</summary>${why(g.h, g.a)}${why(g.a, g.h)}${p.few ? '<p>치른 경기가 적어서 아직 참고용이에요.</p>' : ''}</details>`;
  }
  $('hero').innerHTML = html;
}

function form() {
  const past = games.filter(g => done(g) && !g.cup), last = games.filter(done).slice(-5);
  $('form').innerHTML = last.map(g => { const r = result(g); return `<div><span class="b ${r}">${WDL[r]}</span><b>${mine(g).join(':')}</b>${esc(T(g.h === me ? g.a : g.h).tla)}</div>`; }).join('');
  if (!past.length) { $('stats').innerHTML = '<p>아직 치른 리그 경기가 없어요.</p>'; return; }
  const wdl = gs => { const c = { W: 0, D: 0, L: 0 }; gs.forEach(g => c[result(g)]++); return `${c.W}승 ${c.D}무 ${c.L}패`; };
  const avg = i => (past.reduce((s, g) => s + mine(g)[i], 0) / past.length).toFixed(1), s = L.power[me];
  const rows = [['홈', wdl(past.filter(g => g.h === me))], ['원정', wdl(past.filter(g => g.a === me))], ['경기당 득점 · 실점', `${avg(0)} · ${avg(1)}`]];
  if (s) rows.push(['공격', level(s.att)], ['수비', level(2 - s.def)]);
  $('stats').innerHTML = rows.map(([a, b]) => `<p><span>${a}</span><b>${b}</b></p>`).join('');
}

function list() {
  const next = games.filter(g => !done(g) && g.status !== 'CANCELLED' && (g.status === 'POSTPONED' || new Date(g.date) > Date.now() - 3 * 36e5)), past = games.filter(done).reverse();
  const all = tab === 'next' ? next : past;
  $('tabNext').setAttribute('aria-pressed', tab === 'next'); $('tabPast').setAttribute('aria-pressed', tab === 'past');
  $('list').innerHTML = all.slice(0, count).map(g => {
    const home = g.h === me, o = home ? g.a : g.h;
    const left = `<span>${day.format(new Date(g.date))}<small>${done(g) ? '' : STATUS[g.status] || time(g)}</small></span>`;
    const mid = `<span class="vs">${crest(o)}<span>${esc(T(o).name)}<small>${home ? '홈' : '원정'}${g.cup ? ` · ${esc(g.cup)}` : ''}${g.pens ? ` · 승부차기 ${(home ? g.pens : [...g.pens].reverse()).join(':')}` : ''}</small></span></span>`;
    if (!done(g)) return `<button class="game" data-id="${g.id}" aria-current="${g === picked}">${left}${mid}<span class="r">${g.pred ? `${pct(g.pred.p[home ? 0 : 2])}<small>승리 확률</small>` : ''}</span></button>`;
    const r = g.hg > g.ag ? 0 : g.hg === g.ag ? 1 : 2, hit = g.pre && g.pre.indexOf(Math.max(...g.pre)) === r;
    return `<div class="game">${left}${mid}<span class="r">${mine(g).join(':')} ${WDL[result(g)]}${g.pre ? `<small>${hit ? '예측 적중' : '예측 빗나감'}</small>` : ''}</span></div>`;
  }).join('') || '<p class="empty">보여줄 경기가 없어요.</p>';
  $('more').hidden = all.length <= count;
  $('ics').hidden = tab !== 'next' || !next.some(g => g.status === 'TIMED');
}

function table() {
  const n = L.table.length, i = Math.max(0, L.table.findIndex(r => r.t === me)), from = Math.max(0, Math.min(i - 2, n - 5));
  const rows = allRows ? L.table : L.table.slice(from, from + 5);
  $('table').innerHTML = `<thead><tr><th></th><th>팀</th><th>경기</th><th>득실</th><th>승점</th></tr></thead><tbody>${rows.map(r => { const d = r.gf - r.ga; return `<tr class="${r.t === me ? 'me' : ''}"><td class="z ${zone(r.pos, n)}">${r.pos}</td><td><div>${crest(r.t)}${esc(T(r.t).name)}</div></td><td>${r.pl}</td><td>${d > 0 ? '+' : ''}${d}</td><td>${r.pts}</td></tr>`; }).join('')}</tbody>`;
  $('all').textContent = allRows ? '접기' : '전체 순위 보기'; $('all').hidden = n <= 5;
  $('zones').innerHTML = [['ucl', '챔피언스리그'], ['po', '강등 플레이오프'], ['down', '강등']].filter(([z]) => rows.some(r => zone(r.pos, n) === z)).map(([z, t]) => `<span class="${z}">${t}</span>`).join('');
}

function goals() {
  const all = L.scorers || [], own = all.filter(p => p.t === me);
  $('goalBox').hidden = !all.length;
  $('gAll').setAttribute('aria-pressed', goalTab === 'all'); $('gMine').setAttribute('aria-pressed', goalTab === 'mine');
  const rows = (goalTab === 'all' ? all : own).slice(0, 5);
  $('goals').innerHTML = rows.length ? `<thead><tr><th></th><th>선수</th><th>도움</th><th>골</th></tr></thead><tbody>${rows.map(p => `<tr class="${goalTab === 'all' && p.t === me ? 'me' : ''}"><td>${1 + all.filter(q => q.g > p.g).length}</td><td><div>${crest(p.t)}<span>${esc(p.n)}${p.pk ? `<small>페널티킥 ${p.pk}골 포함</small>` : ''}</span></div></td><td>${p.a}</td><td>${p.g}</td></tr>`).join('')}</tbody>` : '<tbody><tr><td class="soft">순위 안에 든 선수가 없어요.</td></tr></tbody>';
}

function score() {
  const b = L.backtest, v = L.live;
  if (!b.model.n) { $('score').innerHTML = '<p class="soft">팀마다 5경기 이상 치르면 보여줄게요.</p>'; return; }
  const gap = b.plain.brier - b.model.brier;
  const bar = (t, x, c) => `<div class="rate"><p><span>${t}</span><b>${pct(x)}</b></p><i style="--w:${x * 100}%;--c:var(--${c})"></i></div>`;
  $('score').innerHTML = bar('모델 적중률', b.model.hit, 'me') + bar('무조건 홈 승으로 찍기', b.home.hit, 'mute')
    + (v.n ? bar(`실전 적중률 (${v.n}경기)`, v.hit, 'me') : '')
    + `<p class="soft">${esc(L.name)} ${b.model.n}경기를 그날까지의 결과만 보고 다시 예측한 성적이에요.${v.n ? '' : ' 실전 기록은 저장해 둔 예측의 경기가 끝나면 쌓여요.'}</p>
    <details><summary>자세히</summary><p>브라이어 점수(확률이 빗나간 정도, 낮을수록 좋음)는 모델 ${b.model.brier.toFixed(3)}, 리그 평균 확률만 쓴 경우 ${b.plain.brier.toFixed(3)}이에요. ${gap > .01 ? '모델이 더 정확했어요.' : gap < -.01 ? '모델이 더 부정확했어요.' : '거의 차이가 없어요.'}</p><p>경기 결과만으로 계산해서 부상, 선발 명단, 감독 교체는 반영하지 못해요.</p></details>`;
}

function calendar() {
  const z = d => d.toISOString().replace(/[-:]|\.\d{3}/g, ''), text = s => String(s).replace(/[\\,;]/g, '\\$&');
  const ev = games.filter(g => !done(g) && g.status === 'TIMED').map(g => { const d = new Date(g.date); return ['BEGIN:VEVENT', `UID:${g.id}@football-center`, `DTSTAMP:${z(new Date())}`, `DTSTART:${z(d)}`, `DTEND:${z(new Date(+d + 2 * 36e5))}`, `SUMMARY:${text(`${T(g.h).name} vs ${T(g.a).name}`)}`, `DESCRIPTION:${text(g.cup || L.name)}`, 'END:VEVENT'].join('\r\n'); });
  const url = URL.createObjectURL(new Blob([['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//football-center//KO', ...ev, 'END:VCALENDAR', ''].join('\r\n')], { type: 'text/calendar' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: `${T(me).name} 일정.ics` });
  a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
}

function showTeam(id) {
  me = id; count = 5; tab = 'next'; allRows = false; memory.set('team-' + L.code, id);
  games = [...L.matches, ...cups.flatMap(c => c.matches.map(m => ({ ...m, cup: c.name })))].filter(g => g.h === id || g.a === id).sort((a, b) => a.date < b.date ? -1 : 1);
  picked = games.find(g => !done(g) && ['SCHEDULED', 'TIMED', 'IN_PLAY', 'PAUSED'].includes(g.status) && new Date(g.date) > Date.now() - 3 * 36e5) || null;
  document.title = `${T(id).name} 경기 센터`;
  hero(); form(); list(); table(); goals(); score();
}

async function showLeague(code) {
  const my = ++turn, data = await load(code);
  if (my !== turn) return;             // 그사이 다른 리그를 골랐으면 버린다
  L = { ...data, code }; memory.set('league', code); $('league').value = code;
  const ids = Object.keys(L.teams).sort((a, b) => T(a).name.localeCompare(T(b).name, 'ko'));
  $('team').innerHTML = ids.map(i => `<option value="${esc(i)}">${esc(T(i).name)}</option>`).join('');
  const old = memory.get('team-' + code), id = L.teams[old] ? old : L.table[0]?.t || ids[0];
  $('team').value = id; showTeam(id);
}

const fail = () => { $('notice').hidden = false; $('notice').textContent = '데이터를 불러오지 못했어요. 잠시 뒤 새로고침해 주세요.'; };
$('league').onchange = e => showLeague(e.target.value).catch(fail);
$('team').onchange = e => showTeam(e.target.value);
$('tabNext').onclick = () => { tab = 'next'; count = 5; list(); };
$('tabPast').onclick = () => { tab = 'past'; count = 5; list(); };
$('more').onclick = () => { count += 10; list(); };
$('ics').onclick = calendar;
$('gAll').onclick = () => { goalTab = 'all'; goals(); };
$('gMine').onclick = () => { goalTab = 'mine'; goals(); };
$('all').onclick = () => { allRows = !allRows; table(); };
$('list').onclick = e => {
  const b = e.target.closest('button.game'); if (!b) return;
  picked = games.find(g => String(g.id) === b.dataset.id); hero(); list();
  scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
};

(async () => {
  index = await load('index');
  if (index.sample) { $('notice').hidden = false; $('notice').textContent = '예시 화면이에요. 팀과 결과는 모두 지어낸 것이고, API 키를 넣으면 실제 경기로 바뀌어요.'; }
  $('updated').textContent = `데이터 업데이트: ${day.format(new Date(index.updated))} ${clock.format(new Date(index.updated))}`;
  $('league').innerHTML = index.leagues.map(l => `<option value="${esc(l.code)}">${esc(l.name)}</option>`).join('');
  cups = (await Promise.all(index.cups.map(c => load(c.code).catch(() => null)))).filter(Boolean);
  const old = memory.get('league');
  await showLeague(index.leagues.some(l => l.code === old) ? old : index.leagues[0].code);
})().catch(fail);
