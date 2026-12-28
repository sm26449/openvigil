/* ====================================================================
   Camere: adaugare, editoare (zona, linii), operatii in masa, tabel, panoul de detaliu
   Modul ES al interfetei (app/static/js/); intrarea e app/static/app.js, care le importa
   pe toate; importurile/exporturile sunt verificate de scripts/module_check.py (si in pytest).
   ==================================================================== */
import { S } from './state.js';
import { $, DET_RO, GO2RTC, JOB_STARE_RO, LIMBA, bindMore, html, icon, lista, numeCam, numeGrup, raw, runJob, t, toast } from './00-core.js';
import { show } from './05-navigare.js';
import { buildLive, deleteCamera, filt, filtreazaLive, loadCameras, matches, post, renderGroupChips, renderViews, zoomBtns } from './10-live.js';
import { openHD } from './20-hd.js';
import { buildPbCams } from './30-redare.js';
import { storageData } from './40-evenimente.js';
import { flash } from './60-setari.js';
import { confirmaRetentia } from './62-simulare-retentie.js';
import { regulaDin } from './70-ai.js';
/* ---------- adaugare camera ---------- */
const addOv = $('#addcam-overlay'), addForm = $('#addcam-form'), addMsg = $('#addcam-msg');
function openAdd() { addMsg.textContent = ''; addOv.classList.remove('hidden'); addForm.name.focus(); }
function closeAdd() { addOv.classList.add('hidden'); addForm.reset(); $('#addcam-http').classList.add('hidden'); }
$('#add-cam').onclick = openAdd;
$('#addcam-vendor').onchange = () => $('#addcam-http').classList.toggle('hidden', $('#addcam-vendor').value !== 'onvif');
$('#addcam-cancel').onclick = closeAdd;
addOv.onclick = (e) => { if (e.target === addOv) closeAdd(); };
// prima pornire: pasii aratati in Live cat timp nu exista nicio camera
$('#fc-add').onclick = openAdd;
$('#fc-scan').onclick = () => {
  show('cams');
  if ($('#scan-panel').classList.contains('hidden')) $('#scan-open').click();
  $('#scan-pass').focus();
};
$('#fc-demo').onclick = async () => {
  $('#fc-demo').disabled = true;
  const d = await post('/api/demo/camere', { actiune: 'adauga' });
  $('#fc-demo').disabled = false;
  if (!d || d.error) return;                             // `post` a aratat deja eroarea
  toast(t('Camere demo: {n}. Apar în Live în câteva secunde.', { n: d.demo.length }));
  await loadCameras();
};

addForm.onsubmit = async (e) => {
  e.preventDefault();
  const body = {
    name: addForm.name.value.trim(),
    ip: addForm.ip.value.trim(),
    port: +addForm.port.value || 554,
    user: addForm.user.value.trim(),
    pass: addForm.pass.value,
    vendor: addForm.vendor.value,                      // hik (ISAPI) sau onvif (generic)
    http_port: +addForm.http_port.value || 80,
    detect: addForm.detect.checked,
  };
  addMsg.className = ''; addMsg.textContent = t('Verific camera...');
  $('#addcam-ok').disabled = true;
  try {
    // verificarile iau ~40 s si ruleaza ca job; mesajele lui apar aici pas cu pas
    const j = await runJob('/api/cameras', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }, { download: false, onProgress: (x) => { addMsg.textContent = x.mesaj || t(JOB_STARE_RO[x.stare] || '...'); } });
    if (!j || j.stare !== 'gata') {
      addMsg.className = 'err'; addMsg.textContent = (j && j.mesaj) || t('Eroare');
      return;
    }
    closeAdd();
    await loadCameras();   // reincarca grila cu noua camera
  } finally {
    $('#addcam-ok').disabled = false;
  }
};

