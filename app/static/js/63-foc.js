/* ====================================================================
   Foc si fum in imagine (Setari -> Detectie): pornire, proba, ce a recunoscut si verdictul
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { $, html, lista, numeCam, t, toast } from './00-core.js';
import { post } from './10-live.js';

const FEL = { foc: 'Foc', fum: 'Fum' };
const PARERE = { confirmata: 'confirmat de a doua verificare', infirmata: 'a doua verificare spune că nu e', indisponibila: 'a doua verificare nu a răspuns' };
const cand = (s) => new Date(s * 1000).toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' });

function arata(d) {
  $('#foc-activ').checked = d.activ;
  $('#foc-activ').disabled = !d.instalat && !d.activ;
  $('#foc-proba').checked = d.proba;
  $('#foc-vlm').checked = d.vlm;
  const sel = $('#foc-prag'), v = [...sel.options].map((o) => +o.value);
  sel.value = sel.options[v.indexOf(v.reduce((a, b) => (Math.abs(b - d.prag) < Math.abs(a - d.prag) ? b : a)))].value;
  const s = d.stare;
  $('#foc-stare').innerHTML = html`${!d.instalat ? html`<p class="vx-nu">${t('Modelul pentru foc și fum nu este instalat.')}</p>` : ''}
    ${d.instalat && d.activ ? html`<p>${t('Se uită la {n} camere.', { n: d.camere.length })}</p>` : ''}
    ${d.activ && !d.camere.length ? html`<p class="vx-nu">${t('Nicio cameră nu are urmărirea pornită, deci nu are la ce să se uite.')}</p>` : ''}
    ${d.activ && s && s.eroare ? html`<p class="vx-nu">${t('Verificarea nu merge acum: {e}', { e: s.eroare })}</p>` : ''}
    ${d.activ && !s ? html`<p class="vx-nu">${t('Serviciul AI nu răspunde.')}</p>` : ''}`;
  const judecate = d.lista.filter((x) => 'corect' in x);
  $('#foc-bilant').textContent = judecate.length ? t('Verificate de tine: {n}. Adevărate: {bune}.', { n: judecate.length, bune: judecate.filter((x) => x.corect).length }) : '';
  $('#foc-lista').innerHTML = html`${lista(d.lista, (x) => html`<div class="sun-rand">
    ${x.poza ? html`<a href="/api/foc/${x.id}.jpg" target="_blank" rel="noopener"><img class="foc-poza" loading="lazy" src="/api/foc/${x.id}.jpg" alt="${t('Locul recunoscut, încadrat')}"></a>` : ''}
    <span><b>${t(FEL[x.fel] || x.fel)}</b> · ${numeCam(x.cam)} <span class="hint">${cand(x.ts)}${x.proba ? ' · ' + t('probă') : ''}${PARERE[x.confirmare] ? ' · ' + t(PARERE[x.confirmare]) : ''}</span></span>
    <span class="sun-v"><button type="button" data-id="${x.id}" data-v="1" aria-pressed="${x.corect === true ? 'true' : 'false'}">${t('Adevărat')}</button>
      <button type="button" data-id="${x.id}" data-v="0" aria-pressed="${x.corect === false ? 'true' : 'false'}">${t('Fals')}</button></span></div>`,
  html`<p class="hint">${t('Nicio recunoaștere deocamdată.')}</p>`)}`;
}

async function loadFoc() {
  try {
    const r = await fetch('/api/foc');
    if (!r.ok) throw new Error(r.status);
    arata(await r.json());
  } catch { $('#foc-lista').innerHTML = html`<p class="hint">${t('Recunoașterile nu s-au putut citi.')}</p>`; }
}

async function schimba(corp) {
  const d = await post('/api/foc', corp);
  if (d && d.lista) { arata(d); toast(t('Salvat')); } else loadFoc();     // refuzat: revine la ce e pe server
}
$('#foc-activ').onchange = (e) => schimba({ activ: e.target.checked });
$('#foc-vlm').onchange = (e) => schimba({ vlm: e.target.checked });
$('#foc-prag').onchange = (e) => schimba({ prag: +e.target.value });
$('#foc-proba').onchange = (e) => {
  if (!e.target.checked && !confirm(t('Fără probă, focul și fumul recunoscute devin incidente și pot porni reguli. Continui?'))) { e.target.checked = true; return; }
  schimba({ proba: e.target.checked });
};
$('#foc-lista').addEventListener('click', async (e) => {
  const b = e.target.closest('button[data-v]');
  if (!b) return;
  const nou = b.getAttribute('aria-pressed') === 'true' ? null : b.dataset.v === '1';
  const d = await post(`/api/foc/${b.dataset.id}/verdict`, { corect: nou });
  if (d && d.ok) loadFoc();
});

export { loadFoc };
