import { $, core, main, load, page, state, teams, teamName, teamOptions, player, photo, color, face, health, esc, select, list, pct } from './site.js'
import board from './trade_board.js'
import { model } from './trade_model.js'

const D = await load('trades'), M = D.weeks.length ? model(D) : null
const f = { fair: 50, sort: 'me', size: { 1: true, 2: true }, both: true, hurt: false, from: '', partner: null, give: [], get: [] }
const SORTS = { me: r => r[3], mutual: r => Math.min(r[3], r[4]), fair: r => r[5] }
const points = v => { const n = Math.round(v * 100); return [n > 0 ? '+' + n : String(n), n > 0 ? 'up' : n < 0 ? 'down' : ''] }
const cards = t => [...D.roster[t]].sort((a, b) => D.players[b].val - D.players[a].val).map(id => { const p = player(id), x = D.players[id]
  return { id, name: p.name, color: color(p.nba), photo: photo(id), line: x.line, health: p.health === 'Healthy' ? '' : p.health, games: x.games } })

function effect() {
  const el = $('#effect'), { give, get, partner } = f
  if (!give.length && !get.length) {
    el.innerHTML = `<div class="fx"><div class="big">${pct(M.outlook(state.me).chance)}<span>win chance</span></div><p>Your average chance to win a week from here on. Put players in the trade to see it move.</p></div>`
    return
  }
  const e = M.trade(state.me, partner, give, get), [a, b] = e.me, regular = a.weeks.filter(w => !w.playoff).length
  const wins = o => o.weeks.reduce((s, w) => s + (w.playoff ? 0 : w.p), 0), [text, tone] = points(Math.round(100 * b.chance) / 100 - Math.round(100 * a.chance) / 100)
  const bars = a.weeks.map((x, i) => { const y = b.weeks[i], who = x.opponent == null ? 'playoffs, average opponent' : teamName(x.opponent)
    return `<div class="${x.playoff ? 'po' : ''}" title="${esc(`Week ${x.week}, ${who}: ${pct(x.p)} to ${pct(y.p)}`)}"><i style="height:${(70 * y.p).toFixed(0)}%"><u style="bottom:${(100 * x.p / Math.max(y.p, .01)).toFixed(0)}%"></u></i>${x.week}</div>` }).join('')
  el.innerHTML = `<div class="fx"><div class="big ${tone}">${pct(a.chance)} → ${pct(b.chance)}<span>${text}% win chance</span></div>
    <p>${regular ? `You’d win ${wins(b).toFixed(1)} of the ${regular} regular weeks left instead of ${wins(a).toFixed(1)}. ` : ''}Average chance to win a week.</p><div class="wks">${bars}</div>
    <div class="nine">${D.show.map(c => { const [t, k] = points(b.cats[c] - a.cats[c]); return `<div>${c}<b class="${k}">${t}</b></div>` }).join('')}</div></div>
    <p class="note" style="margin-top:.625rem">Bars: your chance in each week after the trade, orange for the playoffs. The line on a bar is your chance without it. Below: change in how often you win each category.</p>
    <div class="sg">${e.moves.map(([t, what, id]) => `<div class="p">${face(id, player(id).nba)}<span>${esc(`${teamName(t)} ${what} ${player(id).name} to keep the roster size.`)}</span></div>`).join('')}</div>
    ${give.length && get.length ? `<p><b>${esc(teamName(partner))}:</b> ${points(e.theirGain)[0]}% win chance. <b>Fairness:</b> ${e.fairness.toFixed(0)} of 100.</p>` : ''}<button type="button" class="btn" id="clear">Clear</button>`
  $('#clear').onclick = () => { f.give = []; f.get = []; draw() }
}

function draw() {
  $('#board').innerHTML = '<div class="wrap"></div>'
  board({ data: { give: cards(state.me), get: cards(f.partner), offer: { give: f.give, get: f.get } }, parentElement: $('#board'), setStateValue: (_, o) => { f.give = o.give; f.get = o.get; effect() } })
  effect()
}