/* ---------- editor zona de detectie ---------- */
let zoneCam = null, zonePts = [], zoneImg = null;
async function openZoneEditor(c) {
  zoneCam = c;
  zonePts = (c.zone || []).slice();
  $('#zone-title').textContent = t('▣ Zona de detecție — {nume}', { nume: c.name });
  $('#zone-overlay').classList.remove('hidden');
  zoneImg = new Image();
  zoneImg.onload = drawZone;
  zoneImg.src = `${GO2RTC}/api/frame.jpeg?src=cam${c.id}&_=${Date.now()}`;
}
function drawZone() {
  const cv = $('#zone-canvas'), body = $('#zone-body');
  if (!zoneImg || !zoneImg.width) return;
  const scale = Math.min(body.clientWidth / zoneImg.width, body.clientHeight / zoneImg.height);
  cv.width = zoneImg.width * scale;
  cv.height = zoneImg.height * scale;
  const g = cv.getContext('2d');
  g.drawImage(zoneImg, 0, 0, cv.width, cv.height);
  if (!zonePts.length) return;
  // umbrim exteriorul, conturam zona
  g.save();
  g.fillStyle = 'rgba(0,0,0,.55)';
  g.beginPath();
  g.rect(0, 0, cv.width, cv.height);
  for (let i = 0; i < zonePts.length; i++) {
    const [x, y] = zonePts[i];
    if (i === 0) g.moveTo(x * cv.width, y * cv.height);
    else g.lineTo(x * cv.width, y * cv.height);
  }
  g.closePath();
  g.fill('evenodd');
  g.restore();
  g.strokeStyle = '#57ab5a';
  g.lineWidth = 2;
  g.beginPath();
  zonePts.forEach(([x, y], i) => {
    if (i === 0) g.moveTo(x * cv.width, y * cv.height);
    else g.lineTo(x * cv.width, y * cv.height);
  });
  g.closePath();
  g.stroke();
  g.fillStyle = '#57ab5a';
  for (const [x, y] of zonePts) {
    g.beginPath();
    g.arc(x * cv.width, y * cv.height, 5, 0, 7);
    g.fill();
  }
}
$('#zone-canvas').onclick = (e) => {
  const cv = $('#zone-canvas');
  const r = cv.getBoundingClientRect();
  zonePts.push([(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]);
  drawZone();
};
$('#zone-undo').onclick = () => { zonePts.pop(); drawZone(); };
$('#zone-save').onclick = async () => {
  if (zonePts.length < 3) { toast(t('Desenează minim 3 colțuri (sau alege "Fără zona").'), true); return; }
  const d = await post(`/api/cam/${zoneCam.id}/zone`, { points: zonePts });
  if (d && !d.error) { zoneCam.zone = zonePts.slice(); closeZone(); }
};
$('#zone-clear').onclick = async () => {
  const d = await post(`/api/cam/${zoneCam.id}/zone`, { points: null });
  if (d && !d.error) { zoneCam.zone = null; zonePts = []; closeZone(); }
};
function closeZone() {
  $('#zone-overlay').classList.add('hidden');
  loadCameras();  // reincarca starea butoanelor ▣
}
$('#zone-close').onclick = closeZone;
window.addEventListener('resize', drawZone);

/* ---------- editor linii/zone de numarare (nvr-ai) ----------
   Linie de numarare = tripwire cu 2 puncte: cine o traverseaza e numarat, cu sensul.
   Zona de intrare = poligon: cine intra declanseaza un eveniment. Ambele normalizate
   [0,1], mai multe per camera, salvate in settings.count_lines / count_zones. */
let countCam = null, countLines = [], countZones = [], countMode = 'linie',
  countDraft = [], countImg = null;
const COUNT_HELP = { linie: 'Clic = capăt · o linie are 2 capete, apoi „Adaugă”',
  zona: 'Clic = colț · minimum 3 colțuri, apoi „Adaugă”' };

async function openCountEditor(c) {
  countCam = c;
  countDraft = []; countMode = 'linie';
  try {
    const s = await (await fetch('/api/settings')).json();
    countLines = ((s.count_lines || {})[c.id] || []).map((l) => ({ ...l }));
    countZones = ((s.count_zones || {})[c.id] || []).map((z) => ({ ...z }));
    if ($('#count-intrus')) $('#count-intrus').value = (s.intrus_mode || {})[c.id] || 'persoane';
    if ($('#count-scene')) $('#count-scene').checked = (s.scene_cams || []).includes(c.id);
  } catch { countLines = []; countZones = []; }
  $('#count-title').textContent = t('⳹ Linii/zone de numărare — {nume}', { nume: c.name });
  for (const b of document.querySelectorAll('#count-mode button'))
    b.classList.toggle('on', b.dataset.m === countMode);
  $('#count-help').textContent = t(COUNT_HELP[countMode]);
  $('#count-overlay').classList.remove('hidden');
  countImg = new Image();
  countImg.onload = drawCount;
  countImg.src = `${GO2RTC}/api/frame.jpeg?src=cam${c.id}&_=${Date.now()}`;
  renderCountList();
}

function drawCount() {
  const cv = $('#count-canvas'), body = $('#count-body');
  if (!countImg || !countImg.width) return;
  const scale = Math.min(body.clientWidth / countImg.width, body.clientHeight / countImg.height);
  cv.width = countImg.width * scale;
  cv.height = countImg.height * scale;
  const g = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  g.drawImage(countImg, 0, 0, W, H);
  // liniile existente (albastru) cu sageata pe sensul "intra"
  for (const l of countLines) drawLine(g, l.p1, l.p2, '#4184e4', W, H, l.name);
  // zonele existente (verde)
  for (const z of countZones) drawPoly(g, z.poly, '#57ab5a', W, H, z.name);
  // desenul curent (galben)
  if (countMode === 'linie' && countDraft.length)
    drawLine(g, countDraft[0], countDraft[1] || countDraft[0], '#e3b341', W, H);
  else if (countMode === 'zona' && countDraft.length)
    drawPoly(g, countDraft, '#e3b341', W, H, null, true);
}
function drawLine(g, p1, p2, col, W, H, nume) {
  if (!p1) return;
  const [x1, y1] = [p1[0] * W, p1[1] * H], [x2, y2] = [p2[0] * W, p2[1] * H];
  g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 3;
  g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
  for (const [x, y] of [[x1, y1], [x2, y2]]) { g.beginPath(); g.arc(x, y, 5, 0, 7); g.fill(); }
  // sageata pe normala (sensul "intra" = partea pozitiva)
  const mx = (x1 + x2) / 2, my = (y1 + y2) / 2, dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1, nx = -dy / len, ny = dx / len;
  g.beginPath(); g.moveTo(mx, my); g.lineTo(mx + nx * 22, my + ny * 22); g.stroke();
  g.beginPath(); g.arc(mx + nx * 22, my + ny * 22, 3, 0, 7); g.fill();
  if (nume) { g.font = '13px system-ui'; g.fillText(nume, mx + 6, my - 6); }
}
function drawPoly(g, pts, col, W, H, nume, open) {
  if (!pts || !pts.length) return;
  g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 2;
  g.beginPath();
  pts.forEach(([x, y], i) => { const X = x * W, Y = y * H; i ? g.lineTo(X, Y) : g.moveTo(X, Y); });
  if (!open) g.closePath();
  g.stroke();
  for (const [x, y] of pts) { g.beginPath(); g.arc(x * W, y * H, 4, 0, 7); g.fill(); }
  if (nume) { g.font = '13px system-ui'; g.fillText(nume, pts[0][0] * W + 6, pts[0][1] * H - 6); }
}

function renderCountList() {
  const items = [
    ...countLines.map((l, i) => ({ t: 'linie', i, name: l.name })),
    ...countZones.map((z, i) => ({ t: 'zona', i, name: z.name })),
  ];
  $('#count-list').innerHTML = html`<h4>${t('Definite')}</h4>${lista(items, (it) => html`
    <div class="count-item">
      <span class="count-badge count-${it.t}">${it.t === 'linie' ? '⳹' : '▱'}</span>
      <span>${it.name}</span>
      <button class="count-regula link-btn" data-t="${it.t}" data-name="${it.name}" title="${it.t === 'linie' ? t('Regulă la trecerea acestei linii (alege sensul în formular)') : t('Regulă la intrarea în această zonă')}">${t('⚙ regulă')}</button>
      <button class="count-del link-btn" data-t="${it.t}" data-i="${it.i}">✕</button>
    </div>`, '<p class="hint">' + t('Nimic încă. Desenează pe imagine.') + '</p>')}`;
  for (const b of $('#count-list').querySelectorAll('.count-del'))
    b.onclick = () => {
      (b.dataset.t === 'linie' ? countLines : countZones).splice(+b.dataset.i, 1);
      renderCountList(); drawCount();
    };
  for (const b of $('#count-list').querySelectorAll('.count-regula'))
    b.onclick = () => {
      // salvat sau nu, regula se refera la nume; daca linia e noua, salveaza intai cu „Salveaza tot”
      $('#count-overlay').classList.add('hidden');
      const linie = b.dataset.t === 'linie';
      regulaDin({ tip: linie ? 'trecere' : 'intrare_zona', valoare: linie ? `${b.dataset.name}:intra` : b.dataset.name,
                  cam: countCam ? countCam.id : null,
                  nume: linie ? t('Trecere {nume} — {cam}', { nume: b.dataset.name, cam: countCam ? countCam.name : '' })
                              : t('Intrare în {nume} — {cam}', { nume: b.dataset.name, cam: countCam ? countCam.name : '' }) });
    };
}

$('#count-canvas') && ($('#count-canvas').onclick = (e) => {
  const r = $('#count-canvas').getBoundingClientRect();
  const p = [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
  if (countMode === 'linie') {
    if (countDraft.length >= 2) countDraft = [];
    countDraft.push(p);
  } else countDraft.push(p);
  drawCount();
});
for (const b of document.querySelectorAll('#count-mode button'))
  b.onclick = () => {
    countMode = b.dataset.m; countDraft = [];
    for (const x of document.querySelectorAll('#count-mode button')) x.classList.toggle('on', x === b);
    $('#count-help').textContent = t(COUNT_HELP[countMode]);
    drawCount();
  };
$('#count-undo') && ($('#count-undo').onclick = () => { countDraft.pop(); drawCount(); });
$('#count-add') && ($('#count-add').onclick = () => {
  if (countMode === 'linie') {
    if (countDraft.length < 2) { toast(t('O linie are nevoie de 2 capete'), true); return; }
    const nume = prompt(t('Numele liniei (ex. „Poarta"):'), t('linie {n}', { n: countLines.length + 1 }));
    if (!nume) return;
    countLines.push({ name: nume.trim(), p1: countDraft[0], p2: countDraft[1] });
  } else {
    if (countDraft.length < 3) { toast(t('O zonă are nevoie de minimum 3 colțuri'), true); return; }
    const nume = prompt(t('Numele zonei (ex. „Curte"):'), t('zona {n}', { n: countZones.length + 1 }));
    if (!nume) return;
    countZones.push({ name: nume.trim(), poly: countDraft.slice() });
  }
  countDraft = []; renderCountList(); drawCount();
});
$('#count-save') && ($('#count-save').onclick = async () => {
  // citesc config-ul complet, actualizez doar camera curenta, salvez
  const s = await (await fetch('/api/settings')).json();
  const cl = { ...(s.count_lines || {}) }, cz = { ...(s.count_zones || {}) };
  const im = { ...(s.intrus_mode || {}) };
  if (countLines.length) cl[countCam.id] = countLines; else delete cl[countCam.id];
  if (countZones.length) cz[countCam.id] = countZones; else delete cz[countCam.id];
  im[countCam.id] = $('#count-intrus') ? $('#count-intrus').value : 'persoane';
  // scene_cams = lista: adaug/scot camera curenta dupa checkbox
  const sc = new Set(s.scene_cams || []);
  if ($('#count-scene') && $('#count-scene').checked) sc.add(countCam.id); else sc.delete(countCam.id);
  const r = await post('/api/settings', { count_lines: cl, count_zones: cz, intrus_mode: im,
    scene_cams: [...sc] });
  if (r && !r.error) { toast(t('Salvat.')); $('#count-overlay').classList.add('hidden'); }
});
$('#count-deploy') && ($('#count-deploy').onclick = async () => {
  // salvez intai (ca settings sa aiba desenul curent), apoi trimit pe camera
  const s = await (await fetch('/api/settings')).json();
  const cl = { ...(s.count_lines || {}) }, cz = { ...(s.count_zones || {}) };
  if (countLines.length) cl[countCam.id] = countLines; else delete cl[countCam.id];
  if (countZones.length) cz[countCam.id] = countZones; else delete cz[countCam.id];
  await post('/api/settings', { count_lines: cl, count_zones: cz });
  const r = await post(`/api/cam/${countCam.id}/deploy-smart`, {});
  if (r && r.ok) {
    const rez = (r.rezultat || []).map((x) => `${x[0]}: ${x[2] ? t('OK') : t('esec ({motiv})', { motiv: x[1] })}`).join(' · ');
    const ign = (r.zone_ignorate || []).length
      ? ' · ' + t('zone ignorate (min 4 colțuri pe camera): {zone}', { zone: r.zone_ignorate.join(', ') }) : '';
    toast(t('Trimis pe camera — {rezultat}', { rezultat: rez + ign }));
  } else toast(r && r.error ? r.error : t('Deploy eșuat'), true);
});
$('#count-close') && ($('#count-close').onclick = () => $('#count-overlay').classList.add('hidden'));
window.addEventListener('resize', () => { if (!$('#count-overlay').classList.contains('hidden')) drawCount(); });

/* ---------- selectie multipla + operatii in masa ---------- */
const selected = new Set();
function refreshBulkBar() {
  const bar = $('#bulk-bar');
  bar.classList.toggle('hidden', selected.size === 0);
  $('#bulk-count').textContent = t('{n} camere selectate', { n: selected.size });
}
$('#sel-all').onclick = () => {
  // doar camerele de pe PAGINA curenta, nu toate cele filtrate de pe alte pagini — altfel o
  // operatie in masa ar atinge mai multe camere decat cele vazute pe ecran (audit C6)
  const shown = paginaCamere;
  const allIn = shown.length > 0 && shown.every((c) => selected.has(c.id));
  for (const c of shown) allIn ? selected.delete(c.id) : selected.add(c.id);
  buildCamsTable();
};
$('#bulk-clear').onclick = () => { selected.clear(); buildCamsTable(); };
$('#bulk-apply').onclick = async () => {
  const body = { ids: [...selected] };
  if ($('#bulk-record').value) body.record = $('#bulk-record').value;
  if ($('#bulk-group').value.trim()) body.group = $('#bulk-group').value.trim();
  const st = {};
  if ($('#bulk-codec').value) st.codec = $('#bulk-codec').value;
  if ($('#bulk-kbps').value) st.kbps = +$('#bulk-kbps').value;
  if ($('#bulk-fps').value) st.fps = +$('#bulk-fps').value;
  if (Object.keys(st).length) body.stream = st;
  if ($('#bulk-detect').value !== '') body.detect = $('#bulk-detect').value === '1';
  if (Object.keys(body).length < 2) { flash('#bulk-msg', t('Alege ce să se schimbe'), true); return; }
  const n = selected.size;
  if (!confirm(t('Aplici modificările pe {n} camere?', { n }))) return;
  const btn = $('#bulk-apply');
  btn.disabled = true;
  flash('#bulk-msg', t('Aplic pe {n} camere (durează ~{sec}s)...', { n, sec: Math.ceil(n * 0.6) }));
  const d = await post('/api/cameras/bulk', body);
  btn.disabled = false;
  if (d && !d.error) {
    const rele = (d.results || []).filter((r) => !r.ok);
    flash('#bulk-msg', t('Aplicat pe {reusite}/{total}', { reusite: d.reusite, total: d.total }) +
      (rele.length ? ' — ' + t('probleme: {lista}', { lista: rele.map((r) => 'cam' + r.id).join(', ') }) : ' ✓'),
      rele.length > 0);
    for (const el of ['#bulk-record','#bulk-group','#bulk-codec','#bulk-kbps','#bulk-fps','#bulk-detect'])
      $(el).value = '';
    await loadCameras();
    buildCamsTable();
  }
};

/* ---------- tabul Camere (administrare) ---------- */
const SMART_RO = { motion: 'Mișcare', line: 'Trecere linie', field: 'Intruziune',
                   enter: 'Intrare zona', exit: 'Ieșire zona', scene: 'Schimbare scena' };
// Cele 12 sunete din firmware, traduse. Sunt rostite in engleza de catre camera;
// eticheta spune ce se aude, ca sa stii ce alegi.
const SOUND_RO = {
  1: 'Sirenă', 2: 'Avertisment: zona cu acces interzis',
  3: 'Avertisment: zona interzisă, păstrați distanța',
  4: 'Avertisment: parcarea interzisă', 5: 'Avertisment: parcare interzisă, indepartati-va',
  6: 'Atenție: zona este supravegheată', 7: 'Bun venit; zona este supravegheată',
  8: 'Bun venit', 9: 'Pericol! Păstrați distanța',
  10: 'Sirena + Pericol, păstrați distanța', 11: 'Avertisment sonor', 12: 'Bip scurt',
};
const REC_RO = { continuous: 'Continuu', motion: 'La mișcare', off: 'Oprit' };

/* sortare + paginare, retinute pe dispozitiv */
let sortBy = localStorage.getItem('camSort') || 'id';
let sortDir = localStorage.getItem('camSortDir') === '-1' ? -1 : 1;
let page = 1;
let pageSize = +(localStorage.getItem('camPageSize') ?? 25);
let paginaCamere = [];   // camerele de pe PAGINA curenta — „selecteaza tot ce se vede" ia doar atat (audit C6)
let openCam = null;      // camera deschisa in panou (pentru evidentiere)
let pulseData = {};      // stare live per camera (din /api/pulse)
    // spatiu ocupat per camera (din /api/storage)

function sortCams(list) {
  const key = (c) => ({
    id: c.id, name: (c.name || '').toLowerCase(), group: (c.group || '').toLowerCase(),
    record: c.record || '', detect: c.detect ? 0 : 1,
    gb: -(storageData[c.id] || 0),
  }[sortBy] ?? c.id);
  return [...list].sort((a, b) => {
    const ka = key(a), kb = key(b);
    return (ka < kb ? -1 : ka > kb ? 1 : 0) * sortDir;
  });
}
function setSort(col) {
  if (sortBy === col) sortDir = -sortDir; else { sortBy = col; sortDir = 1; }
  localStorage.setItem('camSort', sortBy);
  localStorage.setItem('camSortDir', String(sortDir));
  buildCamsTable();
}

// LISTA COMPACTA: un rand per camera (~52px) in loc de un card de 400px. Cu 100 de
// camere, o pagina de 5000px nu se poate folosi — un tabel de 5000px nici atat, dar
// randurile scurte se scaneaza din ochi si detaliile se deschid la cerere.
function buildCamsTable() {
  const box = $('#cams-table');
  box.innerHTML = '';
  renderGroupChips('#cams-groups', 'cams', buildCamsTable);
  $('#group-list').innerHTML = html`${[...new Set(S.cameras.map((x) => x.group || 'Altele'))]
    .sort().map((g) => html`<option value="${g}">`)}`;
  refreshBulkBar();
  const all = sortCams(S.cameras.filter((c) => matches(c, filt.cams)));
  $('#cams-info').textContent = all.length === S.cameras.length
    ? t('{n} camere', { n: S.cameras.length }) : t('{n} din {total}', { n: all.length, total: S.cameras.length });
  const per = pageSize || all.length || 1;
  const pages = Math.max(1, Math.ceil(all.length / per));
  if (page > pages) page = pages;
  const shown = pageSize ? all.slice((page - 1) * per, page * per) : all;
  paginaCamere = shown;
  renderPager(all.length, pages);

  const head = document.createElement('div');
  head.className = 'cam-row cam-row-head';
  const cols = [['', ''], ['', ''], [t('Camera'), 'name'], [t('Grup'), 'group'], [t('Dotări'), ''],
                [t('Stare'), ''], [t('Înregistrare'), 'record'], [t('AI'), 'detect'], [t('Spațiu'), 'gb'], ['', '']];
  for (const [label, key] of cols) {
    const s = document.createElement('span');
    if (key) {
      s.className = 'sortable' + (sortBy === key ? ' sorted' : '');
      s.textContent = label + (sortBy === key ? (sortDir > 0 ? ' ↑' : ' ↓') : '');
      s.onclick = () => setSort(key);
    } else s.textContent = label;
    head.appendChild(s);
  }
  box.appendChild(head);

  if (!shown.length) {
    const empty = document.createElement('div');
    empty.className = 'cams-empty';
    empty.textContent = t('Nicio camera nu corespunde filtrelor.');
    box.appendChild(empty);
  }

  for (const c of shown) {
    const f = c.features || {};
    const row = document.createElement('div');
    row.className = 'cam-row' + (selected.has(c.id) ? ' picked' : '');

    const pick = document.createElement('input');
    pick.type = 'checkbox';
    pick.className = 'cam-pick';
    pick.checked = selected.has(c.id);
    pick.title = t('Selectează pentru operatii în masa');
    pick.setAttribute('aria-label', t('Selectează camera {name}', { name: c.name }));   // doar title nu e eticheta (audit UX A7)
    pick.onclick = (e) => e.stopPropagation();
    pick.onchange = () => {
      pick.checked ? selected.add(c.id) : selected.delete(c.id);
      row.classList.toggle('picked', pick.checked);
      refreshBulkBar();
    };

    const th = document.createElement('img');
    th.className = 'row-thumb';
    th.loading = 'lazy';
    th.alt = '';
    th.src = `/api/thumb/${c.id}`;
    th.onerror = () => {   // miniatura rupta: o caseta care spune ce e, nu pictograma rupta a browserului
      const gol = document.createElement('span');
      gol.className = 'row-thumb row-thumb-gol';
      gol.textContent = t('fără imagine');
      th.replaceWith(gol);
    };

    const nm = document.createElement('span');
    nm.className = 'row-name';
    nm.title = c.name;   // pe telefon numele se taie la doua randuri
    nm.innerHTML = html`<b>${c.name}</b><small>${c.ip}${c.model ? ' · ' + c.model : ''}${c.vendor === 'onvif' ? ' · ONVIF' : ''}</small>`;

    const grp = document.createElement('span');
    grp.className = 'row-group';
    grp.textContent = numeGrup(c.group);

    const caps = document.createElement('span');
    caps.className = 'row-caps';
    const capIcons = [['mic', 'talk', 'microfon'], ['talk', 'listen', 'difuzor'],
                      ['siren', 'siren', 'sirena'], ['strobe', 'strobe', 'stroboscop'],
                      ['zoom', 'zoomin', 'zoom optic']];
    caps.innerHTML = lista(capIcons.filter(([k]) => f[k]),
      ([, ic, lab]) => html`<span title="${t(lab)}">${icon(ic, 14)}</span>`, '<i>—</i>');

    // Fara telemetrie (pulseData lipseste sau rec necunoscut) NU afisam verde „in regula" —
    // asta ar sugera ca supravegherea merge cand de fapt n-am verificat (audit C2). Starea
    // implicita e „se verifica", verde doar dupa o masuratoare reala.
    const p = pulseData[c.id];
    const st = document.createElement('span');
    let stCls, stTxt;
    if (!p || p.rec === undefined || p.rec === null) { stCls = 's-unknown'; stTxt = t('se verifică'); }
    else if (p.alarm) { stCls = 's-alarm'; stTxt = t('alarmă'); }
    else if (p.rec === false) { stCls = 's-down'; stTxt = t('nu scrie'); }
    else { stCls = 's-ok'; stTxt = t('în regulă'); }
    st.className = 'row-state ' + stCls;
    st.textContent = stTxt;
    st.dataset.cam = c.id;   // completat cu ultimul segment / golurile de azi (camSanatate)

    const rec = document.createElement('span');
    rec.className = 'row-rec r-' + (c.record || 'continuous');
    // configuratia („Mod …”), separata de ce se masoara in coloana Stare (ultima scriere)
    rec.textContent = { continuous: t('Mod continuu'), motion: t('Mod la mișcare'), off: t('Oprit') }[c.record || 'continuous'];

    const ai = document.createElement('span');
    ai.className = 'row-ai' + (c.detect ? ' on' : '');
    ai.textContent = c.detect ? t('pornit') : '—';

    const gb = document.createElement('span');
    gb.className = 'row-gb';
    gb.textContent = storageData[c.id] !== undefined ? `${storageData[c.id]} GB` : '—';

    const go = document.createElement('span');
    go.className = 'row-go';
    go.textContent = '›';

    row.append(pick, th, nm, grp, caps, st, rec, ai, gb, go);
    row.dataset.cam = c.id;
    if (openCam === c.id) row.classList.add('open');
    row.onclick = () => openCamPanel(c);
    box.appendChild(row);
  }
  camSanatate();   // ultimul segment, reporniri, golurile de azi, intr-un singur apel
}

function renderPager(total, pages) {
  const bar = $('#cams-pager');
  bar.classList.toggle('hidden', !pageSize || total <= pageSize);
  const per = pageSize || total;
  const from = total ? (page - 1) * per + 1 : 0;
  $('#pager-info').textContent = t('{de_la}–{pana_la} din {total}', { de_la: from, pana_la: Math.min(page * per, total), total });
  $('#pg-pos').textContent = `${page} / ${pages}`;
  $('#pg-first').disabled = $('#pg-prev').disabled = page <= 1;
  $('#pg-last').disabled = $('#pg-next').disabled = page >= pages;
  $('#pg-size').value = String(pageSize);
}
$('#pg-first').onclick = () => { page = 1; buildCamsTable(); };
$('#pg-prev').onclick = () => { page = Math.max(1, page - 1); buildCamsTable(); };
$('#pg-next').onclick = () => { page += 1; buildCamsTable(); };
$('#pg-last').onclick = () => { page = 1e9; buildCamsTable(); };
$('#pg-size').onchange = (e) => {
  pageSize = +e.target.value;
  localStorage.setItem('camPageSize', String(pageSize));
  page = 1;
  buildCamsTable();
};

/* ---------- panou de detaliu: toate setarile unei camere, la cerere ---------- */
function section(title, ...els) {
  const s = document.createElement('div');
  s.className = 'panel-sec';
  s.innerHTML = html`<h3>${title}</h3>`;
  s.append(...els.filter(Boolean));
  return s;
}
function field(label, control, hint) {
  const w = document.createElement('label');
  w.className = 'panel-field';
  w.innerHTML = html`<span>${label}</span>`;
  w.appendChild(control);
  if (hint) {
    const h = document.createElement('small');
    h.textContent = hint;
    w.appendChild(h);
  }
  return w;
}
function openCamPanel(c) {
  openCam = c.id;
  document.body.classList.add('panel-open');
  const p = $('#cam-panel');
  const body = $('#cam-panel-body');
  const f = c.features || {};
  $('#cam-panel-title').textContent = c.name;
  body.innerHTML = '';
  const msg = document.createElement('span');
  msg.className = 'cam-msg';
  const flashP = (txt) => { msg.textContent = txt; setTimeout(() => { msg.textContent = ''; }, 2500); };

  const img = document.createElement('img');
  img.className = 'panel-thumb';
  img.src = `/api/thumb/${c.id}?t=${Date.now()}`;
  img.onclick = () => { closeCamPanel(); show('live'); openHD(c); };
  img.title = t('Click pentru imagine mare');
  body.appendChild(img);

  // General
  const nm = document.createElement('input');
  nm.value = c.name;
  nm.onchange = async () => {
    await post(`/api/cam/${c.id}/config`, { name: nm.value });
    c.name = nm.value; $('#cam-panel-title').textContent = nm.value;
    buildCamsTable(); buildLive(); buildPbCams(); flashP(t('Salvat'));
  };
  const gr = document.createElement('input');
  gr.value = !c.group || c.group === 'Altele' ? '' : c.group;
  gr.placeholder = t('Altele');
  gr.setAttribute('list', 'group-list');
  gr.onchange = async () => {
    await post(`/api/cam/${c.id}/config`, { group: gr.value });
    c.group = gr.value.trim() || 'Altele';
    buildCamsTable(); buildLive(); flashP(t('Salvat'));
  };
  const links = document.createElement('div');
  links.className = 'panel-links';
  links.innerHTML = html`<a href="http://${c.ip}" target="_blank">${icon('external', 13)} ${t('Interfața camerei')}</a>${
    c.nvr_channel ? html`<span class="hint">${t('canal NVR {canal} (istoric vechi)', { canal: c.nvr_channel })}</span>` : ''}`;
  body.appendChild(section(t('General'), field(t('Nume'), nm), field(t('Grup'), gr), links));

  if (f.zoom) {
    const bara = document.createElement('div');
    bara.className = 'zoom-bara';
    const reload = () => { img.src = `/api/thumb/${c.id}?t=${Date.now()}`; };
    for (const b of zoomBtns(c, () => setTimeout(reload, 1500))) bara.appendChild(b);
    const nota = document.createElement('p');
    nota.className = 'hint';
    const scrieNota = () => {
      nota.textContent = t('Ține apăsat cât vrei să se apropie.') + ' '
        + (f.ptz ? t('Camera se și rotește — comenzile sunt în meniul de peste imagine.')
                 : f.ptz === false ? t('Camera nu se rotește, are doar lentila motorizată.')
                 : t('Nu știm încă dacă se rotește.'))
        + ' ' + t('Imaginea de sus se reîmprospătează după fiecare reglaj.');
    };
    scrieNota();
    const proba = document.createElement('button');
    proba.className = 'btn sm';
    proba.textContent = f.ptz === undefined ? t('Verifică dacă se rotește') : t('Verifică din nou');
    proba.title = t('Rotește puțin camera și compară imaginile. Poziția se salvează înainte și se reface după, iar dacă nu se poate salva, proba nici nu se face.');
    proba.onclick = async () => {
      proba.disabled = true; proba.textContent = t('Verific...');
      try {
        const r = await (await fetch(`/api/cam/${c.id}/detect-ptz`, { method: 'POST' })).json();
        Object.assign(f, r);
        c.features = f;
        scrieNota();
        flashP(r.ptz ? t('Se rotește — au apărut comenzile de rotire') : t('Nu se rotește'));
        buildLive();
      } catch (e) { flashP(t('Nu a mers')); }
      proba.disabled = false; proba.textContent = t('Verifică din nou');
    };
    body.appendChild(section(t('Zoom și rotire'), bara, proba, nota));
  }

  // Conexiune — pana acum se putea schimba doar editand fisierul de pe server
  const ip = document.createElement('input');
  ip.value = c.ip || '';
  const port = document.createElement('input');
  port.type = 'number'; port.value = c.port || 554;
  const user = document.createElement('input');
  user.value = c.user || 'admin';
  user.autocomplete = 'off';
  const pass = document.createElement('input');
  pass.type = 'password';
  pass.placeholder = t('necompletat = rămâne parola actuală');
  pass.autocomplete = 'new-password';
  const connBtn = document.createElement('button');
  connBtn.className = 'panel-action';
  connBtn.textContent = t('Verifică și salvează conexiunea');
  connBtn.onclick = async () => {
    const body = { ip: ip.value.trim(), port: +port.value || 554, user: user.value.trim() };
    if (pass.value) body.pass = pass.value;
    connBtn.disabled = true;
    connBtn.textContent = t('Verific...');
    const d = await post(`/api/cam/${c.id}/config`, body);
    connBtn.disabled = false;
    connBtn.textContent = t('Verifică și salvează conexiunea');
    if (d && !d.error) {
      Object.assign(c, body);
      pass.value = '';
      flashP(t('Conexiune verificată și salvată'));
      buildCamsTable();
    }
  };
  body.appendChild(section(t('Conexiune'),
    field(t('Adresa IP'), ip), field(t('Port RTSP'), port),
    field(t('Utilizator'), user), field(t('Parola'), pass,
      t('Se testează conexiunea înainte de salvare — dacă datele sunt greșite, nu se schimbă nimic')),
    connBtn));

  // Inregistrare
  const sel = document.createElement('select');
  for (const [v, l] of Object.entries(REC_RO)) {
    const o = document.createElement('option');
    o.value = v; o.textContent = t(l);
    sel.appendChild(o);
  }
  sel.value = c.record || 'continuous';
  sel.onchange = async () => {
    // „la miscare” sterge in cateva minute segmentele fara evenimente din ultimele zile
    if (sel.value === 'motion' && !await confirmaRetentia({ cam: c.id, cam_record: 'motion', cam_days: rd.value || 0, cam_event_days: re.value || 0 })) {
      sel.value = c.record || 'continuous'; return;
    }
    const d = await post(`/api/cam/${c.id}/config`, { record: sel.value });
    if (d && !d.error) { c.record = sel.value; buildCamsTable(); flashP(t('Salvat')); }
  };
  const rd = document.createElement('input');
  rd.type = 'number'; rd.min = 1; rd.max = 365;
  rd.placeholder = t('implicit');
  rd.value = (c.retention || {}).days || '';
  const re = document.createElement('input');
  re.type = 'number'; re.min = 1; re.max = 730;
  re.placeholder = t('implicit');
  re.value = (c.retention || {}).event_days || '';
  const saveRet = async () => {
    const r = {};
    if (rd.value) r.days = +rd.value;
    if (re.value) r.event_days = +re.value;
    if (!await confirmaRetentia({ cam: c.id, cam_days: r.days || 0, cam_event_days: r.event_days || 0 })) {
      rd.value = (c.retention || {}).days || ''; re.value = (c.retention || {}).event_days || ''; return;
    }
    const d = await post(`/api/cam/${c.id}/config`,
      { retention: Object.keys(r).length ? r : null });
    if (d && !d.error) { c.retention = Object.keys(r).length ? r : null; flashP(t('Salvat')); }
  };
  rd.onchange = saveRet; re.onchange = saveRet;
  body.appendChild(section(t('Înregistrare'),
    field(t('Mod'), sel, t('La mișcare = se păstrează doar segmentele cu evenimente (±30 s)')),
    field(t('Păstrează înregistrarea obișnuită (zile)'), rd, t('gol = folosește setarea generală')),
    field(t('Păstrează segmentele cu evenimente (zile)'), re, t('gol = folosește setarea generală'))));

  // Calitate
  const qbox = document.createElement('div');
  qbox.className = 'panel-loading';
  qbox.textContent = t('Citesc setările din camera...');
  body.appendChild(section(t('Calitate și spațiu'), qbox));
  fetch(`/api/cam/${c.id}/stream`).then((r) => r.json()).then((s) => {
    if (s.error) { qbox.textContent = t('Indisponibil: {eroare}', { eroare: s.error }); return; }
    qbox.className = '';
    qbox.innerHTML = '';
    const codec = document.createElement('select');
    for (const cd of (s.codecs.length ? s.codecs : [s.codec])) {
      const o = document.createElement('option');
      o.value = cd; o.textContent = cd === 'H.265' ? t('{codec} (recomandat)', { codec: cd }) : cd;
      codec.appendChild(o);
    }
    codec.value = s.codec;
    const kb = document.createElement('input');
    kb.type = 'number'; kb.step = 256; kb.min = 256; kb.max = 16384; kb.value = s.kbps;
    const fp = document.createElement('input');
    fp.type = 'number'; fp.min = 1; fp.max = 30; fp.value = s.fps;
    const est = document.createElement('small');
    const refresh = () => { est.textContent = t('{rezolutie} · ~{gb} GB/zi', { rezolutie: `${s.width}x${s.height}`, gb: (kb.value * 0.0108).toFixed(1) }); };
    refresh();
    const save = async () => {
      const d = await post(`/api/cam/${c.id}/stream`,
        { codec: codec.value, kbps: +kb.value, fps: +fp.value });
      if (d && !d.error) { refresh(); flashP(t('Salvat')); }
    };
    codec.onchange = save; kb.onchange = save; fp.onchange = save; kb.oninput = refresh;
    qbox.append(field(t('Codec'), codec), field(t('Bitrate (kbps)'), kb),
                field(t('Cadre pe secunda'), fp,
                      t('Unele camere revin singure la maximul lor — vezi nota din README')),
                est);
  });

  // Detectie AI
  const aiWrap = document.createElement('div');
  const aiBtn = document.createElement('button');
  aiBtn.className = 'panel-toggle' + (c.detect ? ' on' : '');
  aiBtn.innerHTML = icon('paw', 14) + ' ' + (c.detect ? t('Detecție pornită') : t('Detecție oprită'));
  aiBtn.onclick = async () => {
    const nou = !c.detect;
    aiBtn.disabled = true;
    const r = await post(`/api/cam/${c.id}/detect`, { on: nou });   // schimbam starea DOAR pe raspuns valid (audit C1)
    aiBtn.disabled = false;
    if (!r || r.error) { flashP(t('Eroare la salvare')); return; }
    c.detect = nou;
    aiBtn.className = 'panel-toggle' + (c.detect ? ' on' : '');
    aiBtn.innerHTML = icon('paw', 14) + ' ' + (c.detect ? t('Detecție pornită') : t('Detecție oprită'));
    buildCamsTable(); flashP(t('Salvat'));
  };
  const zoneBtn = document.createElement('button');
  zoneBtn.className = 'panel-toggle' + (c.zone && c.zone.length ? ' on' : '');
  zoneBtn.innerHTML = icon('zone', 14) + ' ' + (c.zone && c.zone.length ? t('Zona definită') : t('Fără zona'));
  zoneBtn.onclick = () => { closeCamPanel(); openZoneEditor(c); };
  aiWrap.append(aiBtn, zoneBtn);
  if (f.siren) {
    const sirenBtn = document.createElement('button');
    sirenBtn.className = 'panel-toggle' + (c.auto_siren ? ' on' : '');
    sirenBtn.innerHTML = icon('alarm', 14) + ' ' + (c.auto_siren ? t('Anunț automat pornit') : t('Anunț automat oprit'));
    sirenBtn.onclick = async () => {
      const nou = !c.auto_siren;
      sirenBtn.disabled = true;
      const r = await post(`/api/cam/${c.id}/detect`, { auto_siren: nou });
      sirenBtn.disabled = false;
      if (!r || r.error) { flashP(t('Eroare la salvare')); return; }
      c.auto_siren = nou;
      sirenBtn.className = 'panel-toggle' + (c.auto_siren ? ' on' : '');
      sirenBtn.innerHTML = icon('alarm', 14) + ' ' + (c.auto_siren ? t('Anunț automat pornit') : t('Anunț automat oprit'));
      flashP(t('Salvat'));
    };
    aiWrap.append(sirenBtn);
  }
  const cadereBtn = document.createElement('button');
  cadereBtn.className = 'panel-toggle' + (c.cadere ? ' on' : '');
  cadereBtn.title = t('Detectează o persoană căzută și imobilă (pose + confirmare VLM) și escaladează');
  cadereBtn.innerHTML = icon('alarm', 14) + ' ' + (c.cadere ? t('Alertă la cădere pornită') : t('Alertă la cădere oprită'));
  cadereBtn.onclick = async () => {
    const nou = !c.cadere;
    cadereBtn.disabled = true;
    const r = await post(`/api/cam/${c.id}/detect`, { cadere: nou });
    cadereBtn.disabled = false;
    if (!r || r.error) { flashP(t('Eroare la salvare')); return; }
    c.cadere = nou;
    cadereBtn.className = 'panel-toggle' + (c.cadere ? ' on' : '');
    cadereBtn.innerHTML = icon('alarm', 14) + ' ' + (c.cadere ? t('Alertă la cădere pornită') : t('Alertă la cădere oprită'));
    flashP(t('Salvat'));
  };
  aiWrap.append(cadereBtn);
  // filtrul invatat: locurile pe care verdictele tale (✕ în triaj sau pe Telegram) le-au aratat
  // ca false nu mai dau alarme de om, nici episoade, cat timp „omul” sta pe loc acolo
  const filtruTxt = () => (c.scorer_fp ? t('Filtru învățat pornit') : t('Filtru învățat oprit'));
  const filtruBtn = document.createElement('button');
  filtruBtn.className = 'panel-toggle' + (c.scorer_fp ? ' on' : '');
  filtruBtn.title = t('Locurile pe care le-ai marcat de mai multe ori ca alarme false (✕ în triaj sau pe Telegram) nu mai dau alarme de om acolo; un ✓ în același loc anulează filtrul');
  filtruBtn.innerHTML = icon('brain', 14) + ' ' + filtruTxt();
  filtruBtn.onclick = async () => {
    const nou = !c.scorer_fp;
    filtruBtn.disabled = true;
    const r = await post(`/api/cam/${c.id}/detect`, { scorer_fp: nou });
    filtruBtn.disabled = false;
    if (!r || r.error) { flashP(t('Eroare la salvare')); return; }
    c.scorer_fp = nou;
    filtruBtn.className = 'panel-toggle' + (c.scorer_fp ? ' on' : '');
    filtruBtn.innerHTML = icon('brain', 14) + ' ' + filtruTxt();
    flashP(t('Salvat'));
  };
  aiWrap.append(filtruBtn);
  // camerele care vad aceleasi locuri de parcare: o sosire/plecare vazuta de mai multe dintre ele
  // e un singur incident (prima); fara grup, fiecare camera isi are incidentele ei
  const gp = document.createElement('input');
  gp.value = c.grup_parcare || '';
  gp.placeholder = t('ex. curte');
  gp.maxLength = 40;
  gp.setAttribute('list', 'parcare-list');
  let dl = document.getElementById('parcare-list');
  if (!dl) { dl = document.createElement('datalist'); dl.id = 'parcare-list'; document.body.appendChild(dl); }
  dl.innerHTML = html`${[...new Set(S.cameras.map((x) => x.grup_parcare).filter(Boolean))].map((g) => html`<option value="${g}">`)}`;
  // salveaza si din tastare (cu o pauza), nu doar la „change”: panoul inchis cu Escape cat timp
  // cursorul e in camp nu declanseaza „change”, iar grupul scris se pierdea fara niciun semn
  // O singura salvare odata: dupa raspuns se reverifica valoarea din camp, ca o editare facuta
  // cat zbura cererea (curte -> alee -> curte) sa nu lase pe server valoarea intermediara (N07).
  // starea salvarii langa camp (nu doar in mesajul de jos al panoului), legata accesibil (U19)
  const gpStare = document.createElement('span');
  gpStare.className = 'hint gp-stare'; gpStare.id = `gp-stare-${c.id}`;
  gpStare.setAttribute('aria-live', 'polite');
  gp.setAttribute('aria-describedby', gpStare.id);
  const gpArata = (txt) => { gpStare.textContent = txt; };
  let gpTimer, gpZbor = false;
  const gpSalveaza = async () => {
    clearTimeout(gpTimer);
    if (gpZbor) return;                     // cererea in zbor reverifica singura la sfarsit
    const v = gp.value.trim();
    if (v === (c.grup_parcare || '')) { if (gpStare.textContent === t('Nesalvat…')) gpArata(''); return; }
    gpZbor = true;
    gpArata(t('Se salvează…'));
    const r = await post(`/api/cam/${c.id}/detect`, { grup_parcare: v });
    gpZbor = false;
    if (!r || r.error) { gpArata(t('Nesalvat: modifică din nou câmpul ca să reîncerci')); flashP(t('Eroare la salvare')); return; }
    c.grup_parcare = v;
    if (gp.value.trim() !== v) { gpSalveaza(); return; }
    gpArata(t('Salvat'));
    setTimeout(() => { if (gpStare.textContent === t('Salvat')) gpArata(''); }, 2500);
  };
  gp.oninput = () => { clearTimeout(gpTimer); gpArata(t('Nesalvat…')); gpTimer = setTimeout(gpSalveaza, 800); };
  gp.onchange = gpSalveaza;
  const gpWrap = document.createElement('div');
  gpWrap.className = 'gp-wrap';
  gpWrap.append(gp, gpStare);
  // cadre pe secunda la urmarire: treapta ceruta, iar dedesubt cat iese de fapt (placa poate da mai putin)
  const cs = document.createElement('select');
  const zec = (n) => String(n).replace('.', LIMBA === 'ro' ? ',' : '.');
  cs.innerHTML = html`${[[2.5, t('Obișnuit (2,5)')], [5, t('5, pentru mașini')], [7.5, t('7,5, pentru mașini rapide')]].map(([v, e]) => html`<option value="${v}">${e}</option>`)}`;
  cs.value = String(c.cadre_s || 2.5);
  const csReal = document.createElement('span');
  csReal.className = 'hint cadre-real'; csReal.setAttribute('aria-live', 'polite');
  const csCiteste = async () => {
    let d; try { d = await (await fetch(`/api/cam/${c.id}/cadre`)).json(); } catch { d = {}; }
    csReal.textContent = d.obtinute != null ? t('Acum ies {n} pe secundă.', { n: zec(d.obtinute) }) : t('Ritmul real se măsoară în mai puțin de un minut.');
  };
  // panoul inchis opreste citirea
  const csTimer = setInterval(() => { if (!csReal.isConnected) clearInterval(csTimer); else if (!document.hidden && csReal.offsetParent) csCiteste(); }, 15000);
  csCiteste();
  cs.onchange = async () => {
    const nou = +cs.value;
    cs.disabled = true;
    const r = await post(`/api/cam/${c.id}/detect`, { cadre_s: nou });
    cs.disabled = false;
    if (!r || r.error) { cs.value = String(c.cadre_s || 2.5); flashP(t('Eroare la salvare')); return; }
    c.cadre_s = nou;
    csReal.textContent = t('Ritmul real se măsoară în mai puțin de un minut.');
    flashP(t('Salvat'));
  };
  const csWrap = document.createElement('div');
  csWrap.className = 'gp-wrap';
  csWrap.append(cs, csReal);
  body.appendChild(section(t('Detecție AI (pe server)'), aiWrap,
    field(t('Cadre pe secundă la urmărire'), csWrap, t('Mai multe cadre = mașinile rapide sunt numărate mai bine, dar placa video lucrează mai mult și celelalte camere încetinesc puțin. Se aplică imediat.')),
    field(t('Zona deservită'), gpWrap, t('Locurile de parcare pe care le vede camera. Camerele cu aceeași zonă deservită văd aceleași mașini: o sosire sau plecare văzută de mai multe e un singur incident. Gol = camera e separată.'))));

  // Detectii in firmware
  const sm = f.smart || {};
  if (Object.keys(sm).length) {
    const box = document.createElement('div');
    box.className = 'panel-checks';
    for (const [k, on] of Object.entries(sm)) {
      const lab = document.createElement('label');
      const cb = document.createElement('input');
      cb.type = 'checkbox'; cb.checked = on;
      cb.onchange = async () => {
        cb.disabled = true;
        const d = await post(`/api/cam/${c.id}/config`, { smart: { [k]: cb.checked } });
        cb.disabled = false;
        if (d && d.error) cb.checked = !cb.checked; else { sm[k] = cb.checked; flashP(t('Salvat')); }
      };
      lab.append(cb, document.createTextNode(' ' + t(SMART_RO[k] || k)));
      box.appendChild(lab);
    }
    body.appendChild(section(t('Detecții în camera'), box));
  }

  // Audio
  if (f.siren || f.talk) {
    const a = document.createElement('div');
    if (f.siren) {
      const s2 = document.createElement('select');
      for (const snd of (f.sounds || [])) {
        const o = document.createElement('option');
        o.value = snd.id; o.textContent = SOUND_RO[snd.id] ? t(SOUND_RO[snd.id]) : snd.name;
        s2.appendChild(o);
      }
      for (let i = 1; i <= 3; i++) {
        const o = document.createElement('option');
        o.value = 'c' + i; o.textContent = t('Sunetul meu {n}', { n: i });
        s2.appendChild(o);
      }
      const vol = document.createElement('input');
      vol.type = 'range'; vol.min = 1; vol.max = 100; vol.value = 70;
      const play = document.createElement('button');
      play.className = 'panel-action';
      play.innerHTML = icon('siren', 14) + ' ' + t('Redă anunțul');
      play.onclick = async () => {
        play.disabled = true;
        const v = s2.value;
        await post(`/api/cam/${c.id}/siren`, {
          sound: +String(v).replace('c', ''), volume: +vol.value, times: 1,
          custom: String(v).startsWith('c') });
        flashP(t('Redat'));
        setTimeout(() => { play.disabled = false; }, 2000);
      };
      a.append(field(t('Anunț'), s2), field(t('Volum'), vol), play);
    }
    if (f.talk) {
      const txt = document.createElement('input');
      txt.placeholder = t('Scrie ce să spună camera...');
      const say = document.createElement('button');
      say.className = 'panel-action';
      say.innerHTML = icon('talk', 14) + ' ' + t('Rostește');
      say.onclick = async () => {
        if (!txt.value.trim()) return;
        say.disabled = true;
        const d = await post(`/api/cam/${c.id}/say`, { text: txt.value.trim(), repeat: 2 });
        say.disabled = false;
        if (d && !d.error) flashP(t('Transmis {sec}s', { sec: d.secunde }));
      };
      a.append(field(t('Mesaj vocal'), txt, t('Necesită difuzor conectat la ieșirea audio')), say);
    }
    body.appendChild(section(t('Audio'), a));
  }

  const maint = document.createElement('div');
  const reprobe = document.createElement('button');
  reprobe.className = 'panel-toggle';
  reprobe.textContent = t('Reinteroghează dotările');
  reprobe.title = t('După un upgrade de firmware sau după ce ai conectat un difuzor');
  reprobe.onclick = async () => {
    reprobe.disabled = true;
    reprobe.textContent = t('Interoghez...');
    const d = await post(`/api/cam/${c.id}/reprobe`);
    reprobe.disabled = false;
    reprobe.textContent = t('Reinteroghează dotările');
    if (d && !d.error) { await loadCameras(); flashP(t('Dotări actualizate')); buildCamsTable(); }
  };
  const reboot = document.createElement('button');
  reboot.className = 'panel-toggle';
  reboot.textContent = t('Repornește camera');
  reboot.onclick = async () => {
    if (!confirm(t('Repornești camera "{nume}"?\nRevine în aproximativ 40 de secunde.', { nume: c.name }))) return;
    const d = await post(`/api/cam/${c.id}/reboot`);
    if (d && !d.error) flashP(t('Camera repornește...'));
  };
  maint.append(reprobe, reboot);
  body.appendChild(section(t('Întreținere'), maint));
  body.appendChild(recomandariSection(c));
  body.appendChild(scenaSection(c));

  if (c.id >= 101) {
    const del = document.createElement('button');
    del.className = 'panel-action danger';
    del.innerHTML = icon('trash', 14) + ' ' + t('Șterge camera');
    del.onclick = () => { closeCamPanel(); deleteCamera(c); };
    body.appendChild(section(t('Zona periculoasă'), del));
  }
  body.appendChild(msg);
  p.classList.remove('hidden');
  buildCamsTable();   // evidentiaza randul deschis
  // focusul intra in panou (inainte ramanea pe body: tastatura/cititorul nu aflau ca s-a deschis)
  try { $('#cam-panel-title').focus({ preventScroll: true }); } catch (_) {}
}
function closeCamPanel() {
  const fost = openCam;
  const eraDeschis = !$('#cam-panel').classList.contains('hidden');
  openCam = null;
  document.body.classList.remove('panel-open');
  $('#cam-panel').classList.add('hidden');
  buildCamsTable();
  // focusul revine pe randul camerei (randurile se reconstruiesc, deci il cautam dupa id)
  if (eraDeschis && fost !== null && !$('#cams').classList.contains('hidden')) {
    const r = document.querySelector(`#cams-table .cam-row[data-cam="${fost}"]`);
    const tinta = r && (r.querySelector('.cam-pick') || r);
    if (tinta) { if (tinta === r) r.tabIndex = -1; try { tinta.focus({ preventScroll: true }); } catch (_) {} }
  }
}

/* scanner de retea */
$('#cam-panel-close').onclick = closeCamPanel;
// sageti sus/jos parcurg lista, Enter deschide camera
document.addEventListener('keydown', (e) => {
  if ($('#cams').classList.contains('hidden')) return;
  if (/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) return;
  const rows = [...document.querySelectorAll('#cams-table .cam-row:not(.cam-row-head)')];
  if (!rows.length) return;
  if (e.key === 'Enter') {   // Enter deschide randul evidentiat (promis in comentariu, lipsea — audit C5)
    const r = rows.find((x) => x.classList.contains('kb'));
    if (r) { e.preventDefault(); r.click(); }
    return;
  }
  if (!['ArrowDown', 'ArrowUp'].includes(e.key)) return;
  e.preventDefault();
  const cur = rows.findIndex((r) => r.classList.contains('kb'));
  rows.forEach((r) => r.classList.remove('kb'));
  const next = e.key === 'ArrowDown' ? Math.min(rows.length - 1, cur + 1) : Math.max(0, cur - 1);
  rows[next].classList.add('kb');
  rows[next].scrollIntoView({ block: 'nearest' });
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !$('#cam-panel').classList.contains('hidden')) closeCamPanel();
});
$('#cams-search').oninput = (e) => { filt.cams.q = e.target.value; buildCamsTable(); };
let liveQT = 0;
$('#live-search').oninput = (e) => { filt.live.q = e.target.value; S.currentView = ''; clearTimeout(liveQT); liveQT = setTimeout(() => { filtreazaLive(); renderViews(); }, 150); };
$('#scan-open').onclick = () => {
  $('#scan-panel').classList.toggle('hidden');
  if (!$('#scan-cidr').value && S.cameras.length) {
    const ip = S.cameras[0].ip || '192.168.1.1';
    $('#scan-cidr').value = ip.split('.').slice(0, 3).join('.') + '.0/24';
  } else if (!$('#scan-cidr').value && /^(10|192\.168|172\.(1[6-9]|2\d|3[01]))\.[\d.]+$/.test(location.hostname)) {
    // nicio camera inca: reteaua in care e serverul, dupa adresa din browser
    $('#scan-cidr').value = location.hostname.split('.').slice(0, 3).join('.') + '.0/24';
  }
};
// „⋯": desface actiunile de admin din Camere pe mobil (scanare, selectare in masa)
bindMore('#cams-more', '#cams', 'cams-more-open');
let scanTimer = null;
$('#scan-go').onclick = async () => {
  const d = await post('/api/discover', {
    cidr: $('#scan-cidr').value.trim(),
    user: $('#scan-user').value.trim(),
    pass: $('#scan-pass').value,
  });
  if (!d || d.error) return;
  $('#scan-results').innerHTML = '';
  $('#scan-add').classList.add('hidden');
  $('#scan-detect-l').classList.add('hidden');
  clearInterval(scanTimer);
  scanTimer = setInterval(pollScan, 1000);
  pollScan();
};
async function pollScan() {
  const s = await (await fetch('/api/discover')).json();
  $('#scan-status').textContent = s.error ? t('Eroare: {eroare}', { eroare: s.error })
    : s.running ? t('Scanez... {done}/{total} adrese, {gasite} găsite', { done: s.done, total: s.total, gasite: s.found.length })
                : t('Gata: {n} dispozitive găsite', { n: s.found.length });
  if (!s.running) clearInterval(scanTimer);
  const box = $('#scan-results');
  box.innerHTML = '';
  for (const it of s.found) {
    const row = document.createElement('label');
    row.className = 'scan-row' + (it.known ? ' known' : '');
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.disabled = it.known || !it.auth;
    cb.checked = !it.known && it.auth;
    cb.dataset.info = JSON.stringify(it);
    row.appendChild(cb);
    row.append(` ${it.ip} — ${it.model || it.vendor}` + (it.vendor === 'onvif' ? ' [ONVIF]' : '') +
      (it.known ? ' ' + t('(deja adăugată)') : it.auth ? '' : ' ' + t('(parola necunoscută)')));
    box.appendChild(row);
  }
  const addable = s.found.some((i) => !i.known && i.auth);
  $('#scan-add').classList.toggle('hidden', !addable || s.running);
  $('#scan-detect-l').classList.toggle('hidden', !addable || s.running);
}
$('#scan-add').onclick = async () => {
  const picked = [...$('#scan-results').querySelectorAll('input:checked')]
    .map((cb) => JSON.parse(cb.dataset.info));
  if (!picked.length) return;
  $('#scan-status').textContent = t('Adaug {n} camere...', { n: picked.length });
  const d = await post('/api/cameras/import', { cameras: picked, detect: $('#scan-detect').checked });
  if (d && !d.error) {
    $('#scan-status').textContent = t('Adăugate {n} camere ✓', { n: d.added.length });
    await loadCameras();
    buildCamsTable();
  }
};

/* ---------- Recomandari per camera (recomandari.py): deduse din jurnal, candidati, verdicte,
   harta de instabilitate; fiecare cu butonul ei „Aplica” pe reglajele existente. ---------- */
function recomandariSection(c) {
  const box = document.createElement('div');
  box.className = 'recom';
  renderRecomandari(c, box);
  return section(t('Recomandări'), box);
}
const RECOM_ICO = { rezolutie: '🔍', zona: '🗺️', prag: '🌙', scena: '🧩', urmarire: '🎯', vocabular: '📖', filtru: '🧠', info: 'ℹ️' };
async function renderRecomandari(c, box) {
  let d;
  try { d = await (await fetch(`/api/cam/${c.id}/recomandari`)).json(); } catch { d = null; }
  const lst = (d && d.recomandari) || [];
  if (!lst.length) { box.innerHTML = html`<p class="hint">${t('Nimic de recomandat acum: reglajele camerei se potrivesc cu ce a văzut sistemul.')}</p>`; return; }
  box.innerHTML = lista(lst, (r) => html`<div class="recom-card" data-id="${r.id}">
      <b>${RECOM_ICO[r.tip] || '•'} ${r.titlu}</b><p>${r.text}</p>
      ${r.actiune ? html`<button type="button" class="recom-aplica">${t('Aplică')}</button>` : ''}</div>`);
  for (const card of box.querySelectorAll('.recom-card')) {
    const b = card.querySelector('.recom-aplica');
    if (b) b.onclick = async () => {
      b.disabled = true;
      const r = await post(`/api/cam/${c.id}/recomandari/aplica`, { id: card.dataset.id });
      if (r && r.ok) { toast(t('Aplicat: {ce}', { ce: r.aplicata.titlu })); renderRecomandari(c, box); }
      else { b.disabled = false; toast((r && r.error) || t('Eroare'), true); }
    };
  }
}

/* ---------- Invata scena: detectie pe schimbare, in proba, cu feedback ----------
   Fundalul invatat de nvr-ai (scena.py), zonele instabile, candidatii „ceva nou” cu eticheta
   propusa si butoanele omului: corect / gresit (cu numele adevarat). Fiecare verdict intra in
   data/scena/feedback.jsonl, materia prima a antrenamentului urmator. */
function scenaSection(c) {
  const box = document.createElement('div');
  box.className = 'scena';
  box.innerHTML = html`<p class="hint schelet">${t('Se încarcă…')}</p>`;
  renderScena(c, box);
  return section(t('Învață scena'), box);
}
const numeEticheta = (l) => t(DET_RO[l] || l || 'necunoscut');
let scenaCuFundal = false;   // arata si necunoscutii / fundalul in lista (implicit nu: sunt cu zecile pe ora)
async function renderScena(c, box) {
  let d;
  try { d = await (await fetch(`/api/cam/${c.id}/scena?limit=48${scenaCuFundal ? '&fundal=1' : ''}`)).json(); } catch { d = null; }
  if (!d || d.error) { box.innerHTML = html`<p class="hint">${t('Nu am putut citi starea scenei.')}</p>`; return; }
  const st = d.stare || {};
  const ts = Date.now();
  const card = (e) => {
    const fb = e.feedback;
    const pct = e.incredere ? Math.round(e.incredere * (e.sursa === 'vocabular' ? 1000 : 100)) : 0;
    return html`<figure class="scena-card${fb ? ' ' + fb.verdict : ''}" data-id="${e.id}" data-poza="${e.poza || ''}">
      ${e.poza ? html`<img src="/api/cam/${c.id}/scena/fisier/${e.poza}" loading="lazy" alt="">` : html`<div class="scena-fara"></div>`}
      <figcaption><b>${numeEticheta(e.eticheta)}</b> <small>${e.sursa === 'vocabular' ? t('vocabular') : e.sursa === 'yolo' ? 'YOLO' : e.sursa === 'yolo-world' ? 'YOLO-World' : e.sursa === 'yolo-nesigur' ? t('YOLO nesigur') : e.sursa === 'fundal-invatat' ? t('fundal învățat') : e.sursa === 'invatat' ? t('învățat din verdicte') : e.sursa === 'detectie' ? t('detecție YOLO') : ''}${pct ? ' · ' + pct : ''}</small>
        <span class="hint">${(e.t || '').slice(11, 16)}${e.cadre ? ' · ' + t('{n} cadre', { n: e.cadre }) : ''}</span>
        ${e.analiza ? html`<span class="scena-analiza" title="${e.analiza.vlm ? 'VLM: ' + e.analiza.vlm : ''}">🔍 ${numeEticheta(e.analiza.eticheta)}${e.analiza.vlm && e.analiza.vlm !== e.analiza.eticheta ? html` <i>„${e.analiza.vlm}”</i>` : ''}</span>` : ''}
        ${fb ? html`<span class="scena-verdict">${fb.verdict === 'ok' ? '✓ ' + (fb.eticheta ? numeEticheta(fb.eticheta) : t('corect')) : fb.verdict === 'gresit' ? (fb.eticheta === 'nimic' ? '∅ ' + t('doar fundal') : '✕ ' + (fb.eticheta ? numeEticheta(fb.eticheta) : t('greșit'))) : '? ' + t('nu știu')}</span>`
             : html`<span class="scena-fb"><button class="fb-ok" title="${t('Eticheta e corectă')}">✓</button><button class="fb-nu" title="${t('Nu e asta: spune ce e')}">✕</button><button class="fb-ns" title="${t('Nu se vede clar')}">?</button>${e.poza && !e.analiza ? html`<button class="fb-re" title="${t('Reanalizează: YOLO la rezoluție mare, tot vocabularul și modelul de limbaj (câteva secunde)')}">🔍</button>` : ''}</span>`}
      </figcaption></figure>`;
  };
  const etichete = Object.entries(d.etichete || {}).sort((a, b) => b[1] - a[1]);
  const numarate = Object.entries(d.numarate || {}).sort((a, b) => b[1] - a[1]);
  box.innerHTML = html`
    <label class="inline"><input type="checkbox" class="scena-activ" ${d.activ ? 'checked' : ''}>
      ${t('Detecție pe schimbare, în probă: învață fundalul camerei și îți arată ce e nou, fără să dea alarme')}</label>
    ${d.fundal ? html`<div class="scena-harta" title="${t('Fundalul învățat; în roșu zonele instabile (frunze, apă), ignorate')}">
        <img src="/api/cam/${c.id}/scena/fisier/fundal.jpg?t=${ts}" alt="${t('Fundalul învățat')}">
        ${d.instabil ? html`<img class="scena-instabil" src="/api/cam/${c.id}/scena/fisier/instabil.png?t=${ts}" alt="">` : ''}</div>`
      : d.activ ? html`<p class="hint">${t('Fundalul se învață în primele minute; revino puțin mai târziu.')}</p>` : ''}
    ${d.activ && d.telegram_posibil ? html`<label class="inline"><input type="checkbox" class="scena-telegram" ${d.telegram ? 'checked' : ''}>
      ${t('Trimite candidații pe Telegram, cu butoane ✓ ✕ 🔍 (fără ploaie, umbre, frunze; cel mult unul la 5 minute pe cameră; comun tuturor camerelor)')}</label>` : ''}
    ${d.activ ? html`<p class="hint">${t('{cadre} cadre · {cand} candidați acum · {inst}% zonă instabilă · {zg} cadre sărite (ploaie/zgomot) · {res} reînvățări (lumină)',
        { cadre: st.cadre || 0, cand: st.candidati || 0, inst: st.instabil_pct || 0, zg: st.cadre_zgomot || 0, res: st.resetari || 0 })}</p>` : ''}
    ${etichete.length ? html`<p class="hint">${t('Până acum')}: ${etichete.map(([k, n]) => `${numeEticheta(k)} ${n}`).join(' · ')} · ${t('verdicte')}: ✓ ${d.verdicte.ok} ✕ ${d.verdicte.gresit} ? ${d.verdicte.necunoscut}${d.fundal_exemple || d.obiecte_exemple ? ' · ' + t('{f} exemple de fundal și {o} de obiecte învățate din verdictele tale', { f: d.fundal_exemple || 0, o: d.obiecte_exemple || 0 }) : ''}</p>` : ''}
    ${numarate.length ? html`<p class="hint scena-numarate">${t('Doar numărate, în ultimele 7 zile (nu era niciun obiect)')}: ${numarate.map(([k, n]) => `${numeEticheta(k)} ${n}`).join(' · ')}</p>` : ''}
    ${d.activ ? html`<label class="inline"><input type="checkbox" class="scena-cu-fundal" ${d.cu_fundal ? 'checked' : ''}>
      ${t('Arată și necunoscuții și fundalul (ploaie, umbre, frunze, fundal învățat)')}${!d.cu_fundal && d.ascunsi ? html` <span class="hint">${t('({n} ascunși)', { n: d.ascunsi })}</span>` : ''}</label>` : ''}
    ${lista(d.candidati || [], card, d.activ ? `<p class="hint">${t('Niciun candidat încă: când ceva nou apare în cadru, îl vezi aici cu eticheta propusă.')}</p>` : '')}
    <details class="scena-vocab"><summary>${t('Vocabularul numelor (comun tuturor camerelor), un nume pe rând')}</summary>
      <textarea rows="5">${(d.vocabular || []).join('\n')}</textarea>
      <div class="s-btns row"><button type="button" class="vocab-save">${t('Salvează')}</button><span class="hint">${t('Numele se compară cu imaginea prin SigLIP și YOLO-World: cuvinte simple, în română („cal cu căruță”, „tractor”); pentru un nume pe care interfața nu-l știe în engleză poți scrie „nume = english name”')}</span></div>
    </details>`;
  box.querySelector('.scena-activ').onchange = async (ev) => {
    const r = await post(`/api/cam/${c.id}/scena`, { activ: ev.target.checked });
    if (r && r.ok) { toast(ev.target.checked ? t('Detecția pe schimbare a pornit; fundalul se învață în câteva minute.') : t('Detecția pe schimbare s-a oprit.')); setTimeout(() => renderScena(c, box), 800); }
  };
  const cf = box.querySelector('.scena-cu-fundal');
  if (cf) cf.onchange = () => { scenaCuFundal = cf.checked; renderScena(c, box); };
  const tg = box.querySelector('.scena-telegram');
  if (tg) tg.onchange = async (ev) => {
    const r = await post('/api/settings', { scena_telegram: ev.target.checked });
    if (r && !r.error) toast(ev.target.checked ? t('Candidații pleacă pe Telegram; butoanele de sub poză scriu feedback-ul.') : t('Candidații nu mai pleacă pe Telegram.'));
  };
  box.querySelector('.vocab-save').onclick = async () => {
    const lines = box.querySelector('.scena-vocab textarea').value.split('\n').map((x) => x.trim()).filter(Boolean);
    const r = await post('/api/settings', { scena_vocabular: lines });
    if (r && !r.error) toast(t('Vocabular salvat ({n} nume)', { n: lines.length }));
  };
  const trimite = async (fig, verdict, eticheta) => {
    const r = await post(`/api/cam/${c.id}/scena/feedback`, { id: fig.dataset.id, verdict, eticheta, poza: fig.dataset.poza });
    if (r && r.ok) renderScena(c, box);
  };
  for (const fig of box.querySelectorAll('.scena-card')) {
    const ok = fig.querySelector('.fb-ok'), nu = fig.querySelector('.fb-nu'), ns = fig.querySelector('.fb-ns'), re = fig.querySelector('.fb-re');
    if (ok) ok.onclick = () => trimite(fig, 'ok');
    if (re) re.onclick = async () => {
      re.disabled = true; re.textContent = '…';
      const j = await runJob(`/api/cam/${c.id}/scena/reanalizeaza`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: fig.dataset.id, poza: fig.dataset.poza }) }, { download: false });
      if (j && j.stare === 'gata') { toast((j.rezultat || {}).text || t('Analiză gata')); renderScena(c, box); } else { re.disabled = false; re.textContent = '🔍'; }
    };
    if (ns) ns.onclick = () => trimite(fig, 'necunoscut');
    if (nu) nu.onclick = () => {
      const sel = document.createElement('select');
      sel.innerHTML = html`<option value="">${t('ce e de fapt?')}</option><option value="nimic">∅ ${t('nimic nou (doar fundal)')}</option>${(d.vocabular || []).map((v) => html`<option value="${v}">${t(v)}</option>`)}<option value="__alt">${t('altceva…')}</option>`;
      sel.onchange = async () => {
        let v = sel.value;
        if (v === '__alt') v = (prompt(t('Ce e în imagine? (un nume scurt)')) || '').trim();
        if (v) await trimite(fig, 'gresit', v);
      };
      fig.querySelector('.scena-fb').replaceWith(sel);
      sel.focus();
    };
  }
}

