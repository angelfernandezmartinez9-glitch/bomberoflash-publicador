// Widget «Hoy en Bombero Flash» para Scriptable (iPhone). 26-12-2026.
// Muestra: alumnos de pago, lo cobrado en el mes y los reels de hoy
// (cuántos quedan y el siguiente con su hora).
//
// - Alumnos y dinero: las mismas cifras que Admin → Clientes y bomberoflash.es/cifras
//   (funciones adminRevenueMonth y adminClientCalendar). Solo lee: no cambia nada.
//   No cuenta tu cuenta de prueba ni las suscripciones con cobros pausados.
// - Reels: cola.json del publicador, que lleva tanto los que publica el publicador
//   como los programados dentro de Instagram (estado «programado_instagram»).
//   No cuenta los parados (en revisión, archivados, con error o solo TikTok).
//
// La primera vez, ábrelo en la app Scriptable: te pide correo y contraseña de
// administrador UNA vez. La contraseña no se guarda; en el Llavero del iPhone solo
// queda la sesión, como en la app. Para cerrarla: ejecútalo y elige «Cerrar sesión».

const API_KEY = 'AIzaSyB1jW0ecVICeNv7UnUNMvztJfWI1XbC4ug';
const FN = 'https://europe-west1-imprimir-web.cloudfunctions.net/';
const COLA = 'https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/cola.json';
const URL_CIFRAS = 'https://bomberoflash.es/cifras';
const URL_REELS = 'https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/panel/';
const KEY = 'bf_cifras_refresh'; // la misma sesión que el widget «Cifras BF»
const TZ = 'Europe/Madrid';
const VALIDOS = new Set(['publicado', 'pendiente', 'programado_instagram']);

const NAVY = new Color('#101d39');
const CASCO = new Color('#f5b301');
const WHITE = Color.white();
const SOFT = new Color('#b9c4dc');
const LINE = new Color('#ffffff', 0.16);
const GREEN = new Color('#5fd394');

const fm = FileManager.local();
const cache = name => fm.joinPath(fm.documentsDirectory(), `bf_hoy_${name}.json`);
const leer = name => { try { return fm.fileExists(cache(name)) ? JSON.parse(fm.readString(cache(name))) : null; } catch (e) { return null; } };
const guardar = (name, v) => fm.writeString(cache(name), JSON.stringify(v));

// ---------- Sesión ----------
async function login() {
  const a = new Alert();
  a.title = 'Hoy en Bombero Flash';
  a.message = 'Entra con tu cuenta de administrador de Bombero Flash. Solo se pide una vez.';
  a.addTextField('Correo');
  a.addSecureTextField('Contraseña');
  a.addAction('Entrar');
  a.addCancelAction('Cancelar');
  if (await a.presentAlert() === -1) return false;
  const req = new Request(`https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=${API_KEY}`);
  req.method = 'POST';
  req.headers = { 'Content-Type': 'application/json' };
  req.body = JSON.stringify({ email: a.textFieldValue(0).trim(), password: a.textFieldValue(1), returnSecureToken: true });
  const r = await req.loadJSON();
  if (!r.refreshToken) {
    const e = new Alert();
    e.title = 'No se pudo entrar';
    e.message = 'Revisa el correo y la contraseña.';
    e.addAction('Vale');
    await e.presentAlert();
    return false;
  }
  Keychain.set(KEY, r.refreshToken);
  return true;
}

async function idToken() {
  if (!Keychain.contains(KEY)) throw new Error('sin-sesion');
  const req = new Request(`https://securetoken.googleapis.com/v1/token?key=${API_KEY}`);
  req.method = 'POST';
  req.headers = { 'Content-Type': 'application/x-www-form-urlencoded' };
  req.body = `grant_type=refresh_token&refresh_token=${encodeURIComponent(Keychain.get(KEY))}`;
  const r = await req.loadJSON();
  if (!r.id_token) throw new Error('sin-sesion');
  if (r.refresh_token) Keychain.set(KEY, r.refresh_token);
  return r.id_token;
}