/** What a suggested trade does for a team: the weak spots it fixes, then the categories I'd win more and less often. */
function summary(partner, give, get, team = state.me) {
  const e = M.trade(team, partner, give, get), [a, b] = e.me, my = team === state.me
  const moves = D.show.map(c => [c, Math.round(100 * (b.cats[c] - a.cats[c])), a.cats[c]]).filter(m => Math.abs(m[1]) >= 2).sort((x, y) => y[1] - x[1])
  const up = moves.filter(m => m[1] > 0), down = moves.filter(m => m[1] < 0).reverse(), weak = up.filter(m => m[2] < .45 && m[1] >= 3).slice(0, 3)
  const line = (label, list, tone) => list.length ? `<p><span>${label}</span>${list.map(([c, n]) => `<b class="${tone}">${c} ${n > 0 ? '+' : ''}${n}%</b>`).join('')}</p>` : ''
  return `<div class="why">${weak.length ? `<p>Helps where ${my ? 'you’re' : 'they’re'} weak: ${list(weak.map(([c, , p]) => `${c} (${pct(p)} now)`))}.</p>` : up.length ? `<p>Lifts ${my ? 'your' : 'their'} ${list(up.slice(0, 2).map(m => m[0]))} most.</p>` : ''}
    ${line(my ? 'You win more' : 'They win more', up, 'up')}${line(my ? 'You win less' : 'They win less', down, 'down')}${
    e.moves.filter(m => m[0] === team).map(([, what, id]) => `<p><span>${what === 'drops' ? 'Drops' : 'Picks up'} ${esc(player(id).name)} to keep the roster size.</span></p>`).join('')}</div>`
}

const people = (ids, owner) => `<div>${ids.map(id => `<div class="p">${face(id, player(id).nba)}<span>${esc(player(id).name)}<small>${player(id).nba}${owner ? ', ' + esc(teamName(owner)) : ''}</small></span></div>`).join('')}</div>`
/** Suggested trades as cards; my own can be loaded into the board. */
function show(el, found, team, none) {
  el.innerHTML = found.length || !none ? found.map((r, i) => { const [t, k] = points(r[3]); return `<div class="box"><div class="sg fx"><div class="swp">${people(r[1])}<b>⇄</b>${people(r[2], r[0])}</div><div class="foot"><b class="${k}">${t}% win chance</b><span>Other team ${points(r[4])[0]}%, fairness ${r[5].toFixed(0)}</span></div>${summary(r[0], r[1], r[2], team)}</div>${
    team === state.me ? `<button type="button" class="btn" data-i="${i}">Try it</button>` : ''}</div>` }).join('') : `<p class="off" style="grid-column:1/-1">${none}</p>`
  el.onclick = e => { const b = e.target.closest('[data-i]'); if (!b) return; const r = found[b.dataset.i]; f.partner = r[0]; f.give = [...r[1]]; f.get = [...r[2]]; $('#partner').value = f.partner; draw(); $('#build').scrollIntoView({ behavior: 'smooth' }) }
}

async function ideas() {
  const all = await load(`ideas/${state.me}`)
  const found = all[f.hurt ? 1 : 0].filter(r => f.size[r[1].length] && r[5] >= f.fair && (!f.both || r[4] > 0) && (!f.from || r[0] === +f.from)).sort((a, b) => SORTS[f.sort](b) - SORTS[f.sort](a)).slice(0, 6)
  show($('#ideas'), found, state.me, 'No trade fits these choices. Lower the minimum fairness or pick all teams.')
}