export { SOUND_RO, buildCamsTable, closeCamPanel, openCountEditor, openCamPanel, openZoneEditor, pulseData };

/* ---------- sanatatea fiecarei camere in lista: ultimul segment, reporniri, golurile de azi ----------
   Datele vin din /api/continuity (un singur apel pentru toata lista), dupa ce randurile exista;
   cardul camerei spune singur daca „in regula” inseamna chiar „scrie de 2 secunde” sau „3 goluri azi”. */
async function camSanatate() {
  let d, sab = {};
  try { d = await (await fetch('/api/continuity?days=1')).json(); } catch { return; }
  try { sab = (await (await fetch('/api/sabotaj')).json()).sabotaj || {}; } catch {}
  const acum = Object.fromEntries((d.acum || []).map((x) => [x.id, x]));
  const goluri = d.goluri_azi || {};
  for (const st of document.querySelectorAll('#cams-table .row-state[data-cam]')) {
    const id = +st.dataset.cam, a = acum[id], g = goluri[id] || [];
    const parti = [];
    if (a && a.mod === 'continuous') {
      parti.push(a.scrie ? t('ultima scriere acum {varsta}', { varsta: a.varsta < 90 ? a.varsta + ' s' : Math.round(a.varsta / 60) + ' min' })
                         : t('nu scrie de {min} min', { min: Math.round((a.varsta || 0) / 60) }));
      if (a.reporniri) parti.push(t('{n} reporniri', { n: a.reporniri }));
    } else if (a) parti.push(a.mod === 'motion' ? t('la mișcare') : t('înregistrare oprită'));
    if (g.length) { const min = g.reduce((s, x) => s + (x.minute || 0), 0); parti.push(t('{n} goluri azi ({min} min)', { n: g.length, min })); st.classList.add('s-goluri'); }
    if (sab[id]) { parti.push(t('sabotaj raportat de {n} ori azi', { n: sab[id] }) + (sab[id] >= 10 ? ' ' + t('(probabil IR/insecte noaptea)') : '')); st.classList.add('s-goluri'); }
    const old = st.querySelector('small'); if (old) old.remove();
    if (parti.length) { const sm = document.createElement('small'); sm.textContent = parti.join(' · '); st.appendChild(sm); }
  }
}

