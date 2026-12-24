import { $, core, main, state, load, page, esc, teamName, tabbed, onTabs } from './site.js'
import { squad, versus } from './squad.js'
import strip from './week_strip.js'

const asked = +new URLSearchParams(location.search).get('week')
const f = { week: core.weeks[asked] ? asked : core.now, day: 'all', sort: '' }
let pane = 'both'

const chances = cats => { const all = Object.entries(cats).filter(([, v]) => v[3] != null); return all.length ? `<p><b>Chance to win each category</b>${all.map(([c, v]) => `${c} ${v[3] < 1 ? 'under 1' : v[3] > 99 ? 'over 99' : v[3]}%`).join(', ')}</p>` : '' }

await page(async () => {
  const tiles = (await load('matchup/weeks'))[state.me]
  main.innerHTML = '<div class="week-strip"><div class="strip" role="group" aria-label="Weeks"></div></div><div id="week"></div>'
  const open = async () => {
    strip({ data: { weeks: tiles, chosen: f.week }, parentElement: main, setTriggerValue: (_, w) => { f.week = w; f.day = 'all'; history.replaceState(null, '', w === core.now ? '?' : `?week=${w}`); open() } })
    const at = f.week, d = await load(`matchup/${state.me}-${at}`).catch(() => null)
    if (at !== f.week) return
    if (!d) { $('#week').innerHTML = `<h1>Week ${at}</h1><p>The opponent isn’t known yet. It depends on who reaches this round of the playoffs.</p>`; return }
    // my team on the left, theirs on the right, the matchup between them, as in ESPN's app
    $('#week').innerHTML = `${d.board}<div class="duel">${tabbed({ me: [teamName(state.me), '<div></div>'], both: ['Matchup', `<div id="players"></div>
      <details><summary>${d.side.length ? 'What to work on' : 'About this week'}</summary><div class="say"><p><b>${esc(d.title)}</b>${esc(d.text)}</p>${chances(d.cats)}${d.side.map(([a, b]) => `<p><b>${esc(a)}</b>${esc(b)}</p>`).join('')}</div></details>`], opp: [teamName(d.opp), '<div></div>'] }, pane, 'Matchup and teams')}</div>`
    const draw = v => { pane = v; return v === 'both' ? versus($('#players'), state.me, d.opp, f, d.cats) : squad($(`[data-pane=${v}]>div`), v === 'me' ? state.me : d.opp, f) }
    const to = onTabs(draw)
    document.querySelectorAll('.sb .who').forEach((el, i) => { el.onclick = () => to(i ? 'opp' : 'me') })
    await draw(pane)
  }
  await open()
})
