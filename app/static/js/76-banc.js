/* ====================================================================
   Bancul de proba al urmaririi (AI → Banc de proba): omul vede fiecare clip si scrie ce s-a
   intamplat de fapt (obiecte, treceri pe sensuri, episoade); bancul (app/banc.py, ca job) trece
   clipurile prin urmarirea din productie si le puncteaza pe asteptarile de acum.
   Liniile clipului se deseneaza peste video, cu sageata sensului „intra” (acelasi semn ca
   ai_analytics.crossings: partea pozitiva a dreptei p1→p2).
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js.
   ==================================================================== */
import { $, html, lista, runJob, t, toast } from './00-core.js';
import { post } from './10-live.js';

const ETICHETE = [['person', 'oameni'], ['car', 'mașini'], ['truck', 'camioane'], ['bus', 'autobuze'],
  ['motorcycle', 'motociclete'], ['dog', 'câini'], ['cat', 'pisici']];
let bc = { clipuri: [], rulare: null };
let bcCur = -1;

function vizibile() {
  return bc.clipuri.map((c, i) => [c, i]).filter(([c]) => !$('#bc-nec').checked || !c.completat);
}

function stareClip(c) {
  if (!c.completat) return html`<span class="n" title="${t('necompletat')}">○</span>`;
  if (!c.rezultat) return html`<span class="n" title="${t('completat; nerulat încă')}">●</span>`;
  return c.diferente.length
    ? html`<span class="n st-rau" title="${t('{n} diferențe la ultima rulare', { n: c.diferente.length })}">✕ ${c.diferente.length}</span>`
    : html`<span class="n st-ok" title="${t('bancul a numărat exact')}">✓</span>`;
}

function deseneazaLista() {
  $('#bc-list').innerHTML = lista(vizibile(), ([c, i]) => html`<div class="ad-row${i === bcCur ? ' on' : ''}" data-i="${i}" role="button" tabindex="0">
      <span>${c.nume}</span>${stareClip(c)}</div>`, t('Niciun clip. Clipurile se taie din înregistrări cu scripts/banc.py taie (vezi docs/tracking-benchmark.md).'));
  for (const el of $('#bc-list').querySelectorAll('.ad-row')) {
    el.onclick = () => arata(+el.dataset.i);
    el.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); arata(+el.dataset.i); } };
  }
  const n = bc.clipuri.length, compl = bc.clipuri.filter((c) => c.completat).length;
  $('#ai-stare-banc').textContent = t('{n} clipuri · {c} completate', { n, c: compl });
  const r = bc.rulare;
  $('#bc-scor').textContent = r ? t('Ultima rulare ({la}): {exacte}/{total} verificări exacte, eroare {err}, {ce}/{cl} clipuri fără nicio diferență',
    { la: r.la, exacte: r.scor.exacte, total: r.scor.verificari, err: r.scor.eroare_abs, ce: r.scor.clipuri_exacte, cl: r.scor.clipuri })
    : t('Bancul n-a rulat încă.');
}

async function loadBanc(pastreaza = true) {
  let d;
  try { d = await (await fetch('/api/banc')).json(); } catch { return; }
  if (d.error) return;
  const nume = bcCur >= 0 && bc.clipuri[bcCur] ? bc.clipuri[bcCur].nume : null;
  bc = d;
  bcCur = pastreaza && nume ? bc.clipuri.findIndex((c) => c.nume === nume) : -1;
  deseneazaLista();
  if (bcCur < 0 && bc.clipuri.length) {
    const prim = bc.clipuri.findIndex((c) => !c.completat);
    arata(prim >= 0 ? prim : 0);
  }
}

function camp(k, v, eticheta) {
  return html`<label>${eticheta} <input type="number" min="0" max="10000" data-k="${k}" value="${v ?? ''}"></label>`;
}

