// Change in a team's weekly chances after swapping players. The same calculation as FitModel in fantasy/fit.py.
import { phi } from './trade_model.js'

export function fitModel(F, team) {
  const f = F.factor[team], others = Object.keys(F.base).filter(t => +t !== +team).map(t => F.base[t])
  const zero = () => Array(24).fill(0), add = (a, id, k = 1) => a.map((v, i) => v + k * f * F.players[id][i])
  const now = F.roster[team].reduce((a, id) => add(a, id), zero()) // 11 means, 11 variances, 2 covariances
  const chances = m => F.cats.map(([k, lower], c) => {
    let mu, sd
    if (Array.isArray(k)) {
      const [made, att, cov] = k, A = Math.max(m[att], 1e-9)
      mu = m[made] / A
      sd = Math.sqrt(Math.max((m[11 + made] - 2 * mu * m[22 + cov] + mu * mu * m[11 + att]) / (A * A), 1e-12))
    } else { mu = m[k]; sd = Math.sqrt(Math.max(m[11 + k], 1e-9)) }
    const p = others.reduce((s, [om, os]) => s + phi((mu - om[c]) / Math.hypot(sd, os[c])), 0) / others.length
    return lower ? 1 - p : p
  })
  const base = chances(now)
  /** Change per category when `out` leave and `into` join. */
  const swap = (out, into) => {
    let m = now
    for (const id of out) m = add(m, id, -1)
    for (const id of into) m = add(m, id)
    return chances(m).map((p, c) => p - base[c])
  }
  /** The free players who help most, one after the other, to fill `n` open places. */
  function fillers(out, pool, n, score) {
    const picked = []
    while (picked.length < n) {
      let best = null, top = -Infinity
      for (const id of pool) {
        if (picked.includes(id)) continue
        const v = score(swap(out, [...picked, id]))
        if (v > top) { top = v; best = id }
      }
      if (best == null) break
      picked.push(best)
    }
    return picked
  }
  return { base, swap, fillers }
}
