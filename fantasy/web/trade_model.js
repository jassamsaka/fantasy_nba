// What a trade does to the rest of the season. The same calculation as SeasonOutlook in fantasy/outlook.py.
export const phi = x => { const z = Math.abs(x) / Math.SQRT2, t = 1 / (1 + .3275911 * z), e = 1 - t * (.254829592 + t * (-.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))) * Math.exp(-z * z); return .5 * (1 + Math.sign(x) * e) }

export function model(D) {
  const P = D.players, W = D.weeks, ids = Object.keys(D.roster).map(Number), cats = D.cats.map(c => c[0])

  /** The day's starters: most valuable first, moving others to another slot when that makes room. */
  function lineup(list) {
    const holder = Array(D.slots.length).fill(null)
    const place = (p, seen) => {
      for (let i = 0; i < D.slots.length; i++) {
        if (seen.has(i) || !P[p].s.includes(D.slots[i])) continue
        seen.add(i)
        if (holder[i] == null || place(holder[i], seen)) { holder[i] = p; return true }
      }
      return false
    }
    for (const [p] of list.sort((a, b) => b[1] - a[1])) { if (holder.every(h => h != null)) break; place(p, new Set()) }
    return holder.filter(h => h != null)
  }
  const plays = (p, day) => Array.isArray(P[p].p) ? +(day >= P[p].p[0]) : P[p].p

  /** Expected raw totals, variances and covariances of a roster in every week left. */
  function moments(roster) {
    return W.map(w => {
      const mean = Array(11).fill(0), v = Array(11).fill(0), c = [0, 0]
      for (const [day, teams] of D.days[w]) {
        const list = roster.filter(p => teams.includes(P[p].t)).map(p => [p, P[p].val * plays(p, day), plays(p, day)]).filter(x => x[2] > 0)
        const q = Object.fromEntries(list.map(x => [x[0], x[2]]))
        for (const p of lineup(list)) { for (let i = 0; i < 11; i++) { mean[i] += q[p] * P[p].m[i]; v[i] += q[p] * P[p].v[i] } c[0] += q[p] * P[p].c[0]; c[1] += q[p] * P[p].c[1] }
      }
      return [mean, v, c]
    })
  }
  /** Mean and spread of the nine categories, leaning toward what the team really did so far. */
  const dist = (t, m) => m.map(([mean, v, c], i) => {
    const n = D.days[W[i]].length, x = mean.map((a, k) => Math.max(a + n * D.shift[t][k], 0))
    return D.cats.map(([, k]) => {
      if (!Array.isArray(k)) return [x[k], D.spread * Math.sqrt(Math.max(v[k], 1e-9))]
      const A = Math.max(x[k[1]], 1e-9), r = x[k[0]] / A
      return [r, D.spread * Math.sqrt(Math.max((v[k[0]] - 2 * r * c[k[0] === 7 ? 0 : 1] + r * r * v[k[1]]) / (A * A), 1e-12))]
    })
  })
  const chances = (a, b) => a.map(([m, s], i) => { const p = phi((m - b[i][0]) / Math.hypot(s, b[i][1])); return D.cats[i][2] ? 1 - p : p })
  /** Chance to win more categories than the other side. */
  const weekChance = p => {
    let d = [1]
    for (const q of p) d = [...d, 0].map((v, k) => v * (1 - q) + (k ? d[k - 1] : 0) * q)
    return d.reduce((s, v, k) => s + v * (2 * k > p.length ? 1 : 2 * k === p.length ? .5 : 0), 0)
  }
  const base = Object.fromEntries(ids.map(t => [t, dist(t, moments(D.roster[t]))]))

  function outlook(team, changed = {}) {
    const d = { ...base, ...changed }
    let all = 0, chance = 0, count = 0
    const cat = cats.map(() => 0)
    const weeks = W.map((week, i) => {
      const opponent = D.opponent[team][i], against = opponent == null ? ids.filter(t => t !== team) : [opponent], ps = against.map(o => chances(d[team][i], d[o][i]))
      const p = ps.reduce((s, x) => s + weekChance(x), 0) / ps.length, playoff = week > D.regular, k = playoff ? D.double : 1
      all += k; chance += k * p
      cats.forEach((_, j) => { const v = ps.reduce((s, x) => s + x[j], 0) / ps.length; cat[j] += k * v; count += v })
      return { week, opponent, playoff, p }
    })
    return { weeks, chance: chance / all, expected: count / W.length, cats: Object.fromEntries(cats.map((c, j) => [c, cat[j] / all])) }
  }

  function roster(team, out, into, moves) {
    const size = D.roster[team].length, now = [...D.roster[team].filter(p => !out.includes(p)), ...into]
    while (now.length > size) { const worst = now.filter(p => !into.includes(p)).reduce((a, b) => P[b].use < P[a].use ? b : a); now.splice(now.indexOf(worst), 1); moves.push([team, 'drops', worst]) }
    if (now.length < size && D.free != null) { now.push(D.free); moves.push([team, 'adds', D.free]) }
    return now
  }
  const before = {}
  const today = t => before[t] ??= outlook(t)
  const after = (team, out, into, moves = []) => dist(team, moments(roster(team, out, into, moves)))
  function trade(me, partner, give, get, mineAfter) {
    const moves = [], changed = { [me]: mineAfter ?? after(me, give, get, moves), [partner]: after(partner, get, give, moves) }
    const [mine, theirs] = [me, partner].map(t => [today(t), outlook(t, changed)]), [a, b] = [mine, theirs].map(([x, y]) => y.expected - x.expected)
    const look = s => s.reduce((n, p) => n + P[p].look, 0), x = look(give), y = look(get), top = Math.max(x, y)
    return { me: mine, them: theirs, moves, theirGain: theirs[1].chance - theirs[0].chance,
      fairness: give.length && get.length ? 50 * (a > 0 && b > 0 ? Math.min(a, b) / Math.max(a, b) : 0) + 50 * (top > 0 ? Math.min(x, y) / top : 1) : 0 }
  }

  const box = p => ['PTS', 'REB', 'AST'].reduce((n, c) => n + P[p].m[D.cats.find(x => x[0] === c)[1]], 0), add = (list, f) => list.reduce((n, p) => n + f(p), 0)
  /** How much of what it sends a side gets back: in value over nine categories or in points, rebounds and assists once the
   * roster is back to size, whichever is less. One good fit can look fair while a team gives away far more than it gets. */
  function keeps(moves, team, out, into) {
    const mine = moves.filter(m => m[0] === team), look = p => P[p].look
    const also = what => mine.filter(m => m[1] === what).map(m => m[2])
    return Math.min(add(into, look) / Math.max(add(out, look), 1e-9), add([...into, ...also('adds')], box) / Math.max(add([...out, ...also('drops')], box), 1e-9))
  }

  const combos = (list, n, from = 0) => n === 0 ? [[]] : list.slice(from).flatMap((x, i) => combos(list, n - 1, from + i + 1).map(c => [x, ...c]))
  /** Every trade of `give` for as many players from one other team, worked out in full when it can help.
   * `allowed` says who may come back; `progress` gets the share done. Returns null once `stale()`. */
  async function returns(team, give, allowed, stale, progress = () => {}) {
    const all = ids.filter(t => t !== team).flatMap(t => { const pool = D.roster[t].filter(p => P[p] && allowed(p)); return combos(pool, give.length).map(get => [t, get]) }), found = []
    let last = performance.now()
    for (const [i, [partner, get]] of all.entries()) {
      const moves = [], mine = after(team, give, get, moves)
      // the partner's own change matters only in the weeks I play them, so a clear loss stays one
      if (outlook(team, { [team]: mine }).chance > today(team).chance - .02) {
        const e = trade(team, partner, give, get, mine)
        found.push([partner, give, get, e.me[1].chance - e.me[0].chance, e.theirGain, e.fairness, keeps(moves, team, give, get)])
      }
      if (performance.now() - last > 40) { // let the page breathe
        progress(i / all.length)
        await new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = () => { c.port1.close(); r() }; c.port2.postMessage(0) })
        if (stale()) return null
        last = performance.now()
      }
    }
    return found
  }
  /** Every team's forecast for one week, or for a normal week when none is given: the nine categories, its place in each, and the place by average of those. */
  function standings(changed = {}, week) {
    const d = { ...base, ...changed }, use = W.map((_, i) => i).filter(i => week ? W[i] === week : W[i] <= D.regular), weeks = use.length ? use : W.map((_, i) => i)
    const mean = Object.fromEntries(ids.map(t => [t, cats.map((_, j) => weeks.reduce((s, i) => s + d[t][i][j][0], 0) / weeks.length)]))
    const place = Object.fromEntries(ids.map(t => [t, cats.map((_, j) => 1 + ids.filter(o => D.cats[j][2] ? mean[o][j] < mean[t][j] : mean[o][j] > mean[t][j]).length)]))
    const avg = t => place[t].reduce((s, x) => s + x, 0)
    return Object.fromEntries(ids.map(t => [t, { avg: avg(t) / cats.length, place: 1 + ids.filter(o => avg(o) < avg(t)).length, cats: Object.fromEntries(cats.map((c, j) => [c, [mean[t][j], place[t][j]]])) }]))
  }
  /** My roster and the league once a trade is done, and how much win chance each of my players brings. */
  function afterTrade(me, partner, give, get) {
    const mine = roster(me, give, get, []), changed = { [me]: dist(me, moments(mine)) }
    if (partner) changed[partner] = after(partner, get, give)
    const chance = outlook(me, changed).chance
    const adds = Object.fromEntries(mine.filter(p => P[p]).map(p => [p, chance - outlook(me, { ...changed, [me]: dist(me, moments(mine.filter(x => x !== p))) }).chance]))
    return { adds, now: standings(), then: standings(changed), week: w => [standings({}, w), standings(changed, w)] }
  }
  return { outlook, trade, returns, afterTrade }
}
