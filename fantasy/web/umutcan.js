// Umutcan's view: one page about winning the playoffs. It shares only the data files with the other pages, not their code or
// style, so the two designs can change on their own. tests/umutcan_view_test.py checks the parts of the files used here.
const $ = q => document.querySelector(q)
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const get = async path => { const r = await fetch(`${path}?v=${document.body.dataset.built}`); if (!r.ok) throw new Error(`${path}: ${r.status}`); return r.json() }
const core = await get('data/core.json').catch(e => { $('main').innerHTML = '<p>The numbers couldn’t be loaded. Reload the page to try again.</p>'; throw e })
// the rest can be missing, before the season or after it: its section is left out
const [season, daily, ideas] = await Promise.all(['data/season.json', 'daily.json', `data/ideas/${core.me}.json`].map(f => get(f).catch(() => null)))

const me = core.me, team = Object.fromEntries(core.teams.map(([id, name, star]) => [id, { name, star }]))
const who = id => core.players[id] ?? ['Unknown player', '']
const names = ids => ids.map(id => esc(who(id)[0])).join(', ')
const pct = p => p > 0 && p < .005 ? '<1%' : p < 1 && p > .995 ? '>99%' : Math.round(p * 100) + '%'
const nth = n => n + (n % 100 > 10 && n % 100 < 14 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] ?? 'th')
const signed = n => (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n)
const tone = p => p >= .6 ? 'good' : p <= .4 ? 'bad' : 'even'
const photo = id => id ? `<img src="https://a.espncdn.com/combiner/i?img=/i/headshots/nba/players/full/${id}.png&w=96&h=70" alt="" loading="lazy">` : ''
const section = (title, note, body) => `<section><h2>${title}</h2>${note ? `<p class="note">${note}</p>` : ''}${body}</section>`

const odds = season?.odds?.[me] ? Object.entries(season.odds).map(([t, [title, final, , round]]) => ({ t: +t, title, final, round })).sort((a, b) => b.title - a.title) : []
const rivals = odds.filter(o => o.t !== me).slice(0, 4)

function race() {
  if (!odds.length) return ''
  const mine = odds.find(o => o.t === me), place = 1 + odds.filter(o => o.title > mine.title).length, best = odds[0], top = best.title || 1
  return `<section class="hero"><p class="big">${pct(mine.title)}</p><h1>chance to win the title</h1>
    <p>${place === 1 ? `You are the favourite${rivals[0] ? `, ahead of ${esc(team[rivals[0].t].name)} at ${pct(rivals[0].title)}` : ''}.` : `${nth(place)} of ${odds.length}. ${esc(team[best.t].name)} leads at ${pct(best.title)}.`}
      You reach the final ${pct(mine.final)} of the time.</p></section>` +
    section('Title race', '', `<ol class="race">${odds.map((o, i) => `<li class="${o.t === me ? 'me' : ''}"><span class="n">${i + 1}</span><span class="name">${esc(team[o.t].name)}</span>
      <span class="bar" aria-hidden="true"><i style="width:${(100 * o.title / top).toFixed(1)}%"></i></span><b>${pct(o.title)}</b></li>`).join('')}</ol>`)
}

function week() {
  const m = daily?.matchup
  if (!m) return ''
  const [w, l, t] = m.score_now_w_l_t, d = m.days_left_including_today
  const show = (c, v) => v == null ? '–' : c.endsWith('%') ? (100 * v).toFixed(1) + '%' : Math.round(v).toLocaleString('en-US')
  const rows = [...m.categories].sort((a, b) => b.chance_to_win - a.chance_to_win)
  const row = r => `<tr><th scope="row">${esc(r.category)}</th><td>${show(r.category, r.me_now)}<small>${show(r.category, r.me_projected)}</small></td><td>${show(r.category, r.opp_now)}<small>${show(r.category, r.opp_projected)}</small></td>
    <td class="chance ${tone(r.chance_to_win)}"><span class="bar" aria-hidden="true"><i style="width:${Math.round(100 * r.chance_to_win)}%"></i></span><b>${pct(r.chance_to_win)}</b></td></tr>`
  return section('This week', `Week ${m.week} against ${esc(m.opponent)}, ${d ? `${d} day${d === 1 ? '' : 's'} left` : 'finished'}.`,
    `<div class="score"><div><b>${w}–${l}${t ? `–${t}` : ''}</b><small>score now</small></div><div><b>${pct(m.chance_to_win_week)}</b><small>to win the week</small></div><div><b>${m.starts_left_me_vs_opp.join(' v ')}</b><small>games left</small></div></div>
    <table class="cats"><thead><tr><th scope="col">Category</th><th scope="col">You</th><th scope="col">Them</th><th scope="col">Your chance</th></tr></thead>
      <tbody>${rows.slice(0, 5).map(row).join('')}</tbody><tbody class="rest"><tr class="cut"><td colspan="4">Win the five above and the week is yours</td></tr>${rows.slice(5).map(row).join('')}</tbody></table>
    <p class="note">Small numbers: where each side is heading by the end of the week.</p>`)
}

