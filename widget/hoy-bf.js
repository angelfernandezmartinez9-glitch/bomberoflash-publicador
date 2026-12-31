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
const BILLETES = 'billetes-4.jpg'; // detrás de la cifra del dinero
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
    // Igual que «Pagando ahora» en Administración (31-12-2026): sin cobros fallidos;
    // quien pidió la baja pero tiene el periodo pagado sí cuenta.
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

// Cifras grandes: se dibujan con sus trazos (letra Jost, licencia libre OFL) en vez de con
// una letra del iPhone. Así el tamaño es exacto y nada se encoge ni se corta.
// Cada signo: [avance, borde izquierdo, borde derecho, desplazamiento, trazo], en milésimas.
const TRAZOS = {
  '0': [625, 40, 585, 0, 'M156 350Q156 406 167 453Q178 500 198 534Q219 568 248 586Q277 605 313 605Q349 605 378 586Q406 568 426 534Q447 500 458 453Q469 406 469 350Q469 294 458 247Q447 200 426 166Q406 132 378 114Q349 95 313 95Q277 95 248 114Q219 132 198 166Q178 200 167 247Q156 294 156 350ZM40 350Q40 241 74 160Q109 79 170 34Q232 -11 313 -11Q395 -11 456 34Q517 79 551 160Q585 241 585 350Q585 459 551 540Q517 621 456 666Q395 711 313 711Q232 711 170 666Q109 621 74 540Q40 459 40 350Z'],
  '1': [474, 75, 354, 0, 'M75 536L238 581L238 0L354 0L354 711L75 648Z'],
  '2': [604, 20, 554, 0, 'M20 0L554 0L554 110L251 110L449 305Q492 345 519 396Q546 447 546 502Q546 537 531 574Q516 611 486 642Q457 673 412 692Q367 712 306 712Q227 712 171 678Q115 645 86 586Q58 528 58 453L175 453Q175 499 190 534Q206 569 235 588Q264 606 304 606Q333 606 355 596Q377 587 392 571Q408 555 416 536Q423 516 423 496Q423 468 414 443Q405 418 387 393Q369 368 344 341Z'],
  '3': [576, 55, 537, 0, 'M262 343Q336 343 394 365Q451 387 484 428Q517 469 517 522Q517 574 492 616Q466 659 418 685Q370 711 302 711Q238 711 189 686Q140 660 112 616Q85 572 85 514L196 514Q196 556 227 584Q258 611 303 611Q335 611 356 599Q377 587 388 566Q398 544 398 516Q398 494 388 474Q379 454 362 438Q344 423 319 414Q294 406 262 406ZM297 -12Q369 -12 423 13Q477 38 507 83Q537 128 537 188Q537 240 516 278Q495 315 458 339Q420 363 370 374Q320 385 262 385L262 318Q298 318 326 310Q355 302 376 287Q396 272 407 250Q418 228 418 200Q418 165 404 140Q389 116 362 103Q335 90 299 90Q264 90 236 104Q207 117 190 142Q174 167 174 200L55 200Q55 157 72 118Q89 80 120 50Q152 21 196 4Q241 -12 297 -12Z'],
  '4': [629, 18, 594, 0, 'M18 134L594 134L594 236L451 236L434 228L191 228L371 489L371 187L363 176L363 0L484 0L484 700L413 700Z'],
  '5': [597, 35, 557, 0, 'M557 228Q557 299 528 351Q500 403 452 432Q404 461 346 461Q317 461 289 455Q261 449 235 436L279 596L550 596L550 700L190 700L95 315Q131 337 162 349Q192 361 222 366Q251 370 282 370Q322 370 356 354Q390 338 410 308Q430 278 430 235Q430 193 412 162Q395 132 362 116Q329 99 282 99Q249 99 216 112Q182 126 154 148Q126 171 105 199L35 113Q62 80 98 52Q134 23 184 6Q233 -11 297 -11Q348 -11 394 4Q440 18 477 48Q514 77 536 122Q557 167 557 228Z'],
  '6': [614, 50, 564, 0, 'M166 236Q166 279 184 312Q203 346 235 364Q267 383 307 383Q347 383 379 364Q411 346 430 312Q448 279 448 236Q448 193 430 161Q411 129 379 110Q347 92 307 92Q267 92 235 110Q203 129 184 161Q166 193 166 236ZM331 699L109 401Q83 368 66 326Q50 285 50 236Q50 159 84 103Q119 47 177 18Q235 -12 307 -12Q379 -12 437 18Q495 47 530 103Q564 159 564 236Q564 286 546 328Q529 370 500 400Q470 431 432 448Q394 464 353 464Q317 464 291 456Q265 447 242 421L259 424L481 699Z'],
  '7': [556, 30, 553, 0, 'M30 589L377 589L90 0L216 0L553 700L30 700Z'],
  '8': [579, 54, 525, 0, 'M79 531Q79 487 96 454Q112 420 141 397Q170 374 208 362Q246 350 289 350Q332 350 370 362Q409 374 438 397Q467 420 484 454Q500 487 500 531Q500 585 472 626Q443 666 396 690Q348 713 289 713Q231 713 183 690Q135 666 107 626Q79 585 79 531ZM191 519Q191 548 204 571Q216 594 238 606Q261 619 289 619Q319 619 340 606Q362 594 375 571Q388 548 388 519Q388 489 374 467Q361 445 338 432Q316 420 289 420Q263 420 240 432Q218 445 204 467Q191 489 191 519ZM54 190Q54 146 72 110Q91 73 124 46Q156 18 198 3Q241 -12 289 -12Q338 -12 380 3Q423 18 456 46Q488 73 506 110Q525 146 525 190Q525 241 505 279Q485 317 451 342Q417 368 374 380Q332 393 289 393Q246 393 204 380Q162 368 128 342Q94 317 74 279Q54 241 54 190ZM170 206Q170 239 186 266Q203 293 230 308Q258 324 289 324Q321 324 348 308Q375 293 392 266Q409 239 409 206Q409 168 392 142Q375 116 348 102Q321 88 289 88Q258 88 230 102Q203 116 186 142Q170 168 170 206Z'],
  '9': [614, 50, 564, 0, 'M448 464Q448 421 430 388Q411 355 379 336Q347 317 307 317Q267 317 235 336Q203 355 184 388Q166 421 166 464Q166 507 184 540Q203 572 235 590Q267 609 307 609Q347 609 379 590Q411 572 430 540Q448 507 448 464ZM282 1L505 299Q530 333 547 374Q564 415 564 464Q564 542 530 598Q495 653 437 683Q379 713 307 713Q235 713 177 683Q119 653 84 598Q50 542 50 464Q50 414 67 372Q84 330 114 300Q144 269 182 253Q219 237 261 237Q296 237 322 245Q349 253 372 279L354 276L132 1Z'],
  '.': [230, 45, 186, -39, 'M84 51Q84 23 104 2Q125 -19 155 -19Q185 -19 205 2Q225 23 225 51Q225 80 205 100Q185 121 155 121Q125 121 104 100Q84 80 84 51Z'],
  ':': [230, 45, 186, -39, 'M84 51Q84 23 104 2Q125 -19 155 -19Q185 -19 205 2Q225 23 225 51Q225 80 205 100Q185 121 155 121Q125 121 104 100Q84 80 84 51ZM84 429Q84 401 104 380Q125 359 155 359Q185 359 205 380Q225 401 225 429Q225 458 205 478Q185 499 155 499Q125 499 104 478Q84 458 84 429Z'],
  '€': [610, 25, 538, 0, 'M31 397L528 397L528 459L31 459ZM25 272L504 272L504 335L25 335ZM193 350Q193 430 218 488Q242 546 286 578Q330 610 388 610Q474 610 538 548L538 673Q504 693 466 704Q429 714 388 714Q320 714 264 687Q208 660 167 610Q126 561 104 494Q83 428 83 350Q83 245 122 163Q160 81 228 34Q297 -14 388 -14Q429 -14 466 -3Q504 8 538 27L538 152Q474 90 388 90Q330 90 286 122Q242 154 218 213Q193 272 193 350Z'],
  '–': [758, 70, 685, 0, 'M70 189L685 189L685 286L70 286Z'],
  ' ': [150, 0, 150, 0, ''],
};
// Medidas de una cifra con dígitos de `alto` puntos, reducida si pasa de `maximo` de ancho.
function medirCifra(texto, alto, maximo) {
  const signos = [...String(texto)].map(c => TRAZOS[c]).filter(Boolean);
  const ultimo = signos[signos.length - 1];
  const total = signos.reduce((n, t) => n + t[0], 0) - signos[0][1] - (ultimo[0] - ultimo[2]);
  const em = Math.min(alto / 0.71, (maximo - 2) / total * 1000);
  return { signos, em, ancho: Math.ceil(total * em / 1000) + 2, alto: Math.ceil(em * 0.735) + 2 };
}
function cifra(b, texto, altoDigito, color, maximo, centrada = false) {
  const { signos, em, ancho, alto } = medirCifra(texto, altoDigito, maximo);
  const c = new DrawContext();
  c.size = new Size(ancho, alto);
  c.opaque = false;
  c.respectScreenScale = true;
  c.setFillColor(color);
  let x = -signos[0][1];
  for (const [avance, , , mover, trazo] of signos) {
    const punto = (px, py) => new Point(1 + (x + mover + px) * em / 1000, 1 + (715 - py) * em / 1000);
    const camino = new Path();
    for (const [, tipo, datos] of trazo.matchAll(/([MLQCZ])([^MLQCZ]*)/g)) {
      const n = datos.split(' ').map(Number);
      if (tipo === 'M') camino.move(punto(n[0], n[1]));
      else if (tipo === 'L') camino.addLine(punto(n[0], n[1]));
      else if (tipo === 'Q') camino.addQuadCurve(punto(n[2], n[3]), punto(n[0], n[1]));
      else if (tipo === 'C') camino.addCurve(punto(n[4], n[5]), punto(n[0], n[1]), punto(n[2], n[3]));
      else camino.closeSubpath();
    }
    if (trazo) { c.addPath(camino); c.fillPath(); }
    x += avance;
  }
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
  const hueco = Math.max(2, (lado - 12 - 32 - medirCifra(n, lado * 0.5, lado - 12).alto) / 2);
  b.addSpacer(hueco);
  cifra(b, n, lado * 0.5, WHITE, lado - 12);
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
  // La cifra acaba antes de los billetes, para no pisarlos.
  const cobrado = d.error ? '–' : euros(d.mesCents);
  const hueco = Math.max(2, (alto - 15 - 15 - medirCifra(cobrado, alto * 0.33, ancho * 0.56).alto) / 2);
  b.addSpacer(hueco);
  cifra(b, cobrado, alto * 0.33, BILLETE, ancho * 0.56);
  b.addSpacer(hueco);
}

