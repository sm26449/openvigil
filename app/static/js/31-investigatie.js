/* ====================================================================
   Redarea mai multor camere pe un ceas comun: câte o bandă de acoperire pe cameră, golurile spuse
   pe dala camerei respective, și drumul înapoi spre fișă, căutare sau hartă.
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js.

   Ceasul comun = camera cea mai din urma dintre cele care redau; celelalte o asteapta. O camera
   ajunsa la un gol al ei nu sare inainte: fluxul i se opreste, dala spune pana cand lipseste
   materialul si porneste singura cand ceasul ajunge acolo.
   ==================================================================== */
import { S } from './state.js';
import { $, citesteJson, html, t } from './00-core.js';
import { inapoi } from './05-navigare.js';
import { curSegments, hms, localDay, pbDalaFlux, pbDate, pbGenAcum, pbLaSec, pbOpritDeOm, pbRed, pbSeek, playFrom, secOfDay, tlView, tlX } from './30-redare.js';

const PROASPAT = 60000;        // ziua de azi creste: acoperirea ei se reciteste dupa un minut
const TOLERANTA = 3;           // secunde: granita dintre fisiere nu e gol
const BLOCAT = 8000;           // o camera al carei flux sta atata nu mai tine ceasul in loc
const acop = new Map();        // camera -> {zi, la, seg: [[a, b]] | null (necitit)}
let gen = 0;

const camere = () => { const p = +$('#pb-cam').value; return [p, ...S.pbExtra.filter((x) => x !== p)]; };
const numele = (id) => (S.cameras.find((c) => c.id === id) || {}).name || t('cam {id}', { id });
const intervale = (seg, zi) => seg.map((g) => [secOfDay(g.start), g.end.slice(0, 10) > zi ? 86400 : secOfDay(g.end)]);

/* ---------- acoperirea ---------- */
async function incarcaBenzi() {
  const g = ++gen, zi = $('#pb-date').value, toate = camere();
  if (toate.length < 2) { $('#pb-benzi').classList.add('hidden'); $('#pb-benzi').innerHTML = ''; return; }
  await Promise.all(toate.map(async (ch) => {
    const v = acop.get(ch);
    if (v && v.zi === zi && v.seg && (zi !== localDay() || Date.now() - v.la < PROASPAT)) return;
    let seg = null;
    try {
      seg = ch === toate[0] && curSegments.length ? curSegments
        : (await citesteJson(`/api/recordings?channel=${ch}&start=${zi}T00:00:00Z&end=${zi}T23:59:59Z`, (x) => Array.isArray(x.segments), 60000)).segments;
    } catch {}
    if (g === gen) acop.set(ch, { zi, la: Date.now(), seg: seg && intervale(seg, zi) });
  }));
  if (g === gen) deseneaza(zi, toate);
}
const benzi = (zi, toate) => Object.fromEntries(toate.map((ch) => { const v = acop.get(ch); return [ch, v && v.zi === zi ? v.seg : null]; }));

function deseneaza(zi, toate) {
  const box = $('#pb-benzi'), b = benzi(zi, toate);
  box.innerHTML = html`${toate.map((ch) => {
    const seg = b[ch], min = seg ? Math.round(seg.reduce((a, [x, y]) => a + y - x, 0) / 60) : 0;
    const stare = !seg ? t('acoperirea nu s-a putut citi') : !seg.length ? t('nicio înregistrare') : t('înregistrat {min} min, intervale: {n}', { min, n: seg.length });
    return html`<div class="pb-banda" role="img" aria-label="${numele(ch)}: ${stare}" title="${numele(ch)}: ${stare}">${(seg || []).map(([x, y]) => html`<i data-a="${x}" data-b="${y}"></i>`)}<span>${numele(ch)}${seg && seg.length ? '' : ' · ' + stare}</span></div>`;
  })}<div class="pb-ceas hidden"></div>`;
  box.classList.remove('hidden');
  box.onclick = (e) => {
    const r = box.getBoundingClientRect(), sec = Math.max(0, Math.min(86399, tlView.start + (e.clientX - r.left) / r.width * tlView.span));
    if (pbDate === zi) pbSeek(sec); else playFrom(zi, sec);
  };
  asazaBenzi();
  asazaCeas($('#timeline')._cursorSec);
}
function asazaBenzi() {
  const a0 = tlView.start, b0 = a0 + tlView.span;
  for (const i of document.querySelectorAll('#pb-benzi i')) {
    const a = Math.max(+i.dataset.a, a0), b = Math.min(+i.dataset.b, b0);
    i.style.display = b > a ? '' : 'none';
    i.style.left = tlX(a); i.style.width = Math.max(0.15, (b - a) / tlView.span * 100) + '%';
  }
}
function asazaCeas(sec) {
  const c = document.querySelector('#pb-benzi .pb-ceas');
  if (!c) return;
  c.classList.toggle('hidden', sec == null || sec < tlView.start || sec > tlView.start + tlView.span);
  c.style.left = tlX(sec || 0);
}

