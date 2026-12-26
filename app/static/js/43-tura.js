/* ====================================================================
   Raportul de tură din „Cât ai lipsit”: goluri de înregistrare, camere fără analiză, evenimente
   recuperate târziu, ultima copie. Fiecare rând duce la locul lui (redare, jurnal filtrat, Setări).
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js.
   ==================================================================== */
import { $, ADMIN, html, t } from './00-core.js';
import { showEv } from './05-navigare.js';

const MAX_CAM = 6;
const durata = (s) => (s < 3600 ? t('{m} min', { m: Math.max(1, Math.round(s / 60)) }) : t('{h} h {m} min', { h: Math.floor(s / 3600), m: Math.round((s % 3600) / 60) }));
const PARTI = () => ({ goluri: t('golurile din înregistrare'), fara_analiza: t('camerele fără analiză'), tarzii: t('evenimentele întârziate'), copie: t('copia de siguranță') });

// merita aratat raportul si cand nu a fost niciun incident?
const turaAreCeva = (d) => !!d && (Object.values(d).includes(null) || d.goluri.length > 0 || d.fara_analiza.length > 0 || d.tarzii > 0 || !!(d.copie && !d.copie.ok));

// cu 10 s inainte de inceput: se vede ultimul cadru bun, apoi lipsa
function legatura(r, nume) {
  if (r.cam == null) return html`<span>${t('toate camerele')} (${durata(r.sec)})</span>`;
  const [h, m, s] = r.primul.slice(11).split(':').map(Number);
  return html`<a href="#pb/${r.cam}/${r.primul.slice(0, 10)}/${Math.max(0, h * 3600 + m * 60 + s - 10)}">${nume(r.cam)} (${durata(r.sec)})</a>`;
}
const rand = (titlu, lst, nume) => html`<li><b>${titlu}</b> ${lst.slice(0, MAX_CAM).map((r) => html`${legatura(r, nume)} `)}${lst.length > MAX_CAM ? t('și încă {n}', { n: lst.length - MAX_CAM }) : ''}</li>`;

function turaHtml(d, nume, cand) {
  if (!d) return '';
  const necitite = Object.entries(PARTI()).filter(([k]) => d[k] === null).map(([, v]) => v);
  const r = [];
  if (d.goluri && d.goluri.length) r.push(rand(t('Lipsește înregistrarea:'), d.goluri, nume));
  if (d.fara_analiza && d.fara_analiza.length) r.push(rand(t('Fără analiză AI:'), d.fara_analiza, nume));
  if (d.tarzii) r.push(html`<li><b>${t('Evenimente recuperate târziu:')}</b> <button type="button" class="link-btn abs-tarzii">${d.tarzii}</button></li>`);
  if (d.copie) {
    const cp = d.copie.la ? cand(d.copie.la) : t('niciuna');
    r.push(html`<li class="${d.copie.ok ? '' : 'rau'}"><b>${t('Ultima copie de siguranță:')}</b> ${ADMIN ? html`<a href="#set/unelte">${cp}</a>` : cp}${d.copie.ok ? '' : ' · ' + t('prea veche sau lipsă')}</li>`);
  }
  if (necitite.length) r.push(html`<li class="rau">${t('Nu s-au putut citi: {lista}', { lista: necitite.join(', ') })}</li>`);
  return r.length ? html`<ul class="abs-tura">${r}</ul>` : '';
}

function leagaTura(box, deLa) {
  const b = box.querySelector('.abs-tarzii');
  if (b) b.onclick = () => {
    for (const id of ['ev-tip', 'ev-cam', 'ev-sev', 'ev-day']) $('#' + id).value = '';
    $('#ev-tarzii').checked = true; $('#ev-tarzii').dataset.deLa = deLa;
    showEv('jurnal');
  };
}

export { leagaTura, turaAreCeva, turaHtml };