/** Who a team could get back for one to three of its players. */
const back = { team: null, send: [0, 0, 0], size: 0, fair: 50, more: false, found: null, run: 0 }
async function returns() {
  const run = ++back.run, { team, send } = back, give = send.filter(Boolean), el = $('#back'), say = $('#back-say')
  const squad = [...D.roster[team]].filter(p => D.players[p]).sort((a, b) => D.players[b].val - D.players[a].val)
  $('#send').innerHTML = send.map((h, i) => select(`Send ${i + 1}`, [[0, i ? 'Nobody' : 'Pick a player'], ...squad.filter(p => p === h || !send.includes(p)).map(p => [p, player(p).name])], h, 'send' + i)).join('')
  send.forEach((_, i) => { $('#send' + i).onchange = e => { back.send[i] = +e.target.value; returns() } })
  el.innerHTML = ''; back.found = null; $('#back-more').hidden = true; $('#near-say').textContent = $('#near').innerHTML = ''
  if (!give.length) { say.textContent = 'Pick one to three players to send.'; return }
  say.textContent = 'Trying every trade…'
  const found = await M.returns(team, give, p => !player(p).health.startsWith('Out'), () => run !== back.run || !el.isConnected, x => { say.textContent = `Trying every trade… ${pct(x)}` })
  if (!found) return
  back.found = found
  back.more = false
  offers()
}

/** The trades found that help the team, best first. It never gives away much more than it gets; what the other team thinks of
 * it is up to the fairness. */
function offered() {
  const key = (t, get) => t + ':' + [...get].sort()
  const fits = back.found.filter(r => r[3] >= .005 && r[6] >= .8 && r[4] >= -.15), by = new Map(fits.map(r => [key(r[0], r[2]), r]))
  // a player who adds nothing is only filler: leave the trade out when it's as good and as fair without him
  const filler = r => r[2].length > 1 && r[2].some(p => { const x = by.get(key(r[0], r[2].filter(q => q !== p))); return x && x[3] >= r[3] - .002 && x[5] >= r[5] })
  return fits.filter(r => (!back.size || r[2].length === back.size) && !filler(r)).sort((a, b) => b[3] - a[3])
}

/** The first `n` of a list as a mix: at most two per team, and two for each number of players back, before the rest. */
function mix(list, n, steps = [[1, 2], [2, 2], [n, 2], [n, n]]) {
  const out = new Set(), count = f => [...out].filter(f).length
  for (const [size, team] of steps) for (const r of list) {
    if (out.size < n && !out.has(r) && count(x => x[0] === r[0]) < team && count(x => x[2].length === r[2].length) < size) out.add(r)
  }
  return list.filter(r => out.has(r))
}

function offers() {
  $('#back-fair').value = back.fair; $('#back-fv').textContent = back.fair
  if (!back.found) return
  const { team, send, fair } = back, all = offered(), fits = all.filter(r => r[5] >= fair), n = back.more ? 24 : 6
  const names = `<b>${list(send.filter(Boolean).map(p => esc(player(p).name)))}</b>`, who = team === state.me ? 'you' : esc(teamName(team)), risk = 'Some cost the other team, so they may say no.'
  // never an empty page: when few are this fair, the fairest of the others follow
  const rest = fits.length < 6 ? all.filter(r => r[5] < fair).sort((a, b) => b[5] - a[5]) : []
  $('#back-say').innerHTML = !all.length ? '' : `${fits.length || 'No'} ${fits.length === 1 ? 'trade' : 'trades'} for ${names} with a fairness of ${fair} or more${fits.length ? `, best for ${who} first. ${fits.some(r => r[4] < 0) ? risk : ''}` : '.'}`
  show($('#back'), mix(fits, n), team, all.length ? '' : `No trade for ${names} helps ${who} here. Try other players${back.size ? ' or any number back' : ''}.`)
  $('#back-more').hidden = back.more || fits.length <= n
  $('#near-say').innerHTML = rest.length ? `Less fair, but good for ${who}. ${risk.replace('Some cost', 'Some may cost')} The fairest come first.` : ''
  if (rest.length) show($('#near'), mix(rest, 6, [[6, 2], [6, 6]]), team, ''); else $('#near').innerHTML = ''
}

