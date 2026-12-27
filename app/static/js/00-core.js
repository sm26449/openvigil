/* ====================================================================
   Nucleu: importuri, html``, toast, sesiunea (ME), coada de joburi
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { VideoRTC } from '../video-rtc.js';
import { icon as _icon } from '../icons.js';
import { S } from './state.js';
if (!customElements.get('video-stream')) customElements.define('video-stream', VideoRTC);

// fluxurile video vin prin releul autentificat din nvr-web (:8076), nu direct din go2rtc.
// Pe HTTPS (prin Traefik) releul e pe aceeasi origine: proxy-ul trimite /api/ws si
// /api/frame.jpeg catre :8076, iar browserul nu mai are nevoie de un al doilea port.
const STREAM_PORT = document.querySelector('meta[name="ov-stream-port"]')?.content || '8076';
const GO2RTC = location.protocol === 'https:' ? location.origin
  : `${location.protocol}//${location.hostname}:${STREAM_PORT}`;
const $ = (s) => document.querySelector(s);

// Comutator „mai multe" (butoanele „⋯"/„Unelte" de pe mobil): leaga btnSel sa comute clasa `cls`
// pe targetSel si sa reflecte starea in aria-expanded. Un singur loc pentru cele 5 bare colapsabile.
// Subfilele pe telefon sunt un rand derulabil: lista completa sta intr-un selector langa ele, ca
// nicio sectiune sa nu depinda de derulare. Alegerea apasa fila, deci exista un singur drum.
function selectorSubfile(navSel, itemSel, eticheta) {
  const nav = $(navSel);
  if (!nav) return;
  const file = [...nav.querySelectorAll(itemSel)];
  const sel = document.createElement('select');
  sel.className = 'nav-toate';
  sel.setAttribute('aria-label', eticheta);
  sel.title = eticheta;
  const reface = () => {
    sel.innerHTML = '';
    for (const b of file) {
      if (getComputedStyle(b).display === 'none') continue;
      const nume = [...b.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
      sel.add(new Option(nume, b.dataset.pane, false, b.classList.contains('on')));
    }
  };
  reface();
  sel.addEventListener('focus', reface);
  sel.onchange = () => {
    const b = file.find((x) => x.dataset.pane === sel.value);
    if (b) { b.click(); b.scrollIntoView({ block: 'nearest', inline: 'center' }); }
  };
  nav.addEventListener('click', (e) => { if (e.target.closest(itemSel)) reface(); });
  nav.prepend(sel);
}
function bindMore(btnSel, targetSel, cls) {
  const btn = $(btnSel), target = $(targetSel);
  if (!btn || !target) return;
  btn.onclick = () => { btn.setAttribute('aria-expanded', target.classList.toggle(cls) ? 'true' : 'false'); };
}

/* ---------- scaparea HTML: tot ce intra in innerHTML trece prin html`` ----------
   html`<b>${x}</b>` scapa automat orice valoare interpolata (nume de camere, texte de
   evenimente, raspunsuri AI...) — un sir obisnuit e TEXT, niciodata markup. Ce e deja
   HTML (iconite, alte fragmente html``, tablouri de fragmente) trece ca atare. Rezultatul
   e un obiect SafeHtml, pe care innerHTML il converteste singur la sir; atentie ca e mereu
   truthy, deci "lista goala -> text de rezerva" se face cu lista(), nu cu ||. */
