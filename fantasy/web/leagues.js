// The league row above the page menu: this league, and the + that opens one more league per press.
// Only this league has data. Accounts are examples until each site's sign-in and daily collection exist.
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const SITES = { ESPN: 1, Yahoo: 4, Fantrax: 2 } // how many example leagues a made-up account brings
const a = s => (s === 'ESPN' ? 'an ' : 'a ') + s
const { name, me, teams } = JSON.parse(document.getElementById('leagues-data').textContent)
const myTeam = document.getElementById('my-team')
let mine = me
try { mine = localStorage.getItem('team') in teams ? localStorage.getItem('team') : me } catch { /* private window */ }
const first = { id: 'espn-1', name, sub: teams[mine], live: true }
let accounts = []
try { accounts = (JSON.parse(localStorage.getItem('linked')) ?? []).filter(x => x.site in SITES) } catch { /* private window */ }
const save = () => { try { localStorage.setItem('linked', JSON.stringify(accounts)) } catch { /* private window */ } }
const all = [{ ...first, site: 'ESPN' }, ...accounts.flatMap(x => x.leagues.filter(l => l.open).map(l => ({ ...l, site: x.site, account: x.id })))]
const page = location.pathname.split('/').pop() || 'index.html'
const now = all.find(l => l.id === new URLSearchParams(location.search).get('league')) ?? all[0]
const href = (p, l) => p + (l === all[0] ? '' : `?league=${l.id}`)

const bar = document.createElement('div')
bar.className = 'leagues'; bar.role = 'navigation'; bar.ariaLabel = 'Leagues'
bar.innerHTML = Object.keys(SITES).map(s => `<div class="site"><b>${s}</b>${all.filter(l => l.site === s).map(l =>
  `<a href="${href(page, l)}"${l === now ? ' aria-current="true"' : ''}${l.live ? '' : ' class="empty"'}><strong>${esc(l.name)}</strong><small>${esc(l.live ? l.sub : 'Example')}</small></a>`).join('')}
  <button type="button" class="add" data-site="${s}" aria-label="Add ${a(s)} league"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg></button></div>`).join('')
document.querySelector('header').before(bar)
const on = bar.querySelector('[aria-current]')
const show = () => { // the league on screen stays in view on a phone
  const b = bar.getBoundingClientRect(), r = on.getBoundingClientRect()
  if (r.left < b.left || r.right > b.right) bar.scrollLeft += r.left - b.left - 16
}
show(); document.fonts.ready.then(show) // the names get their real width with the font
for (const el of document.querySelectorAll('header nav a')) el.href = href(el.getAttribute('href'), now) // the page menu keeps the league

const box = document.createElement('dialog')
box.className = 'add-league'; box.setAttribute('aria-labelledby', 'add-title')
document.body.append(box)
// One press opens one league. The first press on a site connects the account; later ones open its next league.
const open = l => { l.open = true; save(); location.href = `${page}?league=${l.id}` }
bar.onclick = e => {
  const site = e.target.closest('.add')?.dataset.site
  if (!site) return
  const linked = accounts.filter(x => x.site === site), next = linked.flatMap(x => x.leagues).find(l => !l.open)
  if (next) return open(next)
  const n = SITES[site], more = linked.length > 0
  box.innerHTML = `<h2 id="add-title">${more ? `Every ${site} league is open` : `Connect ${a(site)} account`}</h2>
    <p>${more ? `Connect another ${site} account to add more.` : `Sign in once. After that, each press of + opens one more of your leagues.`}</p>
    <p class="note">This is a preview, so there is no real sign-in. The example account has ${n} league${n > 1 ? 's' : ''}.</p>
    <div class="row"><button type="button" class="btn" data-close>Cancel</button><button type="button" class="btn order" data-go>Connect ${more ? 'another account' : site}</button></div>`
  box.querySelector('[data-close]').onclick = () => box.close()
  box.querySelector('[data-go]').onclick = () => {
    const id = `${site.toLowerCase()}-${Date.now().toString(36)}`, from = linked.flatMap(x => x.leagues).length
    const leagues = Array.from({ length: n }, (_, i) => ({ id: `${id}-${i + 1}`, name: `${site} league ${from + i + 1}` }))
    accounts.push({ id, site, leagues })
    open(leagues[0])
  }
  box.showModal(); box.querySelector('[data-go]').focus()
}
box.onclick = e => { // a press beside the window closes it
  const r = box.getBoundingClientRect()
  if (e.target === box && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) box.close()
}

myTeam.addEventListener('change', () => { bar.querySelector('small').textContent = teams[myTeam.value] })

if (now.live) import(document.body.dataset.page)
else {
  const title = document.querySelector('header nav [aria-current]').textContent
  document.querySelector('header label.f').hidden = document.getElementById('theme').hidden = true // site.js runs both, and it stays out here
  document.querySelector('footer').hidden = true
  document.querySelector('main').innerHTML = `<div class="connect"><h1>${esc(now.name)} is an example</h1>
    <p>With a real ${esc(now.site)} account, ${esc(title)} opens here with this league’s own teams, players and scores.</p>
    <div class="row"><a class="btn" href="${page}">Back to ${esc(all[0].name)}</a><button type="button" class="btn" id="hide">Hide this league</button><button type="button" class="btn" id="out">Disconnect ${esc(now.site)} account</button></div></div>`
  const go = () => { save(); location.href = page }
  document.getElementById('hide').onclick = () => { for (const l of accounts.flatMap(x => x.leagues)) if (l.id === now.id) l.open = false; go() }
  document.getElementById('out').onclick = () => { accounts = accounts.filter(x => x.id !== now.account); go() }
}
