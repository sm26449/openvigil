/* ====================================================================
   O singura cautare, din antet (campul sau tasta /): textul merge la cautarea semantica
   (poze), un numar de inmatriculare la istoricul LPR, un nume la istoricul persoanei, si
   orice cuvant la jurnalul de evenimente. Rezultatele vin intr-o singura grila, cu chips
   de filtru (Toate / Poze / Numere / Persoane / Jurnal) si perioada; click = fisa evenimentului.
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js.
   ==================================================================== */
import { S } from './state.js';
import { $, DET_RO, fdia, html, lista, t } from './00-core.js';
import { AL_RO, EV_TIP_RO } from './40-evenimente.js';
import { openFisa } from './45-fisa.js';
import { openSemanticReview } from './49-semantic-review.js';

const PLACUTA = /^[A-Z]{1,2}\s?\d{2,3}\s?[A-Z]{3}$/i;
let qRez = [], qCat = '', qUltim = '';
let qAnswer = '', qPeriod = '';
let qQuestion = false;
let qConcept = '';
let qEroare = false, qGen = 0, qEsecuri = [];   // qEroare: toate sursele au esuat (#11); qGen:
// ultima cautare castiga (#2); qEsecuri: sursele picate, pentru avertisment de rezultate partiale (E2).

async function cauta(q) {
  q = (q || '').trim();
  if (!q) return;
  const gen = ++qGen;
  qUltim = q;
  qConcept = q;
  const dlg = $('#cauta'); if (!dlg) return;
  $('#cauta-q').textContent = q;
  $('#cauta-info').textContent = t('caut…');
  $('#cauta-grid').innerHTML = '';
  qAnswer = ''; qPeriod = ''; qQuestion = false;
  if (!dlg.open) dlg.showModal();
  const zile = +($('#cauta-zile').value || 30);
  const names = Object.fromEntries(S.cameras.map((c) => [c.id, c.name]));
  // Contoare LOCALE per cerere (nu module-level): doua cautari concurente nu-si mai amesteca
  // numaratoarea. null = sursa a esuat (retea sau raspuns non-ok); un rezultat gol vine ca
  // {..:[]} (truthy) — asa distingem o cautare picata de una care chiar n-a gasit nimic.
  let ok = 0;
  const esecuri = [];
  const j = async (u, nume) => {
    try { const r = await fetch(u); const d = await r.json(); if (!r.ok || d.error) { esecuri.push(nume); return d; } ok++; return d; }
    catch { esecuri.push(nume); return null; }
  };
  const qd = fdia(q);
  const [sem, pl, jur, hist] = await Promise.all([
    PLACUTA.test(q) ? null : j(`/api/search?q=${encodeURIComponent(q)}&days=${zile}&limit=40`, t('Poze')),   // un numar nu e o descriere de poza
    j(`/api/plates?q=${encodeURIComponent(q.replace(/\s+/g, ''))}`, t('Numere')),
    j(`/api/journal?limit=300&text=${encodeURIComponent(q)}&zile=${zile}`, t('Jurnal')),   // descrierile VLM, rezumatele episoadelor, nume, numere (fara diacritice)
    j(`/api/faces/history?name=${encodeURIComponent(q)}&limit=60`, t('Persoane')),
  ]);
  if (gen !== qGen) return;   // o cautare mai noua a pornit intre timp — nu publicam rezultate vechi
  qEsecuri = esecuri;
  qAnswer = sem?.raspuns || sem?.error || '';
  qPeriod = sem?.period || '';
  qQuestion = sem?.kind === 'question' || sem?.raspuns !== undefined;
  qConcept = sem?.concept || q;
  qEroare = ok === 0 && qEsecuri.length > 0;
  // Perioada uniforma pe TOATE sursele (audit E3): numerele si persoanele nu au filtru de perioada
  // pe server, deci le taiem client-side la aceeasi fereastra ca semantic/jurnal (`zile`).
  const taiat = new Date(Date.now() - zile * 86400000);
  const cutoffZi = `${taiat.getFullYear()}-${String(taiat.getMonth() + 1).padStart(2, '0')}-${String(taiat.getDate()).padStart(2, '0')}`;
  const inFereastra = (ts) => (ts || '').slice(0, 10) >= cutoffZi;
  const rez = [];
  for (const g of sem?.aparitii || []) {
    const stamp = g.cover_t || g.inceput;
    rez.push({ cat: 'poze', cam: g.cover_cam || g.camere[0], t: stamp, rel: rez.length,
      titlu: sem.concept, poza: g.coperta, tip: g.source || 'detectie', det: sem.concept,
      id: g.event_id, weak: g.weak, confirmed: g.confirmed });
  }
  // pozele semantice vin ordonate dupa POTRIVIRE; pastram rangul ca sa putem sorta dupa relevanta (audit E4)
  ((sem && sem.results) || []).forEach((p, i) => {
    rez.push({ cat: 'poze', cam: p.cam, t: `${p.day} ${p.time}`, rel: i, titlu: t(DET_RO[p.label] || AL_RO[p.label] || p.label) + (p.sursa === 'scena' ? ' 🧩' : ''), poza: p.url, tip: 'detectie', det: p.label, weak: p.weak, confirmed: p.confirmed });
  });
  for (const r of ((pl && pl.reads) || [])) {
    if (!inFereastra(r.t)) continue;
    if (!qd || fdia(r.numar).includes(qd.replace(/\s+/g, '')) || fdia(r.nume || '').includes(qd)) {
      rez.push({ cat: 'numere', cam: r.cam, t: r.t, titlu: r.numar + (r.nume ? ` (${r.nume})` : ''), poza: r.url, tip: 'numar', det: r.numar });
    }
  }
  for (const h of ((hist && hist.history) || [])) {
    if (!inFereastra(h.t)) continue;
    rez.push({ cat: 'persoane', cam: h.cam, t: h.t, titlu: `${h.nume} · ${Math.round(h.sim * 100)}%`, tip: 'persoana', det: h.nume, cine: h.nume });
  }
  const qcuv = qd.split(/\s+/).filter(Boolean);
  for (const e of ((jur && jur.events) || [])) {
    const txt = fdia([t(EV_TIP_RO[e.tip] || e.tip), e.eticheta ? t(DET_RO[e.eticheta] || e.eticheta) : '', e.nume, e.numar, e.text, e.vlm, e.context, names[e.cam]].filter(Boolean).join(' '));
    if (qcuv.every((w) => txt.includes(w))) {
      const descr = e.text || e.vlm || '';          // descrierea VLM / rezumatul episodului, in cuvintele lor
      rez.push({ cat: 'jurnal', cam: e.cam, t: e.t, titlu: t(EV_TIP_RO[e.tip] || e.tip) + (descr ? ': ' + descr.slice(0, 80) : e.eticheta || e.nume || e.numar ? ': ' + t(DET_RO[e.eticheta] || e.eticheta || e.nume || e.numar) : ''), tip: e.tip, sev: e.sev, id: e.id, det: e.eticheta || e.nume || e.numar || '', cine: e.nume || '', poza: e.poza && e.tip && e.tip.startsWith('scena') ? `/api/cam/${e.cam}/scena/fisier/${e.poza}` : undefined });
    }
  }
  // dedup (jurnal vs poze la aceeasi secunda pe aceeasi camera) si ordine: cele mai noi primele
  const vazut = new Set();
  qRez = rez.filter((r) => { const k = `${r.cat}|${r.cam}|${r.t}|${r.poza || r.id || r.det || ''}`; if (vazut.has(k)) return false; vazut.add(k); return true; })
    .sort((a, b) => (b.t || '').localeCompare(a.t || ''));
  // pozele semantice sunt ordonate dupa potrivire, nu timp: le tinem primele cand filtrul e „Poze”
  qRender();
}

