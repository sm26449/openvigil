// Suita IZOLATA de regresie a interfetei (audit 5, T6). Fara instanta live, DB, GPU sau
// camere: serveste app/static si intercepteaza /api/* cu date sintetice (tests/ui-fixtures.js).
// Reproduce exact starile pe care auditul le-a semnalat ca periculoase si pe care corecturile
// din 2.0.16→HEAD le-au rezolvat — ca sa ramana rezolvate la fiecare schimbare:
//   GO  prima pornire, fara camere: pasii in loc de ecran gol; detectia aleasa la adaugare
//   A1  salvarea config AI nu confirma „Salvat ✓" dupa HTTP 500
//   A2  editarea unei reguli OPRITE nu o reactiveaza (activ ramane false)
//   S1  daca o sectiune din Setari nu s-a incarcat, salvarea globala e blocata
//   S2  valoarea 0 dBFS se trimite ca 0, nu inlocuita cu -25
//   C2  lipsa telemetriei = „se verifica", niciodata verde „in regula"
//   L2  Enter pe un control din dala NU deschide HD (doar dala insasi, cu focus)
//   T1  „Contul meu" e buton real, focusabil de la tastatura
//   P0  PWA instalabil cu push: meta iOS, manifest (standalone/maskable/scurtaturi), icon-uri
//   M0  mobil (390px): fara debordare pe 6 ecrane; Inregistrari cu unelte export/analiza pliate
//   PI  aplicatia instalata (standalone + notch emulat): niciun control sub marginile nesigure,
//       in picioare si culcat, pe ecrane, foaia „Mai mult”, HD si un modal pe tot ecranul
//   BF  selectiile multiple (Ctrl+clic) sunt bife, sincronizate in ambele sensuri cu select-ul
//   UG  „Cât ai lipsit” la intoarcere + glisarea in triaj pe telefon, cu „Anulează”
//   FL  HD: „Flux mic” = doar substream-ul, „HD 720p” = doar fluxul HD (un singur strat)
//   GR  triaj: incidentele repetate de pe aceeasi camera devin un grup cu actiuni pe toate
//   TE  triaj la eroare: un 500 NU e „Liniște”, insigna nu dispare, lista vazuta ramane, iar la
//       revenire acelasi critic nu suna din nou (audit UX 2026-11-27 U01/U02/U12)
//   W   a treia trecere: fisa grupului cu poza lui (W01), criticul din afara paginii cerut o data
//       (W02), mesajul urmeaza fereastra (W03), antetul urmeaza totalul (W04)
//   NV  navigare: legatura de admin deschisa de viewer -> Live + mesaj; camera din #pb nevazuta ->
//       mesaj; Inapoi revine la ecranul anterior; fisa: verdict -> „Următorul” (U05/U15/U16/U18)
//   PR  precizia incidentelor (din verdicte): tabel pe tip si camera, perioada, Esc
//   AX  accesibilitate (axe-core, WCAG 2.1 AA): zero incalcari critice/serioase pe ecranele
//       principale + reper <main>, titlu de pagina pe ecran, tinte >= 24 px (audit UX 2026-11-14)
// Ruleaza: node tests/ui-regresie.js   (are nevoie de Chromium — npx playwright install chromium)
const { chromium } = require('playwright');
const { startStatic, installApi, err500 } = require('./ui-fixtures');

const pass = [], fail = [];
const ok = (m) => { pass.push(m); console.log('  ✓ ' + m); };
const bad = (m, d) => { fail.push(m + (d ? ' — ' + d : '')); console.log('  ✗ ' + m + (d ? ' — ' + d : '')); };
const note = (m) => console.log('  ⚠ ' + m);

// zgomotul de flux (go2rtc pe :8076 / WebRTC) nu e o defectiune a aplicatiei in izolare
const eStream = (t) => /:8076|go2rtc|videortc|video-stream|ws(e)?\b|websocket/i.test(t);

// deschide aplicatia cu un set de raspunsuri /api si asteapta boot-ul complet (app.js pune
// data-gata='2' dupa loadCameras().then(routeHash)). Intoarce { page, calls, errors, close }.
async function openApp(browser, { api = {}, viewport, mobile = false, init = null, instalat = null } = {}) {
  const dev = mobile ? { isMobile: true, hasTouch: true, deviceScaleFactor: 3 } : {};   // declanseaza pointer:coarse
  const ctx = await browser.newContext({ locale: 'ro-RO', viewport: viewport || { width: 1280, height: 900 }, bypassCSP: true, ...dev });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error' && !eStream(m.text())) errors.push(m.text().slice(0, 160)); });
  page.on('pageerror', (e) => { if (!eStream(String(e))) errors.push('EXCEPTIE: ' + String(e).slice(0, 160)); });
  const calls = await installApi(page, api);
  if (init) await page.addInitScript(init);
  if (instalat) await caAplicatieInstalata(ctx, page, instalat);
  const origin = globalThis.__ORIGIN;
  await page.goto(origin, { waitUntil: 'domcontentloaded', timeout: 20000 });
  await page.waitForSelector('html[data-gata="2"]', { timeout: 15000 });
  return { page, calls, errors, close: () => ctx.close() };
}

const sawCall = (calls, path, method = 'POST') => calls.some((c) => c.path === path && c.method === method);
async function waitForCall(calls, path, method, timeout = 4000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const c = calls.find((x) => x.path === path && x.method === method);
    if (c) return c;
    await new Promise((r) => setTimeout(r, 50));
  }
  return null;
}
async function waitEnabled(page, sel, want, timeout = 6000) {
  try { await page.waitForFunction(([s, w]) => { const e = document.querySelector(s); return e && e.disabled === w; }, [sel, want], { timeout }); return true; }
  catch { return false; }
}

async function scenBoot(browser) {
  console.log('\n== 0. Boot izolat (sanity) ==');
  const app = await openApp(browser);
  try {
    const n = await app.page.locator('#grid .tile').count();
    n >= 1 ? ok(`grila randeaza ${n} dale din date sintetice (fara backend)`) : bad('boot', 'nicio dala in #grid');
    app.errors.length ? note(`erori de consola non-flux: ${app.errors.slice(0, 3).join(' | ')}`) : ok('fara erori de consola non-flux la boot');
  } finally { await app.close(); }
}

async function scenAN(browser) {
  console.log('\n== AN. Antetul nu e acoperit la derulare ==');
  const app = await openApp(browser);
  try {
    const st = await app.page.evaluate(() => [...document.querySelectorAll('.pane-head')].map((e) => getComputedStyle(e).position));
    st.length && st.every((p) => p === 'static') ? ok('AN: titlurile de pagina nu raman lipite peste meniu') : bad('AN', st.join());
  } finally { await app.close(); }
}
async function scenGO(browser) {
  console.log('\n== GO. Prima pornire: nicio camera ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const app = await openApp(browser, { ...opt, api: { '/api/cameras': [], '/api/demo/camere': { ok: true, demo: [101, 102, 103, 104] } } });
    const { page, calls } = app;
    try {
      const st = await page.evaluate(() => ({
        gol: !!document.querySelector('#fara-camere')?.offsetHeight, bare: [...document.querySelectorAll('#live > .live-bar')].filter((e) => e.offsetHeight).length,
        restrans: !!document.querySelector('.fc-restrans')?.offsetHeight, lat: document.documentElement.scrollWidth - innerWidth,
        mici: [...document.querySelectorAll('.fc-pasi button')].filter((b) => b.offsetHeight < 44).length }));
      st.gol && !st.bare && !st.restrans && st.lat <= 0 && !st.mici ? ok(`GO ${nume}: pasii apar, fara bare goale, butoane >= 44 px`) : bad(`GO ${nume}`, JSON.stringify(st));
      await page.click('#fc-demo');
      const c = await waitForCall(calls, '/api/demo/camere', 'POST');
      c && c.body.actiune === 'adauga' ? ok(`GO ${nume}: „Încearcă fără cameră” adauga camerele demo`) : bad(`GO ${nume}`, 'cererea demo nu a plecat');
      await page.click('#fc-add');
      const bifa = await page.evaluate(() => { const i = document.querySelector('#addcam-form [name=detect]'); return i.checked && i.offsetHeight > 0 && !document.querySelector('#addcam-http').offsetHeight; });
      bifa ? ok(`GO ${nume}: detectia se alege la adaugare, bifata din start; portul ONVIF ascuns la Hikvision`) : bad(`GO ${nume}`, 'bifa de detectie lipseste');
      await page.click('#addcam-cancel');
      await page.click('#fc-scan');
      await page.waitForTimeout(200);
      (await page.isVisible('#scan-panel')) && (await page.isVisible('#scan-pass')) ? ok(`GO ${nume}: „Scanează rețeaua” deschide scanarea`) : bad(`GO ${nume}`, 'scanarea nu s-a deschis');
      app.errors.length ? bad(`GO ${nume}`, app.errors.slice(0, 2).join(' | ')) : ok(`GO ${nume}: fara erori de consola`);
    } finally { await app.close(); }
  }
  const app = await openApp(browser);
  try { (await app.page.isVisible('#fara-camere')) ? bad('GO', 'pasii apar si cand exista camere') : ok('GO: cu camere, pasii nu apar'); }
  finally { await app.close(); }
}

async function scenA1(browser) {
  console.log('\n== A1. Config AI: fara „Salvat ✓" dupa HTTP 500 ==');
  const app = await openApp(browser, {
    api: { '/api/faces/config': ({ method }) => method === 'POST' ? err500() : { enabled: false, notify: false, unknown_save: false, antispoof: false } },
  });
  const { page, calls } = app;
  try {
    await page.click('#tab-ai');
    await page.click('.ainav-item[data-pane="config"]');
    await page.waitForSelector('#fc-on', { state: 'visible', timeout: 5000 });
    await page.click('#fc-on');              // schimbam ceva ca salvarea sa trimita grupul faces
    await page.evaluate(() => document.querySelector('#ai-save').click());   // click programatic: bara de salvare poate fi fixata/acoperita, iar actionability pica flaky pe CI
    const c = await waitForCall(calls, '/api/faces/config', 'POST', 4000);
    if (!c) { bad('A1', 'UI nu a trimis POST /api/faces/config'); return; }
    ok('UI a trimis POST /api/faces/config');
    await page.waitForTimeout(200);
    const msg = (await page.locator('#ai-msg-save').textContent() || '').trim();
    /salvat/i.test(msg) && !/eroare/i.test(msg)
      ? bad('A1', `confirma fals salvarea dupa 500: „${msg}"`)
      : ok(`nu confirma salvarea dupa 500 (mesaj: „${msg || '(gol)'}")`);
  } finally { await app.close(); }
}

async function scenA2(browser) {
  console.log('\n== A2. Editarea unei reguli OPRITE nu o reactiveaza ==');
  const app = await openApp(browser, {
    api: { '/api/rules': { rules: [require('./ui-fixtures').REGULA({ activ: false })], triggers: { persoana_necunoscuta: 'Persoană necunoscută' }, zile: ['Lu', 'Ma', 'Mi', 'Jo', 'Vi', 'Sa', 'Du'], groups: [] } },
  });
  const { page, calls } = app;
  try {
    await page.click('#tab-ai');
    await page.click('.ainav-item[data-pane="reguli"]');
    await page.waitForSelector('#ru-list .ru-edit', { timeout: 5000 });
    await page.click('#ru-list .ru-edit');                 // fillRuleForm(rule) — activ:false
    await page.fill('#ru-name', 'Regula redenumita');      // doar corectam numele
    await page.evaluate(() => document.querySelector('#ru-save').click());   // click programatic (vezi #ai-save)
    const c = await waitForCall(calls, '/api/rules', 'POST', 4000);
    if (!c) { bad('A2', 'UI nu a trimis POST /api/rules'); return; }
    c.body && c.body.activ === false
      ? ok('salvarea pastreaza activ:false (regula ramane oprita)')
      : bad('A2', `salvarea trimite activ=${JSON.stringify(c.body && c.body.activ)} — ar reactiva regula`);
  } finally { await app.close(); }
}

async function scenS1(browser) {
  console.log('\n== S1. O sectiune neincarcata blocheaza salvarea globala ==');
  const app = await openApp(browser, { api: { '/api/webhooks': { _abort: true } } });  // loadHooks prinde -> incarcareOk=false
  const { page } = app;
  try {
    await page.click('#tab-set');
    const disabled = await waitEnabled(page, '#s-save', true, 6000);
    disabled ? ok('#s-save e dezactivat cand /api/webhooks nu se incarca')
             : bad('S1', 'salvarea globala a ramas activa desi o sectiune a picat');
    const msg = (await page.locator('#s-msg-save').textContent() || '').trim();
    /blocat|nu s-au încărcat|incarc/i.test(msg) ? ok(`mesaj explicit: „${msg.slice(0, 60)}…"`) : note(`fara mesaj de blocare vizibil (text: „${msg}")`);
  } finally { await app.close(); }
}

async function scenS2(browser) {
  console.log('\n== S2. 0 dBFS se trimite ca 0, nu -25 ==');
  const app = await openApp(browser);
  const { page, calls } = app;
  try {
    await page.click('#tab-set');
    const enabled = await waitEnabled(page, '#s-save', false, 6000);
    if (!enabled) { bad('S2', '#s-save a ramas dezactivat (loaderele nu au terminat?)'); return; }
    // loadNoise (async) populeaza #noise-thr din fixtura (-25) DUPA ce #s-save e deja activ;
    // daca punem 0 inainte, ne suprascrie inapoi la -25 si salvarea trimite -25 (cursa vazuta pe CI).
    // Asteptam intai ca loadNoise sa fi pus valoarea, abia apoi o inlocuim cu 0.
    const noiseGata = await page.waitForFunction(() => document.querySelector('#noise-thr')?.value === '-25', null, { timeout: 6000 }).then(() => true).catch(() => false);
    if (!noiseGata) { bad('S2', '#noise-thr nu s-a populat din loadNoise (-25) la timp'); return; }
    await page.$eval('#noise-thr', (el) => { el.value = '0'; el.dispatchEvent(new Event('input', { bubbles: true })); });
    await page.evaluate(() => document.querySelector('#s-save').click());   // click programatic (vezi #ai-save) — a dat timeout de actionability pe CI
    const c = await waitForCall(calls, '/api/settings', 'POST', 4000);
    if (!c) { bad('S2', 'UI nu a trimis POST /api/settings'); return; }
    c.body && c.body.noise_threshold_db === 0
      ? ok('noise_threshold_db trimis ca 0 (zero nu e tratat ca lipsa)')
      : bad('S2', `trimis noise_threshold_db=${JSON.stringify(c.body && c.body.noise_threshold_db)} in loc de 0`);
  } finally { await app.close(); }
}

async function scenC2(browser) {
  console.log('\n== C2. Lipsa telemetriei = „se verifica", nu verde ==');
  const app = await openApp(browser, { api: { '/api/pulse': {} } });   // nicio telemetrie
  const { page } = app;
  try {
    await page.click('#tab-cams');
    await page.waitForSelector('.row-state', { timeout: 5000 });
    const unknown = await page.locator('.row-state.s-unknown').count();
    const green = await page.locator('.row-state.s-ok').count();
    unknown >= 1 ? ok(`${unknown} camere pe „se verifica" fara telemetrie`) : bad('C2', 'nicio stare „se verifica"');
    green === 0 ? ok('niciun verde „in regula" fara telemetrie') : bad('C2', `${green} camere afisate verde desi nu exista telemetrie`);
  } finally { await app.close(); }
}

async function scenL2(browser) {
  console.log('\n== L2. Enter pe un control din dala NU deschide HD ==');
  const app = await openApp(browser);
  const { page } = app;
  try {
    const res = await page.evaluate(() => {
      const tile = document.querySelector('#grid .tile');
      if (!tile) return { err: 'no-tile' };
      const ov = document.querySelector('#hd-overlay');
      const child = tile.querySelector('button, a, input, select, [tabindex]');
      if (!child) return { err: 'no-child' };
      child.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
      const afterChild = !ov.classList.contains('hidden');   // s-a deschis HD din gresala?
      tile.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
      const afterTile = !ov.classList.contains('hidden');    // dala insasi ar trebui sa deschida
      return { afterChild, afterTile };
    });
    if (res.err) { note(`L2 sarit: ${res.err}`); return; }
    res.afterChild === false ? ok('Enter pe controlul copil nu deschide HD') : bad('L2', 'HD s-a deschis la Enter pe un control copil');
    res.afterTile ? ok('Enter pe dala insasi deschide HD (comportament pastrat)') : note('Enter pe dala nu a deschis HD (verifica separat)');
  } finally { await app.close(); }
}

async function scenT1(browser) {
  console.log('\n== T1. „Contul meu" e buton focusabil ==');
  const app = await openApp(browser);
  const { page } = app;
  try {
    const info = await page.evaluate(() => {
      const el = document.querySelector('#user-chip .me-open');
      if (!el) return { found: false };
      el.focus();
      return { found: true, tag: el.tagName, focused: document.activeElement === el };
    });
    if (!info.found) { bad('T1', 'lipseste #user-chip .me-open'); return; }
    info.tag === 'BUTTON' ? ok('„Contul meu" e <button>') : bad('T1', `este <${info.tag.toLowerCase()}>, nu buton`);
    info.focused ? ok('primeste focus de la tastatura') : bad('T1', 'nu e focusabil');
  } finally { await app.close(); }
}