/* ---------- cine reda si cine asteapta ---------- */
// null = nu mai are material dupa ora asta
function urmatorul(seg, sec) {
  if (seg.some(([a, b]) => sec >= a - TOLERANTA && sec < b - 1)) return sec;
  const u = seg.find(([a]) => a > sec);
  return u ? u[0] : null;
}
// {start, asteapta: {camera: secunda | null}}; o camera cu acoperirea necitita se incearca, nu se declara goala
function planifica(b, toate, sec) {
  const de = {};
  for (const ch of toate) de[ch] = b[ch] ? urmatorul(b[ch], sec) : sec;
  const v = Object.values(de).filter((x) => x !== null);
  if (!v.length) return null;
  const start = Math.min(...v);
  return { start, asteapta: Object.fromEntries(toate.filter((ch) => de[ch] === null || de[ch] > start + TOLERANTA).map((ch) => [ch, de[ch]])) };
}
async function planRedare(zi, toate, sec) {
  if (toate.some((ch) => { const v = acop.get(ch); return !v || v.zi !== zi || !v.seg; }) || zi === localDay()) await incarcaBenzi();
  return planifica(benzi(zi, toate), toate, sec);
}
function punGol(dala, ch, pana) {
  dala.dataset.gol = '1'; dala._pana = pana; dala._ch = ch;
  dala.innerHTML = html`<div class="pb-gol">${numele(ch)}<small>${pana === null ? t('Fără înregistrare până la sfârșitul zilei') : t('Fără înregistrare până la {ora}', { ora: hms(pana) })}</small></div>`;
}
async function reia(dala, zi, sec, g) {
  const ch = dala._ch, seg = benzi(zi, [ch])[ch], u = seg ? urmatorul(seg, sec) : sec;
  if (u === null || u > sec + TOLERANTA) { punGol(dala, ch, u); return; }     // ceasul a sarit peste materialul ei
  delete dala.dataset.gol; dala.dataset.porneste = '1';
  let d;
  try { d = await (await fetch(pbDalaFlux.adresa(ch, zi, sec, camere().length))).json(); } catch { d = { error: t('rețea') }; }
  if (g !== pbGenAcum()) return;
  delete dala.dataset.porneste;
  dala.innerHTML = ''; dala._viu = null;
  pbDalaFlux(dala, ch, d, sec, true);
}

// un pas al ceasului comun; intoarce ora comuna (sau `ultima`, cat nu reda nimeni inca)
function pasComun(zi, sec0, ultima) {
  const g = pbGenAcum(), dale = [...$('#player').querySelectorAll('.pb-dala:not(.vechi)')], acum = Date.now();
  const vii = [];
  for (const d of dale) {
    const v = d.dataset.gol ? null : d.querySelector('video');
    if (!v || !v.videoWidth) continue;
    const ora = pbLaSec(pbRed(v), sec0, v.currentTime), u = d._viu;
    const sarit = u && ora - u.ora > TOLERANTA + 4 * pbRed(v).viteza ? u.ora : null;     // a trecut peste un gol al ei
    if (!u || u.ct !== v.currentTime || d._asteapta || pbOpritDeOm()) d._viu = { ct: v.currentTime, ora, la: acum };
    if (acum - d._viu.la < BLOCAT) vii.push({ d, v, ora, sarit, nou: !u });
  }
  const goale = dale.filter((d) => d.dataset.gol);
  if (!vii.length) {
    // toate camerele sunt intr-un gol: ceasul trece la primul material
    const p = goale.filter((d) => d._pana !== null).map((d) => d._pana);
    if (goale.length && goale.length === dale.length && p.length && !pbOpritDeOm()) playFrom(zi, Math.min(...p));
    return ultima;
  }
  const T = Math.min(...vii.map((x) => x.ora));
  if (pbOpritDeOm()) return T;
  // toate cele care redau au sarit peste un gol, dar alta camera are material mai devreme: de acolo continuam
  const devreme = goale.filter((d) => d._pana !== null).map((d) => d._pana);
  if (vii.every((x) => x.sarit !== null) && devreme.length && Math.min(...devreme) < T - TOLERANTA) { playFrom(zi, Math.min(...devreme)); return ultima; }
  for (const x of vii) {
    const inainte = x.ora - T, et = x.d.querySelector('.pb-eticheta');
    if ((x.sarit !== null && inainte > TOLERANTA) || (x.nou && inainte > 10)) { x.d._viu = null; x.d._asteapta = false; punGol(x.d, x.d._ch, x.ora); continue; }
    if (!x.d._asteapta && inainte > 1.5) { x.d._asteapta = true; x.v.pause(); }
    else if (x.d._asteapta && inainte <= 0.3) { x.d._asteapta = false; x.v.play().catch(() => {}); }
    if (et) et.textContent = numele(x.d._ch) + (inainte > 2 ? ' · ' + t('așteaptă {n} s', { n: Math.round(inainte) }) : '');
  }
  for (const d of goale) if (d._pana !== null && T >= d._pana - 1) reia(d, zi, Math.max(T, d._pana), g);
  return T;
}

/* ---------- drumul inapoi ---------- */
// du redarea la un moment, tinand minte de unde: Inapoi (butonul sau cel al telefonului) redeschide
// fisa, cautarea sau cardul hartii exact cum erau
function laRedare(hash, eticheta, refa) {
  if (location.hash === hash) return;            // esti deja acolo: nu exista „inapoi"
  S.pbRetur = { hash: location.hash, eticheta, refa };
  location.hash = hash;
}
function arataRetur() {
  const b = $('#pb-retur');
  b.classList.toggle('hidden', !S.pbRetur);
  if (S.pbRetur) b.textContent = '← ' + S.pbRetur.eticheta;
}
$('#pb-retur').onclick = inapoi;

export { arataRetur, asazaBenzi, asazaCeas, incarcaBenzi, laRedare, pasComun, planRedare, planifica, punGol };
