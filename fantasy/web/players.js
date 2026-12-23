import { $, core, main, load, page, player, teamName, teamOptions, photo, color, face, health, esc, select, pills, onPills, table, PLAIN, state } from './site.js'

const D = await load('players'), keep = { by: 'rank' }, f = { view: 'game', nba: '', owner: '', week: Object.keys(D.weeks).at(-1), id: +new URLSearchParams(location.search).get('player') || null }
const best = D.game.map(r => r[0])
const flat = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i').toLowerCase()
const text = (c, v) => v == null ? '–' : c.endsWith('%') ? v.toFixed(1) + '%' : f.view === 'game' ? v.toFixed(1) : Math.round(v)

function matches(q) {
  q = flat(q.trim())
  if (!q) return []
  const at = id => { const n = flat(player(id).name), i = n.split(/[\s-]+/).findIndex(w => w.startsWith(q)); return n.startsWith(q) || i >= 0 ? 0 : n.includes(q) ? 1 : 2 }
  return best.map(id => [at(id), id]).filter(x => x[0] < 2).sort((a, b) => a[0] - b[0]).slice(0, 12).map(x => x[1])
}

function search() {
  const box = $('#find'), menu = $('#names')
  let at = 0, ids = []
  const draw = () => {
    ids = matches(box.value); at = Math.min(at, Math.max(ids.length - 1, 0)); menu.hidden = !ids.length; box.ariaExpanded = String(!menu.hidden)
    menu.innerHTML = ids.map((id, i) => { const p = player(id); return `<li role="option" id="o${i}" data-id="${id}" aria-selected="${i === at}">${face(id, p.nba)}<span>${esc(p.name)}<small>${p.nba}, ${esc(teamName(p.owner))}</small></span></li>` }).join('')
    if (ids.length) box.setAttribute('aria-activedescendant', 'o' + at); else box.removeAttribute('aria-activedescendant')
  }
  const pick = id => { f.id = id; history.pushState(null, '', `?player=${id}`); draw_page() }
  box.oninput = () => { at = 0; draw(); if (!box.value && f.id) { f.id = null; history.pushState(null, '', '?'); show() } }
  box.onfocus = () => { if (!f.id) draw() }
  box.onblur = () => setTimeout(() => { menu.hidden = true }, 150)
  box.onkeydown = e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : -1) + ids.length) % (ids.length || 1); draw() }
    else if (e.key === 'Enter' && ids[at]) pick(ids[at])
    else if (e.key === 'Escape') menu.hidden = true
  }
  menu.onpointerdown = e => { const li = e.target.closest('li'); if (li) { e.preventDefault(); pick(+li.dataset.id) } }
}