/* ---------- Centru de sanatate (tab Stare) ----------
   Un singur loc pentru „merge totul?": serverul (procesor/memorie/disc/retea), canalele de
   alerta, subsistemele AI si fiecare camera (scrie? goluri? sabotaj? ultima imagine). Patru
   apeluri in paralel, redesenate la cerere; nimic nu se salveaza, e doar o oglinda. */
const _gb = (n) => (n == null ? '—' : (+n).toLocaleString(LIMBA, { maximumFractionDigits: 1 }) + ' GB');
const _varsta = (s) => (s == null ? '—' : s < 90 ? s + ' s' : s < 5400 ? Math.round(s / 60) + ' min' : Math.round(s / 3600) + ' h');

function hcRand(eticheta, valoare, rau) {
  return html`<div class="hc-rand${rau ? ' hc-rau' : ''}"><span>${eticheta}</span><b>${valoare}</b></div>`;
}

function hcSistem(s) {
  const bits = [
    hcRand(t('Procesor'), (s.cpu != null ? Math.round(s.cpu) + '%' : '—') + (s.cores ? ' · ' + t('{n} nuclee', { n: s.cores }) : ''), s.cpu >= 90),
    hcRand(t('Memorie'), _gb(s.ram_used_gb) + ' / ' + _gb(s.ram_total_gb), s.ram_total_gb && s.ram_used_gb / s.ram_total_gb >= 0.92),
    hcRand(t('Disc liber'), _gb(s.disk_free_gb) + ' / ' + _gb(s.disk_total_gb), s.disk_total_gb && s.disk_free_gb / s.disk_total_gb <= 0.08),
    hcRand(t('Înregistrări'), _gb(s.rec_gb)),
    hcRand(t('Rețea'), '↓ ' + (s.net?.in_mbps ?? 0) + ' · ↑ ' + (s.net?.out_mbps ?? 0) + ' Mbps'),
    hcRand(t('Pornit de'), s.uptime_h != null ? (s.uptime_h < 48 ? s.uptime_h + ' h' : Math.round(s.uptime_h / 24) + ' zile') : '—'),
  ];
  if (s.inregistrari_blocate) bits.unshift(hcRand(t('Înregistrare'), t('BLOCATĂ') + ' · ' + s.inregistrari_blocate, true));
  return html`<section class="hc-card"><h3>${t('Server')}</h3>${bits}</section>`;
}

