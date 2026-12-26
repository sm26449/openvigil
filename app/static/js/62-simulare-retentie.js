/* ====================================================================
   Simularea retentiei: ce s-ar sterge la urmatoarea curatare, inainte de a salva alte termene
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { $, html, numeCam, t } from './00-core.js';
/* Serverul aplica exact deciziile curatarii reale (app/simulare_retentie.py), fara sa stearga nimic. */
const CHEI = ['retention_days', 'retention_event_days', 'retention_snapshots_days', 'retention_min_free_gb', 'arhiva_dir', 'arhiva_zile', 'arhiva_min_free_gb'];
const gb = (x) => (x >= 1000 ? (x / 1024).toFixed(1) + ' TB' : x + ' GB');
const cat = (x) => (x.n ? `${x.n} · ${gb(x.gb)}` : '—');

async function cere(params) {
  const r = await fetch('/api/retention/simulare?' + new URLSearchParams(params));
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.error || !d.in_plus) throw new Error(d.error || t('Eroare {status}', { status: r.status }));
  return d;
}
const doarRetentia = (s) => Object.fromEntries(CHEI.filter((k) => k in s).map((k) => [k, s[k]]));

function tabel(d) {
  const p = d.nou, plus = Object.fromEntries(d.in_plus.camere.map((c) => [c.id, c]));
  const note = (c) => [c.protejate ? t('{n} protejate', { n: c.protejate }) : '', c.nesigure ? t('{n} fără poze, socotite cu evenimente', { n: c.nesigure }) : '',
    c.sterge_spatiu.n ? t('{n} din lipsă de spațiu', { n: c.sterge_spatiu.n }) : '', c.detectie_tacuta ? t('detecția nu a dat evenimente: nu se curăță la mișcare') : ''].filter(Boolean).join(' · ');
  const T = p.total;
  return html`<p><b>${d.in_plus.n ? t('Schimbarea ar șterge în plus: {n} segmente, {gb}', { n: d.in_plus.n, gb: gb(d.in_plus.gb) }) : t('Schimbarea nu șterge nimic în plus față de setările salvate.')}</b>${
      d.in_plus.evenimente ? html` <span class="vx-nu">${t('Cu evenimente: {n}', { n: d.in_plus.evenimente })}</span>` : ''}</p>
    ${p.arhiva_lipsa ? html`<p class="vx-nu">${t('Directorul arhivei nu există: segmentele cu evenimente ar rămâne pe discul principal.')}</p>` : ''}
    ${T.sterge_spatiu.n ? html`<p class="vx-nu">${t('Din lipsă de spațiu, înainte de termen: {n} segmente.', { n: T.sterge_spatiu.n })}</p>` : ''}
    <div class="sim-derul" tabindex="0" role="region" aria-label="${t('Următoarea curățare, pe camere')}"><table class="sp-tab"><thead><tr><th>${t('Camera')}</th><th>${t('Rămâne')}</th><th>${t('Se mută')}</th><th>${t('Se șterge')}</th><th>${t('din care în plus')}</th></tr></thead><tbody>
      ${p.camere.map((c) => html`<tr><td>${numeCam(c.id)}${note(c) ? html`<br><small class="hint">${note(c)}</small>` : ''}</td><td>${cat(c.pastreaza)}</td><td>${cat(c.muta)}</td><td>${cat(c.sterge)}</td><td>${cat(plus[c.id] || { n: 0 })}</td></tr>`)}
      <tr><td><b>${t('Total')}</b></td><td>${cat(T.pastreaza)}</td><td>${cat(T.muta)}</td><td>${cat(T.sterge)}</td><td>${cat(d.in_plus)}</td></tr>
    </tbody></table></div>
    <p class="hint">${t('Segmente · spațiu, după starea de acum. Nimic nu s-a șters.')}</p>`;
}

async function arataSimularea(setari, cutie, buton) {
  buton.disabled = true;
  cutie.textContent = t('Calculez…');
  try { cutie.innerHTML = tabel(await cere(doarRetentia(setari))); }
  catch (e) { cutie.textContent = t('Simularea nu a mers: {err}', { err: e.message || e }); }
  finally { buton.disabled = false; }
}

/* Inainte de salvare: true = se poate salva. Intreaba doar daca schimbarea chiar ar sterge ceva in
   plus, sau daca nu s-a putut afla. */
async function confirmaRetentia(params) {
  let d;
  try { d = await cere(params); }
  catch (e) { return confirm(t('Nu am putut calcula ce s-ar șterge: {err}. Salvezi oricum?', { err: e.message || e })); }
  const p = d.in_plus;
  if (!p.n) return true;
  return confirm(t('Schimbarea șterge definitiv la următoarea curățare {n} segmente ({gb}) care altfel s-ar păstra.', { n: p.n, gb: gb(p.gb) })
    + '\n' + t('Cu evenimente: {n}', { n: p.evenimente }) + '\n' + p.camere.slice(0, 8).map((c) => `${numeCam(c.id)}: ${c.n}`).join(', ') + '\n\n' + t('Salvezi?'));
}
// s-a schimbat vreun termen de retentie intre doua seturi de setari?
const retentiaDifera = (a, b) => CHEI.some((k) => JSON.stringify(a[k]) !== JSON.stringify(b[k]));

export { arataSimularea, confirmaRetentia, doarRetentia, retentiaDifera };