function arata(i) {
  const c = bc.clipuri[i];
  if (!c) return;
  bcCur = i;
  deseneazaLista();
  const v = $('#bc-video');
  v.src = `/api/banc/video/${encodeURIComponent(c.nume)}`;
  v.playbackRate = +(document.querySelector('.bc-viteza .on')?.dataset.v || 1);
  $('#bc-info').textContent = t('camera {cam} · {cand} · {s} s', { cam: c.cam, cand: c.inceput, s: Math.round(c.durata) })
    + (c.completat_la ? ' · ' + t('completat la {la}', { la: c.completat_la }) : '');
  const a = c.asteptat || {};
  $('#bc-obiecte').innerHTML = html`${ETICHETE.map(([k, n]) => camp('obiecte.' + k, (a.obiecte || {})[k], t(n)))}`;
  const linii = c.linii || [];
  $('#bc-treceri-fs').classList.toggle('hidden', !linii.length);
  $('#bc-treceri').innerHTML = html`${linii.map((ln) => {
    const nume = ln.name || 'linie', tr = (a.treceri || {})[nume] || {};
    return html`${camp(`treceri.${nume}.intra`, tr.intra, t('{linie}: intră', { linie: nume }))}${camp(`treceri.${nume}.iese`, tr.iese, t('{linie}: iese', { linie: nume }))}`;
  })}`;
  for (const k of ['episoade', 'persoane_max']) $(`#bc-form [data-k="${k}"]`).value = a[k] ?? '';
  $('#bc-nota').value = c.nota && !c.nota.startsWith('completeaza `asteptat`') ? c.nota : '';
  const r = c.rezultat;
  $('#bc-rezultat').innerHTML = !r ? html`${t('Clipul n-a fost încă prin bancul rulat.')}` : html`
    <div>${t('obiecte: {o} · încă în cadru la final (nepunctate): {f} · treceri: {tr} · episoade: {e}', {
      o: JSON.stringify(r.obiecte || {}), f: JSON.stringify(r.la_final || {}), tr: JSON.stringify(r.treceri || {}), e: r.episoade })}</div>
    ${c.diferente.length ? html`<div>${t('Diferențe față de ce ai scris:')} ${c.diferente.map((x) => `${x.cheie} ${x.asteptat}→${x.obtinut}`).join(' · ')}</div>` : ''}`;
  deseneazaLinii();
}

/* liniile clipului peste video; video-ul e „contain” in cutia lui, deci calculam unde e imaginea */
function deseneazaLinii() {
  const v = $('#bc-video'), cv = $('#bc-linii'), c = bc.clipuri[bcCur];
  const W = v.clientWidth, H = v.clientHeight;
  cv.width = W; cv.height = H;
  const g = cv.getContext('2d');
  g.clearRect(0, 0, W, H);
  if (!c || !v.videoWidth) return;
  const k = Math.min(W / v.videoWidth, H / v.videoHeight);
  const w = v.videoWidth * k, h = v.videoHeight * k, ox = (W - w) / 2, oy = (H - h) / 2;
  const P = ([x, y]) => [ox + x * w, oy + y * h];
  g.lineWidth = 3; g.font = '600 13px system-ui, sans-serif';
  for (const ln of c.linii || []) {
    if (!ln.p1 || !ln.p2) continue;
    const [ax, ay] = P(ln.p1), [bx, by] = P(ln.p2);
    g.strokeStyle = '#ff3b30'; g.fillStyle = '#ff3b30';
    g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.stroke();
    // sensul „intra” = partea pozitiva a dreptei: normala (-dy, dx) in coordonatele imaginii
    const dx = bx - ax, dy = by - ay, L = Math.hypot(dx, dy) || 1;
    const nx = -dy / L, ny = dx / L, mx = (ax + bx) / 2, my = (ay + by) / 2, s = 34;
    g.beginPath(); g.moveTo(mx - nx * s, my - ny * s); g.lineTo(mx + nx * s, my + ny * s); g.stroke();
    g.beginPath();
    g.moveTo(mx + nx * (s + 10), my + ny * (s + 10));
    g.lineTo(mx + nx * s - ny * 8, my + ny * s + nx * 8);
    g.lineTo(mx + nx * s + ny * 8, my + ny * s - nx * 8);
    g.fill();
    g.fillText(`${ln.name || 'linie'} · ${t('intră')}`, mx + nx * (s + 14) + 4, my + ny * (s + 14) + 4);
  }
}