async function profile(row) {
  const p = player(f.id), games = (await load('player-games'))[f.id] ?? []
  $('#out').innerHTML = `<div class="prof" style="--c:${color(p.nba)}"><img src="${photo(f.id, 600)}" alt=""><div class="in"><h2>${esc(p.name)}</h2>${health(p.health)}${row[1] ? `Number ${row[1]} in the NBA. ` : ''}${esc(core.nba[p.nba][0])}. Fantasy team: ${esc(teamName(p.owner))}.${D.news[f.id] ? '<br>' + esc(D.news[f.id]) : ''}
    <div class="nine">${core.cats.map((c, i) => `<div><b>${text(c, row[4 + i])}</b><span>${c}</span></div>`).join('')}</div></div></div><h2>Last games</h2>
    <div class="lt" tabindex="0" role="region" aria-label="Last games"><table><thead><tr><th scope="col" style="text-align:left">Date</th><th scope="col">MIN</th>${core.cats.map(c => `<th scope="col">${c}</th>`).join('')}</tr></thead><tbody>${games.map(([d, m, ...v]) =>
      `<tr><th scope="row" style="text-align:left;font-weight:600">${d}</th><td>${m}</td>${v.map((x, i) => `<td>${x == null ? '–' : core.cats[i].endsWith('%') ? Math.round(x) + '%' : x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
}

function show() {
  const all = f.view === 'week' ? D.weeks[f.week] : D[f.view]
  $('#week-box').hidden = f.view !== 'week'
  $('#filters').hidden = $('#clear').hidden = false
  $('#clear').hidden = !f.id
  if (f.id) {
    const row = all.find(r => r[0] === f.id)
    if (row) profile(row)
    else $('#out').innerHTML = `<p class="off">${esc(player(f.id).name)} didn’t play that week. Pick another week.</p>`
    return
  }
  const rows = all.filter(([id]) => { const p = player(id); return (!f.nba || p.nba === f.nba) && (!f.owner || String(p.owner) === f.owner) })
  const top = rows.filter(r => r[1]).slice(0, 3)
  $('#out').innerHTML = `<p class="note">${rows.length} of ${all.length} ${f.view === 'week' ? 'players who played that week' : 'players'}. Tap a heading to sort by it.</p>
    ${top.length === 3 ? `<div class="top3">${top.map(r => { const p = player(r[0]); return `<a class="pc" href="?player=${r[0]}" style="--c:${color(p.nba)};text-decoration:none"><div class="no">${r[1]}</div><img src="${photo(r[0], 420)}" alt=""><div class="txt"><strong>${esc(p.name)}</strong>${health(p.health)}${p.nba}, ${esc(teamName(p.owner))}<br>${text('PTS', r[4])} pts, ${text('REB', r[5])} reb, ${text('AST', r[6])} ast</div></a>` }).join('')}</div>` : ''}<div id="table"></div>`
  if (!rows.length) { $('#table').innerHTML = '<p class="off">No players here. Set the menus back to all teams.</p>'; return }
  table($('#table'), { keep, label: 'Players', menu: false, limit: 100, cols: [['rank', 'Rank'], ...core.cats.map(c => [c, c]), ['GP', 'Games'], ['MIN', 'MIN']],
    rows: rows.map(([id, rank, gp, min, ...v]) => { const p = player(id); return { id, nba: p.nba, name: p.name, link: `?player=${id}`, me: p.owner === state.me, sub: `${health(p.health)}${p.nba}, <span class="own">${esc(teamName(p.owner))}</span>${p.injury ? ', ' + esc(p.injury.toLowerCase()) : ''}`,
      c: { rank: [rank && -rank, rank ?? '–'], GP: [gp, gp], MIN: [min, text('MIN', min)], ...Object.fromEntries(core.cats.map((c, i) => [c, [v[i], text(c, v[i])]])) } } }) })
}

function draw_page() {
  const nba = [...new Set(best.map(id => player(id).nba))].sort()
  main.innerHTML = `<h1>Players</h1><p>Every active NBA player who has played in the ${core.season - 1}–${core.season % 100} season. <b>Rank</b> counts all nine categories equally, and turnovers count against a player. Per game, it takes ${D.min_games} games to get a rank.</p>
    <div class="ctl"><label class="f combo">Find a player<input type="search" id="find" role="combobox" aria-expanded="false" aria-controls="names" autocomplete="off" placeholder="Type a name" value="${f.id ? esc(player(f.id).name) : ''}"><ul id="names" role="listbox" hidden></ul></label>
    <button type="button" class="btn" id="clear">All players</button><span id="filters" class="ctl" style="margin:0">${select('NBA team', [['', 'All teams'], ...nba.map(t => [t, core.nba[t][0]])], f.nba, 'nba')}
    ${select('Fantasy team', [['', 'All teams'], [0, 'Free agents'], ...teamOptions()], f.owner, 'owner')}</span></div>
    <div class="ctl">${pills([['game', 'Per game'], ['week', 'Per week'], ['total', 'Season total']], f.view, 'view', 'Show')}
    <span id="week-box">${select('Week', Object.keys(D.weeks).reverse().map(w => [w, `Week ${w} (${core.weeks[w].join(' to ')})${D.open.includes(+w) ? ', so far' : ''}`]), f.week, 'week')}</span></div><div id="out"></div>`
  search()
  $('#clear').onclick = () => { f.id = null; history.pushState(null, '', '?'); draw_page() }
  $('#nba').onchange = e => { f.nba = e.target.value; f.id = null; show() }
  $('#owner').onchange = e => { f.owner = e.target.value; f.id = null; show() }
  $('#week').onchange = e => { f.week = e.target.value; show() }
  onPills($('#view'), v => { f.view = v; show() })
  show()
}
addEventListener('popstate', () => { f.id = +new URLSearchParams(location.search).get('player') || null; draw_page() })
await page(async () => draw_page())
