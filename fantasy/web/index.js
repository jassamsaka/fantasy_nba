import { $, core, main, state, load, page, esc } from './site.js'
import strip from './week_strip.js'

const asked = +new URLSearchParams(location.search).get('week')
let week = core.weeks[asked] ? asked : core.now

await page(async () => {
  const tiles = (await load('matchup/weeks'))[state.me]
  main.innerHTML = '<div class="week-strip"><div class="strip" role="group" aria-label="Weeks"></div></div><div id="week"></div>'
  const open = async () => {
    strip({ data: { weeks: tiles, chosen: week }, parentElement: main, setTriggerValue: (_, w) => { week = w; history.replaceState(null, '', w === core.now ? '?' : `?week=${w}`); open() } })
    const at = week, d = await load(`matchup/${state.me}-${week}`).catch(() => null)
    if (at !== week) return
    if (!d) { $('#week').innerHTML = `<h1>Week ${week}</h1><p>The opponent isn’t known yet. It depends on who reaches this round of the playoffs.</p>`; return }
    $('#week').innerHTML = `${d.board}<h1>${esc(d.title)}</h1><p>${esc(d.text)}</p>
      ${d.side.length ? `<div class="wide"><div>${d.cats}</div><div class="say">${d.side.map(([a, b]) => `<p><b>${esc(a)}</b>${esc(b)}</p>`).join('')}</div></div>` : d.cats}`
  }
  await open()
})