async function scenC4(browser) {
  console.log('\n== C4. Lista de camere la 390px nu depaseste ecranul ==');
  const app = await openApp(browser, { viewport: { width: 390, height: 780 } });
  const { page } = app;
  try {
    await page.click('#tab-cams');
    await page.waitForSelector('.row-state', { timeout: 5000 }).catch(() => {});
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    over <= 2 ? ok(`fara derulare orizontala la 390px (debordare ${over}px)`) : bad('C4', `debordare orizontala ${over}px la 390px`);
  } finally { await app.close(); }
}

async function scenP0(browser) {
  console.log('\n== P0. PWA instalabil cu push (meta iOS, manifest, icon-uri, bloc instalare) ==');
  const app = await openApp(browser);
  const { page } = app;
  try {
    // meta-tagurile fara care iOS nu porneste PWA-ul pe tot ecranul (si deci nu da push)
    const ios = await page.evaluate(() => ({
      capable: document.querySelector('meta[name="apple-mobile-web-app-capable"]')?.content,
      title: document.querySelector('meta[name="apple-mobile-web-app-title"]')?.content,
      touch: document.querySelector('link[rel="apple-touch-icon"]')?.getAttribute('href'),
      manifest: document.querySelector('link[rel="manifest"]')?.getAttribute('href'),
    }));
    ios.capable === 'yes' ? ok('meta apple-mobile-web-app-capable=yes') : bad('P0', `meta iOS lipsa (capable=${ios.capable})`);
    ios.manifest ? ok(`link manifest prezent (${ios.manifest})`) : bad('P0', 'link manifest lipsa');
    ios.touch ? ok(`apple-touch-icon declarat (${ios.touch})`) : bad('P0', 'apple-touch-icon lipsa');

    // manifestul real: standalone, un icon maskable (Android nu taie din el), scurtaturi
    const man = await page.evaluate(async () => (await fetch('/manifest.json')).json());
    man.display === 'standalone' ? ok('manifest display=standalone') : bad('P0', `display=${man.display}`);
    (man.icons || []).some((i) => /maskable/.test(i.purpose || '')) ? ok('manifest are icon maskable') : bad('P0', 'niciun icon maskable in manifest');
    (man.shortcuts || []).length >= 2 ? ok(`manifest are ${man.shortcuts.length} scurtaturi`) : bad('P0', 'fara scurtaturi in manifest');

    // icon-urile referite chiar exista (altfel instalarea arata rupt)
    const st = await page.evaluate(async () => {
      const g = async (u) => (await fetch(u)).status;
      return { touch: await g('/apple-touch-icon.png'), mask: await g('/icon-maskable-512.png') };
    });
    st.touch === 200 && st.mask === 200 ? ok('apple-touch-icon.png + icon-maskable-512.png se incarca (200)') : bad('P0', `icon-uri lipsa (touch=${st.touch}, mask=${st.mask})`);

    // blocul de instalare exista in DOM (ascuns la boot; apare la deschiderea Setarilor)
    (await page.locator('#instalare-app').count()) === 1 ? ok('blocul de instalare (#instalare-app) e in pagina') : bad('P0', '#instalare-app lipseste');
  } finally { await app.close(); }
}

async function scenM0(browser) {
  console.log('\n== M0. Mobil (390px): fara debordare + Inregistrari cu unelte pliate ==');
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true });
  const { page } = app;
  try {
    // 0) putine camere (fixtura are 2): grila „auto" pe o coloana (dale mari), nu doua dale mici
    const gf = await page.evaluate(() => { const g = document.querySelector('#grid');
      return { few: g.classList.contains('g-few'), cols: getComputedStyle(g).gridTemplateColumns.split(' ').length }; });
    (gf.few && gf.cols === 1) ? ok('Live cu putine camere: o coloana (dale mari, fara gol inutil)') : bad('M0', `grila putine camere: g-few=${gf.few}, coloane=${gf.cols}`);

    // 1) nicio debordare orizontala pe ecranele principale (la latime de telefon)
    const vinovat = [];
    for (const [nume, tab] of [['live', null], ['harta', '#tab-harta'], ['evenimente', '#tab-ev'], ['inregistrari', '#tab-pb'], ['camere', '#tab-cams'], ['setari', '#tab-set']]) {
      if (tab) { await page.evaluate((s) => document.querySelector(s)?.click(), tab); await page.waitForTimeout(250); }
      const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      if (over > 2) vinovat.push(`${nume}:${over}px`);
    }
    vinovat.length === 0 ? ok('fara debordare orizontala pe 6 ecrane la 390px') : bad('M0', 'debordare: ' + vinovat.join(', '));

    // 2) Inregistrari: uneltele de export/analiza pliate implicit, timeline deasupra fold-ului
    await page.evaluate(() => document.querySelector('#tab-pb')?.click());
    await page.waitForTimeout(300);
    const pliat = await page.evaluate(() => getComputedStyle(document.querySelector('#pb-unelte')).display === 'none');
    pliat ? ok('Inregistrari: unelte export/analiza pliate implicit pe mobil') : bad('M0', '#pb-unelte nu e pliat la 390px');
    const tlTop = await page.evaluate(() => document.querySelector('#timeline').getBoundingClientRect().top);
    tlTop < 844 ? ok(`timeline vizibil fara derulare (sus la ${Math.round(tlTop)}px)`) : bad('M0', `timeline sub fold (${Math.round(tlTop)}px)`);

    // 3) butonul „Unelte" chiar desface export/analiza
    await page.evaluate(() => document.querySelector('#pb-unelte-tgl')?.click());
    await page.waitForTimeout(100);
    const desfacut = await page.evaluate(() => getComputedStyle(document.querySelector('#pb-unelte')).display !== 'none');
    desfacut ? ok('butonul „Unelte" desface export/analiza') : bad('M0', 'Unelte nu deschide #pb-unelte');

    // 4) bara de transport: controalele secundare (.pb-sec) pliate implicit, „⋯" le desface
    const secAscuns = await page.evaluate(() => getComputedStyle(document.querySelector('#pb-ev-prev')).display === 'none');
    secAscuns ? ok('transport: controale secundare pliate implicit pe mobil') : bad('M0', '.pb-sec vizibile la 390px');
    await page.evaluate(() => document.querySelector('#pb-nav-more')?.click());
    await page.waitForTimeout(100);
    const secVizibil = await page.evaluate(() => getComputedStyle(document.querySelector('#pb-ev-prev')).display !== 'none');
    secVizibil ? ok('butonul „⋯" desface controalele secundare') : bad('M0', '⋯ nu desface .pb-sec');

    // 5) Live: camerele primele — actiuni secundare pliate, bara de vizualizari ascunsa pe mobil
    await page.evaluate(() => document.querySelector('#tab-live')?.click());
    await page.waitForTimeout(250);
    const liveSecAscuns = await page.evaluate(() => getComputedStyle(document.querySelector('#preview')).display === 'none');
    liveSecAscuns ? ok('Live: actiuni secundare pliate implicit pe mobil') : bad('M0', 'Live .live-sec vizibile la 390px');
    const viewsAscuns = await page.evaluate(() => getComputedStyle(document.querySelector('#live .views-bar')).display === 'none');
    viewsAscuns ? ok('Live: bara de vizualizari ascunsa pe mobil') : bad('M0', 'views-bar vizibila la 390px');
    await page.evaluate(() => document.querySelector('#live-more')?.click());
    await page.waitForTimeout(100);
    const liveSecVizibil = await page.evaluate(() => getComputedStyle(document.querySelector('#preview')).display !== 'none');
    liveSecVizibil ? ok('butonul „⋯" (Live) desface actiunile secundare') : bad('M0', '⋯ Live nu desface .live-sec');

    // 6) Setari: sub-taburile stau pe un rand derulabil (UX-E); fiecare poate fi adus in ecran,
    //    iar pagina nu se largeste
    await page.evaluate(() => document.querySelector('#tab-set')?.click());
    await page.waitForTimeout(250);
    const tab = await page.evaluate(() => {
      const w = document.documentElement.clientWidth, rand = document.querySelector('#set-nav .snav-tabs');
      const ultim = [...document.querySelectorAll('#set-nav .snav-item')].at(-1);
      ultim.scrollIntoView({ inline: 'nearest', block: 'nearest' });
      const q = ultim.getBoundingClientRect();
      return { derulabil: ['auto', 'scroll'].includes(getComputedStyle(rand).overflowX), ultimInEcran: q.right <= w + 1 && q.left >= 0,
        lata: document.documentElement.scrollWidth > w + 1 };
    });
    (tab.derulabil && tab.ultimInEcran && !tab.lata) ? ok('Setari: sub-taburile pe un rand derulabil, ultimul se poate aduce in ecran, pagina nu se largeste')
      : bad('M0', 'sub-taburi: ' + JSON.stringify(tab));

    // 7) campuri text >= 16px pe mobil (altfel iOS da zoom la focus)
    const inputMic = await page.evaluate(() => {
      const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.offsetParent !== null; };
      return [...document.querySelectorAll('input, select, textarea')].filter((e) => {
        if (!vis(e)) return false;
        const t = (e.getAttribute('type') || '').toLowerCase();
        if (['checkbox', 'radio', 'range', 'color', 'hidden'].includes(t)) return false;
        return parseFloat(getComputedStyle(e).fontSize) < 16;
      }).length;
    });
    inputMic === 0 ? ok('campuri text >=16px pe mobil (fara zoom iOS la focus)') : bad('M0', `${inputMic} campuri <16px`);

    // 8) Camere: actiunile de admin (scanare, selectare in masa) pliate implicit, „⋯" le desface
    await page.evaluate(() => document.querySelector('#tab-cams')?.click());
    await page.waitForTimeout(250);
    const camsAscuns = await page.evaluate(() => getComputedStyle(document.querySelector('#scan-open')).display === 'none');
    camsAscuns ? ok('Camere: actiuni admin pliate implicit pe mobil') : bad('M0', 'Camere .cams-sec vizibile la 390px');
    await page.evaluate(() => document.querySelector('#cams-more')?.click());
    await page.waitForTimeout(100);
    const camsVizibil = await page.evaluate(() => getComputedStyle(document.querySelector('#scan-open')).display !== 'none');
    camsVizibil ? ok('butonul „⋯" (Camere) desface actiunile admin') : bad('M0', '⋯ Camere nu desface .cams-sec');

    // 9) Evenimente: Rezumat + Dosare (secundare) pliate implicit, „⋯" le desface
    await page.evaluate(() => document.querySelector('#tab-ev')?.click());
    await page.waitForTimeout(250);
    const incAscuns = await page.evaluate(() => getComputedStyle(document.querySelector('#inc-digest')).display === 'none');
    incAscuns ? ok('Evenimente: Rezumat/Dosare pliate implicit pe mobil') : bad('M0', 'Evenimente .inc-sec vizibile la 390px');
    await page.evaluate(() => document.querySelector('#inc-more')?.click());
    await page.waitForTimeout(100);
    const incVizibil = await page.evaluate(() => getComputedStyle(document.querySelector('#inc-digest')).display !== 'none');
    incVizibil ? ok('butonul „⋯" (Evenimente) desface Rezumat/Dosare') : bad('M0', '⋯ Evenimente nu desface .inc-sec');
  } finally { await app.close(); }
}

async function scenHD(browser) {
  console.log('\n== HD. Vizualizare camera pe telefon: swipe intre camere + iesire ==');
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true });
  const { page } = app;
  const swipe = (x1, y1, x2, y2) => page.evaluate(([x1, y1, x2, y2]) => {
    const ov = document.querySelector('#hd-overlay');
    const mk = (type, x, y, keep) => { const tch = new Touch({ identifier: 1, target: ov, clientX: x, clientY: y });
      ov.dispatchEvent(new TouchEvent(type, { bubbles: true, cancelable: true, touches: keep ? [tch] : [], changedTouches: [tch] })); };
    mk('touchstart', x1, y1, true); mk('touchend', x2, y2, false);
  }, [x1, y1, x2, y2]);
  try {
    await page.evaluate(() => document.querySelector('#grid .tile')?.click());
    await page.waitForSelector('#hd-overlay:not(.hidden)', { timeout: 5000 });
    const t1 = await page.evaluate(() => document.querySelector('#hd-title').textContent);
    /(^|\s)1\./.test(t1) ? ok(`HD deschis pe camera 1 (${t1})`) : bad('HD', `titlu neasteptat: ${t1}`);

    // „✕ Inchide" vizibil si de 44px (pe iPhone safe-area il scoate de sub notch)
    const close = await page.evaluate(() => { const e = document.querySelector('#hd-close'); const r = e.getBoundingClientRect();
      return { w: Math.round(r.width), h: Math.round(r.height), vis: getComputedStyle(e).display !== 'none' }; });
    (close.vis && close.w >= 44 && close.h >= 44) ? ok(`buton Inchide 44px vizibil (${close.w}x${close.h})`) : bad('HD', `Inchide prea mic/ascuns: ${JSON.stringify(close)}`);

    await swipe(320, 400, 50, 410);   // swipe stanga -> camera urmatoare
    await page.waitForTimeout(300);
    const t2 = await page.evaluate(() => document.querySelector('#hd-title').textContent);
    (t2 && t2 !== t1) ? ok(`swipe stanga trece la alta camera (${t2})`) : bad('HD', `swipe nu a schimbat camera (inca ${t2})`);

    // sageata „›" vizibila (indiciu de swipe) si tap-abila ca alternativa
    const edgeVis = await page.evaluate(() => getComputedStyle(document.querySelector('#hd-next')).display !== 'none');
    edgeVis ? ok('sageti de margine („‹ ›") vizibile pe telefon') : bad('HD', 'sagetile de margine ascunse pe mobil');
    await page.evaluate(() => document.querySelector('#hd-next').click());
    await page.waitForTimeout(200);
    const t3 = await page.evaluate(() => document.querySelector('#hd-title').textContent);
    (t3 && t3 !== t2) ? ok(`tap pe „›" trece la alta camera (${t3})`) : bad('HD', `tap „›" nu a schimbat camera (inca ${t3})`);

    await swipe(200, 200, 200, 520);  // swipe jos -> inchide
    await page.waitForTimeout(300);
    const inchis = await page.evaluate(() => document.querySelector('#hd-overlay').classList.contains('hidden'));
    inchis ? ok('swipe jos inchide HD (revine la grila)') : bad('HD', 'swipe jos nu a inchis HD');
  } finally { await app.close(); }
}

async function scenOV(browser) {
  console.log('\n== OV. Modale full-screen pe telefon: continut derulabil + „Inchide" la indemana ==');
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true });
  const { page } = app;
  try {
    await page.evaluate(() => document.querySelector('#tab-program')?.click());
    await page.waitForSelector('#program-overlay:not(.hidden)', { timeout: 5000 });
    const m = await page.evaluate(() => {
      const ov = document.querySelector('#program-overlay');
      const body = ov.querySelector('.ov-body'); const close = document.querySelector('#program-close');
      const rc = close.getBoundingClientRect();
      return { overflow: getComputedStyle(body).overflowY, canScroll: body.scrollHeight > body.clientHeight,
        closeOk: getComputedStyle(close).display !== 'none' && rc.right <= innerWidth + 1 && rc.top >= 0 && rc.bottom <= innerHeight + 1 };
    });
    (m.overflow === 'auto' || m.overflow === 'scroll') ? ok(`corpul modalului se deruleaza (overflow ${m.overflow})`) : bad('OV', `overflow=${m.overflow} (continutul inalt s-ar taia)`);
    m.closeOk ? ok('butonul „Inchide" e vizibil si in ecran') : bad('OV', 'Inchide in afara ecranului');
    // derulat pana jos: ajungi la „Salveaza programul"
    const jos = await page.evaluate(() => { const b = document.querySelector('#program-overlay .ov-body'); b.scrollTop = b.scrollHeight;
      const s = document.querySelector('#pg-save'); if (!s) return null; const r = s.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; });
    (jos === null || jos === true) ? ok('deruland jos ajungi la actiunile de la finalul modalului') : bad('OV', 'nu ajungi la butoanele de jos');
  } finally { await app.close(); }
}

// Aplicatia instalata pe ecranul de start (PWA): fara bara browserului, cu `viewport-fit=cover`,
// deci pagina ajunge sub bara de stare / notch si sub bara „home" de jos. Chromium emuleaza
// marginile sigure (env(safe-area-inset-*)) prin CDP; `display-mode: standalone` nu se poate
// emula, asa ca il raspundem din matchMedia (doar JS-ul il citeste, CSS-ul nu).
async function caAplicatieInstalata(ctx, page, insets) {
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setSafeAreaInsetsOverride', { insets });
  await page.addInitScript(() => {
    const mm = window.matchMedia.bind(window);
    window.matchMedia = (q) => {
      if (!/display-mode:\s*standalone/.test(q)) return mm(q);
      const r = mm('all'); Object.defineProperty(r, 'matches', { value: true }); Object.defineProperty(r, 'media', { value: q }); return r;
    };
    Object.defineProperty(navigator, 'standalone', { get: () => true });
  });
}