class SafeHtml { constructor(s) { this.s = s; } toString() { return this.s; } }
const raw = (s) => new SafeHtml(String(s));
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g,
  (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const toHtml = (v) => v instanceof SafeHtml ? v.s
  : Array.isArray(v) ? v.map(toHtml).join('')
  : v == null || v === false ? '' : esc(v);
function html(strings, ...vals) {
  let out = strings[0];
  vals.forEach((v, i) => { out += toHtml(v) + strings[i + 1]; });
  return new SafeHtml(out);
}
// lista de fragmente sau, cand e goala, un text de rezerva (markup de incredere)
const lista = (items, fn, gol) => (items.length ? html`${items.map(fn)}` : raw(gol || ''));
// iconitele sunt SVG de incredere: le marcam ca atare, ca sa poata intra in html``
const icon = (name, size) => raw(_icon(name, size));

// mesaj tranzitoriu in coltul ecranului (info sau eroare)
let _toastT = null;
// act = {text, dataset} — un buton in mesaj; ce face il hotarasc handler-ele delegate dupa
// dataset (ex. data-fisa deschide fisa incidentului). Cu buton, mesajul sta mai mult pe ecran.
function toast(msg, err = false, urgent = false, act = null) {
  let el = $('#toast');
  if (!el) {
    el = document.createElement('div');
    el.id = 'toast';
  }
  // o fereastra nativa deschisa (showModal) face restul paginii inert si o acopera cu voalul ei:
  // mesajul se muta in ea cat e deschisa, altfel o eroare la „Confirmat” din fisa era ilizibila
  // (audit UX 2026-11-27 V02); fara fereastra, sta in body
  const gazda = gazdaToast();
  if (el.parentNode !== gazda) gazda.appendChild(el);
  // cititoarele de ecran: status (politicos) pentru mesaje, alert pentru erori si critice
  el.setAttribute('role', err || urgent ? 'alert' : 'status');
  el.setAttribute('aria-live', err || urgent ? 'assertive' : 'polite');
  el.textContent = msg;
  if (act) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'toast-act'; b.textContent = act.text;
    Object.assign(b.dataset, act.dataset || {});
    b.addEventListener('click', () => ascundeToast(el));
    el.append(' ', b);
  }
  // cu buton, mesajul sta 12 s si poate acoperi comenzi (pe telefonul culcat): o atingere pe el
  // il inchide, butonul lui isi face treaba
  el.onclick = act ? (e) => { if (!e.target.closest('.toast-act')) ascundeToast(el); } : null;
  el.title = act ? t('Atinge ca să închizi') : '';
  el.classList.toggle('err', !!err);
  el.classList.toggle('cu-act', !!act);
  el.classList.add('show');
  clearTimeout(_toastT);
  // erorile stau mai mult (6 s): inainte erau ferestre alert() care asteptau omul
  _toastT = setTimeout(() => ascundeToast(el), act ? 12000 : err ? 6000 : 3200);
}
function gazdaToast() {
  const modale = [...document.querySelectorAll('dialog[open]')].filter((d) => d.matches(':modal'));
  return modale.at(-1) || document.body;
}
// mesajul inca vizibil urmeaza fereastra: deschiderea unei ferestre il lasa altfel sub voal, iar
// inchiderea ei il lua cu ea, ascuns, cu tot cu „Vezi incidentul” (audit UX W03). Mutarea nu
// atinge temporizatorul: ramane cat mai avea de stat.
function mutaToast() {
  const el = document.getElementById('toast');
  if (!el || !el.classList.contains('show')) return;
  const g = gazdaToast();
  if (el.parentNode !== g) g.appendChild(el);
}
const _showModal = HTMLDialogElement.prototype.showModal;
HTMLDialogElement.prototype.showModal = function (...a) { const r = _showModal.apply(this, a); mutaToast(); return r; };
document.addEventListener('close', () => setTimeout(mutaToast, 0), true);   // `close` nu urca: il prindem la coborare
// butoanele din mesaj cu data-hash duc la un ecran (ex. alarma critica fara detalii -> triajul)
document.addEventListener('click', (e) => { const b = e.target.closest('.toast-act[data-hash]'); if (b) location.hash = b.dataset.hash; });

// ascuns = si scos din interactiune: caseta invizibila ramanea clicabila peste „Caută” / „Unelte”
// si butonul ei deschidea fisa (audit UX V01); dupa estompare plecam si butonul
function ascundeToast(el) {
  el.classList.remove('show', 'cu-act');
  el.onclick = null;
  setTimeout(() => { if (!el.classList.contains('show')) el.querySelector('.toast-act')?.remove(); }, 250);
}