await page(async () => {
  if (!M) { main.innerHTML = '<h1>Trades</h1><p>The last week of the season has started, so a trade can’t change anything anymore.</p>'; return }
  if (f.partner === state.me || !f.partner) f.partner = [...teams.keys()].find(t => t !== state.me)
  f.give = []; f.get = []; f.from = ''
  const others = teamOptions().slice(1)
  main.innerHTML = `<h1 id="build">Trades</h1><div class="ctl">${select('Trade with', others, f.partner, 'partner')}</div>
    <div class="wide even"><div><div class="tb" id="board"></div><p class="note">Games: what each player has left from week ${D.weeks[0]} to the end of the playoffs (${D.end}).</p></div><section><h2 style="margin-top:0">What it does to your team</h2><div id="effect"></div></section></div>
    <h2>Good for your team</h2><p class="note">Each trade is tried in every week you have left, against your real opponents. The percentages show how much more or less often you’d win a week, and each category.</p><div class="ctl">${select('Sort by', [['me', 'Best for me'], ['mutual', 'Most mutual'], ['fair', 'Fairest']], f.sort, 'sort')}${select('Trade partner', [['', 'All teams'], ...others], '', 'from')}
    <label class="f">Minimum fairness <span id="fv">${f.fair}</span><input type="range" id="fair" min="0" max="100" step="5" value="${f.fair}"></label>
    ${[[1, '1-for-1'], [2, '2-for-2']].map(([n, l]) => `<label class="c"><input type="checkbox" data-n="${n}"${f.size[n] ? ' checked' : ''}>${l}</label>`).join('')}
    <label class="c"><input type="checkbox" id="both"${f.both ? ' checked' : ''}>Only if it helps both teams</label><label class="c"><input type="checkbox" id="inj"${f.hurt ? ' checked' : ''}>Include injured players</label></div>
    <div class="cards" id="ideas"></div>
    <h2>What could you get for them?</h2><p class="note">Pick who to send, for any team. You see who could come back. Raise the fairness for trades the other team is more likely to take. Players who are out are left out.</p>
    <div class="ctl small">${select('Team', teamOptions(), state.me, 'back-team')}<span id="send"></span>${select('Get back', [[0, 'Any number'], [1, '1 player'], [2, '2 players'], [3, '3 players']], back.size, 'back-size')}
    <label class="f">Minimum fairness <span id="back-fv">${back.fair}</span><input type="range" id="back-fair" min="0" max="100" step="5" value="${back.fair}"></label></div><p id="back-say"></p><div class="cards" id="back"></div><button type="button" class="btn" id="back-more" style="margin-top:.75rem" hidden>Show more trades</button><p id="near-say"></p><div class="cards" id="near"></div>
    <details><summary>How this is worked out</summary><ul><li>Every week from week ${D.weeks[0]} is played out against the real opponent: who plays on which day, who fits in the daily lineup, and who is injured. This week isn’t counted, because a trade takes a day or two to go through.</li>
    <li>The forecast is pulled toward what each team really scored in the weeks already played.</li><li>Playoff opponents aren’t known yet, so those weeks use the average opponent. They count double.</li>
    <li>If a side gets more players than it gives, it drops its least useful one. If it gets fewer, it picks up the best free player.</li><li>“What could you get for them?” leaves out trades where the sender gets back less than 80% of what it sends, in value over the nine categories or in points, rebounds and assists.</li><li>These are estimates, so don’t read much into a difference of a point or two.</li></ul></details>`
  $('#partner').onchange = e => { f.partner = +e.target.value; f.give = []; f.get = []; draw() }
  $('#sort').onchange = e => { f.sort = e.target.value; ideas() }
  $('#from').onchange = e => { f.from = e.target.value; ideas() }
  $('#fair').oninput = e => { f.fair = +e.target.value; $('#fv').textContent = f.fair; ideas() }
  for (const b of main.querySelectorAll('[data-n]')) b.onchange = () => { f.size[b.dataset.n] = b.checked; ideas() }
  $('#both').onchange = e => { f.both = e.target.checked; ideas() }
  $('#inj').onchange = e => { f.hurt = e.target.checked; ideas() }
  $('#back-team').onchange = e => { back.team = +e.target.value; back.send = [0, 0, 0]; returns() }
  $('#back-size').onchange = e => { back.size = +e.target.value; back.more = false; offers() }
  $('#back-fair').oninput = e => { back.fair = +e.target.value; back.more = false; offers() }
  $('#back-more').onclick = () => { back.more = true; offers() }
  back.team = state.me; back.send = [0, 0, 0]
  draw(); returns(); await ideas()
})
