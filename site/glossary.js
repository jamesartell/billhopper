'use strict';
/* Glossary: the tab, and the underlined words around the site. Terms live in data/glossary.json:
   t = term, d = meaning, also = other wordings to underline, mark = false keeps a term out of the underlining. */
{
const H = window.BH, {V, F, $, app, esc, num} = H; let G = [], RX = null, by = {}, failed = false;
F.glossary = {q: ''};
V.glossary = () => `<div class="lead"><h1>Glossary</h1><p class="soft">The words Congress uses, explained in a sentence or two. Around the site, point at or tap a word with a dotted underline to see what it means.</p></div><div class="f"><input type="search" id="f-q" data-f="q" value="${esc(F.glossary.q)}" placeholder="Search terms" aria-label="Search the glossary" style="max-width:480px"></div><div id="out"></div>`;
V.glossaryOut = () => { const q = F.glossary.q.trim().toLowerCase(), l = G.filter(g => !q || `${g.t} ${g.d} ${g.also.join(' ')}`.toLowerCase().includes(q)); if (!G.length) return `<p class="soft">${failed ? 'The glossary did not load. Reload the page to try again.' : 'Loading the glossary.'}</p>`; return l.length ? `<dl class="gl">${l.map(g => `<div><dt>${esc(g.t)}</dt><dd>${esc(g.d)}</dd></div>`).join('')}</dl>` : '<p class="soft">No matching terms.</p>'; };

/* Underline the first use of each term on a page. Links, buttons, headings, labels and forms are left alone. */
const SKIP = 'a,button,select,textarea,input,label,h1,h2,h3,h4,.say,#seats,legend,time,pre,.term,.res,.chip,.new,.names,.who,.cell,.party,[contenteditable]', QUIET = /^#(glossary|admin|edit|account|privacy|compare)/;
function mark() { if (!RX || QUIET.test(location.hash)) return; const seen = new Set([...app.querySelectorAll('.term')].map(e => e.dataset.t)), jobs = [], w = document.createTreeWalker(app, NodeFilter.SHOW_TEXT);
  for (let n; (n = w.nextNode()) && seen.size < G.length;) { if (n.data.length < 3 || !RX.test(n.data)) continue; if (n.parentElement.closest(SKIP)) continue; let last = 0, f = null;
    for (const m of n.data.matchAll(new RegExp(RX.source, 'gi'))) { const t = by[m[1].toLowerCase()]; if (seen.has(t.t)) continue; seen.add(t.t); f ??= document.createDocumentFragment(); f.append(n.data.slice(last, m.index)); const s = document.createElement('span'); s.className = 'term'; s.tabIndex = 0; s.dataset.t = t.t; s.textContent = m[0]; f.append(s); last = m.index + m[0].length; }
    if (f) { f.append(n.data.slice(last)); jobs.push([n, f]); } }
  jobs.forEach(([n, f]) => n.replaceWith(f)); }
let due = 0; const watch = new MutationObserver(() => { if (!due) due = requestAnimationFrame(() => { due = 0; if (cur && !cur.isConnected) hide(); watch.disconnect(); mark(); watch.observe(app, {childList: true, subtree: true}); }); });

/* One pop-up for the whole page, so tables cannot cut it off. */
const tip = document.createElement('div'); tip.id = 'tip'; tip.setAttribute('role', 'tooltip'); tip.hidden = true; document.body.append(tip); let cur = null, bye = 0;
function show(e) { clearTimeout(bye); if (cur === e) return; hide(); const g = G.find(g => g.t === e.dataset.t); if (!g) return; cur = e; tip.innerHTML = `<b>${esc(g.t)}</b>${esc(g.d)}`; tip.hidden = false; e.setAttribute('aria-describedby', 'tip');
  const r = e.getClientRects()[0], b = tip.getBoundingClientRect(), wide = document.documentElement.clientWidth, over = r.top - b.height - 8; tip.style.left = Math.max(12, Math.min(r.left, wide - b.width - 12)) + 'px'; tip.style.top = (over > 8 ? over : r.bottom + 8) + 'px'; }
function hide() { clearTimeout(bye); if (cur) cur.removeAttribute('aria-describedby'); cur = null; tip.hidden = true; }
const later = () => { clearTimeout(bye); bye = setTimeout(hide, 180); };
const on = e => e.target.closest?.('.term');
document.addEventListener('mouseover', e => { const t = on(e); if (t) show(t); else if (cur && tip.contains(e.target)) clearTimeout(bye); }); document.addEventListener('mouseout', e => { if (cur && (on(e) || tip.contains(e.target)) && document.activeElement !== cur) later(); });
document.addEventListener('focusin', e => { const t = on(e); if (t) show(t); else if (cur) hide(); }); document.addEventListener('focusout', e => { if (on(e)) later(); });
document.addEventListener('click', e => { const t = on(e); if (t) show(t); else if (cur && !tip.contains(e.target)) hide(); }); document.addEventListener('keydown', e => { if (e.key === 'Escape') hide(); }); addEventListener('scroll', () => cur && hide(), {passive: true, capture: true}); addEventListener('hashchange', hide);

H.pull('glossary', '').then(l => { G = l.map(g => ({...g, also: g.also || []})); const all = G.filter(g => g.mark !== false).flatMap(g => [g.t, ...g.also].flatMap(w => [w, w + 's']).map(w => [w.toLowerCase(), g])); by = Object.fromEntries(all.reverse()); RX = new RegExp('\\b(' + Object.keys(by).sort((a, b) => b.length - a.length).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')\\b', 'i'); watch.observe(app, {childList: true, subtree: true}); mark(); })
  .catch(() => { failed = true; }).finally(() => { if (H.D.meta && /^#glossary/.test(location.hash)) H.render(true); });
}
