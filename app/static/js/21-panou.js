/* ====================================================================
   Panoul camerei (langa imaginea HD): ce s-a intamplat de la ultima ta vizita si ce vede detectia acum
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { $, DET_RO, LIMBA, html, lista, t, toast } from './00-core.js';
import { show } from './05-navigare.js';
import { post } from './10-live.js';
import { closeHD, hdCam, hdGoLive, hdIsLive, hdPlayAt } from './20-hd.js';
import { localDay } from './30-redare.js';
import { initView } from './40-evenimente.js';
import { openCamPanel } from './50-camere.js';

const FEL = { om: 'Om', vehicul: 'Vehicul', animal: 'Animal', foc: 'Foc', fum: 'Fum', sunet: 'Sunet recunoscut', zgomot: 'Zgomot',
  obiect_nou: 'Obiect nou apărut', obiect_disparut: 'Obiect dispărut', camera_offline: 'Camera căzută',
  gol_inregistrare: 'Gol înregistrare', sabotaj: 'Imagine schimbată sau acoperită' };
const MOTIV = { marime: 'prea mic sau prea mare', margine: 'tăiat de marginea imaginii', zona: 'în afara zonei alese',
  neconfirmat: 'văzut o singură dată', stationar: 'parcat, nu se mai anunță', noapte: 'prea nesigur pentru noapte',
  vreme: 'prea nesigur pe vremea asta', invatat: 'loc unde ai spus „Fals”', loc_fix: 'lucru fix, spus de tine' };
const PLECAT_MS = 3 * 60 * 1000;     // atata fara mouse, taste sau atingere = nu mai esti in fata ecranului
const VIZITA_MS = 5000;              // o deschidere mai scurta (din greseala, in trecere) nu conteaza ca vizita
const CHEIE = 'hd_panou';

let date = null, cam = null, deLa = 0, atins = Date.now(), ultimulText = '', ultimeleSetari = '', tLista = null, tAcum = null, cerere = 0;
const telefon = matchMedia('(max-width: 760px)');
const deschis = () => !$('#hd-panou').hidden;
const ora = (s) => { const d = new Date(s * 1000), o = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
  return localDay(d) === localDay() ? o : `${d.toLocaleDateString([], { day: '2-digit', month: '2-digit' })} ${o}`; };
const interval = (g) => (ora(g.de_la) === ora(g.pana_la) ? ora(g.pana_la) : `${ora(g.de_la)} – ${ora(g.pana_la)}`);

const verdict = (g) => html`<div class="pan-v">
  <button type="button" data-id="${g.id}" data-v="1" aria-pressed="${g.corect === true ? 'true' : 'false'}">${t('Adevărat')}</button>
  <button type="button" data-id="${g.id}" data-v="0" aria-pressed="${g.corect === false ? 'true' : 'false'}">${t('Fals')}</button></div>`;

function rand(g) {
  const nume = t(FEL[g.fel] || g.fel) + (g.n > 1 ? ` × ${g.n}` : '');
  return html`<div class="pan-rand ${g.nou ? 'nou' : ''} sev-${g.sev}">
    <button type="button" class="pan-mergi" data-ts="${g.pana_la}" title="${t('Vezi momentul în înregistrare')}">
    ${g.poza ? html`<img src="${g.poza}" alt="" loading="lazy">` : html`<span class="pan-gol"></span>`}
    <span><b>${nume}</b><span class="pan-ora">${interval(g)}${g.proba ? ' · ' + t('probă') : ''}</span>
      ${g.detalii.length ? html`<span class="pan-det">${g.detalii.join(' · ')}</span>` : ''}</span></button>
    ${g.fix ? html`<p class="pan-fix">${t('Apare mereu în același loc. Dacă e un lucru fix, apasă „Fals” și nu-l mai anunț acolo.')}</p>` : ''}
    ${g.verdict ? verdict(g) : ''}</div>`;
}

/* „Cum e setata camera”: doar pentru administrator (serverul nu trimite altora `setari`). */
function arataSetari() {
  const s = date && date.setari, el = $('#hd-panou-setari');
  if (!s) { el.innerHTML = ''; ultimeleSetari = ''; return; }
  const da = (on, txt, da_, nu) => ({ on, txt, val: on ? da_ : nu });
  const pornit = t('pornit'), oprit = t('oprit'), pr = (p) => (p ? t('pornit, în probă') : pornit);
  const rd = [da(s.detectie, t('Detecție'), s.zona ? t('pornită, doar în zona desenată') : t('pornită, pe toată imaginea'), t('oprită')),
    da(s.urmarire, t('Urmărire'), t('{n} cadre pe secundă', { n: String(s.cadre_s).replace('.', LIMBA === 'en' ? '.' : ',') }), t('oprită')),
    da(!!s.prag_noapte, t('Mai strict noaptea'), t('de la {n}%', { n: Math.round((s.prag_noapte || 0) * 100) }), oprit),
    da(s.filtru, t('Filtrul învățat din verdicte'), pornit, oprit), da(s.scena, t('Învață scena'), pornit, oprit),
    da(s.foc, t('Foc și fum'), pr(s.foc_proba), oprit), da(s.sunete, t('Sunete'), pr(s.sunete_proba), oprit),
    da(s.cadere, t('Alertă la cădere'), pornit, oprit), da(s.sirena, t('Anunț automat'), pornit, oprit)];
  const h = html`<h3>${t('Cum e setată camera')}</h3><dl>${lista(rd, (r) => html`<dt>${r.txt}</dt><dd class="${r.on ? 'da' : ''}">${r.val}</dd>`, '')}</dl>
    ${s.locuri.length ? html`<h3>${t('Locuri ignorate')}</h3>${lista(s.locuri, (l) => html`<div class="pan-loc"><span>${t('Luat drept: {ce}', { ce: t(DET_RO[l.eticheta] || l.eticheta) })}<span class="pan-ora">${t('din {cand}', { cand: ora(l.la) })}</span></span>
      <button type="button" data-loc="${l.id}">${t('Anunță din nou')}</button></div>`, '')}` : ''}
    <button type="button" id="hd-panou-cfg">${t('Schimbă setările camerei')}</button>`;
  if (String(h) === ultimeleSetari) return;
  ultimeleSetari = String(h);
  el.innerHTML = h;
}

