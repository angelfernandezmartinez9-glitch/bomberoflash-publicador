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
const CODIGO = 'https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/widget/hoy-bf.js';
const BILLETES = 'billetes-3.jpg'; // detrás de la cifra del dinero
const FONDO = 'montana-1'; // imagen de fondo: montana-mediano-1.jpg, -pequeno-, -grande-. Si cambia, cambia el número
const URL_CIFRAS = 'https://bomberoflash.es/cifras';
const URL_REELS = 'https://angelfernandezmartinez9-glitch.github.io/bomberoflash-publicador/panel/';
const KEY = 'bf_cifras_refresh'; // la misma sesión que el widget «Cifras BF»
const TZ = 'Europe/Madrid';
const VALIDOS = new Set(['publicado', 'pendiente', 'programado_instagram']);

const NEGRO = new Color('#000000');
const CRISTAL = new Color('#071a2c', 0.62);
const GRIS = new Color('#d5e0ea');
const WHITE = new Color('#f7efe6'); // blanco cálido, el de la nieve de la foto
const NUMEROS = 'Futura-Medium'; // letra de las cifras grandes
const REELS = new Color('#b9def2', 0.65); // círculo de reels pendientes, deja ver la montaña
const TINTA = new Color('#12304a'); // letras sobre ese círculo
const ACENTO = new Color('#b9def2'); // horas pendientes y visto
const BILLETE = new Color('#d2dca6'); // el verde claro del papel de los billetes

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
const euros = c => `${String(Math.round((Number(c) || 0) / 100)).replace(/\B(?=(\d{3})+$)/g, '.')} €`;
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const nombreMes = key => MESES[Number(String(key).slice(5, 7)) - 1] || 'el mes';

// «reel_113_notebooklm_tension_paso» → «Tension paso»
function tituloReel(id) {
  const t = String(id).replace(/^reel_\d+_?/, '').replace(/notebooklm_?/g, '').replace(/_v\d+$/, '').replace(/_/g, ' ').trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : 'Reel';
}

// ---------- Datos ----------
// trialsLive contaba como pruebas las ya canceladas que siguen dentro de sus 7 días, y
// «paying» incluye a quien le falló el cobro. Los cobros previstos y fallidos lo aclaran.
function alumnos(cal, now) {
  const ev = Array.isArray(cal?.events) ? cal.events : [];
  const correos = lista => new Set(lista.map(e => e.email)).size;
  const fallidos = Number.isFinite(cal?.pastDue) ? cal.pastDue : correos(ev.filter(e => e.type === 'failed' && e.retryAt));
  return {
    pagan: Math.max(0, (Number(cal?.paying) || 0) - fallidos),
    prueba: correos(ev.filter(e => e.type === 'upcoming' && e.fromTrial && !e.pendingInvoice && e.at > now)),
  };
}

