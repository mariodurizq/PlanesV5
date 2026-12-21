// Capturas para la App Store (iPhone 6,9": 1320 × 2868). Uso: node tools/capturas_app.js http://127.0.0.1:8080/ carpeta
const { chromium } = require('playwright'); const fs = require('fs');
const BASE = process.argv[2], DIR = process.argv[3] || 'capturas'; fs.mkdirSync(DIR, { recursive: true });
const app = () => { const g = () => new Proxy({}, { get: () => async () => ({ connected: true }) }); const P = {};
  ['LocalNotifications', 'Haptics', 'StatusBar', 'Network', 'App', 'SplashScreen', 'Share', 'Filesystem'].forEach(n => P[n] = g());
  P.Preferences = { set: async () => {}, get: async () => ({ value: null }), remove: async () => {} };
  window.Capacitor = { isNativePlatform: () => true, Plugins: P }; };
(async () => {
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const c = await b.newContext({ viewport: { width: 440, height: 956 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, locale: 'es-ES', timezoneId: 'Europe/Madrid', serviceWorkers: 'block' });
  await c.addInitScript(app);
  await c.route(/overpass|nominatim|goatcounter/, r => r.fulfill({ status: 504, body: '' }));
  const p = await c.newPage(); const errores = []; p.on('pageerror', e => errores.push(e.message));
  await p.goto(BASE, { waitUntil: 'load' }); await p.waitForTimeout(3000);
  const saltar = p.locator('button:has-text("Saltar")'); if (await saltar.count()) await saltar.first().click().catch(() => {});
  await p.waitForTimeout(600);
  const foto = async n => { await p.waitForTimeout(3500); await p.screenshot({ path: `${DIR}/${n}.png` }); };
  const pide = async (q, desde) => { await p.click('#tabPide'); await p.fill('#pideText', q); await p.click('#pideBtn');
    for (let i = 0; i < 60; i++) { await p.waitForTimeout(300); if (!(await p.evaluate(() => !!document.querySelector('#pideResults .thinking')))) break; }
    await p.waitForTimeout(800);
    await p.evaluate(d => { document.activeElement && document.activeElement.blur(); const e = document.querySelector(d); e && window.scrollTo({ top: e.getBoundingClientRect().top + scrollY - 12, behavior: 'instant' }); }, desde); };
  await pide('cena y copas en Malasaña el sábado', 'body'); await foto('1_pideme');
  await pide('pasar el día por el centro', '#pideResults'); await foto('2_plan_del_dia');
  await p.click('#tabGuiado'); await p.waitForTimeout(1500); await p.evaluate(() => { const m = document.getElementById('radarMap'); window.scrollTo({ top: m.getBoundingClientRect().top + scrollY - 150, behavior: 'instant' }); }); await foto('3_mapa');
  await pide('5 rooftops en el centro', '#pideResults'); await foto('4_rooftops');
  await p.click('#tabRadarLab'); await p.evaluate(() => window.scrollTo(0, 0)); await foto('5_tu_espacio');
  await b.close(); if (errores.length) { console.log('Errores:', errores.slice(0, 5)); process.exit(1); }
})();