// GET JSON care NU confunda o eroare cu un raspuns gol: HTTP != 2xx sau o forma neasteptata
// arunca, iar apelantul arata „indisponibil”, nu „nimic” (audit UX 2026-11-27 U01/U04). Cu termen:
// o cerere agatata (retea mobila, proxy) tinea sondarea oprita la nesfarsit, fara semn (V04).
async function citesteJson(url, valid = null, termenMs = 20000) {
  const ctl = new AbortController();
  const tm = setTimeout(() => ctl.abort(), termenMs);
  try {
    const r = await fetch(url, { signal: ctl.signal });
    const d = r.ok ? await r.json() : null;
    if (!d || d.error || (valid && !valid(d))) throw new Error(t('Eroare {status}', { status: r.status }));
    return d;
  } finally { clearTimeout(tm); }
}

// camp invalid intr-un formular: focus pe el, marcat pentru cititorul de ecran, mesajul ca eroare
// (inainte un toast de 3 s, departe de camp, cu focusul ramas pe buton — audit UX V06)
function campInvalid(el, msg) {
  toast(msg, true);
  if (!el) return;
  el.setAttribute('aria-invalid', 'true');
  el.focus();
  el.addEventListener('input', () => el.removeAttribute('aria-invalid'), { once: true });
}

/* ---------- limba interfetei ----------
   Cheia unui text e textul romanesc insusi (vezi app/i18n.py): t('Adaugă camera'). Dictionarul
   limbii alese de server (<html lang>) vine de la /i18n/<limba>.json; fara traducere, t()
   intoarce cheia. Parametrii se pun DUPA traducere: t('{n} camere', { n }) — ordinea
   cuvintelor difera intre limbi, deci textele nu se lipesc din bucati. O valoare-obiect
   {one, few, other} e o forma de plural, aleasa dupa `n` cu regulile limbii. */
const _fetch = window.fetch.bind(window);
const LIMBA = document.documentElement.lang || 'ro';
let _DICT = {};
try {
  const r = await _fetch(`/i18n/${LIMBA}.json`);
  if (r.ok) _DICT = await r.json();
} catch {}
const _plural = new Intl.PluralRules(LIMBA);
function t(cheie, p) {
  let v = _DICT[cheie];
  if (v && typeof v === 'object') v = (p && p.n != null ? v[_plural.select(+p.n)] : null) ?? v.other ?? cheie;
  if (typeof v !== 'string' || !v) v = cheie;
  return p ? v.replace(/\{(\w+)\}/g, (m, k) => (k in p ? String(p[k]) : m)) : v;
}

/* ---------- cine sunt eu (rol + jeton CSRF), inainte de orice ----------
   Toate cererile care modifica ceva poarta jetonul CSRF al sesiunii in antetul
   X-CSRF — serverul refuza POST/DELETE fara el. Wrapper-ul il adauga singur, ca sa
   nu depindem de fiecare loc de apel; tot el prinde 401 (sesiune expirata) si duce
   la login in loc sa lase pagina sa esueze tacut. */
let ME = { user: '', role: 'admin', csrf: '' };
window.fetch = (url, opts = {}) => {
  const method = (opts.method || 'GET').toUpperCase();
  if (method !== 'GET' && method !== 'HEAD'
      && typeof url === 'string' && url.startsWith('/')) {
    opts.headers = { ...(opts.headers || {}), 'X-CSRF': ME.csrf };
  }
  return _fetch(url, opts).then((r) => {
    if (r.status === 401) location.href = '/login';
    return r;
  });
};
try {
  const r = await _fetch('/api/me');
  if (r.status === 401) location.href = '/login';
  ME = await r.json();
} catch {}
const ADMIN = ME.role === 'admin';
// operatorul (paznicul) vede + actioneaza (sirena, vorbit, PTZ), dar nu configureaza
const CAN_ACT = ADMIN || ME.role === 'operator';
// Doua niveluri de restrictie (audit #8): operatorul (paznicul) NU configureaza — pierde doar
// administrarea (`no-admin`: Setari, Camere, AI, adaugare camera, legaturi). Dar pastreaza
// actiunile: sirena/strobo/releu/difuzor (panoul I/O), comutarea modului si triajul de
// incidente. Doar vizualizarea pura (`viewer`, pe langa `no-admin`) pierde si actiunile.
if (!ADMIN) document.body.classList.add('no-admin');
if (!CAN_ACT) document.body.classList.add('viewer');
if (ME.user) {
  const rol = ADMIN ? '' : ` (${ME.role === 'operator' ? t('operator') : t('vizualizare')})`;
  $('#user-chip').innerHTML = html`<button type="button" class="me-open" aria-label="${t('Contul meu ({user})', { user: ME.user })}" title="${t('Contul meu: 2FA, notificări push, dispozitive')}">${ME.user}${rol}${ME.totp ? ' 🔐' : ''}</button> · <a href="/logout">${t('ieși')}</a>`;
}
// Versiunea care ruleaza, mereu vizibila langa titlu — ca sa stii pe ce build esti (mai ales in
// dev, cu build-uri locale ne-publicate). Vine din /api/me (ME.versiune); „dev" daca lipseste.
if ($('#nume-sistem') && !$('#ver-badge')) {
  const v = document.createElement('sup');
  v.id = 'ver-badge';
  v.textContent = ME.versiune || 'dev';
  v.title = t('Versiunea care rulează');
  $('#nume-sistem').appendChild(v);
}