function moves() {
  const out = [], issues = daily?.today?.lineup_issues ?? [], p = daily?.pickups
  if (issues.length) out.push(`<h3>Fix your lineup</h3><ul class="issues">${issues.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`)
  if (p) {
    const best = p.players.filter(x => x.week_win_chance_change_pts > 0).sort((a, b) => b.week_win_chance_change_pts - a.week_win_chance_change_pts).slice(0, 3)
    out.push(`<h3>Pick up</h3>` + (best.length ? `<p class="note">For this week, in place of ${esc(p.drop)}.</p><ul class="moves">${best.map(x => {
      const helps = Object.entries(x.this_week_win_rate_change_pts).filter(([, v]) => v >= 5).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([c]) => c)
      return `<li>${photo(x.player_id)}<div><b>${esc(x.name)}</b><small>${esc(x.team)}, ${x.games_left_this_week} game${x.games_left_this_week === 1 ? '' : 's'} left${helps.length ? `. Helps ${helps.join(', ')}` : ''}</small></div><span class="gain">${signed(x.week_win_chance_change_pts)}%<small>chance to win this week</small></span></li>`
    }).join('')}</ul>` : '<p class="note">No free agent clearly raises your chance this week.</p>'))
  }
  // fair trades that help both sides: the best one with each team, the simplest when several are as good
  const seen = new Set(), trades = (ideas?.[0] ?? []).filter(r => r[4] > 0 && r[5] >= 50).sort((a, b) => b[3] - a[3] || a[1].length - b[1].length || b[4] - a[4])
    .filter(r => !seen.has(r[0]) && seen.add(r[0])).slice(0, 3)
  if (trades.length) out.push(`<h3>Trade</h3><p class="note">Fair offers that help both teams.</p><ul class="moves trades">${trades.map(([t, give, take, gain]) => `<li><div><small>${esc(team[t].name)}${rivals.some(r => r.t === t) ? ' <em>title rival</em>' : ''}</small>
    <p><span>Give</span>${names(give)}</p><p><span>Get</span>${names(take)}</p></div><span class="gain">${signed(Math.round(gain * 100))}%<small>chance to win a week</small></span></li>`).join('')}</ul>`)
  return out.length ? section('What to do', '', out.join('')) : ''
}

function threats() {
  if (!rivals.length || !season.versus?.[me]) return ''
  const versus = new Map(season.versus[me].map(([t, win, cats]) => [t, { win, cats }]))
  return section('Playoff threats', 'Your chance in a playoff round against the teams most likely to win the title, and in each category. Five categories win it.',
    rivals.filter(r => versus.has(r.t)).map(r => { const v = versus.get(r.t)
      return `<article><header>${photo(team[r.t].star)}<h3>${esc(team[r.t].name)}</h3><span><b>${pct(v.win)}</b> you win</span></header>
        <dl>${core.cats.map((c, i) => `<div class="${tone(v.cats[i])}"><dt>${esc(c)}</dt><dd>${pct(v.cats[i])}</dd></div>`).join('')}</dl></article>` }).join('') +
    '<p class="note key"><i class="good"></i>You are ahead <i class="even"></i>Close <i class="bad"></i>They are ahead</p>')
}

$('#team').textContent = team[me].name
$('#updated').textContent = core.updated
$('main').innerHTML = race() + week() + moves() + threats() || '<p>There is nothing to show yet.</p>'