function arataLista() {
  const n = date ? date.noi : 0, b = $('#hd-panou-nr');
  b.textContent = n > 99 ? '99+' : n; b.hidden = !n;
  $('#hd-panou-btn').setAttribute('aria-label', n ? t('Ce s-a întâmplat: {n} noi', { n }) : t('Ce s-a întâmplat'));
  arataSetari();
  if (!date) return;
  const noi = date.intamplari.filter((g) => g.nou), vechi = date.intamplari.filter((g) => !g.nou);
  const cap = date.vazut ? t('Noi de la {ora}, ultima ta vizită', { ora: ora(date.vazut) }) : t('Prima ta vizită pe camera asta');
  const s = html`<h3>${cap}</h3>
    ${date.vazut ? lista(noi, rand, html`<p class="hint">${t('Nimic nou.')}</p>`) : ''}
    ${date.noi > noi.length ? html`<p class="hint">${t('Încă {n} mai vechi, în Evenimente.', { n: date.noi - noi.length })}</p>` : ''}
    ${vechi.length ? html`<h3>${date.vazut ? t('Văzute deja') : t('Ultimele 24 de ore')}</h3>${lista(vechi, rand, '')}` : ''}
    ${!date.vazut && !vechi.length ? html`<p class="hint">${t('Nimic în ultimele 24 de ore.')}</p>` : ''}`;
  if (String(s) === ultimulText) return;        // neschimbat: derularea si focusul raman unde sunt
  ultimulText = String(s);
  $('#hd-panou-lista').innerHTML = s;
}

async function citeste() {
  const c = cam, nr = ++cerere;
  if (!c) return;
  try {
    const r = await fetch('/api/me/camera?cam=' + c);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    if (nr !== cerere || c !== cam) return;       // alta camera intre timp
    date = d;
    arataLista();
  } catch {
    if (nr === cerere && !date) $('#hd-panou-lista').innerHTML = html`<p class="hint">${t('Nu am putut citi ce s-a întâmplat. Reîncerc singur.')}</p>`;
  }
}

/* Vizita se incheie doar daca ai avut ce vedea: cu panoul inchis si noutati nevazute, ele raman noi. */
function incheie(la) {
  if (!cam || !date || Date.now() - deLa < VIZITA_MS || (date.noi && !deschis())) return Promise.resolve();
  return fetch('/api/me/camera', { method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(la ? { cam, la: Math.floor(la / 1000) } : { cam }) }).catch(() => {});
}

async function acum() {
  if (!cam || !deschis() || document.hidden) return;
  const el = $('#hd-panou-acum'), c = cam;
  if (!hdIsLive()) {
    if (!el.querySelector('button')) {
      el.innerHTML = html`<p class="hint">${t('Te uiți la o înregistrare. Detecția se vede doar pe live.')}</p><button type="button">${t('Înapoi la live')}</button>`;
      el.querySelector('button').onclick = () => hdGoLive();
    }
    return;
  }
  let d;
  try { d = await (await fetch('/api/events?full=1')).json(); } catch { return; }
  if (c !== cam || !hdIsLive()) return;
  const st = (d.detect || {})[c], parcate = (d.stationare || {})[c] || [];
  const box = (st && st.boxes) || [];
  el.innerHTML = html`${!st ? html`<p class="hint">${t('Detecția e oprită pe camera asta.')}</p>` : ''}
    ${lista(box, (b) => html`<div class="pan-box ${b.filtru ? '' : 'da'}"><b>${t(DET_RO[b.lbl] || b.lbl)}</b> ${Math.round(b.conf * 100)}% ·
      ${b.filtru ? t('ignorat: {motiv}', { motiv: t(MOTIV[b.filtru] || b.filtru) }) : t('luat în seamă')}</div>`, '')}
    ${st && !box.length ? html`<p class="hint">${t('Nu vede nimic acum.')}</p>` : ''}
    ${lista(parcate, (p) => html`<div class="pan-box">${t('{ce} pe loc de {durata}', { ce: t(DET_RO[p.lbl] || p.lbl),
    durata: p.minute >= 2880 ? t('{n} zile', { n: Math.round(p.minute / 1440) }) : p.minute >= 60 ? t('{n}h', { n: Math.round(p.minute / 60) }) : t('{n}min', { n: p.minute }) })}</div>`, '')}`;
}

