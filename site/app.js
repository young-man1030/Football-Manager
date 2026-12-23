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

let index, L, cups = [], me, games = [], picked = null, tab = 'next', count = 8, turn = 0;

const T = id => L.teams[id] || cups.map(c => c.teams[id]).find(Boolean) || { name: '미정', tla: '-' };
const crest = id => { const u = T(id).crest; return /^https:\/\//.test(u || '') ? `<img class="crest" src="${esc(u)}" alt="" loading="lazy" onerror="this.remove()">` : ''; };
const name = id => crest(id) + esc(T(id).name);
const done = g => 'hg' in g;
const mine = g => g.h === me ? [g.hg, g.ag] : [g.ag, g.hg];
const result = g => { const [f, a] = mine(g); return f > a ? 'W' : f < a ? 'L' : 'D'; };
const time = g => g.status === 'SCHEDULED' ? '시간 미정' : clock.format(new Date(g.date));

function hero() {
  const g = picked;
  if (!g) {
    $('when').textContent = ''; $('versus').innerHTML = name(me); $('detail').innerHTML = '';
    $('pitch').hidden = true; $('detail').innerHTML = '<p class="none" style="grid-column:1/-1">예정된 경기가 아직 없어요. 새 일정이 나오면 여기에 보여줄게요.</p>';
    return;
  }
  const d = new Date(g.date), n = daysLeft(d);
  $('when').textContent = [day.format(d), time(g), g.cup || (g.md ? `${g.md}라운드` : ''), STATUS[g.status] || (n > 0 ? `D-${n}` : n === 0 ? '오늘' : '')].filter(Boolean).join(' · ');
  $('versus').innerHTML = `${name(g.h)} vs ${name(g.a)}`;
  const p = g.pred;
  $('pitch').hidden = !p;
  if (!p) { $('detail').innerHTML = `<p class="none" style="grid-column:1/-1">${g.cup ? '다른 리그 팀끼리는 실력을 비교할 기준이 달라서 컵 대회는 예측하지 않아요.' : '아직 예측할 수 없는 경기예요.'}</p>`; return; }
  const best = p.p.indexOf(Math.max(...p.p)), who = [`${T(g.h).name} 승`, '무승부', `${T(g.a).name} 승`];
  $('pitch').innerHTML = '<svg viewBox="0 0 100 60" preserveAspectRatio="none" fill="none" stroke="#fff" stroke-width="2"><path d="M0 14H15V46H0M100 14H85V46H100M0 23H5V37H0M100 23H95V37H100" vector-effect="non-scaling-stroke"/><ellipse cx="50" cy="30" rx="9" ry="15" vector-effect="non-scaling-stroke"/></svg>'
    + p.p.map((x, i) => `<div class="${i === best ? 'best' : ''}" style="flex-grow:${Math.max(x, .17)}"><b>${pct(x)}</b>${esc(who[i])}</div>`).join('');
  const P = L.power, side = (id, o) => {
    const a = P[id]?.att ?? 1, b = P[o]?.def ?? 1;
    return `${esc(T(id).name)}: 공격은 리그 평균 ${than(a)}, 상대 수비는 평균 ${than(2 - b)}`;
  };
  $('detail').innerHTML = `<p><b>예상 득점</b>${p.xg[0].toFixed(1)} : ${p.xg[1].toFixed(1)}</p>
    <p><b>가장 그럴듯한 점수</b>${p.top.map(t => `${t[0]}:${t[1]} (${pct(t[2])})`).join(', ')}</p>
    <p><b>이렇게 본 이유</b>${side(g.h, g.a)}<br>${side(g.a, g.h)}</p>
    ${p.few ? '<p><b>참고만 하세요</b>치른 경기가 적어서 숫자가 크게 바뀔 수 있어요.</p>' : ''}`;
}
const than = x => word(x).replace('비슷함', '수준').replace(/^(\d+%)/, '대비 $1');
const word = x => { const d = Math.round((x - 1) * 100); return Math.abs(d) < 5 ? '비슷함' : d > 0 ? `${d}% 강함` : `${-d}% 약함`; };

function form() {
  const past = games.filter(g => done(g) && !g.cup), last = games.filter(done).slice(-5);
  $('form').innerHTML = last.length ? last.map(g => { const r = result(g); return `<span class="${r}"><b>${{ W: '승', D: '무', L: '패' }[r]}</b>${mine(g).join(':')}<br>${esc(T(g.h === me ? g.a : g.h).tla)}</span>`; }).join('') : '<p class="soft">아직 치른 경기가 없어요.</p>';
  const row = (label, gs) => {
    const c = { W: 0, D: 0, L: 0 }; let f = 0, a = 0;
    gs.forEach(g => { c[result(g)]++; const s = mine(g); f += s[0]; a += s[1]; });
    const avg = x => gs.length ? (x / gs.length).toFixed(1) : '-';
    return `<tr><td>${label}</td><td>${c.W}승 ${c.D}무 ${c.L}패</td><td>${avg(f)}</td><td>${avg(a)}</td></tr>`;
  };
  $('split').innerHTML = `<thead><tr><th>리그 경기</th><th>성적</th><th>평균 득점</th><th>평균 실점</th></tr></thead><tbody>${row('홈', past.filter(g => g.h === me))}${row('원정', past.filter(g => g.a === me))}${row('전체', past)}</tbody>`;
  const s = L.power[me], bar = (t, x) => `<div class="bar"><p><span>${t}</span><span>${word(x).replace('비슷함', '평균 수준')}</span></p><i style="--w:${Math.max(3, Math.min(100, x * 50))}%"></i></div>`;
  $('power').innerHTML = s ? bar('공격', s.att) + bar('수비', 2 - s.def) : '<p class="soft">경기 결과가 쌓이면 보여줄게요.</p>';
}

function list() {
  const next = games.filter(g => !done(g) && g.status !== 'CANCELLED' && (g.status === 'POSTPONED' || new Date(g.date) > Date.now() - 3 * 36e5)), past = games.filter(done).reverse();
  const all = tab === 'next' ? next : past;
  $('tabNext').setAttribute('aria-pressed', tab === 'next'); $('tabPast').setAttribute('aria-pressed', tab === 'past');
  $('listHint').textContent = !all.length ? '보여줄 경기가 없어요.' : tab === 'next' ? '경기를 누르면 위에서 예측을 볼 수 있어요.' : '경기 전에 기록해 둔 예측이 있으면 맞았는지도 보여줘요.';
  $('list').innerHTML = all.slice(0, count).map(g => {
    const d = new Date(g.date), left = `<span>${day.format(d)}<small>${done(g) ? '' : STATUS[g.status] || time(g)}</small></span>`;
    const mid = s => `<span>${name(g.h)} <strong>${s}</strong> ${name(g.a)}<small>${esc(g.cup || L.name)}${g.md ? ` ${g.md}라운드` : ''}${g.pens ? ` · 승부차기 ${g.pens.join(':')}` : ''}</small></span>`;
    if (!done(g)) return `<button class="game" data-id="${g.id}" aria-current="${g === picked}">${left}${mid('vs')}<span class="r">${g.pred ? `승 ${pct(g.pred.p[g.h === me ? 0 : 2])}` : ''}</span></button>`;
    const r = g.hg > g.ag ? 0 : g.hg === g.ag ? 1 : 2, hit = g.pre && g.pre.indexOf(Math.max(...g.pre)) === r;
    return `<div class="game">${left}${mid(`${g.hg}:${g.ag}`)}<span class="r">${{ W: '승', D: '무', L: '패' }[result(g)]}${g.pre ? `<small>${hit ? '예측 적중' : '예측 빗나감'}</small>` : ''}</span></div>`;
  }).join('');
  $('more').hidden = all.length <= count;
  $('ics').hidden = !next.some(g => g.status === 'TIMED');
}

function table() {
  $('table').innerHTML = `<thead><tr><th>순위</th><th>팀</th><th>경기</th><th class="opt">승</th><th class="opt">무</th><th class="opt">패</th><th>득실</th><th>승점</th></tr></thead><tbody>${L.table.map(r => { const d = r.gf - r.ga; return `<tr class="${r.t === me ? 'me' : ''}"><td>${r.pos}</td><td>${name(r.t)}</td><td>${r.pl}</td><td class="opt">${r.w}</td><td class="opt">${r.d}</td><td class="opt">${r.l}</td><td>${d > 0 ? '+' : ''}${d}</td><td><b>${r.pts}</b></td></tr>`; }).join('')}</tbody>`;
}

function score() {
  const b = L.backtest, v = L.live;
  if (!b.model.n) { $('score').innerHTML = '<p>팀마다 5경기 이상 치르면 검증 결과를 보여줄게요.</p>'; return; }
  const gap = b.plain.brier - b.model.brier;
  $('score').innerHTML = `<p>과거로 돌아가 <b>그날까지의 결과만 보고</b> ${esc(L.name)} ${b.model.n}경기를 예측해 봤어요.</p>
    <div class="num"><p><b>${pct(b.model.hit)}</b>모델 적중률</p><p><b>${pct(b.home.hit)}</b>무조건 홈 승으로 찍었을 때</p></div>
    <p>확률의 정확도(브라이어 점수, 낮을수록 좋음)는 모델 ${b.model.brier.toFixed(3)}, 리그 평균 확률만 쓴 경우 ${b.plain.brier.toFixed(3)}이에요. ${gap > .01 ? '모델이 더 정확했어요.' : gap < -.01 ? '모델이 더 부정확했어요.' : '거의 차이가 없어요.'}</p>
    <p><b>실전 기록:</b> ${v.n ? `경기 전에 저장한 예측 ${v.n}개 중 ${Math.round(v.hit * v.n)}개 적중 (${pct(v.hit)})` : '아직 채점할 경기가 없어요. 경기 전 예측을 저장했다가 끝나면 채점해요.'}</p>
    <p class="soft">경기 결과만으로 계산해서 부상, 선발 명단, 감독 교체는 반영하지 못해요.</p>`;
}

function calendar() {
  const z = d => d.toISOString().replace(/[-:]|\.\d{3}/g, ''), text = s => String(s).replace(/[\\,;]/g, '\\$&');
  const ev = games.filter(g => !done(g) && g.status === 'TIMED').map(g => { const d = new Date(g.date); return ['BEGIN:VEVENT', `UID:${g.id}@football-center`, `DTSTAMP:${z(new Date())}`, `DTSTART:${z(d)}`, `DTEND:${z(new Date(+d + 2 * 36e5))}`, `SUMMARY:${text(`${T(g.h).name} vs ${T(g.a).name}`)}`, `DESCRIPTION:${text(g.cup || L.name)}`, 'END:VEVENT'].join('\r\n'); });
  const url = URL.createObjectURL(new Blob([['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//football-center//KO', ...ev, 'END:VCALENDAR', ''].join('\r\n')], { type: 'text/calendar' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: `${T(me).name} 일정.ics` });
  a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
}

function showTeam(id) {
  me = id; count = 8; tab = 'next'; memory.set('team-' + L.code, id);
  games = [...L.matches, ...cups.flatMap(c => c.matches.map(m => ({ ...m, cup: c.name })))].filter(g => g.h === id || g.a === id).sort((a, b) => a.date < b.date ? -1 : 1);
  picked = games.find(g => !done(g) && ['SCHEDULED', 'TIMED', 'IN_PLAY', 'PAUSED'].includes(g.status) && new Date(g.date) > Date.now() - 3 * 36e5) || null;
  document.title = `${T(id).name} 경기 센터`;
  hero(); form(); list(); table(); score();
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
$('tabNext').onclick = () => { tab = 'next'; count = 8; list(); };
$('tabPast').onclick = () => { tab = 'past'; count = 8; list(); };
$('more').onclick = () => { count += 10; list(); };
$('ics').onclick = calendar;
$('list').onclick = e => {
  const b = e.target.closest('button.game'); if (!b) return;
  picked = games.find(g => String(g.id) === b.dataset.id); hero(); list();
  $('hero').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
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
