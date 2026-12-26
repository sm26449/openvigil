/* ====================================================================
   Fisa evenimentului: un singur loc pentru orice eveniment (din flux, jurnal, incidente):
   poza, clipul, ce / cine / unde / cand, si toate actiunile — reda momentul, confirma / fals,
   la dosar, export 30 s, regula din asta. Dialog nativ (Esc, focus, inertizare gratis).
   Deschidere: openFisa({cam, t: 'YYYY-MM-DD HH:MM:SS', tip, sev, id, det, poza, cat}) sau orice
   element cu data-fisa='{...json...}' (delegare pe document).
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js.
   ==================================================================== */
import { S } from './state.js';
import { $, ADMIN, CAN_ACT, DET_RO, html, t } from './00-core.js';
import { post } from './10-live.js';
import { AL_RO, EV_TIP_RO, evCompact, openCases, openClip } from './40-evenimente.js';
import { laRedare } from './31-investigatie.js';
import { deschidePartajare } from './44-partajare.js';
import { regulaDin } from './70-ai.js';

const SEV_RO = { info: 'informativ', atentie: 'atenție', critic: 'critic' };
let fisaEv = null;

function fisaCe(ev) {
  const tip = t(EV_TIP_RO[ev.tip] || AL_RO[ev.tip] || DET_RO[ev.tip] || ev.tip || 'Eveniment');
  const det = ev.det ? t(DET_RO[ev.det] || AL_RO[ev.det] || ev.det) : '';
  return det && det !== tip ? `${tip}: ${det}` : tip;
}
function fisaSec(t) { const [h, m, s] = t.slice(11).split(':').map(Number); return h * 3600 + m * 60 + s; }

// istoricul alertei (conditie, reguli, AI, canale, verdict): se cere abia cand e deschis; raspunsul
// unei fise parasite intre timp nu se scrie peste cea noua
async function incarcaExplicatia() {
  const ev = fisaEv, el = $('#fisa-explicatie-rez');
  el.textContent = t('se încarcă…');
  let d;
  try { d = await (await fetch(`/api/incidents/${encodeURIComponent(ev.id)}/explicatie`)).json(); } catch { d = null; }
  if (fisaEv !== ev) return;
  if (!d || d.error || !d.randuri) { el.textContent = (d && d.error) || t('Istoricul nu s-a putut citi.'); return; }
  el.innerHTML = html`<ul>${d.randuri.map((r) => html`<li class="${'ex-' + (r.stare || 'info')}"><b>${r.ce}</b> <span>${r.text}</span></li>`)}</ul>${d.nota ? html`<p class="hint">${d.nota}</p>` : ''}`;
}