function qRender() {
  const names = Object.fromEntries(S.cameras.map((c) => [c.id, c.name]));
  let items = qCat ? qRez.filter((r) => r.cat === qCat) : qRez;
  // la filtrul „Poze" pastram ordinea dupa POTRIVIRE (rangul semantic), nu cronologica — altfel
  // relevanta cautarii se pierdea (audit E4). Celelalte categorii / „Toate" raman dupa timp.
  if (qCat === 'poze' || qQuestion) items = [...items].sort((a, b) =>
    (a.cat === 'poze' ? a.rel ?? 1e9 : 1e9) - (b.cat === 'poze' ? b.rel ?? 1e9 : 1e9));
  items = items.slice(0, 120);
  const nr = {}; for (const r of qRez) nr[r.cat] = (nr[r.cat] || 0) + 1;
  for (const b of document.querySelectorAll('#cauta-chips button')) {
    const c = b.dataset.cat; b.classList.toggle('on', c === qCat);
    b.textContent = b.dataset.txt + (c ? ` ${nr[c] || 0}` : ` ${qRez.length}`);
  }
  // rezultate partiale: unele surse au raspuns, altele au picat — o spunem explicit, ca lista sa
  // nu para completa (audit E2)
  const partial = qEsecuri.length ? ' · ' + t('rezultate parțiale — indisponibile: {surse}', { surse: qEsecuri.join(', ') }) : '';
  $('#cauta-info').textContent = (qRez.length
    ? (qCat ? t('{n} rezultate pentru „{q}”', { n: items.length, q: qUltim })
      : t('{n} rezultate din toate sursele pentru „{q}”', { n: items.length, q: qUltim }))
    // fara rezultate: daca TOATE sursele interogate au esuat, e o eroare, nu „gol"
    : qEroare ? t('Căutarea nu a mers — reîncearcă')
    : t('nimic pentru „{q}”', { q: qUltim })) + (qPeriod ? ` · ${qPeriod}` : '') + partial;
  $('#cauta-grid').innerHTML = html`${qAnswer ? html`<div class="ask-answer">${qAnswer}</div>` : ''}` + lista(items, (r, i) => html`
    <button class="q-item" data-i="${i}" data-cat="${r.cat}">
      ${r.poza ? html`<img src="${r.poza}" alt="" loading="lazy">` : html`<span class="q-noimg">${r.cat === 'persoane' ? '👤' : '•'}</span>`}
      <span class="q-main"><span class="q-titlu">${r.titlu}</span><span class="hint">${names[r.cam] || 'cam ' + r.cam} · ${r.t}</span>${r.confirmed ? html`<span class="hint">${t('Confirmat pentru această descriere')}</span>` : ''}${r.weak ? html`<span class="hint">${t('Potrivire slabă — verifică imaginile.')}</span>` : ''}</span>
    </button>`, '');
  for (const b of $('#cauta-grid').querySelectorAll('.q-item')) {
    b.onclick = () => { const r = items[+b.dataset.i]; $('#cauta').close(); openFisa({ cam: r.cam, t: r.t, tip: r.tip, sev: r.sev, id: r.id, det: r.det, poza: r.poza, cine: r.cine,
      inapoi: () => { if (!$('#cauta').open) $('#cauta').showModal(); } }); };
  }
}

$('#cauta') && (() => {
  $('#cauta-close').onclick = () => $('#cauta').close();
  $('#cauta-learn').onclick = () => openSemanticReview(qConcept || qUltim, { days: +$('#cauta-zile').value });
  $('#cauta').onclick = (e) => { if (e.target.id === 'cauta') $('#cauta').close(); };
  for (const b of document.querySelectorAll('#cauta-chips button')) { b.dataset.txt = b.textContent; b.onclick = () => { qCat = b.dataset.cat; qRender(); }; }
  $('#cauta-zile').onchange = () => cauta(qUltim);
  const inp = $('#q-global');
  inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { cauta(inp.value); e.preventDefault(); } });
  $('#cauta-again').addEventListener('keydown', (e) => { if (e.key === 'Enter') { cauta($('#cauta-again').value); e.preventDefault(); } });
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName) && !document.querySelector('dialog[open]')) { inp.focus(); inp.select(); e.preventDefault(); }
  });
})();

export { cauta };