// mode 'mse,webrtc' pt. grila (substream Main, WebRTC merge); 'mse' pt. HD/playback
// (rezolutie nativa 6MP -> WebRTC o refuza, MSE suporta orice rezolutie/profil).
// iOS/iPadOS Safari nu are MSE fiabil si WebRTC refuza HD-ul 6MP -> HLS nativ Apple.
// canPlayType(m3u8) e adevarat doar pe Safari; pe restul e fals, deci 'hls' se ignora.
// maxTouchPoints>1 separa iOS/iPadOS de Safari desktop (unde MSE merge si pe HD).
const HLS_NATIVE = !!document.createElement('video').canPlayType('application/vnd.apple.mpegurl');
const IOS = HLS_NATIVE && navigator.maxTouchPoints > 1;
const HLS_SUFFIX = HLS_NATIVE ? ',hls' : '';   // fallback HLS pe orice Safari
// HD pe MSE peste tot (cu HLS doar ca rezerva pe Apple fara MSE). Calea HLS a go2rtc
// advertizeaza audio FLAC in manifest (CODECS="avc1...,fLaC"), pe care Apple/Chrome nu-l
// parseaza -> tot stream-ul pica (DEMUXER_ERROR_COULD_NOT_PARSE) si HD-ul ramanea gri,
// tinandu-ne pe substream (640x480 = calitate slaba). MSE nu are pista FLAC si merge
// dovedit pe Apple (substream-ul si Synology 4K ruleaza tot prin MSE/VideoToolbox).
const HD_MODE = 'mse' + HLS_SUFFIX;

function streamEl(name, mode = 'mse,webrtc', lazy = false, bufferTarget = 0) {
  const el = document.createElement('video-stream');
  el.mode = mode;
  el.background = false;
  // Buffer de jitter (secunde): 0 = low-latency (lipit de live, pt. HD/PTZ); >0 = mod fluid
  // (grila), tine un buffer care absoarbe variatiile de retea -> imagine neteda ca "Fluent".
  el.bufferTarget = bufferTarget;
  // Cand schimbi tabul (sau derulezi un tile in afara ecranului) playerul se deconecteaza ca
  // sa nu consume degeaba — dar abia dupa DISCONNECT_TIMEOUT, ca reveniri sub un minut si
  // jumatate sa fie instantanee (fara WebSocket nou + asteptare keyframe ~2.5s). Fereastra
  // asta lunga se aplica DOAR cat timp elementul ramane in DOM; cand e scos de tot (inchidere
  // HD, schimbare sursa, reconstruire grila) video-rtc.js il opreste imediat (vezi acolo).
  el.DISCONNECT_TIMEOUT = 90000;
  // Streaming lenes: un tile derulat in afara ecranului se deconecteaza (dupa
  // DISCONNECT_TIMEOUT) si se reconecteaza singur la revenire. La 100 de camere e
  // diferenta dintre a merge si a ingenunchea browserul.
  if (lazy) el.visibilityThreshold = 0.01;
  el.src = `${GO2RTC}/api/ws?src=${encodeURIComponent(name)}`;
  return el;
}

