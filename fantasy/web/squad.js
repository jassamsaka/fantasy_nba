// Fantasy teams with their players, like the team and matchup screens of ESPN's app: any day, any week, the last days, two seasons.
import { $, core, load, player, teams, photo, color, face, health, esc, pills, onPills } from './site.js'
import { sheet, hero } from './sheet.js'

const Q = await load('squads'), today = Q.today
// a game of a day: [opponent, at home, own score, their score, ...box]; a box: [MIN, PTS, REB, AST, STL, BLK, 3PM, FGM, FGA, FTM, FTA, TO]
const COLS = [['MIN', 0], ['PTS', 1], ['REB', 2], ['AST', 3], ['STL', 4], ['BLK', 5], ['3PM', 6], ['FG', 7], ['FT', 9], ['TO', 11]]
const RANGES = [['week', 'By week'], ['today', 'Today'], ['7', 'Last 7 days'], ['15', 'Last 15'], ['30', 'Last 30'], ['season', String(core.season)], ['prev', String(core.season - 1)]]
const bench = s => Q.bench.includes(s), ORDER = s => bench(s) ? 100 + s : s
const add = boxes => boxes.length ? boxes.reduce((a, b) => a.map((v, i) => v + b[i])) : null
const clock = at => at ? new Date(at * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''

/** The days of a week to slide through: the whole week, then day by day. */
export const strip = (W, day) => `<div class="days" role="group" aria-label="Day">${[['all', 'Whole', 'week'], ...W.days.map(([d, name, n]) => [d, d === today ? 'Today' : name, n])].map(([d, a, b]) =>
  `<button type="button" data-day="${d}" aria-pressed="${String(d) === String(day)}">${a}<b>${b}</b></button>`).join('')}</div>`
export function onStrip(el, pick) {
  const bar = $('.days', el), on = $('[aria-pressed=true]', bar)
  bar.scrollLeft = on.offsetLeft - bar.offsetLeft - bar.clientWidth / 2 + on.offsetWidth / 2
  bar.onclick = e => { const b = e.target.closest('button'); if (b) pick(b.dataset.day === 'all' ? 'all' : +b.dataset.day) }
}

/** Who was on a team on a day, or at any time in the week, with what he did: {id, slot, box, games, line, left}. */
function lines(W, team, day) {
  const now = Q.teams[team] ?? [], on = d => W.rosters[d]?.[team] ?? (d < today ? [] : now)
  const meet = g => g ? `${g[1] === 0 ? '@' : 'vs'} ${g[0]}` : ''
  if (day !== 'all') return on(day).map(([id, slot]) => {
    const g = W.games[id]?.[day], next = W.plan[player(id).nba]?.[day]
    return { id, slot, box: g ? g.slice(4) : null, line: g ? `${meet(g)}${g[2] == null ? '' : `, ${g[2] > g[3] ? 'W' : 'L'} ${g[2]}–${g[3]}`}` : !next ? 'No game' : day < today ? `${meet(next)}, did not play` : `${meet(next)} ${clock(next[2])}` }
  })
  const found = new Map(), days = W.days.map(d => d[0])
  for (const d of days) for (const [id, slot] of on(d)) { const r = found.get(id) ?? { id, boxes: [], left: 0 }; r.slot = slot; r.last = d; const g = W.games[id]?.[d]; if (g) r.boxes.push(g.slice(4)); else if (d >= today && W.plan[player(id).nba]?.[d]) r.left++; found.set(id, r) }
  return [...found.values()].map(r => ({ id: r.id, slot: r.slot, gone: r.last < days.at(-1), box: add(r.boxes), games: r.boxes.length,
    line: [r.boxes.length || !r.left ? `${r.boxes.length} ${r.boxes.length === 1 ? 'game' : 'games'}` : '', r.left ? `${r.left} ${r.boxes.length ? 'left' : r.left === 1 ? 'game to come' : 'games to come'}` : '', r.last < days.at(-1) ? 'left the team' : ''].filter(Boolean).join(', ') }))
}
const lineup = rows => rows.sort((a, b) => (a.gone ?? 0) - (b.gone ?? 0) || ORDER(a.slot) - ORDER(b.slot) || (b.box?.[1] ?? -1) - (a.box?.[1] ?? -1))

function grid(rows, { per = false, sort, sum }) {
  const cell = (b, k, n) => { if (!b) return '–'; const v = i => per ? (b[i] / n).toFixed(1) : b[i]; return k === 7 || k === 9 ? `${v(k)}-${v(k + 1)}<small>${b[k + 1] ? Math.round(100 * b[k] / b[k + 1]) + '%' : '–'}</small>` : v(k) }
  const by = r => { const k = COLS.find(c => c[0] === sort)[1]; return !r.box ? -1 : k === 7 || k === 9 ? r.box[k] / (r.box[k + 1] || 1e9) : r.box[k] / (per ? r.games : 1) }
  const part = s => s === 13 ? 'Injured reserve' : bench(s) ? 'Bench' : 'Starters'
  let title = ''
  const all = sort ? [...rows].sort((a, b) => by(b) - by(a)) : lineup(rows), total = sum && add(rows.map(r => r.box).filter(Boolean))
  return `<div class="lt log sq" tabindex="0" role="region" aria-label="Players"><table><thead><tr><th scope="col"><button type="button" data-sort="">Player</button></th>${COLS.map(([c]) => `<th scope="col"${c === sort ? ' class="on" aria-sort="descending"' : ''}><button type="button" data-sort="${c}">${c}${c === sort ? ' ▼' : ''}</button></th>`).join('')}</tr></thead><tbody>${all.map(r => {
    const p = player(r.id), t = r.gone ? 'Left during the week' : part(r.slot), head = !sort && t !== title ? `<tr class="mon"><th scope="colgroup" colspan="${COLS.length + 1}">${title = t}</th></tr>` : ''
    return `${head}<tr><th scope="row" class="who"><div><b>${Q.slots[r.slot] ?? ''}</b>${face(r.id, p.nba)}<div><strong><button type="button" class="name" data-player="${r.id}">${esc(p.name)}</button></strong><small>${health(p.health)}${p.nba}${r.line ? `, ${r.line}` : ''}</small></div></div></th>${COLS.map(([c, k]) => `<td${c === (sort || 'PTS') ? ' class="on"' : ''}>${cell(r.box, k, r.games)}</td>`).join('')}</tr>`
  }).join('')}${total ? `<tr class="sum-row"><th scope="row">All players</th>${COLS.map(([, k]) => `<td>${cell(total, k, 1)}</td>`).join('')}</tr>` : ''}</tbody></table></div>`
}

/** A team's players in `el`. f holds the choices: {range, week, day, sort}. `arrows`: the week can be changed here too. */
export async function squad(el, team, f, { arrows = false } = {}) {
  const redraw = () => squad(el, team, f, { arrows })
  const range = f.range ?? 'week', numbers = !['week', 'today'].includes(range)
  const W = numbers ? null : await load(`squads/${range === 'today' ? core.now : f.week}`)
  let rows, note, opts = { sort: f.sort }, dated = ''
  if (numbers) {
    rows = Q.teams[team].map(([id, slot]) => { const b = Q.numbers[id]?.[range]; return { id, slot, box: b?.slice(1) ?? null, games: b?.[0], line: b ? `${b[0]} ${b[0] === 1 ? 'game' : 'games'}` : 'no games' } })
    opts.per = true; note = 'Per game, for the players on the team today.'
  } else {
    const day = range === 'today' ? today : f.day, idle = range === 'today' && !Object.values(W.plan).some(d => d[today])
    rows = lines(W, team, day); opts.sum = true
    const next = idle && W.days.map(d => d[0]).find(d => d > today && Object.values(W.plan).some(p => p[d]))
    note = idle ? `No NBA games today.${next ? ` The next ones are on ${W.days.find(d => d[0] === next).slice(1, 3).join(' ')}.` : ''}`
      : day === 'all' ? 'Totals of the days a player was on the team. Bench games are in them too, so they can be more than the team’s score.'
        : day >= today ? 'The site is updated once a day, so numbers appear the morning after. Times are your own.' : 'The lineup as it was saved that day; a later change can be missing.'
    if (range === 'week') dated = `${arrows ? `<div class="ctl wk"><button type="button" class="btn icon" data-step="-1" aria-label="Previous week"${core.weeks[f.week - 1] ? '' : ' disabled'}>‹</button><b>Week ${f.week}</b><span class="note">${core.weeks[f.week].join(' to ')}</span><button type="button" class="btn icon" data-step="1" aria-label="Next week"${core.weeks[f.week + 1] ? '' : ' disabled'}>›</button></div>` : ''}${strip(W, f.day)}`
  }
  const left = $('.sq', el)?.scrollLeft ?? 0
  el.innerHTML = `${pills(RANGES, range, 'range-' + team, 'Which games')}${dated}${rows.length ? grid(rows, opts) : '<p>No lineup was saved for this day.</p>'}<p class="note">${note}</p>`
  if ($('.sq', el)) $('.sq', el).scrollLeft = left
  onPills($('.pills', el), v => { f.range = v; redraw() })
  if (dated) onStrip(el, d => { f.day = d; redraw() })
  for (const b of el.querySelectorAll('[data-step]')) b.onclick = () => { f.week += +b.dataset.step; f.day = 'all'; redraw() }
  for (const b of el.querySelectorAll('[data-sort]')) b.onclick = () => { f.sort = b.dataset.sort === f.sort ? '' : b.dataset.sort; redraw() }
}

/** The nine categories of the week, or of one finished day, added up from the starters. */
function score(week, sides, W, day) {
  const played = day !== 'all' && sides.some(s => s.some(r => r.box)), sums = played && sides.map(s => add(s.filter(r => r.box && !bench(r.slot)).map(r => r.box)))
  const cats = !played ? week : Object.fromEntries(core.cats.map(c => {
    const k = COLS.find(x => x[0] === c.replace('%', ''))?.[1]
    const [a, b] = sums.map(s => !s || k == null ? null : c.endsWith('%') ? s[k + 1] ? 100 * s[k] / s[k + 1] : null : s[k]), show = v => v == null ? '–' : c.endsWith('%') ? v.toFixed(1) : v
    return [c, [show(a), show(b), a == null || b == null || a === b ? null : (a > b) === (c !== 'TO') ? 'left' : 'right', null]]
  }))
  const names = core.cats.filter(c => cats[c]), row = (label, cell) => `<tr><th scope="row">${label}</th>${names.map(c => cell(cats[c])).join('')}</tr>`
  const side = (i, lead) => { const t = teams.get(score.teams[i]); return row(`<span title="${esc(t.name)}">${face(t.star, t.nba)}</span>`, v => `<td class="${v[2] === lead ? 'up' : ''}"${v[4 + i] ? ` title="${esc(v[4 + i])}"` : ''}>${String(v[i]).replace('%', '')}</td>`) }
  const w = W.days.find(d => d[0] === day)
  return `<table class="nine9"><thead><tr><th scope="col">${played ? `${w[1]} ${w[2]}` : 'Week'}</th>${names.map(c => `<th scope="col">${c}</th>`).join('')}</tr></thead><tbody>${side(0, 'left')}${side(1, 'right')}${
    names.some(c => cats[c][3] != null) ? row('Win', v => `<td class="${v[3] >= 60 ? 'hi' : v[3] <= 40 ? 'lo' : ''}">${v[3] < 1 ? '<1' : v[3] > 99 ? '>99' : v[3]}%</td>`) : ''}</tbody></table>`
}

/** The whole matchup in one table: the days, the nine categories, then both teams face to face, slot by slot. `week`: the categories so far. */
export async function versus(el, mine, theirs, f, week) {
  const W = await load(`squads/${f.week}`), sides = [mine, theirs].map(t => lineup(lines(W, t, f.day)))
  score.teams = [mine, theirs]
  const groups = [...new Set(sides.flat().map(r => r.gone ? 'gone' : r.slot))].sort((a, b) => (a === 'gone' ? 999 : ORDER(a)) - (b === 'gone' ? 999 : ORDER(b)))
  const one = (r, right) => { if (!r) return '<div></div>'; const p = player(r.id), b = r.box
    return `<button type="button" class="${right ? 'r' : ''}" data-player="${r.id}">${face(r.id, p.nba)}<span><strong>${esc(p.name)}</strong><small>${health(p.health)}${p.nba}<i>${r.line}</i></small>${b ? `<em>${b[1]} pts, ${b[2]} reb, ${b[3]} ast<i>${b[4]} stl, ${b[5]} blk, ${b[6]} 3pm</i></em>` : ''}</span></button>` }
  el.innerHTML = `${strip(W, f.day)}${score(week, sides, W, f.day)}<div class="face2">${groups.map(g => { const [a, b] = sides.map(s => s.filter(r => (r.gone ? 'gone' : r.slot) === g))
    return Array.from({ length: Math.max(a.length, b.length) }, (_, i) => `<div class="${g === 'gone' || bench(g) ? 'off2' : ''}">${one(a[i])}<b>${g === 'gone' ? 'Left' : Q.slots[g]}</b>${one(b[i], true)}</div>`).join('') }).join('')}</div>`
  onStrip(el, d => { f.day = d; versus(el, mine, theirs, f, week) })
}

let show
/** Opens a team's window. */
export async function openTeam(team) {
  show ??= sheet()
  const t = teams.get(team), box = await show(t.name, `${hero(color(t.nba), photo(t.star, 350), esc(t.name), [`Week ${core.now} is on now`])}<div class="body"></div>`)
  await squad($('.body', box), team, { range: 'week', week: core.now, day: 'all', sort: '' }, { arrows: true })
}