function pune(on, tineMinte) {
  $('#hd-panou').hidden = !on;
  $('#hd-panou-btn').setAttribute('aria-expanded', on ? 'true' : 'false');
  if (tineMinte && !telefon.matches) try { localStorage.setItem(CHEIE, on ? '1' : '0'); } catch {}
  if (on) acum();
}

function porneste(id) {
  cam = id; date = null; ultimulText = ''; deLa = atins = Date.now();
  $('#hd-panou-lista').innerHTML = html`<p class="hint">${t('Se încarcă…')}</p>`;
  $('#hd-panou-acum').innerHTML = '';
  arataLista(); citeste(); acum();
  clearInterval(tLista); clearInterval(tAcum);
  tLista = setInterval(() => { if (!document.hidden) citeste(); }, 20000);
  tAcum = setInterval(acum, 2000);
}

function opreste() {
  clearInterval(tLista); clearInterval(tAcum);
  cam = null; date = null; ++cerere;
}

// 20-hd.js anunta camera deschisa (sau null la inchidere)
document.addEventListener('hd-camera', (e) => {
  const id = e.detail;
  if (id === cam) return;
  const inceput = cam === null;
  incheie();
  if (!id) { opreste(); return; }
  if (inceput) {
    let ales = '1';
    try { ales = localStorage.getItem(CHEIE) || '1'; } catch {}
    pune(!telefon.matches && ales === '1');      // pe telefon ar acoperi imaginea: se deschide din buton
  }
  porneste(id);
});

/* Ai plecat de la ecran cu camera deschisa: la intoarcere, „nou” inseamna de cand ai plecat. */
async function intors(plecatLa) {
  await incheie(plecatLa);
  deLa = Date.now();
  citeste();
}
function miscare() {
  const inainte = atins;
  atins = Date.now();
  if (cam && atins - inainte > PLECAT_MS) intors(inainte);
}
for (const ev of ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart']) document.addEventListener(ev, miscare, { passive: true });
let ascunsLa = 0;
document.addEventListener('visibilitychange', () => {
  if (!cam) return;
  if (document.hidden) { ascunsLa = Date.now(); incheie(Math.min(ascunsLa, atins + PLECAT_MS)); return; }
  atins = deLa = Date.now();
  citeste(); acum();
});
addEventListener('pagehide', () => { if (cam && !document.hidden) incheie(); });

$('#hd-panou-btn').onclick = () => pune(!deschis(), true);
$('#hd-panou-x').onclick = () => { pune(false, true); $('#hd-panou-btn').focus(); };
$('#hd-panou-lista').addEventListener('click', (e) => {
  const v = e.target.closest('[data-v]');
  if (v) { judeca(v); return; }
  const b = e.target.closest('.pan-mergi');
  if (!b || !hdCam) return;
  if (telefon.matches) pune(false);              // altfel panoul acopera tocmai momentul cerut
  hdPlayAt(new Date((+b.dataset.ts - 6) * 1000)).then(acum);
});

async function judeca(b) {
  const c = cam, frati = b.parentElement.querySelectorAll('button');
  frati.forEach((x) => { x.disabled = true; });
  const r = await post(`/api/cam/${c}/verdict`, { id: b.dataset.id, corect: b.dataset.v === '1' });
  frati.forEach((x) => { x.disabled = false; });
  if (!r || r.error) return;                      // post() a spus deja de ce
  toast(r.loc ? t('Notat. Nu mai anunț nimic în locul acela; îl găsești mai jos, la „Locuri ignorate”.') : t('Notat, mulțumesc.'));
  if (c === cam) citeste();
}
$('#hd-panou-setari').addEventListener('click', async (e) => {
  const l = e.target.closest('[data-loc]'), c = hdCam;
  if (l) {
    l.disabled = true;
    let ok = false;
    try { ok = (await fetch(`/api/cam/${cam}/loc-fix/${l.dataset.loc}`, { method: 'DELETE' })).ok; } catch {}
    l.disabled = false;
    toast(ok ? t('Anunț din nou ce apare acolo.') : t('Nu s-a putut salva. Mai încearcă.'), !ok);
    citeste();
  } else if (e.target.closest('#hd-panou-cfg') && c) {
    await closeHD();
    show('cams'); initView('cams');
    openCamPanel(c);
  }
});