// Controalele care intra sub marginile nesigure (notch, bara de stare, bara „home", notch-ul
// lateral cand telefonul e culcat). Sus si lateral: orice control vizibil (la derulare 0 nimic nu
// are voie acolo). Jos: doar ce e fix/lipicios (continutul derulabil trece legitim pe sub bara).
// Dreptunghiul se taie cu stramosii care taie (overflow), ca filele derulate in afara sa nu conteze.
function controaleSubMargini(page, ins) {
  return page.evaluate((ins) => {
    const W = innerWidth, H = innerHeight, out = [];
    // fix = are un stramos fix/lipicios INAINTE de orice derulare: ce sta intr-un panou care se
    // deruleaza (corpul unui modal) poate trece pe sub bara „home"; acolo conteaza capatul derularii
    const fixa = (el) => { for (let e = el.parentElement ? el : null; e && e !== document.body; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (e !== el && /auto|scroll/.test(cs.overflowY) && e.scrollHeight > e.clientHeight + 1) return false;
      if (cs.position === 'fixed' || cs.position === 'sticky') return true; } return false; };
    const vizibil = (el) => {
      let r = el.getBoundingClientRect(), t = r.top, b = r.bottom, l = r.left, d = r.right;
      for (let e = el.parentElement; e && e !== document.documentElement; e = e.parentElement) {
        const cs = getComputedStyle(e);
        if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') {
          const q = e.getBoundingClientRect();
          if (cs.overflowY !== 'visible') { t = Math.max(t, q.top); b = Math.min(b, q.bottom); }
          if (cs.overflowX !== 'visible') { l = Math.max(l, q.left); d = Math.min(d, q.right); }
        }
      }
      return { t, b, l, d };
    };
    for (const el of document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab]')) {
      if (el.closest('[inert], .hidden, [aria-hidden="true"]')) continue;
      const cs = getComputedStyle(el);
      if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
      const r = vizibil(el);
      if (r.d - r.l < 4 || r.b - r.t < 4 || r.b <= 0 || r.t >= H || r.d <= 0 || r.l >= W) continue;
      const unde = [];
      if (r.t < ins.top - 1) unde.push('sus');
      if (fixa(el) && r.b > H - ins.bottom + 1) unde.push('jos');
      if (r.l < ins.left - 1) unde.push('stanga');
      if (r.d > W - ins.right + 1) unde.push('dreapta');
      if (unde.length) out.push(`${el.id ? '#' + el.id : el.tagName.toLowerCase()}${el.id ? '' : '「' + (el.textContent || el.getAttribute('aria-label') || '').trim().slice(0, 18) + '」'} ${unde.join('+')}`);
    }
    return [...new Set(out)];
  }, ins);
}

// ---- PI: aplicatia instalata pe telefon (ecran complet + notch), in picioare si culcat ----
// Problemele de pe telefon le-a gasit pana acum omul, pe aplicatia instalata: „✕" din HD sub
// notch, bara modalelor taiata, antetul sub bara de stare. Testele vechi rulau in browser, unde
// marginile sigure sunt 0. Aici le punem ca pe un iPhone cu Dynamic Island.
async function scenPI(browser) {
  console.log('\n== PI. Aplicatia instalata pe telefon: nimic sub notch / bara de stare / bara „home" ==');
  for (const [forma, viewport, ins] of [
    ['in picioare', { width: 393, height: 852 }, { top: 59, bottom: 34, left: 0, right: 0 }],
    ['culcat', { width: 852, height: 393 }, { top: 0, bottom: 21, left: 59, right: 59 }],
  ]) {
    const app = await openApp(browser, { viewport, mobile: true, instalat: ins });
    const { page } = app;
    const verifica = async (unde) => {
      const sub = await controaleSubMargini(page, ins);
      sub.length ? bad(`PI ${forma}`, `${unde}: ${sub.slice(0, 6).join(' | ')}`) : ok(`${forma}, ${unde}: niciun control sub marginile nesigure`);
    };
    try {
      if (forma === 'in picioare') {
        const inst = await page.evaluate(() => matchMedia('(display-mode: standalone)').matches);
        inst ? ok('ruleaza ca aplicatie instalata (display-mode: standalone)') : bad('PI', 'emularea standalone nu s-a aplicat');
      }
      for (const [nume, tab] of [['Live', null], ['Harta', '#tab-harta'], ['Evenimente', '#tab-ev'], ['Inregistrari', '#tab-pb'], ['Camere', '#tab-cams'], ['Setari', '#tab-set']]) {
        if (tab) { await page.evaluate((s) => document.querySelector(s)?.click(), tab); await page.waitForTimeout(250); }
        await page.evaluate(() => scrollTo(0, 0));
        await verifica(nume);
      }
      // in Setari, aplicatia deja instalata nu mai ofera „instaleaza"
      if (forma === 'in picioare') {
        const ascuns = await page.evaluate(() => document.querySelector('#instalare-app')?.classList.contains('hidden'));
        ascuns ? ok('Setari: blocul „instaleaza aplicatia" ascuns cand e deja instalata') : bad('PI', 'blocul de instalare apare in aplicatia instalata');
      }
      // foaia „Mai mult" (doar unde bara de jos are butonul)
      if (await page.evaluate(() => { const b = document.querySelector('#nav-more'); return !!b && getComputedStyle(b).display !== 'none'; })) {
        await page.evaluate(() => document.querySelector('#nav-more').click());
        await page.waitForSelector('#sheet:not(.hidden)', { timeout: 3000 });
        await verifica('foaia „Mai mult”');
        await page.keyboard.press('Escape');
      }
      // HD peste grila
      await page.evaluate(() => document.querySelector('#tab-live')?.click());
      await page.waitForTimeout(200);
      await page.evaluate(() => document.querySelector('#grid .tile')?.click());
      await page.waitForSelector('#hd-overlay:not(.hidden)', { timeout: 5000 });
      await page.waitForTimeout(200);
      await verifica('HD');
      await page.evaluate(() => document.querySelector('#hd-close').click());
      await page.waitForSelector('#hd-overlay.hidden', { state: 'attached', timeout: 3000 });
      // un modal pe tot ecranul (Program)
      await page.evaluate(() => document.querySelector('#tab-program')?.click());
      await page.waitForSelector('#program-overlay:not(.hidden)', { timeout: 5000 });
      await verifica('modalul Program');
      // derulat pana la capat, ultimul control iese deasupra barei „home"
      const jos = await page.evaluate((ins) => {
        const b = document.querySelector('#program-overlay .ov-body'); b.scrollTop = b.scrollHeight;
        const c = [...b.querySelectorAll('button, input, select, a[href]')].filter((e) => e.getClientRects().length).pop();
        return c ? { ok: c.getBoundingClientRect().bottom <= innerHeight - ins.bottom + 1, txt: (c.id || c.textContent).trim().slice(0, 20) } : { ok: true };
      }, ins);
      jos.ok ? ok(`${forma}, modalul Program derulat la capat: ultimul control deasupra barei „home”`) : bad(`PI ${forma}`, `la capatul derularii, „${jos.txt}” ramane sub bara „home”`);
    } finally { await app.close(); }
  }
}

// ---- PR: precizia incidentelor (Evenimente → ⋯ → Precizie) ----
async function scenPR(browser) {
  console.log('\n== PR. Precizia incidentelor: tabel pe tip si camera, din verdicte ==');
  const r = (cheie, incidente, confirmate, fals, precizie) => ({ cheie, incidente, confirmate, false: fals, fara_verdict: incidente - confirmate - fals, precizie });
  const date = (zile) => ({ zile, total: r('total', 40, 6, 9, 0.4),
    pe_tip: [r('episod', 30, 1, 9, 0.1), r('intrus:person', 6, 5, 0, 1), r('parcare_inceput', 4, 0, 0, null)],
    pe_camera: [r(1, 31, 1, 9, 0.1), r(2, 9, 5, 0, 1)] });
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true,
    api: { '/api/incidents/precizie': ({ url }) => date(+url.searchParams.get('zile')) } });
  const { page, calls, errors } = app;
  try {
    await page.evaluate(() => { location.hash = '#ev/inc'; });
    await page.waitForSelector('#inc-more', { state: 'visible', timeout: 6000 });
    await page.click('#inc-more');
    await page.click('#inc-prec');
    await page.waitForSelector('#prec-body .prec-tab', { timeout: 5000 });
    const v = await page.evaluate(() => {
      const tab = [...document.querySelectorAll('#prec-body .prec-tab')];
      const rand = (i, j) => [...([...tab[i].querySelectorAll('tbody tr')][j]?.cells || [])].map((c) => c.textContent.replace(/\s+/g, ' ').trim()).join('|');
      return { n: tab.length, tip0: rand(0, 0), tip1: rand(0, 1), tip2: rand(0, 2), cam1: rand(1, 1),
        slab: !!tab[0].querySelector('tbody tr .prec-bar.slab'),
        total: [...document.querySelectorAll('#prec-body .dig-num b')].map((b) => b.textContent).join('|') };
    });
    (v.n === 2 && v.tip0 === 'Episod de prezență|30|1|9|20|10%' && /^INTRUS confirmat · Om\|6\|5\|0\|1\|100% \(5\)$/.test(v.tip1) && /\|—$/.test(v.tip2))
      ? ok('tabelul pe tip: nume citibile, procentul pe randurile judecate, „—” fara verdicte') : bad('PR', JSON.stringify(v));
    (v.slab && v.total === '40|6|9|40%') ? ok('sus: totalul; sub 50% bara e marcata slaba') : bad('PR', JSON.stringify(v));
    (v.cam1 === 'Terasă|9|5|0|4|100% (5)') ? ok('pe camera: numele camerei, iar sub 10 verdicte procentul arata cate sunt') : bad('PR', 'randul camerei: ' + v.cam1);
    await page.selectOption('#prec-zile', '7');
    await page.waitForTimeout(200);
    calls.some((c) => c.path === '/api/incidents/precizie' && c.method === 'GET') ? ok('perioada aleasa reincarca raportul') : bad('PR', 'nicio cerere');
    await page.keyboard.press('Escape');
    const inchis = await page.evaluate(() => document.querySelector('#prec-modal').classList.contains('hidden'));
    inchis ? ok('Esc inchide fereastra') : bad('PR', 'Esc nu a inchis');
    errors.length ? bad('PR', 'erori in consola: ' + errors.join(' | ')) : ok('fara erori in consola');
  } finally { await app.close(); }
}

// ---- BF: <select multiple> -> bife (audit UX-E) ----
async function scenBF(browser) {
  console.log('\n== BF. Selectiile multiple sunt bife, pe telefon ==');
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true,
    api: { '/api/rules': { rules: [], triggers: { persoana_necunoscuta: 'Persoană necunoscută' }, zile: ['Lu', 'Ma', 'Mi', 'Jo', 'Vi', 'Sa', 'Du'], groups: ['Curte', 'Strada'] } } });
  const { page } = app;
  try {
    await page.evaluate(() => { location.hash = '#ai/reguli'; });
    await page.waitForFunction(() => document.querySelectorAll('#ru-cams + .bife .bifa').length >= 2, null, { timeout: 6000 });
    const a = await page.evaluate(() => ({ selVizibil: getComputedStyle(document.querySelector('#ru-cams')).display !== 'none',
      bife: document.querySelectorAll('#ru-cams + .bife .bifa').length, grupuri: document.querySelectorAll('#ru-groups + .bife .bifa').length }));
    (!a.selVizibil && a.bife === 2 && a.grupuri === 2) ? ok('lista Ctrl+clic e inlocuita de bife (2 camere, 2 zone)') : bad('BF', JSON.stringify(a));
    await page.locator('#ru-cams + .bife .bifa').nth(1).click();
    const sel = await page.evaluate(() => [...document.querySelector('#ru-cams').selectedOptions].map((o) => o.value));
    sel.length === 1 && sel[0] === '2' ? ok('o atingere pe bifa selecteaza optiunea din select') : bad('BF', 'selectate: ' + sel);
    const sync = await page.evaluate(async () => {
      for (const o of document.querySelector('#ru-cams').options) o.selected = o.value === '1';   // ca la editarea unei reguli
      await new Promise((r) => setTimeout(r, 0));
      return [...document.querySelectorAll('#ru-cams + .bife input')].map((c) => c.checked);
    });
    JSON.stringify(sync) === '[true,false]' ? ok('setarea din cod (editare regula) se vede in bife') : bad('BF', 'bife: ' + JSON.stringify(sync));
  } finally { await app.close(); }
}

// ---- UG: „Cât ai lipsit” + glisare (audit UX-G) ----
async function scenUG(browser) {
  console.log('\n== UG. Rezumatul de la intoarcere si glisarea in triaj ==');
  const rez = { de_la: '2026-11-14 01:00:00', ore: 7.5, incidente: 4, critice: 3, netratate: 4, grupuri_total: 1,
    grupuri: [{ tip: 'episod', cam: 1, n: 3, netratate: 3, sev: 'critic', de_la: '2026-11-14 01:00:00', pana_la: '2026-11-14 01:30:00',
      id: 'ep0', text: 'o persoană necunoscută', poza: '/api/flux/thumb/2026-11-14/013000_cam1_person.jpg' }],
    persoane: [{ nume: 'ana', n: 2 }], vehicule: [], camere_cazute: [2] };
  const ep = (i, ora) => ({ id: 'ep' + i, tip: 'episod', cam: 1, sev: 'critic', stare: 'nou', t: `2026-11-14 ${ora}`, text: 'x' });
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true,
    init: () => { try { localStorage.setItem('ov.vazutLa.admin', String(Math.round(Date.now() / 1000) - 5 * 3600)); } catch (e) {} },
    api: { '/api/rezumat/absenta': rez,
      '/api/incidents': { incidente: [ep(0, '23:45:00'), { id: 'x', tip: 'intrus', cam: 2, sev: 'critic', stare: 'nou', t: '2026-11-14 22:00:00', eticheta: 'person' }], counts: { noi: 2, critic_noi: 2 } },
      '/api/incidents/stare-bloc': ({ body }) => ({ ok: true, n: (body && body.ids || []).length }) } });
  const { page, calls } = app;
  try {
    await page.waitForSelector('#absenta:not(.hidden)', { timeout: 6000 });
    const a = await page.evaluate(() => ({ titlu: document.querySelector('#absenta h2')?.textContent, n: document.querySelectorAll('#absenta .abs-item').length,
      rez: document.querySelector('#absenta .abs-rez')?.textContent || '', fisa: !!document.querySelector('#absenta [data-fisa]') }));
    (a.titlu === 'Cât ai lipsit' && a.n === 1 && /ana de 2 ori/.test(a.rez) && /nu răspund: Terasă/.test(a.rez) && a.fisa)
      ? ok('dupa 5 ore, „Cât ai lipsit” arata grupul, pe ana si camera cazuta (cu nume), cu fisa') : bad('UG', JSON.stringify(a));
    await page.click('#absenta .abs-ok');
    const dupa = await page.evaluate(() => ({ ascuns: document.querySelector('#absenta').classList.contains('hidden'),
      vazut: +localStorage.getItem('ov.vazutLa.admin') }));
    (dupa.ascuns && Date.now() / 1000 - dupa.vazut < 60) ? ok('„Am văzut” il inchide si muta reperul la acum') : bad('UG', JSON.stringify(dupa));
    // glisare spre dreapta pe primul incident = confirmat, cu „Anulează”
    await page.evaluate(() => { location.hash = '#ev/inc'; });
    await page.waitForSelector('#inc-list .inc-card', { timeout: 6000 });
    await page.evaluate(() => {
      const c = document.querySelector('#inc-list .inc-card'); const r = c.getBoundingClientRect(), y = r.top + r.height / 2;
      const ev = (tip, x) => c.dispatchEvent(new PointerEvent(tip, { pointerType: 'touch', clientX: x, clientY: y, bubbles: true, isPrimary: true }));
      ev('pointerdown', r.left + 20); for (const x of [40, 80, 160, 260, 340]) ev('pointermove', r.left + x); ev('pointerup', r.left + 340);
    });
    const c1 = await waitForCall(calls, '/api/incidents/stare-bloc', 'POST');
    (c1 && c1.body.stare === 'confirmat' && c1.body.ids[0] === 'ep0') ? ok('glisarea spre dreapta confirma incidentul') : bad('UG', 'cerere: ' + JSON.stringify(c1 && c1.body));
    await page.waitForSelector('#inc-anulare.show', { timeout: 3000 });
    calls.length = 0;
    await page.click('#inc-anulare button');
    const c2 = await waitForCall(calls, '/api/incidents/stare-bloc', 'POST');
    (c2 && c2.body.stare === 'nou' && c2.body.ids[0] === 'ep0') ? ok('„Anulează” il readuce la netratat') : bad('UG', 'anulare: ' + JSON.stringify(c2 && c2.body));
  } finally { await app.close(); }
}

