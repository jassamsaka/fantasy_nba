import { $, core, main, load, page, state, teams, teamName, teamOptions, player, esc, select, table, signed, PLAIN, pct } from './site.js'
import { weights, saveWeights, even, total, heads, tone, who, contributions } from './contributions.js'

const D = await load('impact'), keep = { teams: {}, fit: {}, list: {} }, f = {}

function glance() {
  const n = D.teams.length, sums = D.teams.map(([, ...z]) => total(z, even))
  const place = (a, v) => a.filter(x => x > v).length + 1, t3 = p => p <= n / 3 ? 'hi' : p > 2 * n / 3 ? 'lo' : ''
  table($('#teams'), { keep: keep.teams, first: 'Team', label: 'Teams at a glance', cols: heads(even), rows: D.teams.map(([t, ...z], k) => {
    const x = teams.get(t), p = place(sums, sums[k])
    return { id: x.star, nba: x.nba, name: x.name, me: t === state.me, sub: t === state.me ? `${signed(total(z, weights))} with your weights` : '', c: { total: [sums[k], signed(sums[k]), `${p} of ${n}`, t3(p)],
      ...Object.fromEntries(core.cats.map((c, i) => { const q = place(D.teams.map(r => r[i + 1]), z[i]); return [c, [z[i], signed(z[i]), `${q} of ${n}`, t3(q)]] })) } }
  }) })
}

async function fit() {
  const team = f.to, F = await load(`fit/${team}`), w = team === state.me ? weights : even
  const value = Object.fromEntries(D.players[team].map(([id, gp, , , z]) => [id, gp ? total(z, w) : null]))
  const order = [...F.out].sort((a, b) => (value[a] ?? -1e9) - (value[b] ?? -1e9)), least = order.find(p => value[p] != null) ?? order[0]
  if (!order.includes(f.out)) f.out = least
  $('#drop-box').innerHTML = select('In place of', order.map(p => [p, player(p).name + (p === least ? ' (lowest total)' : '')]), f.out, 'drop')
  $('#drop').onchange = e => { f.out = +e.target.value; fit() }
  const line = F.change[F.out.indexOf(f.out)], from = new Set(D.players[f.from].map(r => r[0])), rows = []
  F.in.forEach((id, k) => {
    if (!from.has(id)) return
    const z = core.cats.map((_, i) => line[k * 9 + i] / 1000), t = total(z, w)
    rows.push({ ...who(id), c: { total: [t, signed(t, 2), 'wins a week', tone(t, .05)], ...Object.fromEntries(core.cats.map((c, i) => [c, [z[i], signed(100 * z[i], 0, '%'), '', tone(z[i], .02)]])) } })
  })
  table($('#fit'), { keep: keep.fit, label: 'If they played for another team', cols: heads(w, 'Overall'), rows, limit: 40 })
  $('#fit-note').textContent = `How much more or less often ${teamName(team)} would win each category in an average week. Overall: extra categories won a week. Chances now: ` + core.cats.map((c, i) => `${PLAIN[c].toLowerCase()} ${pct(F.base[i])}`).join(', ') + '.'
}

await page(async () => {
  Object.assign(f, { team: state.me, from: 'fa', to: state.me, out: null })
  main.innerHTML = `<h1>Impact</h1><p>How every player helps or hurts a team, from this season’s games.</p>
    <details><summary>Category weights</summary><p class="note">How much each category counts in the totals of your team. 0 leaves it out (a punt).</p><div class="ctl" id="weights">${core.cats.map(c =>
      `<label class="f">${c}<select data-c="${c}" style="width:5.5rem">${[0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3].map(v => `<option${v === weights[c] ? ' selected' : ''}>${v}</option>`).join('')}</select></label>`).join('')}</div></details>
    <h2>Teams at a glance</h2><div id="teams"></div><p class="note">Each team’s players added up, this season per game. Blue is the top third of the league, orange the bottom third.</p>
    <div class="head"><h2>Player contributions</h2>${select('Team', [...teamOptions(), ['fa', 'Free agents']], f.team, 'team')}</div><div id="players"></div>
    <h2>If they played for another team</h2><div class="ctl"><span id="from-box"></span>${select('Would play for', teamOptions(), f.to, 'to')}<span id="drop-box"></span></div><div id="fit"></div><p class="note" id="fit-note"></p>`
  const list = () => contributions($('#players'), f.team, keep.list)
  const from = () => { if (String(f.from) === String(f.to)) f.from = 'fa'; $('#from-box').innerHTML = select('Players from', teamOptions([['fa', 'Free agents']], f.to), f.from, 'from'); $('#from').onchange = e => { f.from = e.target.value; fit() } }
  $('#weights').onchange = e => { weights[e.target.dataset.c] = +e.target.value; saveWeights(); glance(); list(); fit() }
  $('#team').onchange = e => { f.team = e.target.value === 'fa' ? 'fa' : +e.target.value; list() }
  $('#to').onchange = e => { f.to = +e.target.value; f.out = null; from(); fit() }
  glance(); from(); await list(); await fit()
})
