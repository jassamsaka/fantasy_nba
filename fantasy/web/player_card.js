// One player's window over any page: this season's averages and every game, like a player's page in ESPN's app.
import { $, core, load, player, photo, color, tag, esc, tabbed, onTabs } from './site.js'

export const text = (c, v, view) => v == null ? '–' : c.endsWith('%') ? v.toFixed(1) + '%' : view === 'game' ? v.toFixed(1) : Math.round(v)
export const VIEWS = [['game', 'Per game'], ['week', 'Per week'], ['total', 'Season total']]
export const weekOptions = D => Object.keys(D.weeks).reverse().map(w => [w, `Week ${w} (${core.weeks[w].join(' to ')})${D.open.includes(+w) ? ', so far' : ''}`])
export const rowsOf = (D, view, week) => view === 'week' ? D.weeks[week] : D[view]

// a game: [month, day, opponent, at home, own score, their score, MIN, PTS, REB, AST, STL, BLK, 3PM, FGM, FGA, FTM, FTA, TO]
const MIN = 6, STATS = { PTS: 7, REB: 8, AST: 9, STL: 10, BLK: 11, '3PM': 12, TO: 17 }, SHOTS = { 'FG%': 13, 'FT%': 15 }
const HEAD = ['MIN', 'PTS', 'REB', 'AST', 'STL', 'BLK', '3PM', 'FG', 'FT', 'TO']
const sum = (games, k) => games.reduce((s, g) => s + g[k], 0)
const grid = (label, first, rows, cls = '') => `<div class="lt log ${cls}" tabindex="0" role="region" aria-label="${label}"><table><thead><tr><th scope="col">${first}</th>${HEAD.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>`
const shot = (made, tried) => `${made}-${tried}<small>${tried ? Math.round(100 * made / tried) + '%' : '–'}</small>`

function log(games) {
  let month = ''
  return grid('Every game', 'Game', games.map(g => {
    const [m, day, opp, home, own, their] = g, title = m === month ? '' : `<tr class="mon"><th scope="colgroup" colspan="${HEAD.length + 1}">${m}</th></tr>`
    month = m
    const score = own == null ? '' : `<small><b class="${own > their ? 'up' : 'down'}">${own > their ? 'W' : 'L'}</b> ${own}–${their}</small>`
    return `${title}<tr><th scope="row"><div><i>${day}</i><span>${opp ? `${home ? 'vs' : '@'} ${opp}` : ''}${score}</span></div></th><td>${g[MIN]}</td>${Object.values(STATS).slice(0, 6).map((k, i) =>
      `<td${i ? '' : ' class="on"'}>${g[k]}</td>`).join('')}${Object.values(SHOTS).map(k => `<td>${shot(g[k], g[k + 1])}</td>`).join('')}<td>${g[STATS.TO]}</td></tr>`
  }).join(''))
}

function averages(games) {
  const n = games.length, line = (name, list, per = list.length) => {
    const v = k => per === 1 ? sum(list, k) : (sum(list, k) / per).toFixed(1), p = k => { const tried = sum(list, k + 1); return `${v(k)}-${v(k + 1)}<small>${tried ? (100 * sum(list, k) / tried).toFixed(1) + '%' : '–'}</small>` }
    return `<tr><th scope="row"><div>${name}<span><small>${list.length} ${list.length === 1 ? 'game' : 'games'}</small></span></div></th><td>${v(MIN)}</td>${Object.values(STATS).slice(0, 6).map((k, i) => `<td${i ? '' : ' class="on"'}>${v(k)}</td>`).join('')}${Object.values(SHOTS).map(k => `<td>${p(k)}</td>`).join('')}<td>${v(STATS.TO)}</td></tr>`
  }
  const spots = [[true, 'At home'], [false, 'Away']].map(([home, name]) => [name, games.filter(g => g[2] && !!g[3] === home)]).filter(x => x[1].length)
  return grid('Averages', 'Per game', line('Season', games) + [5, 10, 15].filter(k => k < n).map(k => line(`Last ${k}`, games.slice(0, k))).join('') + spots.map(x => line(...x)).join('') + line('Season total', games, 1), 'avg')
}

function weekly(D, id) {
  const rows = Object.keys(D.weeks).reverse().map(w => [w, D.weeks[w].find(r => r[0] === id)])
  return `<div class="lt log" tabindex="0" role="region" aria-label="Fantasy weeks"><table><thead><tr><th scope="col">Week</th><th scope="col">Games</th><th scope="col">MIN</th>${core.cats.map(c => `<th scope="col">${c}</th>`).join('')}</tr></thead><tbody>${rows.map(([w, r]) =>
    `<tr><th scope="row"><div>Week ${w}<span><small>${D.open.includes(+w) ? 'so far' : core.weeks[w].join(' to ')}</small></span></div></th>${r ? `<td>${r[2]}</td><td>${Math.round(r[3])}</td>${core.cats.map((c, i) => `<td>${text(c, r[4 + i], 'week')}</td>`).join('')}` : `<td>0</td>${'<td>–</td>'.repeat(core.cats.length + 1)}`}</tr>`).join('')}</tbody></table></div>`
}

let box, asked = 0, opener, leaving
/** Opens the player's window. The cross, Escape, a tap outside and the browser's back button close it; the page behind stays as it was. */
export async function openPlayer(id) {
  if (!box) {
    box = document.createElement('dialog')
    box.className = 'sheet'
    document.body.append(box)
    box.onclick = e => { if (e.target === box) box.close() }
    box.onclose = () => { document.documentElement.style.overflow = ''; if (history.state?.sheet) { leaving = new Promise(r => { addEventListener('popstate', r, { once: true }); setTimeout(r, 1000) }); history.back() } opener?.focus({ preventScroll: true }) }
    addEventListener('popstate', () => { if (box.open) box.close() })
  }
  const turn = ++asked, from = document.activeElement
  const [D, games] = await Promise.all([load('players').catch(() => null), load(`player/${id}`).catch(() => []), leaving]) // `leaving`: the last window has left the browser's history
  if (turn !== asked) return // another player was tapped meanwhile
  const p = player(id), row = D?.game.find(r => r[0] === id), news = D?.news[id]
  const panes = { log: ['Game log', games.length ? log(games) : '<p>No games this season.</p>'],
    ...(games.length ? { avg: ['Averages', averages(games)] } : {}), ...(games.length && D ? { weeks: ['Fantasy weeks', weekly(D, id)] } : {}) }
  box.setAttribute('aria-label', p.name)
  box.innerHTML = `<div class="hero" style="--c:${color(p.nba)}"><img src="${photo(id, 350)}" alt=""><div><h2>${esc(p.name)}</h2><p>${tag(p)}</p>${row?.[1] ? `<p>Number ${row[1]} in the NBA</p>` : ''}</div><button type="button" class="x" aria-label="Close">✕</button></div>
    <div class="body">${row ? `<div class="nine">${core.cats.map((c, i) => `<div><b>${text(c, row[4 + i], 'game')}</b><span>${c}</span></div>`).join('')}</div>` : ''}${news ? `<p class="note">${esc(news)}</p>` : ''}${tabbed(panes, 'log', 'Numbers')}</div>`
  $('.x', box).onclick = () => box.close()
  onTabs(() => {}, box)
  if (box.open) return
  opener = from
  history.pushState({ sheet: true }, '')
  document.documentElement.style.overflow = 'hidden'
  box.showModal()
  box.scrollTop = 0
}
