// One player's numbers: the profile on the Players page, and the same as a window over any other page.
import { $, core, load, player, teamName, photo, color, health, esc, select, pills, onPills } from './site.js'

export const text = (c, v, view) => v == null ? '–' : c.endsWith('%') ? v.toFixed(1) + '%' : view === 'game' ? v.toFixed(1) : Math.round(v)
export const VIEWS = [['game', 'Per game'], ['week', 'Per week'], ['total', 'Season total']]
export const weekOptions = D => Object.keys(D.weeks).reverse().map(w => [w, `Week ${w} (${core.weeks[w].join(' to ')})${D.open.includes(+w) ? ', so far' : ''}`])
export const rowsOf = (D, view, week) => view === 'week' ? D.weeks[week] : D[view]

/** `row` is the player's line in the chosen view: [id, rank, games, minutes, ...nine categories]. */
export async function profile(D, id, row, view) {
  const p = player(id), games = (await load('player-games'))[id] ?? []
  return `<div class="prof" style="--c:${color(p.nba)}"><img src="${photo(id, 600)}" alt=""><div class="in"><h2>${esc(p.name)}</h2>${health(p.health)}${row?.[1] ? `Number ${row[1]} in the NBA. ` : ''}${esc(core.nba[p.nba]?.[0] ?? p.nba)}. Fantasy team: ${esc(teamName(p.owner))}.${D.news[id] ? '<br>' + esc(D.news[id]) : ''}
    ${row ? `<div class="nine">${core.cats.map((c, i) => `<div><b>${text(c, row[4 + i], view)}</b><span>${c}</span></div>`).join('')}</div>` : `<p>${view === 'week' ? 'Didn’t play that week. Pick another week.' : 'Hasn’t played this season.'}</p>`}</div></div>${!games.length ? '' : `<h2>Last games</h2>
    <div class="lt" tabindex="0" role="region" aria-label="Last games"><table><thead><tr><th scope="col" style="text-align:left">Date</th><th scope="col">MIN</th>${core.cats.map(c => `<th scope="col">${c}</th>`).join('')}</tr></thead><tbody>${games.map(([d, m, ...v]) =>
      `<tr><th scope="row" style="text-align:left;font-weight:600">${d}</th><td>${m}</td>${v.map((x, i) => `<td>${x == null ? '–' : core.cats[i].endsWith('%') ? Math.round(x) + '%' : x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`}`
}

const f = { view: 'game', week: null }
let box
/** Opens the player's window. Escape, the cross, a tap outside and the browser's back button close it. */
export async function openPlayer(id) {
  if (!box) {
    box = document.createElement('dialog')
    box.className = 'sheet'
    document.body.append(box)
    box.onclick = e => { if (e.target === box) box.close() }
    box.onclose = () => { document.documentElement.style.overflow = ''; if (history.state?.sheet) history.back() }
    addEventListener('popstate', () => { if (box.open) box.close() })
  }
  let D
  try { D = await load('players') } catch { location.href = `players.html?player=${id}`; return }
  f.week ??= Object.keys(D.weeks).at(-1)
  const draw = async () => {
    const html = await profile(D, id, rowsOf(D, f.view, f.week)?.find(r => r[0] === id), f.view)
    $('.body', box).innerHTML = html
    $('#sheet-week-box', box).hidden = f.view !== 'week'
  }
  box.setAttribute('aria-label', player(id).name)
  box.innerHTML = `<div class="top"><div class="ctl">${pills(VIEWS, f.view, 'sheet-view', 'Show')}<span id="sheet-week-box">${select('Week', weekOptions(D), f.week, 'sheet-week')}</span></div><button type="button" class="btn x" aria-label="Close">✕</button></div><div class="body"></div>`
  $('.x', box).onclick = () => box.close()
  onPills($('#sheet-view', box), v => { f.view = v; draw() })
  $('#sheet-week', box).onchange = e => { f.week = e.target.value; draw() }
  await draw()
  if (box.open) return
  history.pushState({ sheet: true }, '')
  document.documentElement.style.overflow = 'hidden'
  box.showModal()
  box.scrollTop = 0
}