// ---- TU: raportul de tura din „Cât ai lipsit” ----
async function scenTU(browser) {
  console.log('\n== TU. Raportul de tura: fiecare numar deschide locul lui; viewer-ul il vede fara actiuni ==');
  const rez = { de_la: '2026-12-20 01:00:00', de_la_sec: 1797721200, ore: 7.5, incidente: 0, critice: 0, netratate: 0, grupuri_total: 0, grupuri: [], persoane: [], vehicule: [], camere_cazute: [],
    tura: { goluri: [{ cam: 1, n: 1, sec: 900, primul: '2026-12-20 02:00:10' }], fara_analiza: [{ cam: null, sec: 4000, primul: '2026-12-20 03:00:00' }], tarzii: 3, copie: { la: '2026-12-18 03:30:00', ok: false } } };
  for (const rol of ['admin', 'viewer']) {
    const r = JSON.parse(JSON.stringify(rez)); if (rol === 'viewer') { delete r.tura.copie; r.tura.goluri = null; }
    const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true,
      init: () => { try { for (const u of ['admin', 'viewer', 'test', '']) localStorage.setItem('ov.vazutLa.' + u, String(Math.round(Date.now() / 1000) - 5 * 3600)); } catch (e) {} },
      api: { '/api/me': { user: 'admin', role: rol, csrf: 'test-csrf', totp: false, versiune: 'test' }, '/api/rezumat/absenta': r, '/api/journal': { events: [{ id: 'a', t: '2026-12-20 02:00:00', tip: 'detectie', cam: 1, sev: 'info', eticheta: 'person', intarziere_s: 900 }], episodes: [], types: ['detectie'] } } });
    const { page, calls } = app;
    try {
      await page.waitForSelector('#absenta:not(.hidden) .abs-tura', { timeout: 6000 });
      const a = await page.evaluate(() => ({ txt: document.querySelector('.abs-tura').textContent, pb: document.querySelector('.abs-tura a[href^="#pb/"]')?.getAttribute('href'),
        set: !!document.querySelector('.abs-tura a[href="#set/unelte"]'), tot: !!document.querySelector('.abs-tot'), lat: document.documentElement.scrollWidth <= innerWidth + 1 }));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'tu-' + rol + '.png' });
      if (rol === 'admin') (a.pb === '#pb/1/2026-12-20/7200' && a.set && a.tot && /toate camerele \(1 h 7 min\)/.test(a.txt) && /prea veche/.test(a.txt) && a.lat) ? ok('admin: goluri, analiza, copie, cu legaturi') : bad('TU admin', JSON.stringify(a));
      else (!a.set && !a.tot && /Nu s-au putut citi: golurile/.test(a.txt) && a.lat) ? ok('viewer: fara copie si fara triaj; partea necitita e spusa') : bad('TU viewer', JSON.stringify(a));
      calls.length = 0;
      await page.click('.abs-tarzii');
      await page.waitForFunction(() => /15min întârziere/.test(document.querySelector('#ev-list').textContent), null, { timeout: 4000 });
      ok(`${rol}: numarul deschide jurnalul filtrat, cu intarzierea fiecarui eveniment`);
    } finally { await app.close(); }
  }
}

// ---- FL: un singur flux vizibil in HD, ales din „Calitate” ----
async function scenFL(browser) {
  console.log('\n== FL. HD cu un singur strat: Flux mic / HD 720p ==');
  for (const [mod, asteptat] of [['mic', 'cam1'], ['eco', 'hd1_h720']]) {
    const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true,
      init: (m) => { try { localStorage.setItem('hd_quality', m); } catch (e) {} },
      api: { '/api/play': { stream: 'hd1_h720' } } });
    const { page, calls } = app;
    try {
      await page.evaluate((m) => { localStorage.setItem('hd_quality', m); location.hash = '#hd/1'; }, mod);
      await page.waitForSelector('#hd-overlay:not(.hidden) #hd-player video-stream', { timeout: 6000 });
      await page.waitForTimeout(600);
      const r = await page.evaluate(() => ({ n: document.querySelectorAll('#hd-player video-stream').length,
        src: [...document.querySelectorAll('#hd-player video-stream')].map((e) => String(e.wsURL || e.getAttribute('src') || '')) }));
      const play = calls.some((c) => c.path === '/api/play');
      const ok1 = r.n === 1 && r.src[0].includes(asteptat) && (mod === 'mic' ? !play : play);
      ok1 ? ok(`„${mod}”: un singur flux in HD (${asteptat})${mod === 'mic' ? ', fara cerere de transcodare' : ''}`) : bad('FL', mod + ' ' + JSON.stringify({ ...r, play }));
    } finally { await app.close(); }
  }
}

// ---- GR: triaj pe grupuri (audit UX-F) ----
async function scenGR(browser) {
  console.log('\n== GR. Incidentele repetate devin un grup, tratat dintr-un clic ==');
  const ep = (i, ora) => ({ id: 'ep' + i, tip: 'episod', cam: 1, sev: 'critic', stare: 'nou', t: `2026-11-14 ${ora}`,
    text: 'o persoană necunoscută · 45s · a zăbovit pe loc', poza: i === 0 ? '/api/flux/thumb/2026-11-14/120000_cam1_person.jpg' : undefined });
  const inc = [ep(0, '23:45:00'), ep(1, '23:30:00'), ep(2, '23:10:00'), ep(3, '22:55:00'),
    { id: 'x', tip: 'intrus', cam: 2, sev: 'critic', stare: 'nou', t: '2026-11-14 23:40:00', eticheta: 'person' }];
  const app = await openApp(browser, { api: {
    '/api/incidents': { incidente: inc, counts: { noi: 5, critic_noi: 5 } },
    '/api/incidents/stare-bloc': ({ body }) => ({ ok: true, n: (body && body.ids || []).length, ignorate: 0 }),
  } });
  const { page, calls } = app;
  try {
    await page.evaluate(() => { location.hash = '#ev/inc'; });
    await page.waitForSelector('#inc-list .inc-grup', { timeout: 6000 });
    const m = await page.evaluate(() => ({ grupuri: document.querySelectorAll('#inc-list .inc-grup').length,
      carduri: document.querySelectorAll('#inc-list .inc-card:not(.inc-grup)').length,
      ids: document.querySelector('#inc-list .inc-grup').dataset.ids,
      poza: !!document.querySelector('#inc-list .inc-grup img.inc-poza'),
      info: document.querySelector('#inc-info').textContent }));
    (m.grupuri === 1 && m.carduri === 1) ? ok('4 episoade de pe aceeasi camera = 1 grup; intrusul ramane separat') : bad('GR', JSON.stringify(m));
    m.ids === 'ep0,ep1,ep2,ep3' ? ok('grupul are toate cele 4 id-uri') : bad('GR', 'ids=' + m.ids);
    m.poza ? ok('grupul arata miniatura cadrului') : bad('GR', 'fara miniatura');
    /5 de tratat/.test(m.info) ? ok(`numarul de tratat vine din counts: „${m.info}”`) : bad('GR', 'info=' + m.info);
    const txt = await page.textContent('#inc-list .inc-grup .inc-grup-ok');
    /\(4\)/.test(txt) ? ok(`butonul grupului spune cate atinge: „${txt.trim()}”`) : bad('GR', 'buton: ' + txt);
    await page.click('#inc-list .inc-grup .inc-grup-ok');
    await page.waitForSelector('#inc-anulare.show button', { timeout: 4000 })
      .then(() => ok('dupa „confirmă toate” apare „Anulează”')).catch(() => bad('GR', 'fara anulare pentru grup'));
    const c = await waitForCall(calls, '/api/incidents/stare-bloc', 'POST');
    (c && c.body && c.body.stare === 'confirmat' && c.body.ids.length === 4) ? ok('„confirmă toate” trimite cele 4 id-uri intr-o cerere') : bad('GR', 'cerere: ' + JSON.stringify(c && c.body));
    await page.waitForSelector('#inc-list .inc-grup', { timeout: 6000 });
    await page.click('#inc-list .inc-grup .inc-grup-arata');
    const n = await page.evaluate(() => document.querySelectorAll('#inc-list .inc-grup-desfasurat .inc-card').length);
    n === 4 ? ok('„Arată toate” desface grupul in 4 carduri') : bad('GR', `desfasurat: ${n}`);
  } finally { await app.close(); }
}

// ---- RD: redarea tine camera, ziua, playerul si listele ca o singura stare (audit 2026-12-25 V1–V3) ----
async function scenRD(browser) {
  console.log('\n== RD. Redare: camera noua goleste contextul; eroarea nu e „Nicio probă”; ora vine din harta ==');
  let probe = 'ok', inreg = 'ok';
  const app = await openApp(browser, { api: {
    '/api/recordings': ({ url }) => (inreg !== 'ok' ? err500() : { segments: [{ start: url.searchParams.get('start').slice(0, 10) + 'T10:00:00Z',
      end: url.searchParams.get('start').slice(0, 10) + 'T11:00:00Z', type: 'continuous' }] }),
    '/api/probe': () => (probe === 'ok' ? { probe: [{ id: 1, cam: 1, start: 0, end: 1, motiv: 'P', nume: 'P' }] } : err500()),
    '/api/marcaje': { marcaje: [] }, '/api/alarms': { _json: [] },
    '/api/play': { stream: 'pb1', viteza: 2, harta: [[0, 36000], [10, 39600]] } } });
  const { page, calls } = app;
  try {
    await page.evaluate(() => { location.hash = '#pb/1'; });
    await page.waitForFunction(() => !document.querySelector('#pb-play').disabled, null, { timeout: 6000 });
    const b0 = await page.textContent('#pb-play');
    /Redă/.test(b0) ? ok(`inainte de primul cadru butonul e „${b0.trim()}”, nu „Pauză”`) : bad('RD', 'buton: ' + b0);
    await page.click('#pb-play');
    await page.waitForSelector('#player .pb-dala', { timeout: 6000 });
    calls.some((c) => c.path === '/api/play') ? ok('butonul porneste primul interval') : bad('RD', 'fara /api/play');
    const info = await page.textContent('#pb-info');
    /2x/.test(info) ? ok('viteza reala diferita de cea ceruta e spusa') : bad('RD', 'info=' + info);
    probe = 'rau'; inreg = 'rau';
    await page.selectOption('#pb-cam', '2');
    await page.waitForSelector('#pb-retry', { timeout: 6000 });
    const m = await page.evaluate(() => ({ dale: document.querySelectorAll('#player .pb-dala').length, hash: location.hash,
      probe: document.querySelector('#pb-probe').textContent, play: document.querySelector('#pb-play').disabled }));
    (m.dale === 0 && m.hash.startsWith('#pb/2/') && !m.probe.trim() && m.play)
      ? ok('camera noua + eroare: player gol, adresa noua, nicio proba a camerei vechi, redarea blocata') : bad('RD', JSON.stringify(m));
    inreg = 'ok';
    await page.click('#pb-retry');
    await page.waitForSelector('#pb-probe .pb-err', { timeout: 6000 });
    const p = await page.textContent('#pb-probe');
    (!/Nicio probă/.test(p) && /nu s-au putut/.test(p)) ? ok('probe: eroarea e spusa ca eroare, cu Reîncearcă') : bad('RD', 'probe=' + p);
  } finally { await app.close(); }
}

// ---- IN: mai multe camere pe un ceas comun, benzi de acoperire, drumul inapoi ----
async function scenIN(browser) {
  console.log('\n== IN. Investigatie: benzi pe camera, golul spus pe dala, ceas comun, Inapoi la fisa ==');
  const zi = '2026-01-01', T = (h) => `${zi}T${h}Z`;
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const seg = { 1: [{ start: T('10:00:00'), end: T('10:05:00') }, { start: T('10:15:00'), end: T('11:00:00') }], 2: [{ start: T('10:10:00'), end: T('10:40:00') }] };
    let rau2 = false, lent = 0; const jucate = [];
    const app = await openApp(browser, { ...opt, api: { '/api/marcaje': { marcaje: [] }, '/api/alarms': { _json: [] }, '/api/probe': { probe: [] },
      '/api/recordings': async ({ url }) => { if (lent) await new Promise((r) => setTimeout(r, lent)); const c = url.searchParams.get('channel'); return rau2 && c === '2' ? err500() : { segments: seg[c] }; },
      '/api/play': ({ url }) => { const c = url.searchParams.get('channel'), s = url.searchParams.get('start').slice(9, 15); jucate.push(c + '@' + s);
        const sec = +s.slice(0, 2) * 3600 + +s.slice(2, 4) * 60 + +s.slice(4); return { stream: 'x' + c, viteza: 1, harta: c === '1' && sec < 36300 ? [[0, sec], [36300 - sec, 36900]] : [[0, sec]] }; } } });
    const { page } = app;
    // fara video adevarat: fiecare dala primeste un <video> caruia ii punem noi timpul
    const joaca = (cam, ct) => page.evaluate(([c, x]) => { const d = [...document.querySelectorAll('#player .pb-dala:not(.vechi)')].find((e) => e._ch === c && !e.dataset.gol); if (!d) return false;
      let v = d._proba; if (!v || !d.contains(v)) { d.querySelector('video-stream')?.remove(); v = d._proba = document.createElement('video'); v._t = 0; v._p = 0;
        Object.defineProperty(v, 'videoWidth', { get: () => 640 }); Object.defineProperty(v, 'currentTime', { get: () => v._t, set: (y) => { v._t = y; } });
        v.play = () => { v._p = 0; return Promise.resolve(); }; v.pause = () => { v._p = 1; }; d.append(v); }
      v._t = x; return true; }, [cam, ct]);
    const stare = () => page.evaluate(() => ({ pos: document.querySelector('#pb-pos').textContent, dale: [...document.querySelectorAll('#player .pb-dala:not(.vechi)')].map((d) => (d.dataset.gol ? 'gol:' : 'viu:') + d.textContent + (d._proba && d._proba._p ? '|pauza' : '')), info: document.querySelector('#pb-info').textContent }));
    try {
      await page.waitForSelector('#grid .tile', { state: 'attached' });
      await page.evaluate((z) => { location.hash = `#pb/1/${z}/36060/2`; }, zi);
      await page.waitForSelector('#pb-benzi .pb-banda:nth-child(2) i', { timeout: 6000, state: 'attached' });
      await page.waitForSelector('#player .pb-dala[data-gol]', { timeout: 6000 });
      let s = await stare();
      const b = await page.evaluate(() => { const tl = document.querySelector('#timeline').getBoundingClientRect(), x = document.querySelector('#pb-benzi').getBoundingClientRect();
        return { al: Math.abs(tl.left - x.left) < 2 && Math.abs(tl.width - x.width) < 2, et: [...document.querySelectorAll('.pb-banda')].map((e) => e.getAttribute('aria-label')), lat: document.documentElement.scrollWidth <= innerWidth + 1, hash: location.hash }; });
      (b.al && b.lat && /intervale: 2/.test(b.et[0]) && /intervale: 1/.test(b.et[1]) && /\/2$/.test(b.hash)) ? ok(`${nume}: cate o banda pe camera, aliniata cu bara; camerele sunt in adresa`) : bad('IN ' + nume, JSON.stringify(b));
      (jucate.join() === '1@100100' && /^gol:.*10:10:00/.test(s.dale[1])) ? ok(`${nume}: camera fara material nu porneste flux si spune pana cand`) : bad('IN ' + nume, JSON.stringify({ jucate, s }));
      await page.waitForTimeout(600);
      await joaca(1, 100); await page.waitForTimeout(700);
      s = await stare(); s.pos === '10:02:40' ? ok(`${nume}: ceasul comun urmeaza camera care reda`) : bad('IN ' + nume, JSON.stringify(s));
      // camera 1 intra in golul ei: ceasul sare la primul material al altcuiva (10:10), nu la 10:15
      await joaca(1, 241); 
      await page.waitForFunction(() => [...document.querySelectorAll('#player .pb-dala:not(.vechi)')].length === 2, null, { timeout: 5000 });
      await page.waitForTimeout(1500);
      s = await stare();
      const dupa = jucate.slice(1);
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'in-' + nume + '.png' });
      (/^gol:.*10:15:00/.test(s.dale[0]) && dupa.includes('2@101000')) ? ok(`${nume}: la golul camerei principale continua cealalta, de la primul ei material`) : bad('IN ' + nume, JSON.stringify({ jucate, s }));
      await page.waitForTimeout(500); await joaca(2, 300);
      for (let i = 0; i < 30 && !jucate.slice(1).some((x) => x.startsWith('1@1015')); i++) await page.waitForTimeout(100);
      jucate.some((x) => x.startsWith('1@1015')) ? ok(`${nume}: camera revine singura cand ceasul ajunge la materialul ei`) : bad('IN ' + nume, jucate.join());
      await page.waitForTimeout(900); await joaca(2, 300); await joaca(1, 4); await page.waitForTimeout(700);
      s = await stare(); /pauza/.test(s.dale[0]) && s.pos === '10:15:00' ? ok(`${nume}: camera luata inainte o asteapta pe cealalta`) : bad('IN ' + nume, JSON.stringify(s));
      rau2 = true;
      await page.evaluate(() => { location.hash = '#pb/1/2026-01-02/36060/2'; });
      await page.waitForFunction(() => /nu s-a putut citi/.test(document.querySelector('#pb-benzi').textContent), null, { timeout: 5000 });
      ok(`${nume}: acoperirea necitita e spusa, nu aratata ca gol`);
      // fisa -> redare -> Inapoi
      await page.evaluate(() => { location.hash = '#live'; }); await page.waitForTimeout(300);
      await page.evaluate(() => { const x = document.createElement('button'); x.dataset.fisa = JSON.stringify({ id: 'e1', cam: 1, t: '2026-01-01 10:01:00', tip: 'intrus', sev: 'critic' }); document.body.append(x); x.click(); x.remove(); });
      await page.click('#fisa-play'); await page.waitForSelector('#pb-retur:not(.hidden)', { timeout: 4000 });
      await page.click('#pb-retur'); await page.waitForSelector('dialog#fisa[open]', { timeout: 4000 });
      (await page.evaluate(() => location.hash === '#live' && document.querySelector('#pb').classList.contains('hidden'))) ? ok(`${nume}: Inapoi redeschide fisa pe ecranul de unde a plecat`) : bad('IN ' + nume, 'inapoi');
      lent = 1500; const inainte = jucate.length;
      await page.click('#fisa-play'); await page.waitForSelector('#pb-retur:not(.hidden)', { timeout: 4000 });
      await page.waitForTimeout(200); await page.click('#pb-retur');
      await page.waitForSelector('dialog#fisa[open]', { timeout: 6000 }); await page.waitForTimeout(1200);
      (await page.evaluate(() => location.hash === '#live' && document.querySelector('#pb').classList.contains('hidden')) && jucate.length === inainte)
        ? ok(`${nume}: Inapoi cat inca se incarca: redarea veche nu mai porneste si nu rescrie adresa`) : bad('IN ' + nume, await page.evaluate(() => location.hash) + ' ' + jucate.slice(inainte));
    } finally { await app.close(); }
  }
}