// Cadrul curent al unei camere din grila (deja decodat in browser) ca data-URL — poster
// instant, 0ms, imaginea reala de acum. null daca grila nu ruleaza acel flux (-> /api/thumb).
function gridFrame(id) {
  try {
    const vs = [...document.querySelectorAll('#grid video-stream')]
      .find((el) => (el.src || '').endsWith(`src=cam${id}`));
    const v = vs && (vs.video || vs.querySelector('video'));
    if (v && v.readyState >= 2 && v.videoWidth > 0) {
      const cv = document.createElement('canvas');
      cv.width = v.videoWidth; cv.height = v.videoHeight;
      cv.getContext('2d').drawImage(v, 0, 0);
      return cv.toDataURL('image/jpeg', 0.7);
    }
  } catch (e) { /* CORS/decode -> cadem pe /api/thumb */ }
  return null;
}

S.cameras = [];

/* ---------- coada de joburi: lucrul lung ruleaza pe server, interfata urmareste ----------
   Export MP4, fisa probatorie, clip, chenare, dosar ZIP, camera noua: ruta raspunde 202 +
   job, noi intrebam /api/jobs/<id> pana e gata si descarcam fisierul. Tava din dreapta-jos
   arata progresul si lasa anularea. */
const JOB_RO = { backup: 'Copie de siguranță', export: 'Export MP4', raport: 'Fișă probatorie', clip: 'Clip', chenare: 'Chenare pe clip',
                 dosar: 'Dosar ZIP', camera_noua: 'Camera nouă', banc: 'Banc de probă', partajare: 'Link de clip' };