// Hardware-ul gazdei (gazda.py): memoria ECC, temperaturile, SMART. Un modul de memorie care cedeaza
// da semne cu saptamani inainte; aici se vad fara sa le caute cineva in /sys.
function hcGazda(g) {
  if (!g) return '';
  const bits = [];
  const e = g.ecc, kb = g.memorie_scoasa_kb;
  if (e || kb != null) {
    const rau = (e && e.ue > 0) || kb > 0;
    const parti = [];
    if (e) parti.push(e.ue > 0 ? t('{n} erori NECORECTABILE', { n: e.ue }) : e.ce > 0 ? t('{n} erori corectate', { n: e.ce.toLocaleString(LIMBA) }) : t('fără erori'));
    if (kb > 0) parti.push(t('{mb} MB scoși din uz', { mb: Math.round(kb / 1024) }));
    if (e && rau && e.module.length) parti.push(e.module.map((m) => m.eticheta).join(', '));
    bits.push(hcRand(t('Memorie (ECC)'), parti.join(' · '), rau));
  }
  for (const tmp of g.temperaturi || []) {
    const nume = { cpu: t('Procesor'), nvme: t('Disc NVMe'), gpu: t('Placă video'), disc: t('Disc') }[tmp.fel] || tmp.senzor;
    bits.push(hcRand(t('Temperatură: {n}', { n: nume }), Math.round(tmp.c) + ' °C', tmp.c >= tmp.prag));
  }
  const sm = g.smart;
  if (sm) {
    const rele = (sm.discuri || []).filter((d) => d.ok === false || d.realocate > 0 || d.in_asteptare > 0 || d.necorectabile > 0);
    bits.push(hcRand(t('Discuri (SMART)'), sm.vechi ? t('raport vechi — verifică timer-ul de pe gazdă')
      : rele.length ? rele.map((d) => d.disc).join(', ') : t('{n} discuri în regulă', { n: (sm.discuri || []).length }), sm.vechi || rele.length > 0));
  }
  if (!bits.length) return '';
  return html`<section class="hc-card"><h3>${t('Hardware')}</h3>${bits}</section>`;
}

