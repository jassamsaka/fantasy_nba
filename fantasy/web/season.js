import { $, core, main, load, page, state, teams, teamName, teamOptions, esc, select, pills, onPills, table } from './site.js'

const D = await load('season'), keep = {}, f = { span: 'season', week: D.now, cat: core.cats[0] }
const nth = n => n + (n % 100 >= 10 && n % 100 <= 20 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] ?? 'th')
const weeks = Object.keys(D.weeks).map(Number)

function league() {
  const W = f.span === 'week' ? D.weeks[f.week] : null, rows = W ? W.rows : D.season, n = rows.length
  const tone = p => p <= n / 3 ? 'hi' : p > n * 2 / 3 ? 'lo' : ''
  $('#pick-week').hidden = !W
  $('#back').disabled = f.week <= weeks[0]; $('#next').disabled = f.week >= weeks.at(-1); $('#week').value = f.week
  table($('#league'), { keep, first: 'Team', label: 'League table', words: ['Best first', 'Worst first'], cols: [['all', 'Overall'], ...core.cats.map(c => [c, c])],
    rows: rows.map(([t, avg, place, ...v]) => { const x = teams.get(t); return { id: x.star, nba: x.nba, name: x.name, me: t === state.me, sub: esc(W ? W.sub[t] ?? '' : D.record[t]),
      c: { all: [-avg, avg.toFixed(1), '', tone(place)], ...Object.fromEntries(core.cats.map((c, i) => [c, [-v[i][1], v[i][0], nth(v[i][1]), tone(v[i][1])]])) } } }) })
  $('#about').innerHTML = (W ? W.coming ? `<b>Forecast</b> for week ${f.week}, from today’s rosters and the games on the schedule. ` : `Week ${f.week} totals. ` : 'Season totals. ') +
    'Overall is the average place over the nine categories. Blue is the top third of the league, orange the bottom third.' + (D.live && (!W || D.live === f.week) ? ` Week ${D.live} is still being played.` : '')
}

function trend() {
  const i = core.cats.indexOf(f.cat) + 3, done = weeks.filter(w => !D.weeks[w].coming && w !== D.live), v = x => parseFloat(x[i][0].replace(/[,%]/g, ''))
  const mine = done.map(w => v(D.weeks[w].rows.find(r => r[0] === state.me))), mid = done.map(w => { const s = D.weeks[w].rows.map(v).sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2 })
  const lo = Math.min(...mine, ...mid), hi = Math.max(...mine, ...mid), X = k => 40 + 700 * k / Math.max(done.length - 1, 1), Y = n => 170 - 130 * (n - lo) / ((hi - lo) || 1), unit = f.cat.endsWith('%') ? '%' : ''
  const line = (a, c, dash) => `<polyline points="${a.map((n, k) => `${X(k)},${Y(n)}`).join(' ')}" fill="none" stroke="${c}" stroke-width="3" ${dash ? 'stroke-dasharray="3 6"' : ''}/>` + a.map((n, k) => `<circle cx="${X(k)}" cy="${Y(n)}" r="5" fill="${c}"><title>Week ${done[k]}: ${n}${unit}</title></circle>`).join('')
  $('#trend').innerHTML = `<svg class="trend" viewBox="0 0 780 205" role="img" aria-label="Weekly ${f.cat}">${line(mid, '#8a8984', true)}${line(mine, '#3b82f6')}${mine.map((n, k) => `<text x="${X(k)}" y="${Y(n) - 11}" text-anchor="middle">${n}${unit}</text><text x="${X(k)}" y="200" text-anchor="middle">Week ${done[k]}</text>`).join('')}</svg>
    <p class="note">Blue is ${esc(teamName(state.me))}, the dotted line is the middle of the league.</p>`
}

await page(async () => {
  main.innerHTML = `${D.teams[state.me].profile}<h1>League table</h1><div class="ctl">${pills([['season', 'Season'], ['week', 'Weekly']], f.span, 'span', 'Show')}
    <span id="pick-week" class="ctl" style="margin:0;align-items:center;gap:.375rem"><button type="button" class="btn icon" id="back" aria-label="Previous week">‹</button><select id="week" aria-label="Week">${weeks.map(w =>
      `<option value="${w}">Week ${w}${{ [D.now - 1]: ', last week', [D.now]: ', this week', [D.now + 1]: ', next week' }[w] ?? ''}</option>`).join('')}</select><button type="button" class="btn icon" id="next" aria-label="Next week">›</button></span></div>
    <div id="league"></div><p class="note" id="about"></p>
    <div class="head"><h2>Categories</h2>${select('Team', teamOptions(), state.me, 'cat-team')}</div><p class="note">Weeks won, lost and tied in each category, strongest first. The corner shows the place in the league.</p><div id="cats"></div>
    <div class="head"><h2>Weeks</h2>${select('Team', teamOptions(), state.me, 'week-team')}</div><p class="note">Blue categories are the ones this team won.</p><div id="weeks"></div>
    <details><summary>My weekly totals against the league</summary><div class="ctl">${pills(core.cats.map(c => [c, c]), f.cat, 'tc', 'Category')}</div><div id="trend"></div></details>`
  onPills($('#span'), v => { f.span = v; league() })
  const go = w => { f.week = w; league() }
  $('#back').onclick = () => go(f.week - 1); $('#next').onclick = () => go(f.week + 1); $('#week').onchange = e => go(+e.target.value)
  const cats = t => { $('#cats').innerHTML = D.teams[t].cats }, wk = t => { $('#weeks').innerHTML = D.teams[t].weeks }
  $('#cat-team').onchange = e => cats(e.target.value); $('#week-team').onchange = e => wk(e.target.value)
  onPills($('#tc'), v => { f.cat = v; trend() })
  league(); cats(state.me); wk(state.me); trend()
})