const JOB_STARE_RO = { asteapta: 'în coada', ruleaza: 'ruleaza', gata: 'gata', eroare: 'eroare', anulat: 'anulat' };
const jobsSeen = new Map();   // id -> ultimul job vazut (pentru tava)
function jobsTray() {
  let el = $('#jobs-tray');
  if (!el) { el = document.createElement('div'); el.id = 'jobs-tray'; document.body.appendChild(el); }
  return el;
}
function renderJobs() {
  const tray = jobsTray();
  // tava se redeseneaza la fiecare tic: focusul de pe un buton (✕, ⬇) se pierdea (audit #12)
  const fa = document.activeElement && tray.contains(document.activeElement)
    ? [document.activeElement.closest('.job')?.dataset.id, document.activeElement.className.split(' ')[0]] : null;
  const jobs = [...jobsSeen.values()].slice(-6).reverse();
  tray.innerHTML = lista(jobs, (j) => {
    const activ = j.stare === 'asteapta' || j.stare === 'ruleaza';
    return html`<div class="job ${j.stare}" data-id="${j.id}">
      <div class="job-head">
        <span class="job-t">${t(JOB_RO[j.tip] || j.tip)}</span>
        <span class="job-m">${j.mesaj || t(JOB_STARE_RO[j.stare] || j.stare)}${activ && j.progres ? ' · ' + j.progres + '%' : ''}</span>
        ${activ ? html`<button class="job-x link-btn" title="${t('Anuleaza')}">✕</button>`
          : j.stare === 'gata' && j.are_fisier ? html`<button class="job-dl link-btn" title="${t('Descarcă din nou')}">⬇</button>`
          : html`<button class="job-hide link-btn" title="${t('Închide')}">✕</button>`}
      </div>
      ${activ ? html`<div class="job-bar"><i style="width:${j.progres || 0}%"></i></div>` : ''}
    </div>`;
  }, '');
  for (const el of tray.querySelectorAll('.job')) {
    const id = el.dataset.id;
    const x = el.querySelector('.job-x'), dl = el.querySelector('.job-dl'), h = el.querySelector('.job-hide');
    if (x) x.onclick = () => fetch(`/api/jobs/${id}`, { method: 'DELETE' });
    if (dl) dl.onclick = () => descarcaJob(jobsSeen.get(id));
    if (h) h.onclick = () => { jobsSeen.delete(id); renderJobs(); };
  }
  if (fa && fa[0]) tray.querySelector(`.job[data-id="${fa[0]}"] .${fa[1]}`)?.focus();
}
function descarcaJob(j) {
  const a = document.createElement('a');
  a.href = `/api/jobs/${j.id}/fisier`;
  a.download = j.nume_fisier || '';
  document.body.appendChild(a); a.click(); a.remove();
}
async function jobWait(job, { onProgress, download = true } = {}) {
  let pauza = 800;
  for (;;) {
    jobsSeen.set(job.id, job);
    renderJobs();
    if (onProgress) onProgress(job);
    if (['gata', 'eroare', 'anulat'].includes(job.stare)) break;
    await new Promise((r) => setTimeout(r, pauza));
    try {
      job = await (await fetch(`/api/jobs/${job.id}`)).json();
      pauza = 800;
    } catch {
      // fara legatura: spunem asta in tava si rarim incercarile (pana la 10 s), in loc sa
      // batem serverul la 800 ms in tacere (audit #12)
      pauza = Math.min(10000, pauza * 2);
      job = { ...job, mesaj: t('fără legătură cu serverul — reîncerc…') };
    }
    if (job.error) { job = { ...jobsSeen.get(job.id || ''), stare: 'eroare', mesaj: job.error }; }
  }
  if (job.stare === 'eroare') toast(`${t(JOB_RO[job.tip] || job.tip)}: ${job.mesaj}`, true);
  else if (job.stare === 'gata' && job.are_fisier && download) descarcaJob(job);
  setTimeout(() => { if (jobsSeen.get(job.id) === job && job.stare !== 'eroare') { jobsSeen.delete(job.id); renderJobs(); } }, 12000);
  return job;
}
// fetch + (daca raspunsul e 202) asteptarea jobului. Intoarce jobul final, sau pentru un
// raspuns sincron {stare:'gata', rezultat, sincron:true}; null la eroare (cu toast).
async function runJob(url, opts = {}, ui = {}) {
  let r;
  try { r = await fetch(url, opts); } catch (e) { toast(t('Eroare rețea: {e}', { e }), true); return null; }
  const d = await r.json().catch(() => ({}));
  if (r.status === 202 && d.id) return jobWait(d, ui);
  if (!r.ok || d.error) { toast(d.error || t('Eroare {status}', { status: r.status }), true); return null; }
  return { stare: 'gata', rezultat: d, sincron: true };
}
// clipul e gata in cache? (altfel asteapta jobul care il genereaza)
async function clipReady(src) {
  const j = await runJob(src + '&job=1', {}, { download: false });
  return !!j && j.stare === 'gata';
}
// legaturile de descarcare (MP4, raport, ZIP) raman <a href>, dar trec prin coada
document.addEventListener('click', (e) => {
  const a = e.target.closest('a.job-link');
  if (!a) return;
  e.preventDefault();
  runJob(a.getAttribute('href'));
});
// La (re)incarcarea paginii reatasam urmarirea la joburile inca in lucru ale utilizatorului:
// a pornit un export/dosar si a dat refresh -> tava revine cu progresul si fisierul se descarca
// singur la final (serverul tine jobul cat ruleaza; vezi /api/jobs?active=1) (audit #12).
async function recoverJobs() {
  try {
    const d = await (await fetch('/api/jobs?active=1')).json();
    for (const j of (d.joburi || [])) jobWait(j, { download: true });
  } catch {}
}
recoverJobs();

/* ---------- pagina „Exporturi": istoricul joburilor care produc fisiere ----------
   Tava din colt e tranzitorie (dispare la refresh / dupa 12s); aici e lista persistenta a
   exporturilor recente (MP4, clip, dosar ZIP, raport, time-lapse) cu stare, interval, rezultat
   partial/eroare si descarcare din nou. Serverul tine fisierele ~1 ora (vezi /api/jobs). */