function openFisa(ev) {
  const dlg = $('#fisa'); if (!dlg || !ev || !ev.t) return;
  const ex = $('#fisa-explicatie'), aceeasi = !!(fisaEv && ev.id && fisaEv.id === ev.id && dlg.open);
  fisaEv = ev;
  ex.classList.toggle('hidden', !ev.id);
  if (!aceeasi) { ex.open = false; $('#fisa-explicatie-rez').textContent = ''; }
  else if (ex.open) incarcaExplicatia();                 // verdictul tocmai dat se vede si aici
  const cam = S.cameras.find((c) => c.id === +ev.cam);
  const zi = ev.t.slice(0, 10), ora = ev.t.slice(11, 19);
  $('#fisa-title').textContent = fisaCe(ev);
  $('#fisa-sev').textContent = SEV_RO[ev.sev] ? t(SEV_RO[ev.sev]) : '';
  $('#fisa-sev').className = 'chip sev-' + (ev.sev || 'info') + (ev.sev ? '' : ' hidden');
  $('#fisa-meta').innerHTML = html`<div><b>${t('Unde')}</b> ${cam ? cam.name : 'cam ' + ev.cam}</div>
    <div><b>${t('Când')}</b> ${zi} ${ora}</div>${ev.cine ? html`<div><b>${t('Cine')}</b> ${ev.cine}</div>` : ''}${
    ev.stare ? html`<div><b>${t('Stare')}</b> ${ev.tratat_de === 'auto' && ev.stare !== 'nou' ? t('închis automat') : ev.stare === 'confirmat' ? t('confirmat') : ev.stare === 'fals' ? t('alarmă falsă') : t('de tratat')}${ev.tratat_de && ev.tratat_de !== 'auto' && ev.stare !== 'nou' ? ' ' + t('de {cine}', { cine: ev.tratat_de }) : ''}</div>` : ''}`;
  const img = $('#fisa-img');
  if (ev.poza) { img.src = ev.poza; img.classList.remove('hidden'); } else { img.removeAttribute('src'); img.classList.add('hidden'); }
  $('#fisa-noimg').classList.toggle('hidden', !!ev.poza);
  $('#fisa-tratare').classList.toggle('hidden', !(ev.id && CAN_ACT));
  $('#fisa-regula').classList.toggle('hidden', !ADMIN);
  $('#fisa-reid').classList.toggle('hidden', !(ev.poza && /\/snapshots\/|\/api\/flux\/thumb\//.test(ev.poza)));
  // 30 s in jurul momentului (±15 s), cat spune eticheta butonului — nu 60 s. Si parametrul
  // de filigran e `watermark`, cel citit de server; `wm=1` era ignorat, deci clipul de proba
  // iesea FARA filigran (audit #5).
  const iv = `channel=${ev.cam}&start=${evCompact(ev.t, -15)}&end=${evCompact(ev.t, 15)}`;
  $('#fisa-export').href = `/api/export?${iv}&watermark=1`;
  $('#fisa-sec').value = fisaSec(ev.t);
  $('#fisa-urm').classList.add('hidden');
  const mai = dlg.querySelector('.fisa-mai'); if (mai) mai.open = false;
  if (!dlg.open) dlg.showModal();
}

// urmatorul incident NETRATAT de dupa acesta, din lista de triaj afisata (datele fisei lui),
// calculat inainte de verdict: dupa verdict lista se reincarca si cardul curent dispare (U18).
// Grupurile intra si ele: fisa primului lor incident (V07).
function fisaUrmator(id) {
  const carduri = [...document.querySelectorAll('#inc-list .inc-card')];
  const al = (c) => c.dataset.id === String(id) || (c.dataset.ids || '').split(',').includes(String(id));
  const i = carduri.findIndex(al);
  for (const c of carduri.slice(i + 1)) {
    if (c.dataset.ids && c.querySelector('.inc-grup-ok')) return c.dataset.fisaPrim;
    const b = c.querySelector('.fisa-btn');
    if (c.dataset.id && b && c.querySelector('.inc-ok')) return b.dataset.fisa;
  }
  return null;
}

function fisaInchide() { const d = $('#fisa'); if (d && d.open) d.close(); }

$('#fisa') && (() => {
  $('#fisa-close').onclick = fisaInchide;
  $('#fisa-print').onclick = () => window.print();
  $('#fisa-link').onclick = () => deschidePartajare({ channel: +fisaEv.cam, start: evCompact(fisaEv.t, -15), end: evCompact(fisaEv.t, 15) });
  $('#fisa-explicatie').addEventListener('toggle', () => { if ($('#fisa-explicatie').open && fisaEv && fisaEv.id) incarcaExplicatia(); });
  // meniul „Probe și altele”: se inchide la clic in afara lui si la Escape (Escape nu mai inchide
  // toata fisa cat meniul e deschis) — audit UX V07
  const mai = $('#fisa .fisa-mai');
  $('#fisa').addEventListener('click', (e) => { if (mai.open && !e.target.closest('.fisa-mai')) mai.open = false; });
  $('#fisa').addEventListener('cancel', (e) => { if (mai.open) { e.preventDefault(); mai.open = false; mai.querySelector('summary').focus(); } });
  $('#fisa').onclick = (e) => { if (e.target.id === 'fisa') fisaInchide(); };
  $('#fisa-play').onclick = () => { if (!fisaEv) return; const ev = fisaEv; fisaInchide();
    laRedare(`#pb/${ev.cam}/${ev.t.slice(0, 10)}/${fisaSec(ev.t)}`, ev.inapoi ? t('Înapoi la căutare') : t('Înapoi la fișă'), () => { if (ev.inapoi) ev.inapoi(); openFisa(ev); }); };
  $('#fisa-clip').onclick = () => { if (!fisaEv) return; fisaInchide(); openClip(+fisaEv.cam, fisaEv.t, fisaCe(fisaEv) + ' — ' + fisaEv.t); };
  $('#fisa-reid').onclick = () => { if (!fisaEv) return; fisaInchide(); document.dispatchEvent(new CustomEvent('reid-cauta', { detail: { poza: fisaEv.poza } })); };
  $('#fisa-dosar').onclick = () => {
    if (!fisaEv) return;
    S.pendingProba = { cam: +fisaEv.cam, start: evCompact(fisaEv.t, -30), end: evCompact(fisaEv.t, 30), nota: fisaCe(fisaEv), event_id: fisaEv.id || null };
    fisaInchide(); openCases(true);
  };
  for (const [id, stare] of [['fisa-ok', 'confirmat'], ['fisa-fals', 'fals']]) {
    $('#' + id).onclick = async () => {
      if (!fisaEv || !fisaEv.id) return;
      const urm = fisaUrmator(fisaEv.id);
      const d = await post(`/api/incidents/${fisaEv.id}/stare`, { stare });
      if (d && !d.error) {
        fisaEv.stare = stare; openFisa(fisaEv); document.dispatchEvent(new CustomEvent('incident-schimbat'));
        const b = $('#fisa-urm');
        b.classList.remove('hidden');
        if (urm) { b.dataset.fisa = urm; b.disabled = false; b.textContent = t('Următorul ›'); }
        else { delete b.dataset.fisa; b.disabled = true; b.textContent = t('Nu mai sunt incidente netratate în listă'); }
        b.focus();
      }
    };
  }
  $('#fisa-regula').onclick = () => {
    if (!fisaEv) return;
    fisaInchide();
    const cn = (S.cameras.find((c) => c.id === +fisaEv.cam) || {}).name || 'cam ' + fisaEv.cam;
    regulaDin({ tip: fisaEv.tip, valoare: fisaEv.det || '', cam: fisaEv.cam, nume: t('{ce} pe {cam}', { ce: fisaCe(fisaEv), cam: cn }) });
  };
})();

// orice element cu data-fisa (JSON) deschide fisa — butoanele din jurnal, incidente, flux
document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-fisa]');
  if (!el) return;
  e.preventDefault();
  try { openFisa(JSON.parse(el.dataset.fisa)); } catch {}
});

export { openFisa, fisaInchide };
