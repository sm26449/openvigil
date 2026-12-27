/* ====================================================================
   Verificarea dinaintea exportului: goluri, protectie, recodari, amprente; export pe bucati continue
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { $, citesteJson, html, lista, numeCam, runJob, t, toast } from './00-core.js';
/* Orice descarcare de MP4 sau de dosar trece pe aici: serverul spune intai ce material exista
   (/api/export/verificare, /api/cases/<id>/verificare). Interval complet = se descarca direct, fara
   niciun pas in plus; cu goluri = dialogul arata ce lipseste si ofera bucatile continue. */
const dlg = $('#vexp');
let tura = 0;            // o verificare noua (sau inchiderea) opreste recalcularea amprentelor in curs
let actiuni = {};

const ora = (c) => c.replace(/^\d{8}T(\d{2})(\d{2})(\d{2})Z$/, '$1:$2:$3');
const zi = (c) => c.replace(/^(\d{4})(\d{2})(\d{2})T.*$/, '$1-$2-$3');
const interval = (x) => ora(x.start) + '–' + (zi(x.start) === zi(x.end) ? '' : zi(x.end) + ' ') + ora(x.end);
const durata = (s) => (s < 60 ? s + ' s' : Math.floor(s / 60) + ' min' + (s % 60 ? ' ' + (s % 60) + ' s' : ''));
const STARE = { amprentat: 'cu amprentă', recodat: 'recomprimat', asteapta: 'amprenta se calculează', fara_amprenta: 'fără amprentă', necunoscut: 'stare necunoscută' };

const areProbleme = (v) => !!(v.eroare || v.goluri.length) && !v.pe_nvr;

// o constatare: titlul pe scurt, motivul la clic
const linie = (fel, titlu, motiv) => html`<details class="vx-av vx-${fel}"><summary>${titlu}</summary><p class="hint">${motiv}</p></details>`;

function constatari(v) {
  if (v.eroare) return [linie('rau', v.eroare, t('Scoate proba din dosar și adaug-o din nou cu un interval corect.'))];
  if (v.pe_nvr) return [linie('atentie', t('Materialul vine de pe NVR'), t('Golurile și amprentele se pot verifica doar pentru înregistrările făcute de acest sistem.'))];
  const out = [], seg = v.segmente, cate = (s) => seg.filter((x) => x.stare === s).length;
  if (!v.bucati.length) out.push(linie('rau', t('Nu există material în interval'), t('Înregistrarea era oprită, camera era pe mișcare fără evenimente sau retenția a șters deja segmentele.')));
  else if (v.goluri.length) out.push(linie('rau', t('Lipsesc {d} din {total}: {ore}', { d: durata(v.goluri.reduce((a, g) => a + g.secunde, 0)), total: durata(v.secunde), ore: v.goluri.map(interval).join(', ') }),
    t('Peste un gol clipul sare, iar filigranul ar arăta o oră greșită. Bucățile continue au ora corectă de la început la sfârșit.')));
  else out.push(linie('bine', t('Material complet: {d}, fără goluri', { d: durata(v.secunde) }), t('Întreruperile sub 15 secunde dintre două fișiere nu sunt socotite goluri.')));
  if (!seg.length) return out;
  out.push(v.protejat === true ? linie('bine', t('Protejat: retenția nu îl șterge'), t('Protecția se ridică doar din lista de probe.'))
    : v.protejat === false ? linie('atentie', t('Neprotejat: retenția îl va șterge la termen'), t('Fișierul exportat rămâne, dar originalul nu. Adaugă intervalul la un dosar sau păstrează-l ca probă.'))
      : linie('atentie', t('Protecția nu s-a putut verifica'), t('Baza de date nu răspunde. Încearcă din nou.')));
  if (cate('recodat')) out.push(linie('atentie', t('Segmente recomprimate: {n} din {total}', { n: cate('recodat'), total: seg.length }), t('Copia de pe disc nu mai e fișierul original. Fișa probatorie arată amprenta originalului și pe a copiei.')));
  if (cate('fara_amprenta')) out.push(linie('atentie', t('Segmente fără amprentă: {n} din {total}', { n: cate('fara_amprenta'), total: seg.length }), t('Nu se poate dovedi că sunt neschimbate de la înregistrare. Exportul merge, iar fișa le listează separat.')));
  if (cate('asteapta')) out.push(linie('atentie', t('Segmente recente care își așteaptă amprenta: {n}', { n: cate('asteapta') }), t('Amprenta se calculează la câteva minute după închiderea fișierului.')));
  if (cate('necunoscut')) out.push(linie('atentie', t('Amprentele nu s-au putut citi'), t('Baza de date nu răspunde. Încearcă din nou.')));
  return out;
}