const JOB_CU_FISIER = new Set(['export', 'clip', 'dosar', 'raport', 'timelapse', 'chenare']);
function _ivJob(p) {
  if (!p) return '';
  const hms = (s) => { const m = String(s).match(/T(\d{2})(\d{2})(\d{2})/); return m ? `${m[1]}:${m[2]}:${m[3]}` : ''; };
  return p.start && p.end ? `${hms(p.start)}–${hms(p.end)}` : '';
}
async function renderExports() {
  const box = $('#exports-list');
  if (!box) return;
  box.innerHTML = html`<p class="hint">${t('Se încarcă…')}</p>`;
  let joburi;
  try { joburi = (await (await fetch('/api/jobs?limit=50')).json()).joburi || []; }
  catch { box.innerHTML = html`<p class="hint">${t('Nu s-au putut încărca exporturile.')}</p>`; return; }
  joburi = joburi.filter((j) => JOB_CU_FISIER.has(j.tip));
  box.innerHTML = lista(joburi, (j) => {
    const iv = _ivJob(j.parametri);
    const camId = j.cam || (j.parametri && j.parametri.channel);
    const cam = camId ? numeCam(camId) : '';
    const r = j.rezultat || {};
    const partial = r.partial ? ' · ' + t('parțial {r}/{n}', { r: r.probe, n: r.din }) : '';
    const detaliu = j.stare === 'eroare' ? (j.mesaj || t('eroare'))
      : j.stare === 'gata' ? (t('gata') + partial)
      : t(JOB_STARE_RO[j.stare] || j.stare) + (j.progres ? ` ${j.progres}%` : '');
    return html`<div class="exp-row" data-id="${j.id}">
      <div class="exp-main">
        <div><b>${t(JOB_RO[j.tip] || j.tip)}</b> <span class="hint">${[j.creat_t || '', cam, iv].filter(Boolean).join(' · ')}</span></div>
        <span class="exp-st exp-st-${j.stare}">${detaliu}</span>
      </div>
      ${j.are_fisier ? html`<button class="exp-dl link-btn" title="${t('Descarcă din nou')}">⬇</button>` : ''}
    </div>`;
  }, html`<p class="hint">${t('Niciun export recent.')}</p>`);
  for (const row of box.querySelectorAll('.exp-row')) {
    const j = joburi.find((x) => x.id === row.dataset.id);
    const dl = row.querySelector('.exp-dl');
    if (dl && j) dl.onclick = () => descarcaJob(j);
  }
}
$('#pb-exports') && ($('#pb-exports').onclick = () => { $('#exports-modal').classList.remove('hidden'); renderExports(); });
$('#exports-close') && ($('#exports-close').onclick = () => $('#exports-modal').classList.add('hidden'));
$('#exports-refresh') && ($('#exports-refresh').onclick = renderExports);

// push-to-talk: element ascuns doar-microfon pe acelasi stream (go2rtc face backchannel ISAPI)
function talkStart(c, btn) {
  if (ptt) talkStop();
  btn.classList.add('on');
  ptt = document.createElement('video-stream');
  ptt.mode = 'webrtc';
  ptt.media = 'microphone';
  ptt.style.display = 'none';
  ptt.src = `${GO2RTC}/api/ws?src=${encodeURIComponent('cam' + c.id)}`;
  document.body.appendChild(ptt);
  ptt._btn = btn;
}
function talkStop() {
  if (!ptt) return;
  try { if (ptt.pc) ptt.pc.getSenders().forEach((s) => s.track && s.track.stop()); } catch {}
  ptt.remove();
  try { ptt.ondisconnect(); } catch {}
  if (ptt._btn) ptt._btn.classList.remove('on');
  ptt = null;
}

// starea microfonului (push-to-talk): scrisa de talkStart/talkStop din nucleu
let ptt = null;

// tabel de etichete folosit la evaluare de mai multe ecrane: sta in nucleu (evaluat primul)
const DET_RO = {
  person: 'Om', bird: 'Pasăre', cat: 'Pisică', dog: 'Câine',
  horse: 'Cal', sheep: 'Oaie', cow: 'Vacă', bear: 'Urs',
  car: 'Mașină', motorcycle: 'Motocicletă', bus: 'Autobuz', truck: 'Camion',
  chicken: 'Găină', pigeon: 'Porumbel',
};

