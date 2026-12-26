/* ====================================================================
   Linkuri de clip care expira: creare (termen, sunet, filigran), copiere / trimitere, lista si retragere
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { $, html, jobWait, lista, numeCam, t, toast } from './00-core.js';
import { post } from './10-live.js';

const dlg = $('#part-dlg');
let clip = null;       // {channel, start, end} (compact) sau null = doar lista
let tura = 0;          // dialogul redeschis pe alt clip nu primeste raspunsul celui vechi

const ora = (c) => c.replace(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/, '$3.$2 $4:$5:$6');
const pana = (s) => new Date(s * 1000).toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

/* Deschide dialogul pentru un interval; fara interval arata doar linkurile active. */
function deschidePartajare(c = null) {
  tura++;
  clip = c;
  $('#part-nou').classList.toggle('hidden', !c);
  $('#part-gata').classList.add('hidden');
  $('#part-info').textContent = '';
  $('#part-creeaza').disabled = false;
  if (c) $('#part-ce').textContent = `${numeCam(c.channel)} · ${ora(c.start)} – ${ora(c.end)}`;
  if (!dlg.open) dlg.showModal();
  incarca();
}

async function incarca() {
  const el = $('#part-lista');
  try {
    const r = await fetch('/api/partajari');
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    el.innerHTML = html`${lista(d.partajari || [], (p) => html`<div class="tel-rand">
      <span><b>${p.titlu || numeCam(p.cam)}</b> <span class="hint">${ora(p.inceput)} · ${t('până la {cand}', { cand: pana(p.expira) })} · ${p.gata ? t('deschis de {n} ori', { n: p.deschideri }) : t('se pregătește')}</span></span>
      <button type="button" class="link-btn part-retrage" data-id="${p.id}">${t('retrage')}</button></div>`,
    html`<p class="hint">${t('Niciun link activ.')}</p>`)}`;
  } catch { el.innerHTML = html`<p class="hint">${t('Linkurile nu s-au putut citi.')}</p>`; }
}

$('#part-lista').onclick = async (e) => {
  const b = e.target.closest('.part-retrage');
  if (!b) return;
  b.disabled = true;
  try {
    const r = await fetch('/api/partajari/' + b.dataset.id, { method: 'DELETE' });
    if (!r.ok) throw new Error((await r.json()).error || r.status);
    toast(t('Link retras: nu mai poate fi deschis.'));
    if ($('#part-gata').dataset.id === b.dataset.id) $('#part-gata').classList.add('hidden');
  } catch (err) { toast(t('Eroare: {e}', { e: err.message }), true); }
  incarca();
};

$('#part-creeaza').onclick = async () => {
  const eu = tura;
  $('#part-creeaza').disabled = true;
  $('#part-info').textContent = t('Pregătesc clipul…');
  const d = await post('/api/partajari', { ...clip, ore: +$('#part-ore').value, titlu: $('#part-titlu').value.trim(),
    sunet: $('#part-sunet').checked, watermark: $('#part-wm').checked });
  const j = d && d.link ? await jobWait(d.job, { download: false }) : null;
  if (eu !== tura) {     // dialogul e deja pe alt clip: linkul asta n-ar mai fi vazut de nimeni
    if (d && d.id) fetch('/api/partajari/' + d.id, { method: 'DELETE' }).catch(() => {});
    return;
  }
  if (!dlg.open) dlg.showModal();     // inchis cat se pregatea: adresa se vede o singura data
  $('#part-creeaza').disabled = false;
  incarca();
  if (!j || j.stare !== 'gata') { $('#part-info').textContent = j && j.mesaj ? t('Linkul nu s-a putut crea: {e}', { e: j.mesaj }) : t('Linkul nu s-a putut crea.'); return; }
  const lipsa = (j.rezultat || {}).lipsa_s;
  $('#part-info').textContent = lipsa ? t('Atenție: din interval lipsesc {n} secunde de înregistrare.', { n: lipsa }) : '';
  $('#part-link').value = d.link;
  $('#part-gata').dataset.id = d.id;
  $('#part-nou').classList.add('hidden');
  $('#part-gata').classList.remove('hidden');
  $('#part-link').focus(); $('#part-link').select();
};
$('#part-copiaza').onclick = async () => {
  try { await navigator.clipboard.writeText($('#part-link').value); }
  catch { $('#part-link').select(); document.execCommand('copy'); }   // http in LAN: fara clipboard API
  toast(t('Link copiat.'));
};
$('#part-trimite').classList.toggle('hidden', !navigator.share);
$('#part-trimite').onclick = () => navigator.share({ url: $('#part-link').value }).catch(() => {});
$('#part-inchide').onclick = () => dlg.close();
dlg.addEventListener('close', () => { $('#part-link').value = ''; });
dlg.addEventListener('keydown', (e) => { if (e.key === 'Escape') e.stopPropagation(); });
dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
$('#exports-linkuri').onclick = () => deschidePartajare();

export { deschidePartajare };