// Círculo de color: reels que quedan hoy. Con todo publicado, un visto.
function circuloReels(padre, r, lado) {
  const hecho = !r.error && !r.quedan;
  const b = bloque(padre, lado, lado, hecho ? CRISTAL : REELS, lado / 2);
  b.url = URL_REELS;
  const aire = Math.max(2, (lado - 16 - (hecho ? lado * 0.32 : medirCifra('0', lado * 0.36, lado).alto)) / 2);
  b.addSpacer(aire);
  if (hecho) {
    const f = b.addStack();
    f.addSpacer();
    const i = f.addImage(SFSymbol.named('checkmark').image);
    i.imageSize = new Size(lado * 0.32, lado * 0.32);
    i.tintColor = ACENTO;
    f.addSpacer();
  } else {
    cifra(b, r.error ? '–' : r.quedan, lado * 0.36, TINTA, lado * 0.7, true);
  }
  b.addSpacer(2);
  linea(b, 'reels', 11, hecho ? GRIS : TINTA, '', true);
  b.addSpacer(aire);
}

function bloqueSiguiente(padre, r, ancho, alto) {
  const b = bloque(padre, ancho, alto, CRISTAL);
  b.url = URL_REELS;
  b.setPadding(6, 12, 6, 10);
  const x = r.siguiente || r.manana;
  linea(b, r.error ? 'Reels' : r.siguiente ? 'Hoy' : 'Mañana', 11, GRIS);
  const hueco = Math.max(0, (alto - 12 - 27 - medirCifra('0', alto * 0.28, ancho).alto) / 2);
  b.addSpacer(hueco);
  cifra(b, r.error || !x ? '–' : x.hora, alto * 0.28, WHITE, ancho - 22);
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
    n.addSpacer(4);
    cifra(n, pagan, 42, WHITE, lado - 52 - 12);
    n.addSpacer(3);
    linea(n, 'de pago', 12, GRIS);
    n.addSpacer();
    arriba.addSpacer();
    circuloReels(arriba, r, 52);
    w.addSpacer(G);
    const b = bloque(w, lado, 48, CRISTAL, 16);
    if (billetes) b.backgroundImage = billetes;
    b.setPadding(0, 12, 0, 12);
    b.addSpacer();
    if (d.error) linea(b, notaDinero(d), 13, BILLETE); else cifra(b, euros(d.mesCents), 19, BILLETE, lado * 0.56);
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