// tabel de etichete folosit la evaluare de mai multe ecrane: sta in nucleu (evaluat primul)
const EV_RO = {
  VMD: 'Mișcare', linedetection: 'Linie trecută', fielddetection: 'Intruziune',
  regionEntrance: 'Intrare în zona', regionExiting: 'Ieșire din zona', IO: 'Alarma I/O',
  shelteralarm: 'Obiectiv acoperit', tamperdetection: 'Sabotaj', audioexception: 'Zgomot',
  scenechangedetection: 'Scena schimbată',
};

// text fara diacritice si cu litere mici, pentru cautari („Masina” gaseste „mașină”)
const fdia = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

/* ---------- selectiile multiple devin bife (audit UX-E) ----------
   <select multiple> cerea Ctrl+clic — imposibil pe telefon si greu de descoperit pe desktop.
   Select-ul ramane sursa adevarului (ascuns): codul care il umple (innerHTML) sau il seteaza
   (option.selected = …) si cel care citeste selectedOptions merg neschimbate; bifele il urmeaza. */
function bifeMultiple(sel) {
  if (!sel || sel._bife) return;
  const box = document.createElement('div');
  box.className = 'bife';
  box.setAttribute('role', 'group');
  const nume = sel.getAttribute('aria-label') || (sel.labels && sel.labels[0] ? sel.labels[0].textContent.replace(/\s+/g, ' ').trim() : '');
  if (nume) box.setAttribute('aria-label', nume);
  sel.classList.add('bife-sursa');
  sel.after(box);
  sel._bife = box;
  const deseneaza = () => {
    box.textContent = '';
    for (const o of sel.options) {
      const l = document.createElement('label');
      l.className = 'bifa' + (o.selected ? ' on' : '');
      const c = document.createElement('input');
      c.type = 'checkbox'; c.checked = o.selected; c.disabled = o.disabled || sel.disabled;
      c.onchange = () => {
        o.selected = c.checked;
        sel.dispatchEvent(new Event('input', { bubbles: true }));
        sel.dispatchEvent(new Event('change', { bubbles: true }));
      };
      l.append(c, document.createTextNode(' ' + o.textContent));
      box.appendChild(l);
    }
  };
  sel._bifeSync = () => {
    const cs = box.querySelectorAll('input');
    [...sel.options].forEach((o, i) => { if (cs[i]) { cs[i].checked = o.selected; cs[i].parentElement.classList.toggle('on', o.selected); } });
  };
  new MutationObserver(deseneaza).observe(sel, { childList: true, subtree: true, characterData: true });
  deseneaza();
}
// option.selected = … din cod (editarea unei reguli, golirea formularului) actualizeaza si bifele
(() => {
  const sync = (sel) => { if (sel && sel._bifeSync && !sel._bifeProgramat) { sel._bifeProgramat = true; queueMicrotask(() => { sel._bifeProgramat = false; sel._bifeSync(); }); } };
  const d = Object.getOwnPropertyDescriptor(HTMLOptionElement.prototype, 'selected');
  if (d && d.set) Object.defineProperty(HTMLOptionElement.prototype, 'selected', { ...d, set(v) { d.set.call(this, v); sync(this.closest('select')); } });
  for (const prop of ['selectedIndex', 'value']) {
    const ds = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, prop);
    if (ds && ds.set) Object.defineProperty(HTMLSelectElement.prototype, prop, { ...ds, set(v) { ds.set.call(this, v); sync(this); } });
  }
})();
for (const sel of document.querySelectorAll('select[multiple]')) bifeMultiple(sel);

// numele camerei pentru afisare; „cam N” doar daca a disparut din configurare (audit UX-D)
// grupul implicit se pastreaza in date ca „Altele”; pe ecran se arata in limba interfetei
const numeGrup = (g) => (!g || g === 'Altele' ? t('Altele') : g);
const numeCam = (id) => (S.cameras.find((c) => c.id === +id) || {}).name || t('cam {id}', { id });
export { $, ADMIN, CAN_ACT, DET_RO, EV_RO, GO2RTC, HD_MODE, HLS_SUFFIX, JOB_STARE_RO, LIMBA, ME, bindMore, campInvalid, citesteJson, clipReady, esc, fdia, gridFrame, html, icon, jobWait, lista, numeCam, numeGrup, raw, runJob, selectorSubfile, streamEl, t, talkStart, talkStop, toast };