const segmente = (v) => (v.segmente && v.segmente.length ? html`<details class="vx-seg"><summary>${t('Segmentele-sursă ({n})', { n: v.segmente.length })}</summary>
  <div class="vx-lista" tabindex="0" role="region" aria-label="${t('Segmentele-sursă ({n})', { n: v.segmente.length })}">${v.segmente.map((s) => html`<div class="vx-rand" data-cam="${v.camera}" data-nume="${s.nume}" data-stare="${s.stare}">
    <b>${interval(s)}</b>
    <span>${t('în clip de la {d}', { d: durata(Math.round(s.secunda_in_clip)) })}</span>
    <span class="vx-st">${t(STARE[s.stare])}${s.arhivat ? ' · ' + t('în arhivă') : ''}</span></div>`)}</div></details>` : '');

function deschide(titlu, parti, butoane) {
  tura++;
  $('#vexp-title').textContent = titlu;
  $('#vexp-body').innerHTML = html`${parti}`;
  $('#vexp-amprente').classList.toggle('hidden', !$('#vexp-body').querySelector('.vx-rand[data-stare="amprentat"], .vx-rand[data-stare="recodat"]'));
  $('#vexp-amprente').disabled = false;
  $('#vexp-info').textContent = '';
  actiuni = Object.fromEntries(butoane.map((b, i) => ['b' + i, b.fa]));
  $('#vexp-acts').innerHTML = lista(butoane, (b, i) => html`<button data-act="b${i}" class="${b.principal ? 'vx-prim' : ''}">${b.text}</button>`, '');
  if (!dlg.open) dlg.showModal();
}

function aratExport(v, href, ui) {
  const u = new URL(href, location.href), filigran = u.searchParams.get('watermark') === '1';
  const bucata = (b) => { const x = new URL(u); x.searchParams.set('start', b.start); x.searchParams.set('end', b.end); return x.pathname + x.search; };
  const but = [];
  if (areProbleme(v) && v.bucati.length) {
    but.push({ principal: true, text: v.bucati.length === 1 ? t('Descarcă bucata continuă ({ore})', { ore: interval(v.bucati[0]) }) : t('Descarcă toate cele {n} bucăți', { n: v.bucati.length }),
      fa: async () => { for (const b of v.bucati) await runJob(bucata(b), {}, ui); } });
    if (!filigran) but.push({ text: t('Un singur fișier, cu salturi'), fa: () => runJob(href, {}, ui) });
  } else if (v.bucati.length || v.pe_nvr) but.push({ principal: true, text: t('Descarcă MP4'), fa: () => runJob(href, {}, ui) });
  deschide(t('Verificare înainte de export'), [
    html`<p><b>${numeCam(v.camera)}</b> · ${zi(v.start)} ${interval(v)} · ${v.fus}</p>`, constatari(v),
    v.bucati.length > 1 ? html`<div class="vx-buc"><p class="hint">${t('Sau doar una dintre bucăți:')}</p>${v.bucati.map((b) => html`<button class="link-btn" data-href="${bucata(b)}">⬇ ${interval(b)} (${durata(b.secunde)})</button>`)}</div>` : '',
    segmente(v)], but);
}

function aratDosar(d, href) {
  const rele = d.probe.filter(areProbleme), taiabile = rele.filter((v) => v.bucati && v.bucati.length), bune = d.probe.length - rele.length;
  const but = [];
  if (taiabile.length) but.push({ principal: true, text: t('ZIP cu bucățile continue'), fa: () => runJob(href + '?bucati=1') });
  if (bune) but.push({ principal: !taiabile.length, text: rele.length ? t('ZIP doar cu probele complete ({n})', { n: bune }) : t('Descarcă ZIP'), fa: () => runJob(href) });
  deschide(t('Verificarea dosarului: {titlu}', { titlu: d.titlu }), [
    html`<p>${rele.length ? t('Probe cu probleme: {n} din {total}', { n: rele.length, total: d.probe.length }) : t('Toate probele sunt complete ({n}).', { n: d.probe.length })}</p>`,
    d.probe.map((v, i) => html`<section class="vx-proba"><h3>${i + 1}. ${numeCam(v.camera)}${v.fus ? ' · ' + zi(v.start) + ' ' + interval(v) + ' · ' + v.fus : ''}</h3>${v.nota ? html`<p class="hint">${v.nota}</p>` : ''}${constatari(v)}${segmente(v)}</section>`)], but);
}