function hcCanale(n) {
  const canale = [];
  if (n.telegram) canale.push('Telegram');
  if (n.email) canale.push('e-mail');
  if (n.push) canale.push(t('{n} notificări push', { n: n.push }));
  return html`<section class="hc-card"><h3>${t('Canale de alertă')}</h3>
    ${n.canal
      ? hcRand(t('Active'), canale.join(' · '))
      : hcRand(t('Niciun canal'), t('alertele rămân doar în jurnal'), true)}</section>`;
}

function hcSubsistem(nume, x) {
  if (!x) return '';
  const stare = !x.pornit ? t('oprit') : x.model ? t('activ') : t('pornit, model neîncărcat');
  return hcRand(nume, stare, x.pornit && !x.model);
}

function hcAi(ai) {
  if (!ai) return '';
  const bits = [
    hcRand(t('Serviciu'), ai.serviciu === 'nvr-ai' ? 'nvr-ai (GPU)' : t('local')),
    // ai.gpu e {folosit_mb, total_mb, procent}; afisat direct ar iesi „[object Object]"
    ai.gpu ? hcRand(t('Memorie GPU'), typeof ai.gpu === 'object'
      ? t('{folosit} din {total} GB ({p}%)', { folosit: (ai.gpu.folosit_mb / 1024).toFixed(1).replace('.', ','), total: (ai.gpu.total_mb / 1024).toFixed(1).replace('.', ','), p: ai.gpu.procent })
      : ai.gpu, typeof ai.gpu === 'object' && ai.gpu.procent >= 90) : '',
    ai.video_gpu != null ? hcRand(t('Codare video pe placă'), ai.video_gpu ? t('merge') : t('nu merge (HD și redarea pe procesor)'), !ai.video_gpu) : '',
    hcUrmarire(ai.urmarire),
    ai.neobisnuit ? hcRand(t('Detecția față de ultima săptămână'), ai.neobisnuit.length ? ai.neobisnuit.join(' · ') : t('ca de obicei'), ai.neobisnuit.length > 0) : '',
    hcSubsistem(t('Fețe'), ai.face),
    hcSubsistem(t('Numere (LPR)'), ai.lpr),
    hcSubsistem(t('Descriere'), ai.descriere),
    hcSubsistem(t('Semantic'), ai.semantic),
    hcRand('MQTT', ai.mqtt?.pornit ? (ai.mqtt.connected ? t('conectat') : t('deconectat')) : t('oprit'), ai.mqtt?.pornit && !ai.mqtt.connected),
    hcRand(t('Reguli active'), ai.reguli ?? 0),
  ];
  return html`<section class="hc-card"><h3>${t('Inteligență')}</h3>${bits}</section>`;
}