function citesteForm() {
  const a = { obiecte: {}, treceri: {}, episoade: null, persoane_max: null };
  for (const el of $('#bc-form').querySelectorAll('input[data-k]')) {
    const val = el.value === '' ? null : +el.value;
    const p = el.dataset.k.split('.');
    if (p[0] === 'obiecte') a.obiecte[p[1]] = val;
    else if (p[0] === 'treceri') {
      const sens = p.pop(), linie = p.slice(1).join('.');
      (a.treceri[linie] = a.treceri[linie] || {})[sens] = val;
    } else a[p[0]] = val;
  }
  return a;
}

$('#bc-form').onsubmit = async (e) => {
  e.preventDefault();
  const c = bc.clipuri[bcCur];
  if (!c) return;
  const d = await post(`/api/banc/clip/${encodeURIComponent(c.nume)}`, { asteptat: citesteForm(), nota: $('#bc-nota').value });
  if (!d || d.error) return;
  Object.assign(c, { asteptat: d.asteptat, completat: d.completat });
  toast(d.completat ? t('Salvat ✓') : t('Salvat — fără nimic de punctat'));
  await loadBanc();
  // urmatorul necompletat dupa cel curent, altfel urmatorul din lista
  const rest = bc.clipuri.map((x, i) => [x, i]).filter(([, i]) => i > bcCur);
  const urm = rest.find(([x]) => !x.completat) || rest[0];
  if (urm) arata(urm[1]);
};
$('#bc-gol').onclick = () => { for (const el of $('#bc-form').querySelectorAll('input[data-k]')) el.value = ''; };
$('#bc-sterge').onclick = async () => {
  const c = bc.clipuri[bcCur];
  if (!c || !confirm(t('Ștergi clipul {nume} din banc (video + așteptări)?', { nume: c.nume }))) return;
  const r = await fetch(`/api/banc/clip/${encodeURIComponent(c.nume)}`, { method: 'DELETE' });
  if (!r.ok) { toast(t('Nu s-a putut șterge'), true); return; }
  bcCur = -1;
  loadBanc(false);
};
$('#bc-nec').onchange = deseneazaLista;
$('#bc-ruleaza').onclick = async () => {
  const j = await runJob('/api/banc/ruleaza', { method: 'POST' }, { download: false });
  if (j && j.stare === 'gata') { toast(t('Bancul a terminat ✓')); loadBanc(); }
};
for (const b of document.querySelectorAll('.bc-viteza button')) {
  b.onclick = () => {
    for (const x of document.querySelectorAll('.bc-viteza button')) x.classList.toggle('on', x === b);
    $('#bc-video').playbackRate = +b.dataset.v;
  };
}
$('#bc-video').addEventListener('loadedmetadata', deseneazaLinii);
window.addEventListener('resize', () => { if (!$('#aipane-banc').classList.contains('hidden')) deseneazaLinii(); });
document.addEventListener('keydown', (e) => {
  if ($('#aipane-banc').classList.contains('hidden') || $('#ai').classList.contains('hidden')) return;
  if (e.target.closest('input, textarea, select, button, [role="button"]') || e.ctrlKey || e.metaKey || e.altKey) return;
  const v = $('#bc-video');
  if (e.key === ' ') { e.preventDefault(); if (v.paused) v.play(); else v.pause(); }
  else if (e.key === 'ArrowLeft') { e.preventDefault(); v.currentTime = Math.max(0, v.currentTime - 2); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); v.currentTime += 2; }
});

export { loadBanc };