// ---- CS: cadrele pe secunda la urmarire, din fisa camerei ----
async function scenCS(browser) {
  console.log('\n== CS. Fisa camerei: cadre pe secunda cerute si obtinute ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    let pica = false; const trimise = [];
    const app = await openApp(browser, { ...opt, api: { '/api/cam/1/cadre': { cerute: 2.5, obtinute: 4.1 },
      '/api/cam/1/detect': () => (pica ? err500() : { ok: true }) } });
    const { page } = app;
    page.on('request', (r) => { if (r.url().endsWith('/api/cam/1/detect')) trimise.push(r.postData()); });
    try {
      await page.waitForSelector('#grid .tile', { state: 'attached' });
      await page.evaluate(() => { location.hash = '#cams'; });
      await page.locator('#cams').getByText('Poartă').first().click();
      const camp = page.locator('#cam-panel .panel-field', { hasText: 'Cadre pe secundă' });
      const sel = camp.locator('select');
      await sel.waitFor({ state: 'attached', timeout: 5000 });
      await sel.scrollIntoViewIfNeeded();
      await page.waitForFunction(() => /4,1/.test(document.querySelector('.cadre-real')?.textContent || ''), null, { timeout: 4000 });
      ok(`${nume}: ritmul obtinut apare langa cel cerut`);
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'cs-' + nume + '.png' });
      await sel.selectOption('7.5'); await page.waitForTimeout(400);
      (trimise.length === 1 && JSON.parse(trimise[0]).cadre_s === 7.5 && await sel.inputValue() === '7.5') ? ok(`${nume}: alegerea se salveaza`) : bad('CS ' + nume, JSON.stringify(trimise));
      pica = true;
      await sel.selectOption('2.5'); await page.waitForTimeout(400);
      await sel.inputValue() === '7.5' ? ok(`${nume}: salvarea picata readuce valoarea de pe server`) : bad('CS ' + nume, await sel.inputValue());
    } finally { await app.close(); }
  }
}

// ---- TP: telefonul inscris („plecat” automat) ----
async function scenTP(browser) {
  console.log('\n== TP. Telefonul meu si „Plecat” automat ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const tel = [{ id: 'abc', user: 'admin', nume: '<b>Telefon</b>', ip: '192.0.2.10', stare: 'absent', lipsa_min: 7 }];
    let lst = []; const trimise = [];
    const app = await openApp(browser, { ...opt, api: {
      '/api/me/telefon': (r) => (r.method === 'POST' ? { ok: true, id: 'abc' } : { acasa: true, telefoane: lst, activ: false }),
      '/api/prezenta': { ok: true, activ: false, minute: 15, retele: ['192.0.2.0/24'], telefoane: tel, nimeni: false } } });
    const { page } = app;
    page.on('dialog', (d) => d.accept());
    page.on('request', (r) => { if (r.method() === 'POST' && /telefon|prezenta/.test(r.url())) trimise.push([new URL(r.url()).pathname, r.postData()]); });
    try {
      await page.waitForSelector('#grid .tile', { state: 'attached' });
      await page.evaluate(() => document.querySelector('.me-open').click());
      await page.locator('#tel-lista').getByText('Niciun telefon').waitFor({ timeout: 4000 });
      lst = tel;
      await page.locator('#tel-adauga').click();
      await page.locator('#tel-lista .tel-rand').waitFor({ timeout: 4000 });
      const txt = await page.locator('#tel-lista').textContent();
      (trimise.some(([u]) => u === '/api/me/telefon') && txt.includes('<b>Telefon</b>') && txt.includes('7 min')) ? ok(`${nume}: telefonul se inscrie si apare cu starea lui`) : bad('TP ' + nume, txt + JSON.stringify(trimise));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'tp-cont-' + nume + '.png' });
      await page.locator('#me-close').click();
      await page.evaluate(() => { location.hash = '#set'; });
      await page.waitForFunction(() => document.querySelector('#prez-lista .tel-rand'), null, { timeout: 6000 });
      await page.evaluate(() => { document.querySelector('#prez-activ').checked = true; document.querySelector('#prez-salveaza').click(); });
      await page.waitForTimeout(400);
      const p = trimise.find(([u]) => u === '/api/prezenta');
      (p && JSON.parse(p[1]).activ === true && JSON.parse(p[1]).minute === 15) ? ok(`${nume}: setarea se trimite`) : bad('TP set ' + nume, JSON.stringify(trimise));
    } finally { await app.close(); }
  }
}

// ---- LK: link de clip care expira ----
async function scenSU(browser) {
  console.log('\n== SU. Recunoasterea sunetelor (proba) ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const trimise = [];
    const st = { activ: false, proba: true, prag_geam: 0.07, camere: [{ id: 1, name: 'Curte <b>', mut: false }, { id: 2, name: 'Poarta', mut: true }],
      lista: [{ id: 'abc123', ts: 1767300000, cam: 1, fel: 'geam', proba: true, scor: 0.3 }, { id: 'def456', ts: 1767200000, cam: 1, fel: 'alarma_fum', proba: true, corect: true }],
      stare: { intrebari: 4, esecuri: 0, ultima: 1767300000 } };
    const app = await openApp(browser, { ...opt, api: {
      '/api/sunete': ({ method, body }) => {
        if (method === 'POST') { const b = typeof body === 'string' ? JSON.parse(body) : body; trimise.push(b); if (b.prag_geam) return { error: 'refuzat' }; Object.assign(st, b); }
        return st;
      },
      '/api/sunete/abc123/verdict': ({ body }) => { const b = typeof body === 'string' ? JSON.parse(body) : body; trimise.push(b); if (b.corect === null) delete st.lista[0].corect; else st.lista[0].corect = b.corect; return { ok: true }; } } });
    const { page } = app;
    try {
      await page.evaluate(() => { location.hash = '#set/detectie'; });
      await page.locator('#pane-detectie button').getByText('Recunoașterea sunetelor').click({ timeout: 6000 });
      await page.waitForSelector('#sun-lista .sun-rand', { timeout: 4000 });
      const c = await page.textContent('#sun-camere');
      (c.includes('Ascultă: Curte <b>') && /Nu aud nimic: Poarta/.test(c)) ? ok(`${nume}: camera fara microfon e spusa separat`) : bad('SU ' + nume, c);
      await page.click('#sun-activ'); await page.waitForTimeout(200);
      (trimise[0] && trimise[0].activ === true && await page.isChecked('#sun-activ')) ? ok(`${nume}: pornirea se trimite`) : bad('SU ' + nume, JSON.stringify(trimise));
      const v = '#sun-lista .sun-rand:first-child button[data-v="0"]';
      await page.click(v); await page.waitForTimeout(250);
      const ap = await page.getAttribute(v, 'aria-pressed'), bil = await page.textContent('#sun-bilant');
      (ap === 'true' && trimise.at(-1).corect === false && /2.*1/.test(bil)) ? ok(`${nume}: verdictul se vede si intra in bilant`) : bad('SU ' + nume, JSON.stringify([ap, bil, trimise]));
      await page.click(v); await page.waitForTimeout(250);
      (trimise.at(-1).corect === null && await page.getAttribute(v, 'aria-pressed') === 'false') ? ok(`${nume}: verdictul se poate retrage`) : bad('SU ' + nume, JSON.stringify(trimise.at(-1)));
      await page.selectOption('#sun-prag', '0.12'); await page.waitForTimeout(250);
      (await page.inputValue('#sun-prag')) === '0.07' ? ok(`${nume}: o alegere refuzata revine la cea de pe server`) : bad('SU ' + nume, 'pragul a ramas');
      const [lat, h] = await page.evaluate(() => [document.documentElement.scrollWidth - innerWidth, document.querySelector('.sun-v button').getBoundingClientRect().height]);
      (lat <= 0 && h >= 44) ? ok(`${nume}: incape si butoanele au 44 px`) : bad('SU ' + nume, `${lat} ${h}`);
      if (process.env.POZE) await (await page.$('#sun-card')).screenshot({ path: process.env.POZE + 'su-' + nume + '.png' });
    } catch (e) { bad('SU ' + nume, e.message); }
    await app.close();
  }
}

async function scenFO(browser) {
  console.log('\n== FO. Foc si fum in imagine (proba) ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const trimise = [], corp = (b) => (typeof b === 'string' ? JSON.parse(b) : b);
    const st = { activ: false, proba: true, vlm: true, prag: 0.5, instalat: true, camere: [1, 2], stare: { eroare: null },
      lista: [{ id: 'aaaaaaaaaaaa', ts: 1767300000, cam: 1, fel: 'foc', scor: 0.8, confirmare: 'confirmata', proba: true, poza: true },
        { id: 'bbbbbbbbbbbb', ts: 1767200000, cam: 1, fel: 'fum', scor: 0.6, confirmare: 'indisponibila', proba: true, poza: false, corect: true }] };
    const app = await openApp(browser, { ...opt, api: {
      '/api/foc': ({ method, body }) => {
        if (method === 'POST') { const b = corp(body); trimise.push(b); if (b.prag) return { error: 'refuzat' }; Object.assign(st, b); }
        return st;
      },
      '/api/foc/aaaaaaaaaaaa/verdict': ({ body }) => { const b = corp(body); trimise.push(b); if (b.corect === null) delete st.lista[0].corect; else st.lista[0].corect = b.corect; return { ok: true }; } } });
    const { page } = app;
    try {
      await page.evaluate(() => { location.hash = '#set/detectie'; });
      await page.locator('#pane-detectie button').getByText('Foc și fum în imagine').click({ timeout: 6000 });
      await page.waitForSelector('#foc-lista .sun-rand', { timeout: 4000 });
      const l = await page.textContent('#foc-lista');
      (/confirmat de a doua verificare/.test(l) && /nu a răspuns/.test(l) && await page.locator('#foc-lista img').count() === 1) ? ok(`${nume}: lista spune cat de verificat e fiecare`) : bad('FO ' + nume, l);
      await page.click('#foc-activ'); await page.waitForTimeout(200);
      (trimise[0] && trimise[0].activ === true && /2 camere/.test(await page.textContent('#foc-stare'))) ? ok(`${nume}: pornirea se trimite`) : bad('FO ' + nume, JSON.stringify(trimise));
      const v = '#foc-lista .sun-rand:first-child button[data-v="0"]';
      await page.click(v); await page.waitForTimeout(250);
      (trimise.at(-1).corect === false && await page.getAttribute(v, 'aria-pressed') === 'true' && /2.*1/.test(await page.textContent('#foc-bilant'))) ? ok(`${nume}: verdictul se vede si intra in bilant`) : bad('FO ' + nume, JSON.stringify(trimise));
      await page.selectOption('#foc-prag', '0.7'); await page.waitForTimeout(250);
      (await page.inputValue('#foc-prag')) === '0.5' ? ok(`${nume}: o alegere refuzata revine la cea de pe server`) : bad('FO ' + nume, 'pragul a ramas');
      const [lat, h] = await page.evaluate(() => [document.documentElement.scrollWidth - innerWidth, document.querySelector('#foc-lista .sun-v button').getBoundingClientRect().height]);
      (lat <= 0 && h >= 44) ? ok(`${nume}: incape si butoanele au 44 px`) : bad('FO ' + nume, `${lat} ${h}`);
      if (process.env.POZE) await (await page.$('#foc-card')).screenshot({ path: process.env.POZE + 'fo-' + nume + '.png' });
      for (let i = 0; i < 9; i++) st.lista.push({ id: 'c0000000000' + i, ts: 1767100000 - i, cam: 1, fel: 'foc', scor: 0.6, confirmare: 'infirmata', proba: true, poza: false, ...(i === 8 ? {} : { corect: false }) });
      await page.selectOption('#foc-prag', '0.35'); await page.waitForTimeout(250);
      const r0 = await page.locator('#foc-lista .sun-rand').count(), u = '#foc-lista button[data-id="c00000000008"]';
      const [ov, bl] = await page.evaluate(() => [getComputedStyle(document.querySelector('#foc-lista')).overflowY, document.querySelector('#foc-bilant').textContent]);
      (r0 === 6 && ov === 'visible' && await page.locator(u).count() === 2 && /Fără verdict: 1/.test(bl)) ? ok(`${nume}: ultima fara verdict se vede, fara derulare in lista`) : bad('FO ' + nume, JSON.stringify([r0, ov, bl]));
      await page.click('#foc-lista [data-toate]');
      (await page.locator('#foc-lista .sun-rand').count() === 11 && await page.locator('#foc-lista [data-toate]').count() === 0) ? ok(`${nume}: „Arată toate” le deschide`) : bad('FO ' + nume, 'arata toate');
      st.instalat = false; st.activ = false;
      await page.selectOption('#foc-prag', '0.35'); await page.waitForTimeout(250);
      (await page.isDisabled('#foc-activ') && /nu este instalat/.test(await page.textContent('#foc-stare'))) ? ok(`${nume}: fara model nu se poate porni si spune de ce`) : bad('FO ' + nume, 'model lipsa');
    } catch (e) { bad('FO ' + nume, e.message); }
    await app.close();
  }
}