// Urmarirea si indexul, din /health al lui ai: alertele „urmarire lenta”, „fara cadre”, „cititoare”
// trimit aici, deci aici trebuie sa se vada ce camere si de ce (revizia 6, W-02)
function hcUrmarire(u) {
  if (!u) return '';
  const cam = (l) => l.map((c) => numeCam(+c)).join(', ');
  const tura = u.tura_s != null ? t('o tură la {s} s', { s: String(u.tura_s).replace('.', ',') }) : '—';
  return [
    hcRand(t('Urmărire'), tura, u.tura_s != null && u.tura_s > 0.8),
    u.fara_cadre.length ? hcRand(t('Fără imagine în urmărire'), cam(u.fara_cadre), true) : '',
    u.cititoare_lente.length ? hcRand(t('Fluxuri decodate prea încet'), cam(u.cititoare_lente), true) : '',
    u.emit_coada > 100 ? hcRand(t('Evenimente în așteptare'), u.emit_coada, true) : '',
    u.amanate.vectori ? hcRand(t('Index vizual: vectori fără poze'), t('{n} în {d} directoare (pozele lipsesc)', { n: u.amanate.vectori, d: u.amanate.directoare }), true) : '',
  ];
}

function hcNvr(nvr) {
  if (!nvr) return '';
  const val = nvr.retras ? t('scos din funcțiune') : nvr.online == null ? t('necunoscut') : nvr.online ? t('online') : t('offline');
  return html`<section class="hc-card"><h3>NVR Hikvision</h3>${hcRand(nvr.ip || '—', val, !nvr.retras && nvr.online === false)}</section>`;
}