async function getDinero() {
  try {
    const token = await idToken();
    const [month, cal] = await Promise.all([callable('adminRevenueMonth', token), callable('adminClientCalendar', token)]);
    const d = {
      at: Date.now(),
      ...alumnos(cal, Date.now()),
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

// Las fotos se bajan una vez y se guardan. Si falta alguna, ese fondo queda liso.
async function cargarFoto(nombre) {
  const ruta = fm.joinPath(fm.documentsDirectory(), `bf_hoy_${nombre}`);
  try {
    if (!fm.fileExists(ruta)) {
      const req = new Request(CODIGO.replace('hoy-bf.js', nombre));
      req.timeoutInterval = 15;
      const img = await req.loadImage();
      if (req.response.statusCode !== 200) return null;
      fm.writeImage(ruta, img);
    }
    return fm.readImage(ruta);
  } catch (e) { return null; }
}

let billetes = null;
async function cargarFondo(family) {
  if (family.startsWith('accessory')) return null;
  const tamano = { small: 'pequeno', medium: 'mediano' }[family] || 'grande';
  const [fondo, dinero] = await Promise.all([cargarFoto(`${FONDO.replace('-', `-${tamano}-`)}.jpg`), cargarFoto(BILLETES)]);
  billetes = dinero;
  return fondo;
}

// ---------- Dibujo ----------
// Foto de fondo, bloques de cristal oscuro y números grandes en Helvetica Neue.
function txt(stack, value, size, color = WHITE, peso = '') {
  const t = stack.addText(String(value));
  t.font = new Font(`HelveticaNeue${peso ? `-${peso}` : ''}`, size);
  t.textColor = color;
  t.lineLimit = 1;
  t.minimumScaleFactor = 0.5;
  return t;
}

// Medidas del widget según la pantalla: [alto de pantalla, ancho, alto pequeño, alto grande].
function medidas() {
  const s = Device.screenSize();
  const alto = Math.max(s.width, s.height);
  const tabla = [[926, 364, 170, 382], [896, 360, 169, 379], [844, 338, 158, 354], [812, 329, 155, 345], [0, 321, 148, 324]];
  const [, ancho, bajo, grande] = tabla.find(f => alto >= f[0]);
  return { ancho, bajo, grande };
}

function bloque(padre, ancho, alto, fondo, radio = 18) {
  const b = padre.addStack();
  b.size = new Size(ancho, alto);
  b.layoutVertically();
  if (fondo) b.backgroundColor = fondo;
  b.cornerRadius = radio;
  return b;
}
// Una línea que ocupa todo el ancho, pegada a la izquierda o centrada.
function linea(b, value, size, color, peso, centrada = false) {
  const f = b.addStack();
  if (centrada) f.addSpacer();
  txt(f, value, size, color, peso);
  f.addSpacer();
}

// Cifra grande, dibujada como imagen: como texto, el iPhone la encogía porque Futura
// reserva mucho aire por arriba y por abajo. Se recorta ese aire y sale a su tamaño.
// Devuelve el alto que ocupa.
const altoCifra = (texto, size, maximo) => Math.round(tamCifra(texto, size, maximo) * 0.9);
function tamCifra(texto, size, maximo) {
  return Math.min(size, maximo / anchoCifra(texto));
}
const anchoCifra = texto => [...String(texto)].reduce((n, c) => n + (/[.: ]/.test(c) ? 0.3 : 0.6), 0);
function cifra(b, texto, size, color, maximo, centrada = false) {
  const tam = tamCifra(texto, size, maximo);
  const ancho = centrada ? maximo : Math.min(maximo, Math.ceil(anchoCifra(texto) * tam * 1.2));
  const alto = altoCifra(texto, size, maximo);
  const c = new DrawContext();
  c.size = new Size(ancho, alto);
  c.opaque = false;
  c.respectScreenScale = true;
  c.setFont(new Font(NUMEROS, tam));
  c.setTextColor(color);
  if (centrada) c.setTextAlignedCenter(); else c.setTextAlignedLeft();
  // El marco sobra por los lados para que nunca salte de línea.
  c.drawTextInRect(String(texto), new Rect(centrada ? -tam : 0, -0.215 * tam, ancho + 2 * tam, tam * 1.4));
  const f = b.addStack();
  if (centrada) f.addSpacer();
  f.addImage(c.getImage()).imageSize = new Size(ancho, alto);
  f.addSpacer();
}

function notaDinero(d) {
  if (d.error) return d.error === 'sin-sesion' ? 'Ábrelo en Scriptable' : 'Sin conexión';
  return d.viejo ? `Dato de las ${madrid(d.at).hora}` : `${d.prueba} en prueba`;
}

function bloqueAlumnos(padre, d, lado) {
  const b = bloque(padre, lado, lado, null, 0);
  b.url = URL_CIFRAS;
  b.setPadding(6, 6, 6, 0);
  linea(b, 'Alumnos de pago', 13, WHITE, 'Medium');
  const n = d.error ? '–' : d.pagan;
  const hueco = Math.max(2, (lado - 12 - 32 - altoCifra(n, lado * 0.66, lado - 12)) / 2);
  b.addSpacer(hueco);
  cifra(b, n, lado * 0.66, WHITE, lado - 12);
  b.addSpacer(hueco);
  linea(b, notaDinero(d), 13, GRIS);
}

function bloqueMes(padre, d, ancho, alto) {
  const b = bloque(padre, ancho, alto, CRISTAL);
  if (billetes) b.backgroundImage = billetes;
  b.url = URL_CIFRAS;
  b.setPadding(8, 13, 7, 13);
  const mes = nombreMes(d.mes || madrid(Date.now()).dia);
  linea(b, mes.charAt(0).toUpperCase() + mes.slice(1), 12, GRIS);
  b.addSpacer(Math.max(2, alto - 15 - 15 - altoCifra('0', alto * 0.47, ancho)));
  cifra(b, d.error ? '–' : euros(d.mesCents), alto * 0.47, BILLETE, ancho - 26);
}

// Círculo de color: reels que quedan hoy. Con todo publicado, un visto.
function circuloReels(padre, r, lado) {
  const hecho = !r.error && !r.quedan;
  const b = bloque(padre, lado, lado, hecho ? CRISTAL : REELS, lado / 2);
  b.url = URL_REELS;
  b.addSpacer(Math.max(2, (lado - 14 - (hecho ? lado * 0.32 : altoCifra('0', lado * 0.5, lado))) / 2));
  if (hecho) {
    const f = b.addStack();
    f.addSpacer();
    const i = f.addImage(SFSymbol.named('checkmark').image);
    i.imageSize = new Size(lado * 0.32, lado * 0.32);
    i.tintColor = ACENTO;
    f.addSpacer();
  } else {
    cifra(b, r.error ? '–' : r.quedan, lado * 0.5, TINTA, lado * 0.7, true);
  }
  linea(b, 'reels', 11, hecho ? GRIS : TINTA, '', true);
}

function bloqueSiguiente(padre, r, ancho, alto) {
  const b = bloque(padre, ancho, alto, CRISTAL);
  b.url = URL_REELS;
  b.setPadding(6, 12, 6, 10);
  const x = r.siguiente || r.manana;
  linea(b, r.error ? 'Reels' : r.siguiente ? 'Hoy' : 'Mañana', 11, GRIS);
  const hueco = Math.max(0, (alto - 12 - 27 - altoCifra('0', alto * 0.37, ancho)) / 2);
  b.addSpacer(hueco);
  cifra(b, r.error || !x ? '–' : x.hora, alto * 0.37, WHITE, ancho - 22);
  b.addSpacer(hueco);
  linea(b, r.error ? 'Sin conexión' : x ? x.titulo : 'Cola vacía', 11, WHITE, 'Medium');
}

function listaReels(padre, r, ancho, alto) {
  const b = bloque(padre, ancho, alto, CRISTAL);
  b.url = URL_REELS;
  b.setPadding(13, 14, 13, 14);
  const filas = (r.hoy || []).slice(-6);
  linea(b, r.error ? 'Reels: sin conexión' : filas.length ? 'Reels de hoy' : 'Hoy no hay reels', 13, WHITE, 'Medium');
  for (const x of filas) {
    b.addSpacer(7);
    const f = b.addStack();
    f.centerAlignContent();
    const h = f.addStack();
    h.size = new Size(48, 17);
    txt(h, x.hora, 14, x.hecho ? GRIS : ACENTO);
    h.addSpacer();
    txt(f, x.titulo, 14, x.hecho ? GRIS : WHITE);
    f.addSpacer();
    if (x.hecho) {
      const i = f.addImage(SFSymbol.named('checkmark').image);
      i.imageSize = new Size(11, 11);
      i.tintColor = GRIS;
    }
  }
  b.addSpacer();
}

function build(family, d, r, now, fondo) {
  const w = new ListWidget();
  w.url = URL_CIFRAS;
  w.refreshAfterDate = new Date(now + 15 * 60000);

  // Pantalla de bloqueo
  const pagan = d.error ? '–' : d.pagan;
  if (family === 'accessoryInline') { txt(w, `${pagan} de pago · ${r.quedan ?? '–'} reels`, 13); return w; }
  if (family === 'accessoryCircular') {
    w.addSpacer(); txt(w, pagan, 24, WHITE, 'Medium').centerAlignText(); txt(w, 'pago', 10).centerAlignText(); w.addSpacer();
    return w;
  }
  if (family === 'accessoryRectangular') {
    txt(w, `${pagan} de pago`, 16, WHITE, 'Bold');
    txt(w, d.error ? notaDinero(d) : `${euros(d.mesCents)} este mes`, 14);
    txt(w, r.error ? 'Reels: sin conexión' : r.siguiente ? `Reel ${r.siguiente.hora} ${r.siguiente.titulo}` : 'Reels hechos', 14);
    return w;
  }

  w.backgroundColor = NEGRO;
  if (fondo) w.backgroundImage = fondo;
  w.setPadding(0, 0, 0, 0);
  const m = medidas();
  const P = 10; // margen
  const G = 8; // hueco entre bloques
  const lado = m.bajo - 2 * P;
  const medio = (lado - G) / 2;

  if (family === 'small') {
    const arriba = w.addStack();
    arriba.size = new Size(lado, lado - 48 - G);
    arriba.centerAlignContent();
    const n = bloque(arriba, lado - 52 - 8, lado - 48 - G, null, 0);
    n.url = URL_CIFRAS;
    n.setPadding(0, 4, 0, 0);
    cifra(n, pagan, 56, WHITE, lado - 52 - 12);
    n.addSpacer(2);
    linea(n, 'de pago', 12, GRIS);
    n.addSpacer();
    arriba.addSpacer();
    circuloReels(arriba, r, 52);
    w.addSpacer(G);
    const b = bloque(w, lado, 48, CRISTAL, 16);
    if (billetes) b.backgroundImage = billetes;
    b.setPadding(0, 12, 0, 12);
    b.addSpacer();
    if (d.error) linea(b, notaDinero(d), 13, BILLETE); else cifra(b, euros(d.mesCents), 26, BILLETE, lado - 24);
    b.addSpacer();
    return w;
  }

  const dcha = m.ancho - 2 * P - lado - G;
  const fila = w.addStack();
  bloqueAlumnos(fila, d, lado);
  fila.addSpacer(G);
  const col = fila.addStack();
  col.layoutVertically();
  bloqueMes(col, d, dcha, medio);
  col.addSpacer(G);
  const abajo = col.addStack();
  circuloReels(abajo, r, medio);
  abajo.addSpacer(G);
  bloqueSiguiente(abajo, r, dcha - medio - G, medio);

  if (family !== 'medium') {
    w.addSpacer(G);
    listaReels(w, r, m.ancho - 2 * P, m.grande - 2 * P - lado - G);
  }
  return w;
}

// ---------- Actualizar ----------
// Solo cuando tú lo pulsas en el menú: nunca se cambia solo.
async function actualizar() {
  const a = new Alert();
  a.addAction('Vale');
  try {
    const req = new Request(`${CODIGO}?t=${Date.now()}`);
    const nuevo = await req.loadString();
    if (req.response.statusCode !== 200 || !nuevo.startsWith('// Widget «Hoy en Bombero Flash»')) throw new Error('descarga rara');
    const ruta = module.filename;
    const f = ruta.includes('Mobile Documents') ? FileManager.iCloud() : FileManager.local();
    f.writeString(ruta, nuevo);
    a.title = 'Actualizado';
    a.message = 'Cierra el script y vuelve a abrirlo.';
  } catch (e) {
    a.title = 'No se pudo actualizar';
    a.message = 'Prueba otra vez con conexión.';
  }
  await a.presentAlert();
}

// ---------- Arranque ----------
const now = Date.now();
if (config.runsInWidget) {
  const family = config.widgetFamily || 'medium';
  const [d, r, fondo] = await Promise.all([getDinero(), getReels(now), cargarFondo(family)]);
  Script.setWidget(build(family, d, r, now, fondo));
} else {
  if (!Keychain.contains(KEY)) await login();
  const a = new Alert();
  a.title = 'Hoy en Bombero Flash';
  a.addAction('Ver widget');
  a.addAction('Abrir bomberoflash.es/cifras');
  a.addAction('Actualizar el diseño');
  a.addDestructiveAction('Cerrar sesión');
  a.addCancelAction('Salir');
  const pick = await a.presentSheet();
  if (pick === 0) {
    const [d, r, fondo] = await Promise.all([getDinero(), getReels(now), cargarFondo('medium')]);
    await build('medium', d, r, now, fondo).presentMedium();
  }
  if (pick === 1) Safari.open(URL_CIFRAS);
  if (pick === 2) await actualizar();
  if (pick === 3) { if (Keychain.contains(KEY)) Keychain.remove(KEY); for (const n of ['dinero', 'cola']) if (fm.fileExists(cache(n))) fm.remove(cache(n)); }
}
Script.complete();