async function scenPN(browser) {
  console.log('\n== PN. Panoul camerei: ce s-a intamplat de la ultima vizita ==');
  const acum = Math.floor(Date.now() / 1000), svg = 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="64" height="36"><rect width="64" height="36" fill="%23456"/></svg>';
  const gr = (o) => ({ fel: 'om', n: 1, de_la: acum - 300, pana_la: acum - 300, nou: true, sev: 'info', detalii: [], poza: svg, proba: false, ...o });
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const tel = nume === 'telefon', vizite = [], redari = [];
    const verd = [], scoase = [];
    const st = { vazut: acum - 3600, noi: 2, acum, setari: { detectie: true, zona: true, urmarire: true, cadre_s: 7.5, prag_noapte: 0.65, filtru: false, cadere: false, sirena: false, foc: true, foc_proba: true, sunete: false, sunete_proba: true, scena: true, locuri: [] },
      intamplari: [gr({ id: 'aaa', verdict: true, corect: null, fix: true, detalii: ['<b>curier</b>'], sev: 'critic' }), gr({ fel: 'vehicul', n: 12, de_la: acum - 1800, pana_la: acum - 600 }),
      gr({ fel: 'foc', nou: false, proba: true, de_la: acum - 90000, pana_la: acum - 90000, poza: null })] };
    const app = await openApp(browser, { ...opt, api: {
      '/api/me/camera': ({ method, body }) => { if (method === 'POST') { vizite.push(typeof body === 'string' ? JSON.parse(body) : body); return { ok: true }; } return st; },
      '/api/cam/1/verdict': ({ body }) => { verd.push(typeof body === 'string' ? JSON.parse(body) : body); st.setari.locuri = [{ id: 'l1', box: [.1, .1, .1, .1], eticheta: 'person', la: acum }]; st.intamplari[0].corect = false; return { ok: true, loc: { id: 'l1' } }; },
      '/api/cam/1/loc-fix/l1': ({ method }) => { scoase.push(method); st.setari.locuri = []; return { ok: true }; },
      '/api/play': ({ url }) => { redari.push(String(url || '')); return { error: 'demo' }; },
      '/api/events': { alarms: {}, detect: { 1: { labels: ['person'], boxes_age: 1, boxes: [{ x: .1, y: .1, w: .1, h: .2, lbl: 'person', conf: .82 }, { x: .5, y: .1, w: .1, h: .2, lbl: 'car', conf: .41, filtru: 'noapte' }] } }, stationare: { 1: [{ lbl: 'car', box: [.2, .2, .1, .1], minute: 190 }] } } } });
    const { page } = app;
    try {
      await page.evaluate(() => document.querySelector('#grid .tile').click());
      await page.waitForSelector('#hd-panou-nr:not([hidden])', { timeout: 5000 });
      const v0 = await page.isVisible('#hd-panou'), nr = await page.textContent('#hd-panou-nr');
      (v0 === !tel && nr === '2') ? ok(`${nume}: ${tel ? 'inchis la inceput, cu numarul pe buton' : 'deschis langa imagine'}`) : bad('PN ' + nume, JSON.stringify([v0, nr]));
      if (tel) {
        await page.waitForTimeout(5300);
        await page.evaluate(() => document.querySelector('#hd-next').click()); await page.waitForTimeout(300);
        vizite.length === 0 ? ok('telefon: noutatile nevazute raman noi') : bad('PN', JSON.stringify(vizite));
        await page.evaluate(() => document.querySelector('#hd-prev').click()); await page.waitForTimeout(300);
        await page.click('#hd-panou-btn');
      }
      await page.waitForSelector('#hd-panou-acum .pan-box', { timeout: 5000 });
      const l = await page.textContent('#hd-panou-lista'), a = (await page.textContent('#hd-panou-acum')).replace(/\s+/g, ' ');
      (/Noi de la/.test(l) && /Vehicul × 12/.test(l) && l.includes('<b>curier</b>') && /Văzute deja/.test(l) && /probă/.test(l)) ? ok(`${nume}: noul e despartit de ce ai vazut`) : bad('PN ' + nume, l);
      (/Om 82% · luat în seamă/.test(a) && /Mașină 41% · ignorat: prea nesigur pentru noapte/.test(a) && /Mașină pe loc de 3h/.test(a)) ? ok(`${nume}: spune ce vede acum si de ce ignora`) : bad('PN ' + nume, a);
      const m = await page.evaluate(() => { const p = document.querySelector('#hd-player').getBoundingClientRect(), a = document.querySelector('#hd-panou').getBoundingClientRect();
        return { lat: document.documentElement.scrollWidth - innerWidth, intreaga: p.width >= innerWidth - 1, prin: getComputedStyle(document.querySelector('#hd-panou')).backgroundColor, jos: a.bottom <= document.querySelector('#hd-tl-wrap').getBoundingClientRect().top + 1, sus: a.top > 100, inchide: document.querySelector('#hd-close').getBoundingClientRect().right <= innerWidth }; });
      (m.lat <= 0 && m.inchide && m.jos && m.intreaga && /0\.\d+\)/.test(m.prin) && (!tel || m.sus)) ? ok(`${nume}: strat transparent, imaginea ramane intreaga`) : bad('PN ' + nume, JSON.stringify(m));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'pn-' + nume + '.png' });
      const s = await page.textContent('#hd-panou-setari');
      (/7,5 cadre pe secundă/.test(s) && /de la 65%/.test(s) && /Foc și fumpornit, în probă/.test(s) && !/Locuri ignorate/.test(s)) ? ok(`${nume}: spune cum e setata camera`) : bad('PN ' + nume, s);
      const h = await page.evaluate(() => Math.min(...[...document.querySelectorAll('.pan-v button')].map((b) => b.getBoundingClientRect().height)));
      await page.click('.pan-v [data-v="0"]'); await page.waitForSelector('[data-loc]', { timeout: 4000 });
      (verd.length === 1 && verd[0].id === 'aaa' && verd[0].corect === false && (!tel || h >= 44) && await page.getAttribute('.pan-v [data-v="0"]', 'aria-pressed') === 'true') ? ok(`${nume}: „Fals” din panou opreste locul fix`) : bad('PN ' + nume, JSON.stringify([verd, h]));
      await page.click('[data-loc]'); await page.waitForFunction(() => !document.querySelector('[data-loc]'), null, { timeout: 4000 });
      scoase[0] === 'DELETE' ? ok(`${nume}: locul ignorat se poate scoate`) : bad('PN ' + nume, JSON.stringify(scoase));
      const n0 = redari.length;
      await page.click('#hd-panou-lista .pan-mergi'); await page.waitForTimeout(400);
      (redari.length === n0 + 1 && /înregistrare/.test(await page.textContent('#hd-when')) && await page.isVisible('#hd-panou') === !tel) ? ok(`${nume}: un clic duce la moment`) : bad('PN ' + nume, JSON.stringify(redari));
      if (tel) await page.click('#hd-panou-btn');
      await page.waitForFunction(() => /Înapoi la live/.test(document.querySelector('#hd-panou-acum').textContent), null, { timeout: 4000 });
      ok(`${nume}: pe inregistrare nu pretinde ca e live`);
      await page.waitForTimeout(5000);
      await page.click('#hd-close'); await page.waitForTimeout(400);
      (vizite.length === 1 && vizite[0].cam === 1) ? ok(`${nume}: la plecare vizita se incheie`) : bad('PN ' + nume, JSON.stringify(vizite));
      if (!tel) {
        await page.evaluate(() => document.querySelector('#grid .tile').click()); await page.waitForSelector('#hd-panou:not([hidden])');
        await page.click('#hd-panou-x'); await page.click('#hd-close'); await page.waitForTimeout(400);
        await page.evaluate(() => document.querySelector('#grid .tile').click()); await page.waitForTimeout(300);
        (await page.isVisible('#hd-panou')) === false ? ok('desktop: ascunderea se tine minte') : bad('PN', 'panoul a revenit');
      }
    } catch (e) { bad('PN ' + nume, e.message); }
    await app.close();
  }
}

async function scenSD(browser) {
  console.log('\n== SD. Setul de proba al detectiei in editorul de adnotare ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const salvate = [], cereri = [], fn = 'cam1-20260101-100000.jpg';
    const app = await openApp(browser, { ...opt, api: {
      '/api/adnotare': ({ url }) => { cereri.push(String(url)); return { cadre: [{ fn, split: 'proba', n: -1, verificat: false }], total: 1, verificate: 0, nesigure: 0, clase: ['person', 'car'], proba: { total: 3, facute: 2 } }; },
      ['/api/adnotare/cadru/proba/' + fn]: ({ method, body }) => { if (method === 'POST') { salvate.push(typeof body === 'string' ? JSON.parse(body) : body); return { ok: true, n: 0 }; }
        return { fn, split: 'proba', w: 512, h: 512, boxes: [{ cls: 0, cx: .3, cy: .5, w: .2, h: .4 }, { cls: 1, cx: .7, cy: .5, w: .02, h: .03 }, { cls: 0, cx: .5, cy: .8, w: .1, h: .1 }], clase: ['person', 'car'] }; } } });
    const { page } = app;
    const poza = require('fs').readFileSync(require('path').join(__dirname, '../app/static/icon-512.png'));
    await page.route('**/api/adnotare/img/**', (r) => r.fulfill({ contentType: 'image/png', body: poza }));
    try {
      await page.evaluate(() => { location.hash = '#ai/adnot'; });
      await page.waitForSelector('#ad-split', { state: 'visible', timeout: 6000 });
      await page.waitForSelector('#ad-proba:not(.hidden)', { timeout: 4000 }); await page.waitForTimeout(400);
      const inainte = !/2 din 3 confirmate/.test(await page.textContent('#ad-count')) || !cereri.at(-1).includes('split=proba') || await page.isVisible('#ad-scan');
      const lat = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      (!inainte && lat <= 0) ? ok(`${nume}: se deschide pe setul neterminat, cu cat mai e, fara sa iasa din ecran`) : bad('SD ' + nume, JSON.stringify([inainte, lat]));
      const cate = () => page.locator('#ad-boxes button').count();
      await page.focus('#ad-split');                                   // Delete mergea doar daca nu atinsesei lista de sus
      await page.locator('#ad-canvas').scrollIntoViewIfNeeded();       // dupa focus: el deruleaza pagina inapoi la lista
      const b = await page.locator('#ad-canvas').boundingBox(), n0 = await cate();
      await page.mouse.click(b.x + b.width * .3, b.y + b.height * .5); await page.keyboard.press('Delete');
      const n1 = await cate();
      await page.locator('#ad-boxes button').first().click();          // ✕ din dreptul chenarului mic
      const n2 = await cate();
      await page.click('#ad-sterge');                                  // a ramas unul singur: butonul il stie
      const n3 = await cate();
      (Math.abs(b.width - b.height) < 2 && '3210' === [n0, n1, n2, n3].join('')) ? ok(`${nume}: chenarele se sterg cu Delete, cu ✕ si din buton`) : bad('SD ' + nume, JSON.stringify([n0, n1, n2, n3, b]));
      await page.click('#ad-confirm'); await page.waitForTimeout(300);
      (salvate.length === 1 && salvate[0].boxes.length === 0 && /Gata: toate cele 3/.test(await page.textContent('#ad-count'))) ? ok(`${nume}: cadrul ramas gol se confirma`) : bad('SD ' + nume, JSON.stringify(salvate));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'sd-' + nume + '.png' });
    } catch (e) { bad('SD ' + nume, e.message); }
    await app.close();
  }
}

async function scenLK(browser) {
  console.log('\n== LK. Link de clip care expira ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    let lst = [], pica = false; const trimise = []; let sterse = 0;
    const app = await openApp(browser, { ...opt, api: {
      '/api/partajari': ({ method, body }) => {
        if (method !== 'POST') return { partajari: lst, ore: [1, 24, 168] };
        trimise.push(typeof body === 'string' ? JSON.parse(body) : body);
        if (!pica) lst = [{ id: 'l1', cam: 1, inceput: '20260101T100000Z', titlu: '<i>Curier</i>', expira: 1767300000, gata: true, deschideri: 3 }];
        return { id: 'l1', link: 'https://exemplu.test/p/JETON', job: { id: 'j1', tip: 'partajare', stare: pica ? 'eroare' : 'gata', mesaj: pica ? 'fara inregistrare' : '', rezultat: { lipsa_s: 12 } } };
      },
      '/api/partajari/l1': () => { sterse++; lst = []; return { ok: true }; } } });
    const { page } = app;
    try {
      await page.evaluate(() => { location.hash = '#pb/1/2026-01-01'; });
      await page.waitForTimeout(500);
      if (opt.mobile) await page.click('#pb-unelte-tgl');
      await page.fill('#exp-a', '10:00:00'); await page.fill('#exp-b', '10:20:00');
      await page.click('#exp-link');
      !(await page.evaluate(() => document.querySelector('#part-dlg').open)) ? ok(`${nume}: peste 10 minute nu se deschide`) : bad('LK ' + nume, 'deschis la 20 min');
      await page.fill('#exp-b', '10:05:00'); await page.click('#exp-link');
      await page.waitForSelector('#part-dlg[open]', { timeout: 4000 });
      await page.fill('#part-titlu', 'Curier'); await page.selectOption('#part-ore', '1');
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'lk-nou-' + nume + '.png' });
      await page.click('#part-creeaza');
      await page.waitForSelector('#part-gata:not(.hidden)', { timeout: 4000 });
      const v = await page.inputValue('#part-link'), info = await page.textContent('#part-info'), l = await page.textContent('#part-lista');
      const c = trimise[0];
      (v.endsWith('/p/JETON') && /12/.test(info) && l.includes('<i>Curier</i>') && c.ore === 1 && c.channel === 1 && c.end === '20260101T100500Z' && c.sunet === false)
        ? ok(`${nume}: linkul apare, golul e spus, cererea e corecta`) : bad('LK ' + nume, JSON.stringify([v, info, l, c]));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'lk-gata-' + nume + '.png' });
      await page.addScriptTag({ content: AXE_SRC });
      const ax = await page.evaluate(async () => (await window.axe.run('#part-dlg', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] } })).violations.map((x) => x.id + ' ' + x.nodes[0].target));
      const lat = await page.evaluate(() => { const b = document.querySelector('#part-dlg').getBoundingClientRect(), x = document.querySelector('#part-dlg .me-box'); return b.left >= 0 && b.right <= innerWidth && x.scrollWidth <= x.clientWidth + 1; });
      (!ax.length && lat) ? ok(`${nume}: dialogul e accesibil si incape`) : bad('LK ' + nume, JSON.stringify([ax, lat]));
      await page.click('.part-retrage');
      await page.locator('#part-lista').getByText('Niciun link').waitFor({ timeout: 4000 });
      (sterse === 1 && await page.locator('#part-gata').isHidden()) ? ok(`${nume}: retragerea ascunde linkul`) : bad('LK ' + nume, 'retragere');
      pica = true;
      await page.click('#part-inchide'); await page.click('#exp-link');
      await page.click('#part-creeaza');
      await page.locator('#part-info').getByText('fara inregistrare').waitFor({ timeout: 4000 });
      await page.locator('#part-gata').isHidden() ? ok(`${nume}: esecul nu arata un link mort`) : bad('LK ' + nume, 'link dupa esec');
    } finally { await app.close(); }
  }
}

