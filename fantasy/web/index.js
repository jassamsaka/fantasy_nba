import { $, core, main, state, teams, teamName, load, page, pills, onPills, PLAIN, select, table, player, health, signed, esc } from './site.js'
import strip from './week_strip.js'
import { contributions } from './contributions.js'

const asked = +new URLSearchParams(location.search).get('week')
let week = core.weeks[asked] ? asked : core.now, tab = 'rosters', cat = core.cats[0]
const keep = {}, TABS = [['rosters', 'Rosters'], ['details', 'Category details'], ['pickup', 'Find a pickup'], ['mine', 'My players'], ['league', 'Whole league']]
const show = (c, v) => v == null ? '–' : c.endsWith('%') ? (100 * v).toFixed(1) + '%' : Math.round(v).toLocaleString('en')

function ranges(rows, c, names) {
  const lo = Math.min(...rows.map(r => r[1])), hi = Math.max(...rows.map(r => r[3])), w = (hi - lo) || 1, at = v => 100 * (v - lo) / w
  return rows.map(([t, l, m, h]) => `<div class="rg ${names[t] ?? ''}" title="Usually ${show(c, l)} to ${show(c, h)}"><span>${esc(teamName(t))}</span>
    <i style="--l:${at(l).toFixed(1)}%;--r:${(100 - at(h)).toFixed(1)}%;--d:${at(m).toFixed(1)}%"></i><b>${show(c, m)}</b></div>`).join('')
}

async function below(d) {
  const el = $('#tab')
  if (tab === 'rosters') {
    el.innerHTML = `<div class="two">${d.players.map(([n, html]) => `<section><h3>${esc(n)}</h3>${html}</section>`).join('')}</div>
      <p class="note">${d.final ? 'Totals for the week while the player was on the team. Bench games are included, so they can add up to more than the team’s score.'
      : 'How many of the days left each player can start, after daily lineup limits.'}</p>`
  } else if (tab === 'mine') {
    el.innerHTML = ''
    await contributions(el, state.me, keep)
  } else if (tab === 'pickup') {
    const { drops, week: w } = await load(`pickups/${state.me}`)
    if (!drops.length) { el.innerHTML = '<p>There’s nothing left to play this week.</p>'; return }
    const draw = () => {
      const [, found] = drops.find(x => x[0] === keep.drop) ?? drops[0]
      const pt = v => [v, signed(100 * v, 0), '', v >= .02 ? 'hi' : v <= -.02 ? 'lo' : '']
      table($('#found'), { keep: keep.pick ??= {}, label: 'Pickups', words: ['Best first', 'Worst first'], cols: [['win', 'Win week'], ['cats', 'Categories'], ['games', 'Games'], ['own', 'Owned'], ...core.cats.map(c => [c, c])],
        rows: found.map(([id, status, games, own, win, cats, ...each]) => { const p = player(id); return { id, nba: p.nba, name: p.name, sub: `${health(p.health)}${p.nba}, ${status.toLowerCase()}`,
          c: { win: pt(win), cats: [cats, signed(cats, 2)], games: [games, games], own: [own, own + '%'], ...Object.fromEntries(core.cats.map((c, i) => [c, pt(each[i])])) } } }) })
    }
    el.innerHTML = `<div class="ctl">${select('Player you would drop', drops.map(([p], i) => [p, player(p).name + (i ? '' : ' (lowest value)')]), keep.drop ?? drops[0][0], 'drop')}</div><div id="found"></div>
      <p class="note">What changes in week ${w} if you drop that player for each free player. Chances are in percentage points: +5 takes you from 40% to 45%.
      The menu has your five least valuable players. Turnovers go up when your chance of having fewer goes up.</p>`
    $('#drop').onchange = e => { keep.drop = +e.target.value; draw() }
    draw()
  } else {
    if (d.final) { el.innerHTML = '<p>This week is over, so there’s nothing left to forecast. The final numbers are above.</p>'; return }
    const L = await load(`matchup/league-${week}`), names = { [state.me]: 'm', [d.opp]: 'o' }
    if (tab === 'details') {
      el.innerHTML = `<div class="cards">${core.cats.map(c => `<div class="box"><b>${PLAIN[c]}${c === 'TO' ? ' (fewer wins)' : ''}</b>${ranges([state.me, d.opp].map(t => L.cats[c].find(r => r[0] === t)), c, names)}</div>`).join('')}</div>
        <p class="note">The dot is the most likely total and the bar shows the usual range, 8 times out of 10.</p>`
      return
    }
    const draw = () => {
      const rows = [...L.cats[cat]].sort((a, b) => (b[2] - a[2]) * (cat === 'TO' ? -1 : 1))
      $('#teams').innerHTML = `<p><b>${PLAIN[cat]}</b>: number ${rows.findIndex(r => r[0] === state.me) + 1} of ${rows.length}${cat === 'TO' ? ', fewer is better' : ''}.</p>` + ranges(rows, cat, names)
    }
    el.innerHTML = `<div class="ctl">${pills(core.cats.map(c => [c, c]), cat, 'cat', 'Category')}</div><div id="teams"></div>
      <p class="note">Every team’s likely total for week ${week}, whoever they play. Blue is you, orange your opponent. The bar is the usual range.</p>`
    onPills($('#cat'), v => { cat = v; draw() })
    draw()
  }
}

await page(async () => {
  const tiles = (await load('matchup/weeks'))[state.me]
  main.innerHTML = '<div class="week-strip"><div class="strip" role="group" aria-label="Weeks"></div></div><div id="week"></div>'
  const open = async () => {
    strip({ data: { weeks: tiles, chosen: week }, parentElement: main, setTriggerValue: (_, w) => { week = w; history.replaceState(null, '', w === core.now ? '?' : `?week=${w}`); open() } })
    const at = week, d = await load(`matchup/${state.me}-${week}`).catch(() => null)
    if (at !== week) return
    if (!d) { $('#week').innerHTML = `<h1>Week ${week}</h1><p>The opponent isn’t known yet. It depends on who reaches this round of the playoffs.</p>`; return }
    $('#week').innerHTML = `${d.board}<h1>${esc(d.title)}</h1><p>${esc(d.text)}</p>
      ${d.side.length ? `<div class="wide"><div>${d.cats}</div><div class="say">${d.side.map(([a, b]) => `<p><b>${esc(a)}</b>${esc(b)}</p>`).join('')}</div></div>` : d.cats}
      ${d.final ? '' : `<details><summary>How to read this</summary><ul><li><b>Your chance</b>: the rest of the week is played out 5,000 times with each player’s real games. 60% means you won that category in 60 of every 100 tries.</li>
      <li><b>The ball</b> moves toward the right basket as you get closer to winning the week.</li><li><b>The line</b>: you need the categories above it to win the week.</li>
      <li>Numbers update once a day, so games in progress are not counted yet.</li></ul></details>`}
      <div class="ctl" style="margin-top:1.75rem">${pills(TABS.filter(t => !d.final || t[0] === 'rosters' || t[0] === 'mine').map(t => t[0] === 'rosters' && d.final ? [t[0], 'What the players did'] : t), tab, 'tabs', 'More')}</div><div id="tab"></div>`
    if (d.final && tab !== 'mine') { tab = 'rosters'; $('#tabs').children[0].ariaPressed = 'true' }
    onPills($('#tabs'), v => { tab = v; below(d) })
    await below(d)
  }
  await open()
})
