/* ====================================================================
   Recunoasterea sunetelor (Setari -> Detectie): pornire, proba, camerele care aud, ascultare si verdict
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { $, html, lista, numeCam, t, toast } from './00-core.js';
import { post } from './10-live.js';

const FEL = { geam: 'Geam spart', alarma_fum: 'Alarmă de fum' };
const cand = (s) => new Date(s * 1000).toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });
const PRAGURI = [0.045, 0.07, 0.12];

/* Lista cu verdicte, fara derulare in derulare: cele fara verdict se vad mereu, cele judecate doar primele;
   restul la „Arata toate”. Ce s-a aratat o data ramane, ca randul sa nu dispara sub deget la apasare. */
function listaVerdicte(sel, l, rand) {
  const el = $(sel), vazute = el._vazute || (el._vazute = new Set());
  l.forEach((x, i) => { if (i < 5 || !('corect' in x)) vazute.add(x.id); });
  const ascunse = l.filter((x) => !vazute.has(x.id)).length;
  el.innerHTML = html`${lista(l.filter((x) => vazute.has(x.id)), rand, html`<p class="hint">${t('Nicio recunoaștere deocamdată.')}</p>`)}
    ${ascunse ? html`<button type="button" class="link-btn" data-toate>${t('Arată toate ({n})', { n: l.length })}</button>` : ''}`;
  const b = el.querySelector('[data-toate]');
  if (b) b.onclick = () => { l.forEach((x) => vazute.add(x.id)); listaVerdicte(sel, l, rand); };
}

function bilant(l) {
  const j = l.filter((x) => 'corect' in x), rest = l.length - j.length;
  return [rest ? t('Fără verdict: {n}.', { n: rest }) : '',
    j.length ? t('Verificate de tine: {n}. Adevărate: {bune}.', { n: j.length, bune: j.filter((x) => x.corect).length }) : ''].filter(Boolean).join(' ');
}

function arata(d) {
  $('#sun-activ').checked = d.activ;
  $('#sun-proba').checked = d.proba;
  $('#sun-prag').value = String(PRAGURI.reduce((a, b) => (Math.abs(b - d.prag_geam) < Math.abs(a - d.prag_geam) ? b : a)));
  const aud = d.camere.filter((c) => c.mut !== true), mute = d.camere.filter((c) => c.mut === true);
  $('#sun-camere').innerHTML = html`${aud.length ? html`<p>${t('Ascultă: {lista}', { lista: aud.map((c) => c.name).join(', ') })}</p>` : html`<p>${t('Nicio cameră cu microfon care să audă.')}</p>`}
    ${mute.length ? html`<p class="vx-nu">${t('Nu aud nimic: {lista}. Nivelul stă pe loc zi și noapte, deci probabil nu au microfon conectat.', { lista: mute.map((c) => c.name).join(', ') })}</p>` : ''}
    ${d.activ && d.stare.esecuri ? html`<p class="vx-nu">${t('Modelul pentru geam nu a răspuns de {n} ori din {total}; alarma de fum merge și fără el.', { n: d.stare.esecuri, total: d.stare.intrebari })}</p>` : ''}`;
  $('#sun-bilant').textContent = bilant(d.lista);
  listaVerdicte('#sun-lista', d.lista, (x) => html`<div class="sun-rand">
    <span><b>${t(FEL[x.fel] || x.fel)}</b> · ${numeCam(x.cam)} <span class="hint">${cand(x.ts)}${x.proba ? ' · ' + t('probă') : ''}</span></span>
    <audio controls preload="none" src="/api/sunete/${x.id}.wav"></audio>
    <span class="sun-v"><button type="button" data-id="${x.id}" data-v="1" aria-pressed="${x.corect === true ? 'true' : 'false'}">${t('Adevărat')}</button>
      <button type="button" data-id="${x.id}" data-v="0" aria-pressed="${x.corect === false ? 'true' : 'false'}">${t('Fals')}</button></span></div>`);
}

async function loadSunete() {
  try {
    const r = await fetch('/api/sunete');
    if (!r.ok) throw new Error(r.status);
    arata(await r.json());
  } catch { $('#sun-lista').innerHTML = html`<p class="hint">${t('Recunoașterile nu s-au putut citi.')}</p>`; }
}

async function schimba(corp) {
  const d = await post('/api/sunete', corp);
  if (d && d.camere) { arata(d); toast(t('Salvat')); } else loadSunete();     // refuzat: bifa revine la ce e pe server
}
$('#sun-activ').onchange = (e) => schimba({ activ: e.target.checked });
$('#sun-prag').onchange = (e) => schimba({ prag_geam: +e.target.value });
$('#sun-proba').onchange = (e) => {
  if (!e.target.checked && !confirm(t('Fără probă, sunetele recunoscute devin incidente și pot porni reguli. Continui?'))) { e.target.checked = true; return; }
  schimba({ proba: e.target.checked });
};
$('#sun-lista').addEventListener('click', async (e) => {
  const b = e.target.closest('button[data-v]');
  if (!b) return;
  const nou = b.getAttribute('aria-pressed') === 'true' ? null : b.dataset.v === '1';
  const d = await post(`/api/sunete/${b.dataset.id}/verdict`, { corect: nou });
  if (d && d.ok) loadSunete();
});

export { bilant, listaVerdicte, loadSunete };