// ---- VX: verificarea dinaintea exportului ----
async function scenVX(browser) {
  console.log('\n== VX. Export: direct cand materialul e complet; cu goluri arata ce lipseste si da bucatile continue ==');
  const G = { start: '20260101T100200Z', end: '20260101T100500Z', secunde: 180 };
  const B = [{ start: '20260101T100000Z', end: '20260101T100200Z', secunde: 120 }, { start: '20260101T100500Z', end: '20260101T101000Z', secunde: 300 }];
  const v = (goluri) => ({ camera: 1, start: '20260101T100000Z', end: '20260101T101000Z', fus: 'EET (UTC+0200)', secunde: 600,
    goluri: goluri ? [G] : [], bucati: goluri ? B : [{ start: '20260101T100000Z', end: '20260101T101000Z', secunde: 600 }], protejat: false,
    segmente: [{ nume: 'a.mp4', start: B[0].start, end: B[0].end, secunda_in_clip: 0, stare: 'amprentat' },
      { nume: 'b.mp4', start: B[1].start, end: B[1].end, secunda_in_clip: 120, stare: 'recodat', arhivat: true }] });
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    let gol = false; const cereri = [];
    const app = await openApp(browser, { ...opt, api: {
      '/api/export/verificare': () => v(gol),
      '/api/export': ({ url }) => { cereri.push(url.search); return { ok: true }; },
      '/api/segmente/verifica': ({ url }) => (url.searchParams.get('nume') === 'a.mp4' ? { ok: true, sha256_acum: 'x' } : { ok: false, sha256_acum: 'y' }),
      '/api/cases': { cazuri: [{ id: 'c1', titlu: 'Caz', nr_probe: 2, creat: '2026-01-01 10:00:00', probe: [] }] },
      '/api/cases/c1/verificare': () => ({ id: 'c1', titlu: 'Caz', probe: [{ id: 'p1', nota: 'poartă', ...v(true) }, { id: 'p2', nota: '', ...v(false) }] }),
      '/api/cases/c1/export': ({ url }) => { cereri.push('caz' + url.search); return { ok: true }; } } });
    const { page } = app;
    const deschis = () => page.evaluate(() => document.querySelector('#vexp').open);
    const asteapta = async (n) => { for (let i = 0; i < 40 && cereri.length < n; i++) await page.waitForTimeout(100); return cereri.length; };
    try {
      await page.evaluate(() => { location.hash = '#pb/1/2026-01-01'; });
      await page.waitForTimeout(500);
      if (opt.mobile) await page.click('#pb-unelte-tgl');
      await page.fill('#exp-a', '10:00:00'); await page.fill('#exp-b', '10:10:00');
      await page.click('#exp-btn');
      (await asteapta(1) === 1 && !(await deschis())) ? ok(`${nume}: interval complet = descarcare directa`) : bad('VX ' + nume, `cereri ${cereri.length}`);
      gol = true; cereri.length = 0;
      await page.click('#exp-btn');
      await page.waitForSelector('#vexp[open]', { timeout: 4000 });
      const txt = await page.textContent('#vexp-body');
      (/Lipsesc 3 min din 10 min: 10:02:00–10:05:00/.test(txt) && /Neprotejat/.test(txt) && /recomprimate/.test(txt) && /UTC\+0200/.test(txt) && !cereri.length)
        ? ok(`${nume}: golul, protectia, recodarea si fusul, fara export pornit`) : bad('VX ' + nume, txt.slice(0, 300));
      await page.click('#vexp-amprente');
      await page.waitForFunction(() => /NU mai corespund/.test(document.querySelector('#vexp-info').textContent), null, { timeout: 4000 });
      const nu = await page.textContent('#vexp .vx-nu');
      /CONȚINUT SCHIMBAT/.test(nu) ? ok(`${nume}: amprenta gresita e aratata pe segment`) : bad('VX ' + nume, nu);
      await page.addScriptTag({ content: AXE_SRC });
      const ax = await page.evaluate(async () => (await window.axe.run('#vexp', { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa'] } })).violations.map((x) => x.id + ' ' + x.nodes[0].target));
      const lat = await page.evaluate(() => { const b = document.querySelector('#vexp').getBoundingClientRect(), c = document.querySelector('#vexp-body'); return b.left >= 0 && b.right <= innerWidth && c.scrollWidth <= c.clientWidth + 1; });
      (!ax.length && lat) ? ok(`${nume}: dialogul e accesibil si incape`) : bad('VX ' + nume, JSON.stringify([ax, lat]));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'vx-' + nume + '.png' });
      await page.click('#vexp .vx-prim');
      (await asteapta(2) === 2 && /start=20260101T100500Z/.test(cereri[1]) && /end=20260101T100200Z/.test(cereri[0]))
        ? ok(`${nume}: „toate bucatile” cere cele doua intervale continue`) : bad('VX ' + nume, JSON.stringify(cereri));
      cereri.length = 0;
      await page.evaluate(() => { location.hash = '#ev/inc'; });
      await page.waitForSelector('#inc-more', { state: opt.mobile ? 'visible' : 'attached', timeout: 4000 });
      if (opt.mobile) await page.click('#inc-more');
      await page.click('#inc-cases');
      await page.click('#cases-body a.job-link');
      await page.waitForSelector('#vexp[open]', { timeout: 4000 });
      await page.keyboard.press('Escape');
      const sub = await page.evaluate(() => !document.querySelector('#cases-modal').classList.contains('hidden') && !document.querySelector('#vexp').open);
      sub ? ok(`${nume}: Escape inchide doar verificarea, dosarele raman`) : bad('VX ' + nume, 'Escape');
      await page.click('#cases-body .caz-verif');
      await page.waitForSelector('#vexp[open]', { timeout: 4000 });
      await page.click('#vexp .vx-prim');
      (await asteapta(1) === 1 && cereri[0] === 'caz?bucati=1') ? ok(`${nume}: dosarul cu goluri iese pe bucati continue`) : bad('VX ' + nume, JSON.stringify(cereri));
      app.errors.length ? bad('VX ' + nume, app.errors.slice(0, 2).join(' | ')) : ok(`${nume}: fara erori de consola`);
    } finally { await app.close(); }
  }
}

// ---- SR: simularea retentiei si confirmarea dinaintea salvarii ----
async function scenSR(browser) {
  console.log('\n== SR. Retentia: simularea arata ce s-ar sterge; salvarea intreaba doar cand sterge ceva in plus ==');
  const x = (n, gb) => ({ n, gb });
  const rez = (n) => { const c = { pastreaza: x(900, 1200), muta: x(3, 1), sterge: x(n, n / 5), sterge_evenimente: x(0, 0), sterge_spatiu: x(0, 0) };
    return { acum: { total: c, camere: [] }, nou: { total: c, arhiva_lipsa: false, camere: [{ id: 1, ...c, protejate: 2, nesigure: 0, detectie_tacuta: false }] },
      in_plus: { n, gb: n / 5, evenimente: n ? 4 : 0, camere: n ? [{ id: 1, n, gb: n / 5, evenimente: 4 }] : [] } }; };
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    const cereri = [];
    const app = await openApp(browser, { ...opt, api: { '/api/retention/simulare': ({ url }) => { const z = +url.searchParams.get('retention_days'); cereri.push(z); return rez(z < 14 ? 50 : 0); } } });
    const { page, calls } = app;
    const pune = (z) => page.$eval('#ret-days', (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); }, z);
    const salvari = () => calls.filter((c) => c.path === '/api/settings' && c.method === 'POST').length;
    let mesaj = null, raspuns = false;
    page.on('dialog', (d) => { mesaj = d.message(); raspuns ? d.accept() : d.dismiss(); });
    try {
      await page.evaluate(() => { location.hash = '#set/inreg'; });
      await waitEnabled(page, '#s-save', false, 6000);
      await page.waitForFunction(() => document.querySelector('#ret-days').value === '14', null, { timeout: 6000 });
      await page.waitForTimeout(300);
      await pune('7');
      await page.click('#ret-sim');
      await page.waitForSelector('#ret-sim-rez table', { timeout: 4000 });
      const s = await page.evaluate(() => ({ txt: document.querySelector('#ret-sim-rez').textContent, lat: document.documentElement.scrollWidth <= innerWidth + 1 }));
      (/în plus: 50 segmente, 10 GB/.test(s.txt) && /2 protejate/.test(s.txt) && s.lat && !salvari()) ? ok(`${nume}: simularea arata diferenta, fara salvare`) : bad('SR ' + nume, JSON.stringify(s).slice(0, 300));
      await page.evaluate(() => document.querySelector('#s-save').click());
      await page.waitForFunction(() => /Nesalvat/.test(document.querySelector('#s-msg-save').textContent), null, { timeout: 4000 });
      (/50 segmente/.test(mesaj) && !salvari()) ? ok(`${nume}: refuzul opreste salvarea`) : bad('SR ' + nume, `${mesaj} / ${salvari()}`);
      raspuns = true;
      await page.evaluate(() => document.querySelector('#s-save').click());
      const c = await waitForCall(calls, '/api/settings', 'POST', 4000);
      c && c.body.retention_days === 7 ? ok(`${nume}: dupa confirmare se salveaza`) : bad('SR ' + nume, 'fara salvare');
      mesaj = null; await page.waitForTimeout(200); await pune('30');
      await page.evaluate(() => document.querySelector('#s-save').click());
      for (let i = 0; i < 30 && salvari() < 2; i++) await page.waitForTimeout(100);
      (salvari() === 2 && !mesaj) ? ok(`${nume}: marirea termenului se salveaza fara intrebare`) : bad('SR ' + nume, `${salvari()} ${mesaj}`);
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'sr-' + nume + '.png' });
    } finally { await app.close(); }
  }
}

// ---- EX: explicatia alertei in fisa ----
async function scenEX(browser) {
  console.log('\n== EX. Fisa explica alerta: motive, canale, verdict; se cere doar la deschidere ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }]]) {
    let cereri = 0, pica = false;
    const app = await openApp(browser, { ...opt, api: { '/api/incidents/e1/explicatie': () => { cereri++; return pica ? { error: 'nu există' } : { nota: 'Nota <b>x</b>',
      randuri: [{ fel: 'mod', ce: 'Modul atunci', text: 'Acasă', stare: '' }, { fel: 'regula', ce: 'Regula „a”', text: 'nu a pornit: în pauza dintre două alerte (60 s)', stare: 'oprit' },
        { fel: 'canal', ce: 'Telegram', text: 'nu a ajuns: HTTP 401', stare: 'eroare' }, { fel: 'canal', ce: 'Notificare push', text: 'trimis pe 1 din 2 dispozitive', stare: 'ok' }] }; } } });
    const { page } = app;
    const deschide = (id) => page.evaluate((i) => { document.querySelector('#fisa').close(); const b = document.createElement('button');
      b.dataset.fisa = JSON.stringify({ id: i, cam: 1, t: '2026-12-20 10:00:00', tip: 'intrus', sev: 'critic' }); document.body.append(b); b.click(); b.remove(); }, id);
    try {
      await page.waitForSelector('#grid .tile', { state: 'attached' });
      await deschide('e1'); await page.waitForSelector('dialog#fisa[open]');
      const inainte = cereri;
      await page.click('#fisa-explicatie > summary');
      await page.waitForSelector('#fisa-explicatie li', { timeout: 4000 });
      const s = await page.evaluate(() => { const d = document.querySelector('#fisa'), x = document.querySelector('#fisa-explicatie-rez');
        return { n: x.querySelectorAll('li').length, txt: x.textContent, html: !!x.querySelector('p b'), lat: d.scrollWidth <= d.clientWidth + 1 && document.querySelector('.fisa-body').scrollWidth <= document.querySelector('.fisa-body').clientWidth + 1,
          eroare: getComputedStyle(x.querySelector('.ex-eroare span'), '::before').content }; });
      (inainte === 0 && cereri === 1 && s.n === 4 && /HTTP 401/.test(s.txt) && !s.html && s.lat && /✕/.test(s.eroare)) ? ok(`${nume}: istoricul se vede, escapat si fara derulare laterala`) : bad('EX ' + nume, JSON.stringify({ inainte, cereri, ...s }));
      if (process.env.POZE) await page.screenshot({ path: process.env.POZE + 'ex-' + nume + '.png' });
      pica = true; await deschide('e1'); await page.click('#fisa-explicatie > summary');
      await page.waitForFunction(() => /nu există/.test(document.querySelector('#fisa-explicatie-rez').textContent), null, { timeout: 4000 });
      ok(`${nume}: eroarea se spune in fisa`);
      await deschide(null);
      (await page.evaluate(() => document.querySelector('#fisa-explicatie').classList.contains('hidden'))) ? ok(`${nume}: fara id, fara istoric`) : bad('EX ' + nume, 'vizibil fara id');
    } finally { await app.close(); }
  }
}

// ---- LV: Live si harta pe telefon, selectorul de subfile (audit 2026-12-25, sectiunea 6) ----
async function scenLV(browser) {
  console.log('\n== LV. Live fara reconstruire la filtrare; harta goala utilizabila; toate subfilele intr-un selector ==');
  const app = await openApp(browser, { viewport: { width: 390, height: 844 }, mobile: true });
  const { page } = app;
  try {
    await page.waitForSelector('#grid .tile');
    const d = await page.evaluate(() => { const q = document.querySelector('#grid .dot');
      return { c: q.classList.contains('conectare'), st: document.querySelector('#grid .label .st').textContent,
        cauta: document.querySelector('#live-search').getBoundingClientRect() }; });
    (d.c && d.st) ? ok('dala porneste neutru, cu starea si in text') : bad('LV', JSON.stringify(d));
    (d.cauta.width >= 100 && d.cauta.right <= 391) ? ok(`cautarea din Live incape pe 390 px (${Math.round(d.cauta.width)} px)`) : bad('LV', JSON.stringify(d.cauta));
    const f = await page.evaluate(async () => {
      const dale = [...document.querySelectorAll('#grid .tile')], i = document.querySelector('#live-search');
      const tasteaza = async (v) => { i.value = v; i.dispatchEvent(new Event('input')); await new Promise((r) => setTimeout(r, 300)); };
      await tasteaza('zzzz'); const ascunse = dale.every((x) => x.classList.contains('hidden'));
      await tasteaza(''); const acum = [...document.querySelectorAll('#grid .tile')];
      return { ascunse, aceleasi: acum.length === dale.length && acum.every((x, k) => x === dale[k] && !x.classList.contains('hidden')) };
    });
    (f.ascunse && f.aceleasi) ? ok('filtrarea ascunde si readuce aceleasi dale (fluxurile raman)') : bad('LV', JSON.stringify(f));
    await page.evaluate(() => { location.hash = '#harta'; });
    await page.waitForSelector('#harta-primul', { timeout: 6000 });
    const h = await page.evaluate(() => ({ w: document.querySelector('#harta-wrap').clientWidth, b: document.querySelector('#harta-primul').getBoundingClientRect() }));
    (h.w > 300 && h.b.left >= 0 && h.b.right <= 390 && h.b.height >= 40) ? ok(`harta fara plan: ${h.w} px si „Creează primul plan”`) : bad('LV', JSON.stringify(h));
    await page.evaluate(() => { location.hash = '#set'; });
    await page.waitForSelector('#set-nav .nav-toate', { state: 'visible', timeout: 6000 });
    await page.selectOption('#set-nav .nav-toate', 'unelte');
    const s = await page.evaluate(() => ({ on: document.querySelector('.snav-item.on').dataset.pane, viz: !document.querySelector('#pane-unelte').classList.contains('hidden') }));
    (s.on === 'unelte' && s.viz) ? ok('selectorul deschide orice sectiune din Setari') : bad('LV', JSON.stringify(s));
  } finally { await app.close(); }
}

// ---- TE: triajul la eroare (audit UX 2026-11-27 U01/U02/U12; a doua trecere V01/V03) ----
async function scenTE(browser) {
  console.log('\n== TE. Triajul la eroare: indisponibil, nu „Liniște”; alarma doar pentru critice noi ==');
  let stare = 'ok';
  const vechi = { id: 'c0', tip: 'intrus', cam: 1, sev: 'critic', stare: 'nou', t: '2026-11-25 03:12:00', eticheta: 'person' };
  const crit = { id: 'c1', tip: 'intrus', cam: 1, sev: 'critic', stare: 'nou', t: '2026-11-27 03:12:00', eticheta: 'person' };
  let lista = [vechi];
  const app = await openApp(browser, { api: {
    '/api/incidents': () => (stare === 'ok' ? { incidente: lista, counts: { noi: lista.length, critic_noi: lista.length, critic_ids: lista.map((x) => x.id) } } : err500()),
  } });
  const { page } = app;
  try {
    await page.waitForTimeout(1500);
    const t0 = await page.evaluate(() => (document.querySelector('#toast') || {}).textContent || '');
    !/CRITIC/.test(t0) ? ok('la deschidere, un critic deja netratat nu mai suna (insigna il arata)') : bad('TE', 'alarma la incarcare: ' + t0);
    lista = [crit, vechi];                       // apare un critic NOU: alarma la urmatoarea sondare
    await page.waitForSelector('#toast.show .toast-act', { timeout: 9000 });
    const t1 = await page.evaluate(() => ({ txt: document.querySelector('#toast').textContent,
      fisa: JSON.parse(document.querySelector('#toast .toast-act').dataset.fisa || '{}').id }));
    (/CRITIC/.test(t1.txt) && t1.txt.includes('·') && t1.fisa === 'c1') ? ok(`criticul nou: camera + drum la fisa lui: „${t1.txt}”`) : bad('TE', 'toast ' + JSON.stringify(t1));
    // atingerea il inchide si nu mai prinde clicuri (V01: caseta invizibila deschidea fisa)
    await page.click('#toast', { position: { x: 6, y: 6 } });
    await page.waitForTimeout(400);
    const v = await page.evaluate(() => { const e = document.querySelector('#toast');
      return { pe: getComputedStyle(e).pointerEvents, btn: !!e.querySelector('.toast-act'), show: e.classList.contains('show') }; });
    (!v.show && v.pe === 'none' && !v.btn) ? ok('mesajul inchis nu mai prinde clicuri si nu mai are buton') : bad('TE', 'V01 ' + JSON.stringify(v));
    await page.evaluate(() => { location.hash = '#ev/inc'; });
    await page.waitForSelector('#inc-list .inc-card', { timeout: 6000 });
    stare = 'err';
    await page.waitForSelector('#inc-info .inc-eroare', { timeout: 9000 });
    const a = await page.evaluate(() => ({ info: document.querySelector('#inc-info').textContent,
      carduri: document.querySelectorAll('#inc-list .inc-card').length,
      badge: !document.querySelector('#inc-badge').classList.contains('hidden'),
      vechi: document.querySelector('#inc-badge').classList.contains('vechi') }));
    (a.carduri === 2 && /lista e cea de la/.test(a.info) && a.badge && a.vechi) ? ok('la eroare in sondare lista si insigna raman (insigna marcata veche), cu ora') : bad('TE', JSON.stringify(a));
    await page.click('#inc-filter button[data-f="noi"]');
    await page.waitForFunction(() => /nu s-au putut încărca/.test(document.querySelector('#inc-info').textContent), null, { timeout: 6000 });
    const b = await page.evaluate(() => ({ lista: document.querySelector('#inc-list').textContent, retry: !!document.querySelector('#inc-retry') }));
    (!/Liniște/.test(b.lista) && b.retry) ? ok('500 = „nu s-au putut încărca” + Reîncearcă, fara „Liniște”') : bad('TE', JSON.stringify(b));
    stare = 'ok';
    await page.evaluate(() => { document.querySelector('#toast').textContent = ''; });
    await page.click('#inc-retry');
    await page.waitForSelector('#inc-list .inc-card', { timeout: 6000 });
    await page.waitForTimeout(400);
    const c = await page.evaluate(() => ({ info: document.querySelector('#inc-info').textContent, toast: (document.querySelector('#toast') || {}).textContent || '' }));
    (/2 de tratat/.test(c.info) && !/CRITIC/.test(c.toast)) ? ok('la revenire: lista refacuta, acelasi critic nu mai suna') : bad('TE', JSON.stringify(c));
    // V02: un mesaj de eroare cu fisa deschisa apare IN fisa (deasupra voalului), nu sub ea
    await page.click('#inc-list .inc-card[data-id="c1"] .fisa-btn');
    await page.waitForSelector('dialog#fisa[open]');
    const inFisa = await page.evaluate(async () => { const m = await import('/js/00-core.js'); m.toast('eroare de proba', true);
      return !!document.querySelector('dialog#fisa #toast.show'); });
    inFisa ? ok('cu fisa deschisa, mesajul de eroare apare in ea, deasupra voalului') : bad('TE', 'V02: toast in afara fisei');
  } finally { await app.close(); }
}