/* Verifica, apoi descarca. \`mereu\` = arata rezultatul si cand totul e in regula. Daca verificarea
   insasi nu raspunde, exportul nu se blocheaza: se spune si se merge mai departe. */
async function exportVerificat(href, { mereu = false, ui = {} } = {}) {
  const u = new URL(href, location.href), dosar = /^\/api\/cases\/[^/]+\/export$/.test(u.pathname);
  let d;
  try {
    d = await citesteJson(dosar ? u.pathname.replace(/export$/, 'verificare') : '/api/export/verificare' + u.search);
    if (dosar ? !Array.isArray(d.probe) : !Array.isArray(d.goluri)) throw new Error(t('răspuns neașteptat'));
  } catch (e) {
    toast(t('Verificarea dinaintea exportului nu a mers: {err}', { err: e.message || e }), true);
    return mereu ? null : runJob(href, {}, ui);
  }
  if (!mereu && !(dosar ? d.probe.some(areProbleme) : areProbleme(d))) return runJob(href, {}, ui);
  if (dosar) aratDosar(d, href); else aratExport(d, href, ui);
  return null;
}

async function verificaAmprente() {
  const eu = ++tura, randuri = [...$('#vexp-body').querySelectorAll('.vx-rand[data-stare="amprentat"], .vx-rand[data-stare="recodat"]')];
  let bune = 0, rele = 0, nestiute = 0;
  $('#vexp-amprente').disabled = true;
  for (const [i, r] of randuri.entries()) {
    $('#vexp-info').textContent = t('Recalculez amprenta {i} din {n}…', { i: i + 1, n: randuri.length });
    let ok = null, lipsa = false;
    try {
      const d = await citesteJson(`/api/segmente/verifica?channel=${r.dataset.cam}&nume=${encodeURIComponent(r.dataset.nume)}`);
      ok = d.ok; lipsa = ok === false && !d.sha256_acum;
    } catch { ok = null; }
    if (eu !== tura || !dlg.open) return;
    const st = r.querySelector('.vx-st');
    st.textContent = ok === true ? (r.dataset.stare === 'recodat' ? t('copia recomprimată e neschimbată') : t('neschimbat de la înregistrare'))
      : ok === false ? (lipsa ? t('fișierul lipsește') : t('CONȚINUT SCHIMBAT')) : t('nu s-a putut verifica');
    st.classList.add(ok === true ? 'vx-ok' : 'vx-nu');
    if (ok === true) bune++; else if (ok === false) { rele++; r.closest('details').open = true; } else nestiute++;
  }
  $('#vexp-info').textContent = rele ? t('Segmente care NU mai corespund amprentei: {n}', { n: rele })
    : nestiute ? t('Segmente care nu s-au putut verifica: {n}', { n: nestiute }) : t('Toate amprentele corespund ({n}).', { n: bune });
  $('#vexp-amprente').disabled = false;
}

$('#vexp-close').onclick = () => dlg.close();
$('#vexp-amprente').onclick = verificaAmprente;
dlg.addEventListener('close', () => { tura++; });
// Esc inchide doar dialogul asta, nu si lista de dosare de sub el
dlg.addEventListener('keydown', (e) => { if (e.key === 'Escape') e.stopPropagation(); });
dlg.addEventListener('click', (e) => {
  if (e.target === dlg) { dlg.close(); return; }
  const b = e.target.closest('[data-act], [data-href]');
  if (!b) return;
  const fa = b.dataset.act ? actiuni[b.dataset.act] : () => runJob(b.dataset.href);
  dlg.close(); fa();
});
// legaturile de MP4 si de dosar din fisa, jurnal si liste: inaintea handlerului general din 00-core
document.addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a.job-link');
  if (!a || !/^\/api\/(export\?|cases\/[^/]+\/export$)/.test(a.getAttribute('href') || '')) return;
  e.preventDefault(); e.stopPropagation();
  exportVerificat(a.getAttribute('href'));
}, true);

export { exportVerificat };