function hcCamere(cont, sab, pulse) {
  const acum = Object.fromEntries((cont.acum || []).map((x) => [x.id, x]));
  const goluri = cont.goluri_azi || {};
  const puls = Object.fromEntries((pulse || []).map((p) => [p.id, p]));
  const ids = [...new Set([...Object.keys(acum).map(Number), ...(pulse || []).map((p) => p.id)])];
  if (!ids.length) return html`<section class="hc-card"><h3>${t('Camere')}</h3><p class="hint">${t('nicio cameră')}</p></section>`;
  const carduri = ids.map((id) => {
    const a = acum[id], g = goluri[id] || [], p = puls[id] || {};
    const parti = [];
    let rau = false;
    if (a && a.mod === 'continuous') {
      if (a.scrie) parti.push(t('ultima scriere acum {varsta}', { varsta: _varsta(a.varsta) }));
      else { parti.push(t('nu scrie de {min} min', { min: Math.round((a.varsta || 0) / 60) })); rau = true; }
      if (a.reporniri) parti.push(t('{n} reporniri', { n: a.reporniri }));
    } else if (a) parti.push(a.mod === 'motion' ? t('la mișcare') : t('înregistrare oprită'));
    if (g.length) { const min = g.reduce((s, x) => s + (x.minute || 0), 0); parti.push(t('{n} goluri azi ({min} min)', { n: g.length, min })); rau = true; }
    if (sab[id]) { parti.push(t('sabotaj raportat de {n} ori azi', { n: sab[id] })); if (sab[id] >= 10) rau = true; }
    if (p.online === false) { parti.unshift(t('canal deconectat (watchdog)')); rau = true; }
    const insigne = [
      p.online === false ? html`<span class="hc-b hc-off">${t('deconectat')}</span>` : '',
      p.rec ? html`<span class="hc-b hc-rec">● REC</span>` : '',
      p.alarm ? html`<span class="hc-b hc-alarm">${t('alarmă')}</span>` : '',
      p.detect ? html`<span class="hc-b">${t('mișcare')}</span>` : '',
    ];
    return html`<div class="hc-cam${rau ? ' hc-rau' : ''}">
      <img loading="lazy" alt="" src="/api/thumb/${id}" onerror="this.style.visibility='hidden'">
      <div class="hc-cam-txt">
        <div class="hc-cam-top"><b>${p.name || ('#' + id)}</b>${insigne}</div>
        <small>${parti.length ? parti.join(' · ') : t('în regulă')}</small>
      </div></div>`;
  });
  return html`<section class="hc-card hc-wide"><h3>${t('Camere')}</h3><div class="hc-grid">${carduri}</div></section>`;
}

async function renderSanatate() {
  const body = $('#health-body');
  if (!body) return;
  const [sis, cont, sab, pulse] = await Promise.all([
    fetch('/api/system').then((r) => r.json()).catch(() => ({})),
    fetch('/api/continuity?days=1').then((r) => r.json()).catch(() => ({})),
    fetch('/api/sabotaj').then((r) => r.json()).then((d) => d.sabotaj || {}).catch(() => ({})),
    fetch('/api/pulse').then((r) => r.json()).catch(() => []),
  ]);
  body.replaceChildren();
  const wrap = document.createElement('div');
  wrap.className = 'hc-wrap';
  wrap.innerHTML = html`${hcSistem(sis)}${hcGazda(sis.gazda)}${hcCanale(sis.notificari || {})}${hcAi(sis.ai)}${hcNvr(sis.nvr)}${hcCamere(cont, sab, Array.isArray(pulse) ? pulse : [])}`;
  body.appendChild(wrap);
  const fr = $('#health-fresh');
  if (fr) fr.textContent = t('actualizat {ora}', { ora: new Date().toLocaleTimeString(LIMBA) });
}

function openSanatate() {
  const ov = $('#health-overlay');
  if (!ov) return;
  ov.classList.remove('hidden');
  const body = $('#health-body');
  if (body) body.innerHTML = html`<p class="hint">${t('se încarcă…')}</p>`;
  renderSanatate();
}

$('#health-close') && ($('#health-close').onclick = () => $('#health-overlay').classList.add('hidden'));
$('#health-refresh') && ($('#health-refresh').onclick = renderSanatate);

export { openSanatate };