// ---- NV: roluri pe legaturi, istoric, fisa (audit UX 2026-11-27 U05/U15/U16/U18) ----
async function scenNV(browser) {
  console.log('\n== NV. Legaturi pe roluri, Inapoi intre ecrane, fisa -> Următorul ==');
  let app = await openApp(browser, { api: { '/api/me': { user: 'v', role: 'viewer', csrf: 'x', totp: false, versiune: 'test' } } });
  try {
    const { page } = app;
    await page.evaluate(() => { location.hash = '#set/notif'; });
    await page.waitForTimeout(500);
    const r = await page.evaluate(() => ({ h: location.hash, set: !document.querySelector('#set').classList.contains('hidden'),
      toast: (document.querySelector('#toast') || {}).textContent || '' }));
    (r.h === '#live' && !r.set && /doar pentru administrator/.test(r.toast)) ? ok('viewer pe #set/notif: ajunge pe Live, cu explicatie') : bad('NV', JSON.stringify(r));
    await page.evaluate(() => { location.hash = '#pb/99/2026-11-27/100'; });
    await page.waitForTimeout(500);
    const p = await page.evaluate(() => (document.querySelector('#toast') || {}).textContent || '');
    /nu e disponibilă pentru acest cont/.test(p) ? ok('#pb cu o camera nevazuta: spune de ce') : bad('NV', 'pb: ' + p);
  } finally { await app.close(); }
  const inc = ['a', 'b'].map((id, i) => ({ id, tip: 'intrus', cam: 1 + i, sev: 'atentie', stare: 'nou', t: `2026-11-27 0${3 + i}:00:00`, eticheta: 'person' }));
  app = await openApp(browser, { api: { '/api/incidents': { incidente: inc, counts: { noi: 2, critic_noi: 0 } },
    '/api/incidents/a/stare': { ok: true } } });
  try {
    const { page } = app;
    await page.click('#tab-ev'); await page.waitForTimeout(200);
    await page.click('#tab-pb'); await page.waitForTimeout(200);
    await page.goBack(); await page.waitForTimeout(400);
    const ev = await page.evaluate(() => !document.querySelector('#ev').classList.contains('hidden'));
    ev ? ok('Inapoi din Înregistrări revine la Evenimente') : bad('NV', 'Inapoi: ' + await page.evaluate(() => location.hash));
    await page.evaluate(() => { location.hash = '#ev/inc'; });
    await page.waitForSelector('#inc-list .inc-card[data-id="a"] .fisa-btn', { timeout: 6000 });
    await page.click('#inc-list .inc-card[data-id="a"] .fisa-btn');
    await page.waitForSelector('dialog#fisa[open]');
    await page.click('#fisa-ok');
    await page.waitForSelector('#fisa-urm:not(.hidden)', { timeout: 4000 });
    await page.click('#fisa-urm'); await page.waitForTimeout(300);
    const unde = await page.evaluate(() => document.querySelector('#fisa-meta').textContent);
    /Terasă/.test(unde) ? ok('fisa: dupa verdict, „Următorul” deschide incidentul urmator') : bad('NV', 'fisa: ' + unde);
  } finally { await app.close(); }
}

// ---- W: a treia trecere a auditului UX (W01-W04) ----
async function scenW(browser) {
  console.log('\n== W. Fisa grupului, criticul din afara paginii, mesajul si antetul ==');
  const ep = (i, ora, poza) => ({ id: 'g' + i, tip: 'episod', cam: 1, sev: 'atentie', stare: 'nou', t: `2026-11-27 ${ora}`, poza });
  let total = 4, ids = ['c0'];
  const pagina = [ep(0, '12:03:00'), ep(1, '12:02:00', '/api/flux/thumb/2026-11-27/120200_cam1_person.jpg'), ep(2, '12:01:00'), ep(3, '12:00:00')];
  const app = await openApp(browser, { api: {
    '/api/incidents': () => ({ incidente: pagina, counts: { noi: total, critic_noi: ids.length, critic_ids: ids } }) } });
  const { page, calls } = app;
  try {
    await page.evaluate(() => { location.hash = '#ev/inc'; });
    await page.waitForSelector('#inc-list .inc-grup', { timeout: 6000 });
    const prim = await page.evaluate(() => JSON.parse(document.querySelector('#inc-list .inc-grup').dataset.fisaPrim || '{}'));
    (prim.id === 'g0' && !prim.poza) ? ok('fisa grupului: primul incident, fara poza altui membru') : bad('W01', JSON.stringify(prim));
    total = 5; ids = ['c0', 'z9'];                 // alt total + un critic redeschis, din afara paginii
    const n0 = calls.filter((c) => c.path === '/api/incidents').length;
    await page.waitForFunction(() => /5 de tratat/.test(document.querySelector('#inc-info').textContent), null, { timeout: 9000 })
      .then(() => ok('antetul urmeaza totalul chiar cu aceleasi carduri')).catch(() => bad('W04', 'antet: ' + 'neschimbat'));
    await page.waitForTimeout(1500);
    const n1 = calls.filter((c) => c.path === '/api/incidents').length - n0;
    const toastTxt = await page.evaluate(() => (document.querySelector('#toast') || {}).textContent || '');
    (n1 <= 3 && /CRITIC/.test(toastTxt)) ? ok(`criticul din afara paginii: ${n1} cereri, alarma generala cu drum la triaj`) : bad('W02', `cereri=${n1} toast=${toastTxt}`);
    // W03: mesajul vizibil intra in fereastra deschisa dupa el si iese cand ea se inchide
    await page.evaluate(async () => { const m = await import('/js/00-core.js'); m.toast('mesaj de proba', true); });
    await page.click('#inc-list .inc-grup .inc-grup-arata');
    await page.click('#inc-list .inc-card[data-id="g1"] .fisa-btn');
    await page.waitForSelector('dialog#fisa[open]');
    const inFisa = await page.evaluate(() => !!document.querySelector('dialog#fisa #toast.show'));
    await page.click('#fisa-close'); await page.waitForTimeout(100);
    const inBody = await page.evaluate(() => document.querySelector('#toast').parentNode === document.body);
    (inFisa && inBody) ? ok('mesajul activ urmeaza fereastra (deschidere si inchidere)') : bad('W03', JSON.stringify({ inFisa, inBody }));
  } finally { await app.close(); }
}

// ---- AX: accesibilitate automata (axe-core) pe ecranele principale, desktop si telefon ----
const AXE_SRC = require('fs').readFileSync(require.resolve('axe-core/axe.min.js'), 'utf8');
const AX_ECRANE = ['#live', '#ev/inc', '#ev/jurnal', '#ev/poze', '#pb', '#ai/pers', '#ai/reguli', '#cams', '#set/stare', '#set/notif', '#set/sistem', '#set/utilizatori'];
// Bancul de proba (AI → Banc de proba): lista, campurile din liniile clipului, ce trimite salvarea
// si trecerea la urmatorul necompletat; pe telefon, fara depasire pe orizontala
const BANC = () => {
  let salvat = null;
  const clip = (nume, over = {}) => ({ nume, cam: 14, inceput: '2026-12-08 08:00:00', durata: 30, latime: 640,
    linii: [{ name: 'Strada', p1: [0.05, 0.5], p2: [0.95, 0.5] }], asteptat: {}, nota: '', completat: false,
    rezultat: null, diferente: [], ...over });
  return {
    '/api/banc': () => ({ director: '/x', rulare: { nume: 'r', la: '2026-12-08 18:00:00', scor: { verificari: 0, exacte: 0, eroare_abs: 0, clipuri: 0, clipuri_exacte: 0 } },
      clipuri: [clip('a-completat', { completat: true, asteptat: { obiecte: { car: 1 } } }), clip('b-gol'), clip('c-gol')]
        .map((c) => (salvat && c.nume === 'b-gol' ? { ...c, completat: true, asteptat: salvat } : c)) }),
    '/api/banc/clip/b-gol': ({ body }) => { salvat = body.asteptat; return { ok: true, asteptat: body.asteptat, completat: true }; },
  };
};
async function scenBC(browser) {
  console.log('\n== BC. Bancul de proba: completarea asteptarilor ==');
  for (const [nume, viewport, mobile] of [['desktop', null, false], ['telefon', { width: 390, height: 844 }, true]]) {
    const app = await openApp(browser, { api: BANC(), viewport, mobile });
    const { page, calls } = app;
    try {
      // pe telefon tabul AI sta in foaia de navigare: intram prin adresa, ca dintr-o legatura primita
      if (mobile) await page.evaluate(() => { location.hash = '#ai/banc'; });
      else { await page.click('#tab-ai'); await page.click('.ainav-item[data-pane="banc"]'); }
      await page.waitForSelector('#bc-list .ad-row', { timeout: 5000 });
      const randuri = await page.locator('#bc-list .ad-row').count();
      randuri === 3 ? ok(`${nume}: lista are cele 3 clipuri`) : bad(`BC ${nume}`, `${randuri} randuri in lista`);
      const activ = (await page.locator('#bc-list .ad-row.on').textContent() || '').trim();
      activ.startsWith('b-gol') ? ok(`${nume}: porneste pe primul clip necompletat`) : bad(`BC ${nume}`, `clipul activ: ${activ}`);
      const trec = await page.locator('#bc-treceri input').count();
      trec === 2 ? ok(`${nume}: campuri intra/iese pentru linia clipului`) : bad(`BC ${nume}`, `${trec} campuri de trecere`);
      if (mobile) {
        const lat = await page.evaluate(() => document.documentElement.scrollWidth);
        lat <= 392 ? ok(`telefon: fara depasire pe orizontala (${lat}px)`) : bad('BC telefon', `pagina are ${lat}px latime`);
        continue;
      }
      await page.fill('#bc-obiecte input[data-k="obiecte.car"]', '2');
      await page.fill('#bc-treceri input[data-k="treceri.Strada.intra"]', '1');
      await page.fill('#bc-form input[data-k="episoade"]', '0');
      await page.press('#bc-form input[data-k="episoade"]', 'Enter');
      const c = await waitForCall(calls, '/api/banc/clip/b-gol', 'POST', 4000);
      const a = c && c.body && c.body.asteptat;
      a && a.obiecte.car === 2 && a.obiecte.person === null && a.treceri.Strada.intra === 1 && a.treceri.Strada.iese === null && a.episoade === 0
        ? ok('salvarea trimite exact ce s-a completat (gol = null)')
        : bad('BC', `corp trimis: ${JSON.stringify(c && c.body)}`);
      await page.waitForFunction(() => (document.querySelector('#bc-list .ad-row.on') || {}).textContent?.trim().startsWith('c-gol'), null, { timeout: 4000 })
        .then(() => ok('dupa salvare trece la urmatorul necompletat'), () => bad('BC', 'nu a trecut la c-gol'));
      app.errors.length ? bad('BC', `erori de consola: ${app.errors.slice(0, 2).join(' | ')}`) : ok('fara erori de consola');
    } finally { await app.close(); }
  }
}

async function scenAX(browser) {
  console.log('\n== AX. Accesibilitate (axe-core, WCAG 2.1 AA) pe ecranele principale ==');
  for (const [nume, opt] of [['desktop', {}], ['telefon', { viewport: { width: 390, height: 844 }, mobile: true }], ['culcat', { viewport: { width: 844, height: 390 }, mobile: true }]]) {
    // fluxul de langa Live cu 30 de cadre: prinde randurile strivite (regresia din UX-B)
    const cadre = Array.from({ length: 30 }, (_, i) => ({ cat: 'om', cam: 1, cam_nume: 'Poartă', zi: '2026-01-01',
      time: `12:${String(59 - i).padStart(2, '0')}:00`, url: `/snapshots/2026-01-01/12${String(59 - i).padStart(2, '0')}00_cam1_person.jpg`,
      thumb: `/api/flux/thumb/2026-01-01/12${String(59 - i).padStart(2, '0')}00_cam1_person.jpg`, label: 'person' }));
    const app = await openApp(browser, { ...opt, api: { '/api/flux': { zi: '2026-01-01', cadre } } });
    const { page } = app;
    try {
      await page.evaluate(() => { if (document.querySelector('#flux')?.classList.contains('hidden')) document.querySelector('#flux-toggle')?.click(); });
      await page.waitForTimeout(300);
      await page.addScriptTag({ content: AXE_SRC });
      const grave = new Map(); const titluri = new Set(); const mici = new Set(); const strivite = new Set();
      for (const h of AX_ECRANE) {
        await page.evaluate((x) => { location.hash = x; }, h);
        await page.waitForTimeout(400);
        titluri.add(await page.title());
        const r = await page.evaluate(async () => {
          const v = (await window.axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'best-practice'] }, resultTypes: ['violations'] })).violations;
          const vis = (e) => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0 && getComputedStyle(e).visibility !== 'hidden' && !e.closest('[inert]'); };
          const tinte = [...document.querySelectorAll('button, a[href], select, input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=range])')]
            .filter(vis).filter((e) => { const b = e.getBoundingClientRect(); return b.height < 23.5 && !e.closest('p, li, td, .hint'); })
            .slice(0, 5).map((e) => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + (e.className || '').toString().split(' ')[0]) + ' ' + Math.round(e.getBoundingClientRect().height) + 'px');
          // controale strivite sub continutul lor (ex. randurile din fluxul Live, 24 px peste o poza de 54)
          const strivite = [...document.querySelectorAll('button, .link-btn')].filter(vis)
            .filter((e) => e.scrollHeight > e.clientHeight + 2 && getComputedStyle(e).overflowY === 'visible')
            .slice(0, 3).map((e) => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0]) + ` ${e.clientHeight}<${e.scrollHeight}`);
          return { v: v.filter((x) => x.impact === 'critical' || x.impact === 'serious')
            .map((x) => `${x.id} (${x.impact}): ${x.nodes.slice(0, 2).map((n) => n.target.join(' ')).join(', ')}`), tinte, strivite };
        });
        for (const x of r.v) if (!grave.has(x.split(':')[0])) grave.set(x.split(':')[0], `${h} ${x}`);
        for (const x of r.tinte) mici.add(`${h} ${x}`);
        for (const x of r.strivite) strivite.add(`${h} ${x}`);
      }
      grave.size ? bad(`AX ${nume}`, `${grave.size} incalcari critice/serioase: ` + [...grave.values()].slice(0, 6).join(' | '))
        : ok(`AX ${nume}: zero incalcari critice/serioase pe ${AX_ECRANE.length} ecrane`);
      const m = await page.evaluate(() => ({ main: document.querySelectorAll('main').length, sari: !!document.querySelector('.sari-continut') }));
      (m.main === 1 && m.sari) ? ok(`AX ${nume}: un singur <main> + „Sari la conținut”`) : bad(`AX ${nume}`, `main=${m.main} sari=${m.sari}`);
      titluri.size >= 5 ? ok(`AX ${nume}: titlul paginii se schimba pe ecran (${titluri.size} titluri distincte)`) : bad(`AX ${nume}`, `titlul nu se schimba: ${[...titluri].join(' | ')}`);
      mici.size ? bad(`AX ${nume}`, `tinte sub 24 px: ${[...mici].slice(0, 6).join(' | ')}`) : ok(`AX ${nume}: nicio tinta de control sub 24 px`);
      strivite.size ? bad(`AX ${nume}`, `controale strivite sub continut: ${[...strivite].slice(0, 6).join(' | ')}`) : ok(`AX ${nume}: niciun control strivit sub continutul lui`);
    } finally { await app.close(); }
  }
}

(async () => {
  const srv = await startStatic();
  globalThis.__ORIGIN = srv.origin;
  const browser = await chromium.launch();
  try {
    for (const scen of [scenBoot, scenAN, scenGO, scenA1, scenA2, scenS1, scenS2, scenC2, scenL2, scenT1, scenC4, scenP0, scenM0, scenHD, scenOV, scenPI, scenBF, scenFL, scenGR, scenRD, scenIN, scenCS, scenTP, scenSU, scenFO, scenPN, scenSD, scenLK, scenVX, scenSR, scenEX, scenLV, scenTE, scenW, scenNV, scenUG, scenTU, scenPR, scenBC, scenAX]) {
      try { await scen(browser); }
      catch (e) { bad(scen.name, 'exceptie in scenariu: ' + String(e).slice(0, 160)); }
    }
  } finally {
    await browser.close();
    await srv.close();
  }
  console.log(`\n==== ${pass.length} trecute, ${fail.length} picate ====`);
  if (fail.length) { console.log('PICATE:\n  - ' + fail.join('\n  - ')); process.exit(1); }
  process.exit(0);
})();
