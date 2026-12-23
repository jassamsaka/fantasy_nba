// The bets of one NBA game: full game, first half and quarters, with lines you can move to match a bookmaker's.
import { $, core, esc, pills, onPills, pct } from './site.js'

export const odds = p => (1 / Math.min(Math.max(p, .01), .99)).toFixed(2)
const phi = z => { // normal distribution, Abramowitz and Stegun 26.2.17
  const t = 1 / (1 + .2316419 * Math.abs(z)), d = .3989422804 * Math.exp(-z * z / 2)
  const p = d * t * (.31938153 + t * (-.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
  return z > 0 ? 1 - p : p
}
export const above = (line, mean, sd) => 1 - phi((line - mean) / sd)
const between = (lo, hi, mean, sd) => above(lo - .5, mean, sd) - above(hi + .5, mean, sd)
const ahead = (line, mean, sd) => above(Math.abs(line) === .5 ? 0 : line, mean, sd) // a game's margin: it never ends level
const start = mean => Math.floor(mean) + .5
const sign = v => (v > 0 ? '+' : '−') + Math.abs(v)
const PARTS = { game: 'the game', h1: 'the first half', q1: 'quarter 1', q2: 'quarter 2', q3: 'quarter 3', q4: 'quarter 4' }

/** g: the game's line in betting.json; d: its details; players: [name, team, points forecast, chance(k) to score at least k]. */
export function bets(el, g, d, players) {
  const [, , , a, h, , , win, realA, realH] = g, { parts, double, sweep, most, fewest } = d.bets
  const lines = {}
  let tab = 'likely'
  // real [home margin, points of both teams] of each part, once it has been played
  const real = {}
  if (realH != null) real.game = [realH - realA, realH + realA]
  if (d.quarters) {
    const [qa, qh] = d.quarters, of = ix => { const s = q => ix.reduce((t, i) => t + q[i], 0); return [s(qh) - s(qa), s(qh) + s(qa)] }
    Object.assign(real, { h1: of([0, 1]), q1: of([0]), q2: of([1]), q3: of([2]), q4: of([3]) })
  }
  const team = (part, home) => { const [m, t, sm, st] = parts[part]; return [(t + (home ? m : -m)) / 2, Math.hypot(sm, st) / 2] }
  const realTeam = (part, home) => real[part] && (real[part][1] + (home ? 1 : -1) * real[part][0]) / 2

  // options: [name, chance, did it happen (undefined: not known)]
  const row = (name, note, options, key) => {
    const best = Math.max(...options.map(o => o[1])), top = options.length === 2 && best < .52 ? null : best // no favourite in a coin flip
    return `<div class="bet"><div><strong>${esc(name)}</strong><small>${esc(note)}</small></div>${key ? `<div class="step"><button type="button" class="btn" data-line="${key}" data-by="-1" aria-label="Lower the line">−</button><button type="button" class="btn" data-line="${key}" data-by="1" aria-label="Raise the line">+</button></div>` : ''}
      <div class="opts">${options.map(([n, p, hit]) => `<div class="${p === top ? 'top' : ''}${hit ? ' hit' : ''}"><span>${esc(n)}${hit ? ' ✓' : ''}</span><b>${pct(p)}</b><small>${odds(p)}</small></div>`).join('')}</div></div>`
  }
  const overUnder = (name, key, mean, sd, got) => {
    const line = lines[key] ??= start(mean), o = above(line, mean, sd)
    return row(name, `Forecast ${mean.toFixed(0)}, usually ${Math.round(mean - 1.28 * sd)} to ${Math.round(mean + 1.28 * sd)}${got == null ? '' : `. Real: ${got}`}`,
      [[`Over ${line}`, o, got == null ? undefined : got > line], [`Under ${line}`, 1 - o, got == null ? undefined : got < line]], key)
  }
  const points = part => overUnder('Total points', part + '-t', parts[part][1], parts[part][3], real[part]?.[1])
  const both = part => [false, true].map(home => overUnder(`${home ? h : a} points`, part + (home ? '-h' : '-a'), ...team(part, home), realTeam(part, home))).join('')
  const handicap = part => {
    const [m, , sd] = parts[part], key = part + '-m', x = lines[key] ??= start(m), o = (part === 'game' ? ahead : above)(x, m, sd), got = real[part]?.[0]
    return row('Handicap', `${m >= 0 ? h : a} should win ${PARTS[part]} by ${Math.abs(m).toFixed(1)}. −4.5 means a win by 5 or more; +4.5 also wins with a loss by up to 4`,
      [[`${a} ${sign(x)}`, 1 - o, got == null ? undefined : got < x], [`${h} ${sign(-x)}`, o, got == null ? undefined : got > x]], key)
  }
  const three = part => { // quarters and halves can end level
    const [m, , sd] = parts[part], ph = above(.5, m, sd), pa = 1 - above(-.5, m, sd), got = real[part]?.[0]
    return [[a, pa, got == null ? undefined : got < 0], ['Level', 1 - ph - pa, got === 0 || undefined], [h, ph, got == null ? undefined : got > 0]]
  }
  const [M, T, SM, ST] = parts.game, got = real.game
  const full = () => {
    const by = (lo, hi) => [[a, -1], [h, 1]].map(([t, s]) => [`${t} by ${lo}${hi > 99 ? '+' : `–${hi}`}`, s > 0 ? ahead(lo - .5, M, SM) - ahead(hi + .5, M, SM) : ahead(-hi - .5, M, SM) - ahead(-lo + .5, M, SM), got && s * got[0] >= lo && s * got[0] <= hi])
    const mid = 10 * Math.floor(T / 10), cut = [mid - 10, mid, mid + 10, mid + 20]
    const bands = [[0, cut[0] - 1], ...cut.slice(0, 3).map(c => [c, c + 9]), [cut[3], 999]]
    const half = { H: h, A: a, D: 'Level' }, side = v => v > 0 ? 'H' : v < 0 ? 'A' : 'D'
    const q = ['q1', 'q2', 'q3', 'q4'].map(k => real[k])
    const best = f => { if (!q[0]) return -1; const t = q.map(x => x[1]), v = f(...t); return t.filter(x => x === v).length > 1 ? 4 : t.indexOf(v) }
    const rank = (name, p, i) => row(name, 'Points of both teams together', p.map((v, j) => [j < 4 ? `Quarter ${j + 1}` : 'Tied', v, i < 0 ? undefined : i === j]))
    const sweeps = (home, p) => { const all = q[0] ? q.every(x => (home ? x[0] : -x[0]) > 0) : null; return row(`${home ? h : a} wins all four quarters`, 'Rare, even for a strong favourite', [['Yes', p, all ?? undefined], ['No', 1 - p, all == null ? undefined : !all]]) }
    return row('Winner', 'Overtime counts', [[a, 1 - win, got && got[0] < 0], [h, win, got && got[0] > 0]]) + handicap('game') + points('game') + both('game') +
      row('Winning margin', 'Which team wins, and by how many points', [...by(1, 5), ...by(6, 10), ...by(11, 999)]) +
      row('Total points range', 'Points of both teams together, overtime counts', bands.map(([lo, hi], i) => [i ? hi > 900 ? `${lo}+` : `${lo}–${hi}` : `Under ${hi + 1}`, i ? between(lo, hi, T, ST) : 1 - above(hi + .5, T, ST), got && got[1] >= lo && got[1] <= hi])) +
      row('Half time / full time', 'Who leads at half time, then who wins the game', Object.entries(double).map(([k, p]) => [`${half[k[0]]} / ${half[k[1]]}`, p, real.h1 && k === side(real.h1[0]) + side(got[0])])) +
      rank('Highest-scoring quarter', most, best(Math.max)) + rank('Lowest-scoring quarter', fewest, best(Math.min)) + sweeps(false, sweep[1]) + sweeps(true, sweep[0])
  }
  const likely = () => {
    const homeFav = M >= 0, fav = homeFav ? h : a, s = homeFav ? 1 : -1, picks = []
    const add = (name, note, p, hit) => picks.push([name, note, p, hit])
    add(`${fav} to win`, 'Overtime counts', homeFav ? win : 1 - win, got && s * got[0] > 0)
    const x = Math.floor(s * M - .7 * SM) + .5
    add(`${fav} ${sign(-x)}`, x < 0 ? `Wins, or loses by ${Math.floor(-x)} or fewer` : `Wins by ${Math.ceil(x)} or more`, ahead(x, s * M, SM), got && s * got[0] > x)
    const t = Math.floor(T - .7 * ST) + .5
    add(`Over ${t} total points`, 'Both teams together', above(t, T, ST), got && got[1] > t)
    const [fm, fs] = team('game', homeFav), f = Math.floor(fm - .7 * fs) + .5
    add(`${fav} over ${f} points`, 'Only this team', above(f, fm, fs), got && realTeam('game', homeFav) > f)
    const lead = three('h1')[homeFav ? 2 : 0]
    add(`${fav} leads at half time`, 'Level at half time loses', lead[1], lead[2])
    players.map(p => [p, [30, 25, 20, 15, 10].find(k => p.atLeast(k) >= .7)]).filter(x => x[1]).sort((x, y) => y[1] - x[1] || y[0].atLeast(y[1]) - x[0].atLeast(x[1])).slice(0, 3)
      .forEach(([p, k]) => add(`${p.name} ${k}+ points`, 'If he plays', p.atLeast(k), p.real == null ? undefined : p.real >= k))
    picks.sort((x, y) => y[2] - x[2])
    return `<p>${Math.max(win, 1 - win) < .55 ? `<b>The winner is close to a coin flip in this game.</b> ` : ''}These have the highest chances here. A high chance also pays little: a bet is only worth it when the bookmaker’s odds are higher than the fair odds below.</p>
      <div class="picks">${picks.map(([n, note, p, hit]) => `<div class="${hit ? 'hit' : ''}"><div><strong>${esc(n)}${got ? hit ? ' ✓' : hit === false ? ' ✕' : '' : ''}</strong><small>${esc(note)}</small></div><b>${pct(p)}</b><small>Fair odds ${odds(p)}</small></div>`).join('')}</div>`
  }
  const tabs = {
    likely: ['Most likely', likely],
    game: ['Full game', full],
    h1: ['First half', () => row('First half winner', 'Half time can be level', three('h1')) + handicap('h1') + points('h1') + both('h1')],
    q: ['Quarters', () => `<p>Single quarters are hard to call: this season the stronger team won only 52 to 58% of them.</p><div class="wide even">${[1, 2, 3, 4].map(i => `<section><h3>Quarter ${i}</h3>${row('Winner', 'A quarter can be level', three('q' + i)) + points('q' + i) + both('q' + i)}</section>`).join('')}</div>`],
  }
  el.innerHTML = `<h2>Bets</h2><p>Percentages are chances, the small number is the fair odds. Use − and + to set the same line as your bookmaker.</p>
    <div class="ctl">${pills(Object.entries(tabs).map(([k, v]) => [k, v[0]]), tab, 'bet-tab', 'Bets')}</div><div id="bet-list"></div>`
  const draw = () => { $('#bet-list', el).innerHTML = tabs[tab][1]() }
  onPills($('#bet-tab', el), v => { tab = v; draw() })
  $('#bet-list', el).onclick = e => {
    const b = e.target.closest('[data-line]')
    if (!b) return
    lines[b.dataset.line] += +b.dataset.by
    draw()
    $(`[data-line="${b.dataset.line}"][data-by="${b.dataset.by}"]`, el).focus()
  }
  draw()
}