async function callable(name, token) {
  const req = new Request(FN + name);
  req.method = 'POST';
  req.headers = { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` };
  req.body = JSON.stringify({ data: {} });
  req.timeoutInterval = 50;
  const r = await req.loadJSON();
  if (!r || !r.result) throw new Error(r?.error?.message || 'sin datos');
  return r.result;
}

// ---------- Fechas y formato ----------
function madrid(ms) {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {
    timeZone: TZ, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  }).formatToParts(new Date(ms)).map(x => [x.type, x.value]));
  return { dia: `${p.year}-${p.month}-${p.day}`, hora: `${p.hour}:${p.minute}` };
}
const euros = c => new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 }).format((Number(c) || 0) / 100);
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const nombreMes = key => MESES[Number(String(key).slice(5, 7)) - 1] || 'el mes';

// «reel_113_notebooklm_tension_paso» → «Tension paso»
function tituloReel(id) {
  const t = String(id).replace(/^reel_\d+_?/, '').replace(/notebooklm_?/g, '').replace(/_v\d+$/, '').replace(/_/g, ' ').trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : 'Reel';
}

// ---------- Datos ----------
async function getDinero() {
  try {
    const token = await idToken();
    const [month, cal] = await Promise.all([callable('adminRevenueMonth', token), callable('adminClientCalendar', token)]);
    const d = {
      at: Date.now(),
      pagan: Number(cal?.paying) || 0,
      prueba: Number(cal?.trialsLive) || 0,
      mesCents: Number(month?.net) || 0,
      pendienteCents: Number(month?.pendingThisMonth) || 0,
      mes: String(month?.month || madrid(Date.now()).dia.slice(0, 7)),
    };
    guardar('dinero', d);
    return d;
  } catch (e) {
    const old = leer('dinero');
    return old ? { ...old, viejo: true } : { error: e.message };
  }
}

async function getReels(now) {
  let posts;
  try {
    const req = new Request(`${COLA}?t=${Math.floor(now / 60000)}`);
    req.timeoutInterval = 20;
    posts = (await req.loadJSON()).posts;
    if (!Array.isArray(posts)) throw new Error('cola rara');
    guardar('cola', posts.filter(p => p.tipo === 'reel').map(p => ({ id: p.id, fecha: p.fecha, estado: p.estado })));
  } catch (e) {
    posts = leer('cola');
    if (!posts) return { error: e.message };
  }
  const hoy = madrid(now);
  const ahora = `${hoy.dia} ${hoy.hora}`;
  const manana = madrid(now + 86400000).dia;
  const reels = posts
    .filter(p => p.tipo === undefined || p.tipo === 'reel')
    .filter(p => VALIDOS.has(p.estado) && typeof p.fecha === 'string')
    .sort((a, b) => a.fecha.localeCompare(b.fecha));
  const deHoy = reels.filter(p => p.fecha.slice(0, 10) === hoy.dia)
    .map(p => ({ hora: p.fecha.slice(11, 16), titulo: tituloReel(p.id), hecho: p.estado === 'publicado' || p.fecha <= ahora }));
  const quedan = deHoy.filter(r => !r.hecho);
  const m = reels.find(p => p.fecha.slice(0, 10) === manana);
  return {
    hoy: deHoy,
    quedan: quedan.length,
    siguiente: quedan[0] || null,
    manana: m ? { hora: m.fecha.slice(11, 16), titulo: tituloReel(m.id) } : null,
  };
}

// ---------- Dibujo ----------
function txt(stack, value, size, color = WHITE, peso = 'medium') {
  const t = stack.addText(String(value));
  t.font = peso === 'bold' ? Font.boldRoundedSystemFont(size) : peso === 'heavy' ? Font.heavyRoundedSystemFont(size) : Font.mediumRoundedSystemFont(size);
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.6;
  return t;
}
const etiqueta = (s, v) => txt(s, v, 11, SOFT, 'bold');

function bloqueDinero(col, d, family) {
  etiqueta(col, 'ALUMNOS DE PAGO');
  if (d.error) {
    txt(col, '—', 34, CASCO, 'heavy');
    txt(col, d.error === 'sin-sesion' ? 'Ábrelo en Scriptable' : 'Sin conexión', 12, SOFT);
    return;
  }
  txt(col, d.pagan, family === 'small' ? 38 : 34, CASCO, 'heavy');
  txt(col, `${euros(d.mesCents)} en ${nombreMes(d.mes)}`, 14, WHITE, 'bold');
  if (family !== 'small') txt(col, `${d.prueba} en prueba`, 12, SOFT);
}

function bloqueReels(col, r) {
  etiqueta(col, 'REELS HOY');
  if (r.error) { txt(col, '—', 34, CASCO, 'heavy'); txt(col, 'Sin conexión', 12, SOFT); return; }
  const fila = col.addStack();
  fila.bottomAlignContent();
  txt(fila, r.quedan, 34, r.quedan ? CASCO : GREEN, 'heavy');
  fila.addSpacer(5);
  const q = fila.addStack(); q.layoutVertically();
  txt(q, r.quedan === 1 ? 'queda' : 'quedan', 13, SOFT);
  q.addSpacer(6);
  if (r.siguiente) {
    txt(col, r.siguiente.titulo, 14, WHITE, 'bold');
    txt(col, `a las ${r.siguiente.hora}`, 12, SOFT);
  } else if (r.manana) {
    txt(col, r.hoy.length ? 'Hoy, todo hecho' : 'Hoy no hay reels', 14, WHITE, 'bold');
    txt(col, `Mañana ${r.manana.hora} · ${r.manana.titulo}`, 12, SOFT);
  } else {
    txt(col, 'Cola vacía', 14, WHITE, 'bold');
    txt(col, 'No hay reels para mañana', 12, SOFT);
  }
}

function separador(row, alto) {
  row.addSpacer(12);
  const l = row.addStack();
  l.size = new Size(1, alto);
  l.backgroundColor = LINE;
  row.addSpacer(12);
}

function build(family, d, r, now) {
  const w = new ListWidget();
  w.url = URL_CIFRAS;
  const prox = r.siguiente ? new Date(`${madrid(now).dia}T${r.siguiente.hora}:00`) : null;
  w.refreshAfterDate = new Date(Math.min(now + 15 * 60000, prox ? prox.getTime() + 60000 : Infinity));

  // Pantalla de bloqueo
  const pagan = d.error ? '—' : d.pagan;
  const sig = r.siguiente ? `${r.siguiente.hora} ${r.siguiente.titulo}` : 'reels hechos';
  if (family === 'accessoryInline') { txt(w, `${pagan} de pago · ${r.quedan ?? '—'} reels`, 13); return w; }
  if (family === 'accessoryCircular') {
    w.addSpacer(); txt(w, pagan, 20, WHITE, 'bold').centerAlignText(); txt(w, 'pago', 10).centerAlignText(); w.addSpacer();
    return w;
  }
  if (family === 'accessoryRectangular') {
    txt(w, `${pagan} de pago`, 15, WHITE, 'bold');
    txt(w, d.error ? 'Sin cifras' : `${euros(d.mesCents)} este mes`, 14);
    txt(w, r.error ? 'Reels: sin conexión' : `Reel ${sig}`, 14);
    return w;
  }

  w.backgroundColor = NAVY;
  w.setPadding(16, 18, 16, 18);

  if (family === 'small') {
    bloqueDinero(w, d, 'small');
    w.addSpacer();
    etiqueta(w, r.quedan ? `REELS HOY · QUEDAN ${r.quedan}` : 'REELS HOY');
    txt(w, r.error ? 'Sin conexión' : r.siguiente ? `${r.siguiente.hora} ${r.siguiente.titulo}` : 'Todo hecho', 13, WHITE, 'bold');
    return w;
  }

  const fila = w.addStack();
  fila.topAlignContent();
  const izq = fila.addStack(); izq.layoutVertically(); izq.url = URL_CIFRAS;
  bloqueDinero(izq, d, family);
  separador(fila, 100);
  const der = fila.addStack(); der.layoutVertically(); der.url = URL_REELS;
  bloqueReels(der, r);
  fila.addSpacer();

  if (family !== 'medium') {
    w.addSpacer(14);
    const l = w.addStack(); l.size = new Size(0, 1); l.backgroundColor = LINE;
    w.addSpacer(12);
    etiqueta(w, 'REELS DE HOY');
    w.addSpacer(4);
    const lista = (r.hoy || []).slice(0, 5);
    if (!lista.length) txt(w, 'Hoy no hay reels en la cola', 13, SOFT);
    for (const x of lista) {
      w.addSpacer(5);
      const f = w.addStack(); f.centerAlignContent();
      const ico = f.addImage(SFSymbol.named(x.hecho ? 'checkmark.circle.fill' : 'circle').image);
      ico.imageSize = new Size(15, 15);
      ico.tintColor = x.hecho ? GREEN : SOFT;
      f.addSpacer(8);
      txt(f, x.hora, 14, x.hecho ? SOFT : WHITE, 'bold');
      f.addSpacer(10);
      txt(f, x.titulo, 14, x.hecho ? SOFT : WHITE);
      f.addSpacer();
    }
    if (r.manana) { w.addSpacer(8); txt(w, `Mañana empieza ${r.manana.hora} · ${r.manana.titulo}`, 12, SOFT); }
    if (!d.error) { w.addSpacer(6); txt(w, `Por cobrar en ${nombreMes(d.mes)}: ${euros(d.pendienteCents)}`, 12, SOFT); }
    w.addSpacer();
  }
  return w;
}

// ---------- Arranque ----------
const now = Date.now();
if (config.runsInWidget) {
  const [d, r] = await Promise.all([getDinero(), getReels(now)]);
  Script.setWidget(build(config.widgetFamily || 'medium', d, r, now));
} else {
  if (!Keychain.contains(KEY)) await login();
  const a = new Alert();
  a.title = 'Hoy en Bombero Flash';
  a.addAction('Ver widget');
  a.addAction('Abrir bomberoflash.es/cifras');
  a.addDestructiveAction('Cerrar sesión');
  a.addCancelAction('Salir');
  const pick = await a.presentSheet();
  if (pick === 0) {
    const [d, r] = await Promise.all([getDinero(), getReels(now)]);
    await build('medium', d, r, now).presentMedium();
  }
  if (pick === 1) Safari.open(URL_CIFRAS);
  if (pick === 2) { if (Keychain.contains(KEY)) Keychain.remove(KEY); for (const n of ['dinero', 'cola']) if (fm.fileExists(cache(n))) fm.remove(cache(n)); }
}
Script.complete();
