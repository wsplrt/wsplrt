#!/usr/bin/env node
'use strict';
/**
 * screen-tunnel — демка экрана по ссылке.
 *
 * Один процесс, ноль зависимостей (только Node >= 18):
 *   1. HTTP + WebSocket сервер на Node stdlib (свой RFC6455, без `ws`).
 *   2. Автоматически качает cloudflared (если нет) и поднимает
 *      Cloudflare Quick Tunnel -> https://*.trycloudflare.com
 *   3. Опционально (--tls): прямой HTTPS-сервер на белом IP без Cloudflare —
 *      самоподписанный сертификат генерируется на лету (чистый crypto + DER).
 *      Через него нет релейной задержки trycloudflare: MJPEG/звук идут
 *      напрямую по TCP, WebRTC — напрямую по UDP (hole punching по ICE).
 *   4. Хост стримит экран и звук (MJPEG+MediaRecorder через WS + опционально WebRTC),
 *      сервер раздаёт кадры/чанки зрителям с учётом backpressure.
 *
 * Бинарный протокол WS от хоста: 1-й байт 0x01 = видео-кадр JPEG, 0x02 = аудио-чанк.
 * Запуск:  node server.js [--no-tunnel] [--tls --public-ip 203.0.113.7] ...
 */
const http = require('node:http');
const https = require('node:https');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawn, spawnSync } = require('node:child_process');
const { pipeline } = require('node:stream/promises');

const ROOT = __dirname;
// В собранном бинарнике (pkg) __dirname — виртуальный снапшот, писать туда нельзя:
// cloudflared кладём рядом с исполняемым файлом.
const WRITABLE_ROOT = process.pkg ? path.dirname(process.execPath) : ROOT;
const BIN_DIR = path.join(WRITABLE_ROOT, 'bin');
// Страницу встраиваем в бинарник при сборке (scripts/embed-index.js) — pkg-снапшот ассетов капризен.
// В dev-режиме (плейсхолдер не заменён) просто читаем файл рядом.
const EMBEDDED_INDEX_B64 = '__SCREEN_TUNNEL_INDEX_B64__';
const INDEX_HTML = EMBEDDED_INDEX_B64.length > 100 && !EMBEDDED_INDEX_B64.startsWith('__SCREEN')
  ? Buffer.from(EMBEDDED_INDEX_B64, 'base64')
  : fs.readFileSync(path.join(ROOT, 'public', 'index.html'));
const INDEX_HTML_STR = INDEX_HTML.toString('utf8');
const WS_GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';
const MAX_PAYLOAD = 8 * 1024 * 1024;      // кадр 2560px JPEG может весить пару МБ
const VIEWER_HIGH_WATER = 2 << 20;        // дропаем кадры медленным зрителям
const MAX_VIEWERS = Math.max(1, Math.min(12, Number(process.env.MAX_VIEWERS) || 3));
const MAX_WS_CONNECTIONS = MAX_VIEWERS + 1;
const CHAT_MAX_MEDIA = 512 * 1024;         // ограничиваем GIF/стикеры, чтобы чат не забил аплоад

// ------------------------------------------------------------------ конфиг
function parseArgs(argv) {
  const cfg = {
    port: Number(process.env.PORT) || 8787,
    host: null,                            // null = авто (туннель -> 127.0.0.1)
    tunnel: true,
    open: true,
    auth: true,
    token: process.env.SHARE_TOKEN || null,
    tunnelToken: process.env.CLOUDFLARE_TUNNEL_TOKEN || null,
    publicUrl: process.env.PUBLIC_URL || null,
    publicIp: process.env.PUBLIC_IP || null,
    tls: false,
    tlsPort: Number(process.env.TLS_PORT) || 8443,
    tunnelProtocol: process.env.TUNNEL_PROTOCOL || 'http2',
    bin: process.env.CLOUDFLARED_BIN || null,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    switch (a) {
      case '--port': cfg.port = Number(next()); break;
      case '--host': cfg.host = next(); break;
      case '--no-tunnel': cfg.tunnel = false; break;
      case '--tunnel': cfg.tunnel = true; break;
      case '--no-open': cfg.open = false; break;
      case '--open': cfg.open = true; break;
      case '--no-auth': cfg.auth = false; break;
      case '--tls': cfg.tls = true; break;
      case '--tls-port': cfg.tlsPort = Number(next()); break;
      case '--tunnel-protocol': cfg.tunnelProtocol = next(); break;
      case '--public-ip': cfg.publicIp = next(); break;
      case '--token': cfg.token = next(); break;
      case '--tunnel-token': cfg.tunnelToken = next(); break;
      case '--public-url': cfg.publicUrl = next(); break;
      case '--bin': cfg.bin = next(); break;
      case '-h': case '--help':
        console.log(`screen-tunnel — демка экрана по Cloudflare-туннелю / прямому IP

  node server.js [опции]
    --port N             порт HTTP сервера (default 8787, если занят -> +1)
    --host H             адрес бинда (default: 127.0.0.1 с туннелем, 0.0.0.0 без)
    --no-tunnel          без туннеля (только localhost/LAN/прямой IP)
    --no-open            не открывать браузер хоста автоматически
    --no-auth            без токена (ссылка открыта всем, кто знает URL)
    --tls                поднять прямой HTTPS на --tls-port (самоподписанный серт)
    --tls-port N         порт прямого HTTPS (default 8443) — пробрось его на роутере
    --public-ip IP       твой белый IP: печатать прямую ссылку + серт с SAN=IP
    --tunnel-protocol P  http2 (по умолчанию, TCP) или quic (UDP)
    --token X            свой токен доступа (?k=X)
    --tunnel-token X     именованный туннель Cloudflare (run --token)
    --public-url U       публичный URL для именованного туннеля
    --bin PATH           путь к cloudflared вручную
  env: PORT, TLS_PORT, PUBLIC_IP, SHARE_TOKEN, CLOUDFLARE_TUNNEL_TOKEN, PUBLIC_URL, CLOUDFLARED_BIN

  Белый IP без Cloudflare (самое быстрое):
    node server.js --no-tunnel --tls --public-ip 203.0.113.7
    роутер: пробросить TCP 8443 -> этот ПК. Кент открывает https://IP:8443/?k=...`);
        process.exit(0);
      default:
        console.error(`Неизвестный флаг: ${a} (см. --help)`); process.exit(2);
    }
  }
  if (cfg.tunnelToken) cfg.tunnel = true;
  if (!cfg.host) cfg.host = (cfg.tunnel || cfg.tls) ? '127.0.0.1' : '0.0.0.0';
  if (cfg.auth && !cfg.token) cfg.token = crypto.randomBytes(9).toString('base64url');
  return cfg;
}
const cfg = parseArgs(process.argv.slice(2));
const tokenOk = (k) => !cfg.auth || (typeof k === 'string' && k.length === cfg.token.length &&
  crypto.timingSafeEqual(Buffer.from(k), Buffer.from(cfg.token)));

// ------------------------------------------------- самоподписанный сертификат
// Минимальный DER-кодировщик + RSA-подпись: ноль зависимостей, работает везде,
// включая Windows без openssl. SAN = IP (или DNS для localhost).
function generateSelfSignedCert(hostname, isIp) {
  const derLen = (len) => {
    if (len < 128) return Buffer.from([len]);
    const bytes = [];
    let v = len;
    while (v > 0) { bytes.unshift(v & 0xff); v >>= 8; }
    return Buffer.from([0x80 | bytes.length, ...bytes]);
  };
  const tlv = (tag, content) => Buffer.concat([Buffer.from([tag]), derLen(content.length), content]);
  const seq = (...parts) => tlv(0x30, Buffer.concat(parts));
  const set = (...parts) => tlv(0x31, Buffer.concat(parts));
  const oid = (arcs) => {
    const out = [arcs[0] * 40 + arcs[1]];
    for (let i = 2; i < arcs.length; i++) {
      let v = arcs[i];
      const stack = [v & 0x7f];
      v >>= 7;
      while (v > 0) { stack.unshift((v & 0x7f) | 0x80); v >>= 7; }
      out.push(...stack);
    }
    return tlv(0x06, Buffer.from(out));
  };
  const integer = (buf) => {
    let b = Buffer.from(buf);
    if (b[0] & 0x80) b = Buffer.concat([Buffer.from([0]), b]);
    return tlv(0x02, b);
  };
  const utf8 = (s) => tlv(0x0c, Buffer.from(s, 'utf8'));
  const utcTime = (d) => {
    const p = (n) => String(n).padStart(2, '0');
    const s = `${p(d.getUTCFullYear() % 100)}${p(d.getUTCMonth() + 1)}${p(d.getUTCDate())}` +
      `${p(d.getUTCHours())}${p(d.getUTCMinutes())}${p(d.getUTCSeconds())}Z`;
    return tlv(0x17, Buffer.from(s, 'ascii'));
  };
  const bitString = (buf) => tlv(0x03, Buffer.concat([Buffer.from([0]), buf]));
  const octetString = (buf) => tlv(0x04, buf);
  const sha256WithRsa = seq(oid([1, 2, 840, 113549, 1, 1, 11]), Buffer.from([0x05, 0x00]));
  const name = (cn) => seq(set(seq(oid([2, 5, 4, 3]), utf8(cn))));

  const { publicKey, privateKey } = crypto.generateKeyPairSync('rsa', { modulusLength: 2048 });
  const spki = publicKey.export({ format: 'der', type: 'spki' });
  const day = 86400000;
  const sanValue = isIp
    ? seq(tlv(0x87, Buffer.from(hostname.split('.').map(Number))))   // [7] iPAddress, implicit
    : seq(tlv(0x82, Buffer.from(hostname, 'ascii')));                // [2] dNSName, implicit
  const extensions = seq(
    seq(oid([2, 5, 29, 17]), octetString(sanValue)),                              // SAN
    seq(oid([2, 5, 29, 19]), octetString(seq(tlv(0x01, Buffer.from([0xff])))))    // basicConstraints CA:true
  );
  const tbs = seq(
    tlv(0xa0, integer(Buffer.from([2]))),                         // version v3
    integer(crypto.randomBytes(8)),                               // serial
    sha256WithRsa,
    name(hostname),                                               // issuer
    seq(utcTime(new Date(Date.now() - day)), utcTime(new Date(Date.now() + 365 * day))),
    name(hostname),                                               // subject
    spki,
    tlv(0xa3, extensions)                                         // [3] extensions
  );
  const signature = crypto.createSign('RSA-SHA256').update(tbs).sign(privateKey);
  const certDer = seq(tbs, sha256WithRsa, bitString(signature));
  const toPem = (label, der) =>
    `-----BEGIN ${label}-----\n${der.toString('base64').replace(/.{1,64}/g, '$&\n')}-----END ${label}-----\n`;
  return {
    cert: toPem('CERTIFICATE', certDer),
    key: privateKey.export({ format: 'pem', type: 'pkcs8' }),
  };
}

// Автоопределение публичного IP (чтобы не вводить руками) + детект серого/CGNAT адреса
async function detectPublicIp() {
  const urls = ['https://api.ipify.org', 'https://ifconfig.me/ip', 'https://icanhazip.com'];
  const tries = urls.map(async (u) => {
    const r = await fetch(u, { signal: AbortSignal.timeout(4000) });
    const body = (await r.text()).trim();
    if (!/^\d{1,3}(\.\d{1,3}){3}$/.test(body)) throw new Error('bad ip');
    return body;
  });
  try { return await Promise.any(tries); } catch { return null; }
}
function isPrivateOrCgnat(ip) {
  const [a, b] = ip.split('.').map(Number);
  return a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) ||
    (a === 100 && b >= 64 && b <= 127) || a === 127 || a === 0;
}

// ------------------------------------------------------- WebSocket (RFC6455)
function encodeFrame(opcode, payload) {
  const len = payload.length;
  let header;
  if (len < 126) { header = Buffer.from([0x80 | opcode, len]); }
  else if (len < 65536) {
    header = Buffer.alloc(4); header[0] = 0x80 | opcode; header[1] = 126;
    header.writeUInt16BE(len, 2);
  } else {
    header = Buffer.alloc(10); header[0] = 0x80 | opcode; header[1] = 127;
    header.writeBigUInt64BE(BigInt(len), 2);
  }
  return Buffer.concat([header, payload]);
}

class WSConn {
  constructor(socket, onMessage, onClose) {
    this.socket = socket;
    this.onMessage = onMessage;
    this.onClose = onClose;
    this.buf = Buffer.alloc(0);
    this.fragOp = 0; this.fragChunks = []; this.fragLen = 0;
    this.dead = false;
    socket.on('data', (c) => this.feed(c));
    socket.on('close', () => this.fail());
    socket.on('error', () => this.fail());
  }
  fail() { if (!this.dead) { this.dead = true; try { this.onClose(); } catch {} } }
  close() { this.dead = true; try { this.socket.destroy(); } catch {} }
  feed(chunk) {
    this.buf = this.buf.length ? Buffer.concat([this.buf, chunk]) : chunk;
    for (;;) {
      const b = this.buf;
      if (b.length < 2) return;
      const fin = b[0] & 0x80, op = b[0] & 0x0f;
      const masked = b[1] & 0x80;
      let len = b[1] & 0x7f, off = 2;
      if (len === 126) { if (b.length < 4) return; len = b.readUInt16BE(2); off = 4; }
      else if (len === 127) { if (b.length < 10) return; len = Number(b.readBigUInt64BE(2)); off = 10; }
      if (len > MAX_PAYLOAD) return this.close();
      let mask = null;
      if (masked) { if (b.length < off + 4) return; mask = b.subarray(off, off + 4); off += 4; }
      if (b.length < off + len) return;                       // ждём остаток кадра
      let payload = b.subarray(off, off + len);
      this.buf = b.subarray(off + len);
      if (mask) {                                             // браузерные кадры маскированы
        payload = Buffer.from(payload);
        for (let i = 0; i < payload.length; i++) payload[i] ^= mask[i & 3];
      }
      if (op === 0x8) { this.sendFrame(0x8, Buffer.alloc(0)); return this.close(); }
      if (op === 0x9) { this.sendFrame(0xA, payload); continue; }   // ping -> pong
      if (op === 0xA) continue;                                       // pong
      if (op === 0x0) {                                               // continuation
        this.fragChunks.push(payload); this.fragLen += payload.length;
        if (this.fragLen > MAX_PAYLOAD) return this.close();
      } else { this.fragOp = op; this.fragChunks = [payload]; this.fragLen = payload.length; }
      if (fin) {
        const full = this.fragChunks.length === 1 ? this.fragChunks[0] : Buffer.concat(this.fragChunks);
        const opcode = this.fragOp;
        this.fragChunks = []; this.fragLen = 0; this.fragOp = 0;
        try { this.onMessage(opcode, full); } catch { return this.close(); }
      }
    }
  }
  sendFrame(opcode, payload) {
    if (this.dead || this.socket.destroyed) return false;
    try { this.socket.write(encodeFrame(opcode, payload)); return true; } catch { return false; }
  }
  sendBuffer(buf) {  // уже готовый кадр — один Buffer на всех зрителей
    if (this.dead || this.socket.destroyed) return false;
    try { this.socket.write(buf); return true; } catch { return false; }
  }
  sendText(str) { return this.sendFrame(0x1, Buffer.from(str)); }
  sendJson(obj) { return this.sendText(JSON.stringify(obj)); }
}

// ------------------------------------------------------------------- сервер
let hostClient = null;
const viewers = new Set();
const wsPeers = new Set();
const ipWindows = new Map();
let lastFrame = null;                    // последний JPEG — новому зрителю мгновенно
let audioMime = null;                    // mime MediaRecorder-сессии хоста (напр. audio/webm;codecs=opus)
let audioInitChunk = null;               // первый чанк (EBML/init-сегмент) — без него MSE не заведётся у поздних
const stats = { frames: 0, audioChunks: 0, bytes: 0, dropped: 0, startedAt: Date.now() };
let listenPort = cfg.port;
let tlsServer = null;

function sendViewerCount() {
  const msg = JSON.stringify({ type: 'viewer-count', n: viewers.size });
  if (hostClient) hostClient.sendText(msg);
  for (const v of viewers) v.sendText(msg);
}
function broadcastHostStatus(online) {
  const msg = JSON.stringify({ type: 'host-status', online });
  for (const v of viewers) v.sendText(msg);
}

function rateLimit(map, key, limit, windowMs) {
  const now = Date.now();
  let row = map.get(key);
  if (!row || now - row.start >= windowMs) { row = { start: now, count: 0 }; map.set(key, row); }
  row.count++;
  return row.count <= limit;
}
// Не даём таблице IP-лимитов расти бесконечно при большом числе уникальных адресов.
const ipMapCleanup = setInterval(() => {
  const cutoff = Date.now() - 5 * 60_000;
  for (const [key, row] of ipWindows) if (row.start < cutoff) ipWindows.delete(key);
  if (ipWindows.size > 20_000) ipWindows.clear();
}, 60_000);
ipMapCleanup.unref();
function peerIp(req) {
  return String(req.socket.remoteAddress || 'unknown').replace(/^::ffff:/, '');
}
function chatPayloadValid(msg) {
  if (typeof msg.text !== 'string' || msg.text.length > 500) return false;
  if (msg.media == null) return true;
  if (typeof msg.media !== 'string' || msg.media.length > Math.ceil(CHAT_MAX_MEDIA * 4 / 3) + 128) return false;
  const m = msg.media.match(/^data:(image\/(?:gif|png|jpeg|webp));base64,([A-Za-z0-9+/=]+)$/i);
  if (!m) return false;
  return Buffer.byteLength(m[2], 'base64') <= CHAT_MAX_MEDIA;
}

function requestHandler(req, res) {
  const ip = peerIp(req);
  if (!rateLimit(ipWindows, `http:${ip}`, 180, 60_000)) {
    res.writeHead(429, { 'content-type': 'text/plain', 'retry-after': '60', 'connection': 'close' });
    return res.end('429 Too Many Requests\n');
  }
  const u = new URL(req.url, 'http://x');
  if (u.pathname === '/healthz') {
    res.writeHead(200, { 'content-type': 'application/json' });
    return res.end(JSON.stringify({
      ok: true, hostOnline: !!hostClient, viewers: viewers.size,
      frames: stats.frames, audioChunks: stats.audioChunks, audioMime,
      tls: !!tlsServer, publicIp: cfg.publicIp, maxViewers: MAX_VIEWERS,
      uptimeSec: Math.round((Date.now() - stats.startedAt) / 1000),
    }));
  }
  if (u.pathname === '/config') {
    if (!tokenOk(u.searchParams.get('k'))) {
      res.writeHead(401, { 'content-type': 'application/json', 'cache-control': 'no-store' });
      return res.end(JSON.stringify({ error: 'unauthorized' }));
    }
    res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store', 'access-control-allow-origin': 'null' });
    return res.end(JSON.stringify({ tunnelUrl: tunnelUrl || cfg.publicUrl, publicIp: cfg.publicIp,
      tls: !!cfg.tls, tlsPort: cfg.tlsPort, httpPort: listenPort }));
  }
  if (u.pathname === '/' || u.pathname === '/index.html') {
    if (!tokenOk(u.searchParams.get('k'))) {
      res.writeHead(401, { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' });
      return res.end('401 · нужен токен: открой ссылку с ?k=... (её печатает сервер при старте)\n');
    }
    // подставляем в страницу конфиг прямого доступа (порт/IP для веб-интерфейса хоста)
    const html = INDEX_HTML_STR
      .replaceAll('__ST_DIRECT_PORT__', String(cfg.tls ? cfg.tlsPort : listenPort))
      .replaceAll('__ST_TLS__', cfg.tls ? '1' : '0')
      .replaceAll('__ST_PUBLIC_IP__', cfg.publicIp || '');
    res.writeHead(200, {
      'content-type': 'text/html; charset=utf-8',
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
      'referrer-policy': 'no-referrer',
    });
    return res.end(html);
  }
  res.writeHead(404, { 'content-type': 'text/plain' }); res.end('404\n');
}

function upgradeHandler(req, socket, head) {
  const u = new URL(req.url, 'http://x');
  const key = req.headers['sec-websocket-key'];
  const ip = peerIp(req);
  const origin = req.headers.origin;
  let sameOrigin = true;
  if (origin) { try { sameOrigin = new URL(origin).host === req.headers.host; } catch { sameOrigin = false; } }
  const requestedRole = u.searchParams.get('role') === 'host' ? 'host' : 'viewer';
  if (!key || !sameOrigin || !tokenOk(u.searchParams.get('k')) ||
      wsPeers.size >= MAX_WS_CONNECTIONS || (requestedRole === 'viewer' && viewers.size >= MAX_VIEWERS) ||
      !rateLimit(ipWindows, `ws:${ip}`, 30, 60_000)) {
    socket.write('HTTP/1.1 401 Unauthorized\r\nConnection: close\r\n\r\n'); socket.destroy(); return;
  }
  const accept = crypto.createHash('sha1').update(key + WS_GUID).digest('base64');
  socket.write(
    'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n' +
    `Sec-WebSocket-Accept: ${accept}\r\n\r\n`);
  socket.setNoDelay(true);

  const client = {
    id: crypto.randomBytes(4).toString('hex'),
    role: u.searchParams.get('role') === 'host' ? 'host' : 'viewer',
    conn: null,
    ip,
    chatRate: { start: 0, count: 0 },
    sendJson: (o) => conn.sendJson(o),
    sendText: (s) => conn.sendText(s),
  };
  const conn = new WSConn(socket,
    (op, payload) => onWsMessage(client, op, payload),
    () => onWsClose(client));
  client.conn = conn;
  wsPeers.add(client);

  if (client.role === 'host') {
    if (hostClient && hostClient !== client) { hostClient.sendJson({ type: 'replaced' }); hostClient.conn.close(); }
    hostClient = client;
    broadcastHostStatus(true);
    sendViewerCount();
  } else {
    viewers.add(client);
    client.sendJson({ type: 'hello', id: client.id, hostOnline: !!hostClient });
    if (lastFrame) conn.sendBuffer(encodeFrame(0x2, lastFrame));   // сразу картинка
    if (audioMime) {                                               // сразу звук (init-сегмент + дальше живой поток)
      client.sendJson({ type: 'audio-init', mime: audioMime });
      if (audioInitChunk) conn.sendBuffer(encodeFrame(0x2, audioInitChunk));
    }
    sendViewerCount();
  }
  if (head && head.length) conn.feed(head);
}

const server = http.createServer(requestHandler);
server.maxConnections = MAX_WS_CONNECTIONS + 32;
server.headersTimeout = 10_000;
server.requestTimeout = 15_000;
server.keepAliveTimeout = 5_000;
server.on('upgrade', upgradeHandler);

function startTlsServer() {
  if (!cfg.tls) return;
  try {
    const hostForCert = cfg.publicIp || 'localhost';
    const isIp = /^\d{1,3}(\.\d{1,3}){3}$/.test(hostForCert);
    const { cert, key } = generateSelfSignedCert(hostForCert, isIp);
    tlsServer = https.createServer({ cert, key }, requestHandler);
    tlsServer.maxConnections = MAX_WS_CONNECTIONS + 32;
    tlsServer.headersTimeout = 10_000;
    tlsServer.requestTimeout = 15_000;
    tlsServer.keepAliveTimeout = 5_000;
    tlsServer.on('upgrade', upgradeHandler);
    tlsServer.on('error', (e) => console.error(`❌ TLS сервер: ${e.message}`));
    tlsServer.listen(cfg.tlsPort, '0.0.0.0', () => {
      console.log(`🔒 Прямой HTTPS без Cloudflare: https://${hostForCert}:${cfg.tlsPort}`);
      console.log(`   Пробрось на роутере TCP ${cfg.tlsPort} -> этот ПК. Сертификат самоподписанный:`);
      console.log(`   зритель один раз жмёт "Дополнительно -> Перейти" — дальше всё быстро и без релея.`);
    });
  } catch (e) {
    console.error(`❌ Не смог поднять TLS (${e.message}) — прямой доступ только по HTTP`);
  }
}

function onWsMessage(client, op, payload) {
  if (op === 0x2) {                                   // бинарный пакет от хоста
    if (client !== hostClient) return;
    // Протокол: 1-й байт 0x02 = аудио-чанк (MSE), иначе видео-кадр JPEG (0x01 или legacy без префикса)
    const isAudio = payload[0] === 0x02;
    stats.bytes += payload.length;
    if (isAudio) {
      stats.audioChunks++;
      if (!audioInitChunk) audioInitChunk = payload;   // init-сегмент для поздних зрителей
    } else {
      lastFrame = payload;
      stats.frames++;
    }
    const frame = encodeFrame(0x2, payload);         // собираем один раз на всех
    // Аудио дропать нельзя (порвёт поток MSE) — для него порог backpressure в 4 раза выше
    const limit = isAudio ? VIEWER_HIGH_WATER * 4 : VIEWER_HIGH_WATER;
    for (const v of viewers) {
      if (v.conn.socket.writableLength > limit) { stats.dropped++; continue; }
      v.conn.sendBuffer(frame);
    }
    return;
  }
  let msg;
  try { msg = JSON.parse(payload.toString()); } catch { return; }
  switch (msg.type) {
    case 'hello':                                     // клиент мог поменять роль
      if (msg.role === 'host' && client.role !== 'host') {
        client.role = 'host';
        if (hostClient && hostClient !== client) hostClient.conn.close();
        hostClient = client; viewers.delete(client);
        broadcastHostStatus(true); sendViewerCount();
      } else if (msg.role === 'viewer' && client.role !== 'viewer') {
        client.role = 'viewer'; viewers.add(client);
        if (hostClient === client) { hostClient = null; broadcastHostStatus(false); }
        sendViewerCount();
      }
      break;
    case 'ping':
      client.sendJson({ type: 'pong', t: msg.t }); break;
    case 'want-webrtc': case 'offer': case 'answer': case 'ice':
      msg.from = client.id;                           // сигналинг WebRTC: хост <-> зритель
      if (client.role === 'host') {
        const to = viewersById(msg.to);
        if (to) to.sendJson(msg);
      } else if (hostClient) hostClient.sendJson(msg);
      break;
    case 'chat': {                                  // чат с жёстким rate/size limit
      if (!chatPayloadValid(msg)) { client.sendJson({ type: 'chat-error', text: 'Сообщение слишком большое или формат файла не поддерживается.' }); break; }
      const now = Date.now();
      if (now - client.chatRate.start >= 10_000) client.chatRate = { start: now, count: 0, mediaCount: 0 };
      if (++client.chatRate.count > 6) { client.sendJson({ type: 'chat-error', text: 'Лимит чата: не больше 6 сообщений за 10 секунд.' }); break; }
      if (msg.media && ++client.chatRate.mediaCount > 1) { client.sendJson({ type: 'chat-error', text: 'Не больше одной GIF/картинки за 10 секунд, чтобы не забивать канал.' }); break; }
      const out = JSON.stringify({ type: 'chat', id: client.id, role: client.role,
        text: msg.text.trim().slice(0, 500), media: msg.media || null, at: now });
      if (!msg.text.trim() && !msg.media) break;
      if (hostClient && hostClient !== client) hostClient.sendText(out);
      for (const v of viewers) if (v !== client) v.sendText(out);
      client.sendText(out);
      break;
    }
    case 'audio-init': case 'audio-off':              // звук: старт/конец MediaRecorder-сессии -> всем зрителям
      if (client === hostClient) {
        if (msg.type === 'audio-init') { audioMime = msg.mime || null; audioInitChunk = null; }
        else { audioMime = null; audioInitChunk = null; }
        const s = JSON.stringify(msg.type === 'audio-init'
          ? { type: 'audio-init', mime: audioMime } : { type: 'audio-off' });
        for (const v of viewers) v.conn.sendText(s);
      }
      break;
    case 'stats':                                     // телеметрия хоста -> зрителям
      if (client === hostClient) {
        const s = JSON.stringify({ type: 'host-stats', ...msg.data });
        for (const v of viewers) v.conn.sendText(s);
      }
      break;
  }
}
function viewersById(id) { for (const v of viewers) if (v.id === id) return v; return null; }
function onWsClose(client) {
  wsPeers.delete(client);
  if (hostClient === client) { hostClient = null; audioMime = null; audioInitChunk = null; broadcastHostStatus(false); }
  if (viewers.delete(client)) sendViewerCount();
}

// ------------------------------------------------------------- cloudflared
function cloudflaredAsset() {
  const a = process.arch === 'arm64' ? 'arm64' : 'amd64';
  if (process.platform === 'win32') return `cloudflared-windows-${a}.exe`;
  if (process.platform === 'darwin') return `cloudflared-darwin-${a}`;
  return `cloudflared-linux-${a}`;
}
function findCloudflared() {
  if (cfg.bin) return cfg.bin;
  const local = path.join(BIN_DIR, process.platform === 'win32' ? 'cloudflared.exe' : 'cloudflared');
  if (fs.existsSync(local)) return local;
  const probe = process.platform === 'win32' ? 'where' : 'which';
  const r = spawnSync(probe, ['cloudflared'], { encoding: 'utf8' });
  if (r.status === 0 && r.stdout.trim()) return r.stdout.trim().split('\n')[0].trim();
  return null;
}
async function downloadCloudflared() {
  const asset = cloudflaredAsset();
  const url = `https://github.com/cloudflare/cloudflared/releases/latest/download/${asset}`;
  const dest = path.join(BIN_DIR, asset.startsWith('cloudflared-windows') ? 'cloudflared.exe' : 'cloudflared');
  const tmp = dest + '.part';
  fs.mkdirSync(BIN_DIR, { recursive: true });
  console.log(`⬇️  cloudflared не найден — качаю ${asset} с GitHub…`);
  try {
    const res = await fetch(url, { redirect: 'follow' });
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
    await pipeline(res.body, fs.createWriteStream(tmp));
  } catch (e) {  // fallback: системный curl (напр., если fetch упёрся в прокси)
    console.log(`   fetch не вышел (${e.cause?.message || e.message}), пробую curl…`);
    try { fs.rmSync(tmp, { force: true }); } catch {}
    const tool = spawnSync('curl', ['-fL', '-o', tmp, url], { encoding: 'utf8', timeout: 300000 });
    if (tool.status !== 0) {
      try { fs.rmSync(tmp, { force: true }); } catch {}
      throw new Error(`fetch: ${e.cause?.message || e.message}; curl недоступен/упал`);
    }
  }
  fs.renameSync(tmp, dest);
  if (process.platform !== 'win32') fs.chmodSync(dest, 0o755);
  console.log(`✅ cloudflared -> ${dest}`);
  return dest;
}

let tunnelChild = null, shuttingDown = false, tunnelAttempts = 0, tunnelUrl = null;

function pathWithToken(role) {
  const q = new URLSearchParams();
  if (cfg.auth) q.set('k', cfg.token);
  if (role) q.set('role', role);
  const s = q.toString();
  return '/' + (s ? `?${s}` : '');
}
function localBase() { return `http://127.0.0.1:${listenPort}`; }
function directBase() {
  return cfg.publicIp ? `${cfg.tls ? 'https' : 'http'}://${cfg.publicIp}:${cfg.tls ? cfg.tlsPort : listenPort}` : null;
}

function copyToClipboard(text) {
  try {
    const cmds = process.platform === 'win32' ? [['clip.exe', []]]
      : process.platform === 'darwin' ? [['pbcopy', []]]
      : [['wl-copy', []], ['xclip', ['-selection', 'clipboard']], ['xsel', ['--clipboard', '--input']]];
    for (const [cmd, args] of cmds) {
      const r = spawnSync(cmd, args, { input: text, timeout: 2000 });
      if (r.status === 0) return true;
    }
  } catch {}
  return false;
}
function openBrowser(url) {
  try {
    const [cmd, args] = process.platform === 'win32' ? ['cmd', ['/c', 'start', '', url]]
      : process.platform === 'darwin' ? ['open', [url]] : ['xdg-open', [url]];
    spawn(cmd, args, { detached: true, stdio: 'ignore' }).unref();
  } catch {}
}

function printLinks(publicUrl) {
  const viewer = publicUrl.replace(/\/$/, '') + pathWithToken('viewer');
  const host = publicUrl.replace(/\/$/, '') + pathWithToken('host');
  const localHost = localBase() + pathWithToken('host');
  const direct = directBase();
  const directViewer = direct ? direct + pathWithToken('viewer') : null;
  // Главная ссылка для кента: прямая по IP, если туннель выключен; иначе туннельная
  const mainViewer = !cfg.tunnel && directViewer ? directViewer : viewer;
  const copied = copyToClipboard(mainViewer) ? ' (уже в буфере обмена)' : '';
  const extra = directViewer && cfg.tunnel
    ? `\n│  ⚡ ПРЯМАЯ по белому IP (быстрее, без Cloudflare):\n│  ${directViewer}`
    : !cfg.tunnel && !directViewer
      ? '\n│  ⚠️ Туннель выключен и нет --public-ip: ссылка выше — только для этого ПК/LAN, кенту не подойдёт!'
      : '';
  console.log(`
┌──────────────────────────────────────────────────────────────
│  👀 ССЫЛКА ДЛЯ КЕНТА (экран + звук):
│  ${mainViewer}${copied}${extra}
│
│  🎬 ТЫ — хост, открой (захват экрана там):
│  ${localHost}
│  Публичная ссылка хоста: ${host}
└──────────────────────────────────────────────────────────────`);
  if (cfg.open) openBrowser(localHost);
}

async function startTunnel() {
  if (!cfg.tunnel) { printLinks(localBase()); return; }
  let bin = findCloudflared();
  if (!bin) {
    try { bin = await downloadCloudflared(); }
    catch (e) {
      console.error(`❌ Не смог скачать cloudflared (${e.message}).
   Поставь вручную: https://developers.cloudflare.com/cloudflared/get-started/`);
      console.error('   Продолжаю без туннеля — ссылки только localhost/LAN/прямой IP.');
      printLinks(localBase()); return;
    }
  }
  if (cfg.tunnelToken && cfg.publicUrl) { tunnelUrl = cfg.publicUrl; printLinks(cfg.publicUrl); }
  spawnTunnel(bin);
}

function spawnTunnel(bin) {
  const args = cfg.tunnelToken
    ? ['tunnel', 'run', '--token', cfg.tunnelToken, '--protocol', cfg.tunnelProtocol]
    : ['tunnel', '--url', `http://127.0.0.1:${listenPort}`, '--no-autoupdate', '--edge-ip-version', '4', '--protocol', cfg.tunnelProtocol];
  console.log('🚇 Поднимаю Cloudflare Tunnel…');
  const child = spawn(bin, args, { stdio: ['ignore', 'pipe', 'pipe'] });
  tunnelChild = child;
  let buf = '', found = false;
  const onData = (d) => {
    const text = d.toString();
    buf += text;
    if (buf.length > 8192) buf = buf.slice(-4096);
    // Cloudflared diagnostics matter when either the ISP or Cloudflare blocks the tunnel.
    // Hide the named-tunnel credential if cloudflared happens to echo it.
    const safeText = cfg.tunnelToken ? text.split(cfg.tunnelToken).join('[REDACTED]') : text;
    for (const line of safeText.split(/\r?\n/).filter(Boolean)) {
      if (/\b(err(or)?|fail(ed|ure)?|warn(ing)?|fatal)\b/i.test(line)) console.error(`☁️  cloudflared: ${line}`);
    }
    if (!found && !cfg.tunnelToken) {
      const m = buf.match(/https:\/\/[a-z0-9-]+\.trycloudflare\.com/);
      if (m) {
        found = true; tunnelAttempts = 0; tunnelUrl = m[0];
        printLinks(m[0]);
      }
    }
  };
  child.stdout.on('data', onData);
  child.stderr.on('data', onData);
  child.on('error', (e) => console.error(`❌ cloudflared: ${e.message}`));
  child.on('exit', (code) => {
    if (tunnelChild === child) tunnelChild = null;
    if (shuttingDown) return;
    if (++tunnelAttempts > 6) {
      console.error('❌ Туннель несколько раз упал — сдаюсь. Смотри строки «cloudflared» выше.');
      if (!tunnelUrl) printLinks(localBase());
      console.error('   HTTP/2 уже включён по умолчанию. Если хочешь проверить QUIC вместо него: перезапусти с `--tunnel-protocol quic`; либо используй прямой HTTPS по белому IP.');
      return;
    }
    const wait = Math.min(30000, 1000 * 2 ** tunnelAttempts);
    console.error(`⚠️  cloudflared завершился (код ${code}), рестарт через ${wait / 1000}с…`);
    setTimeout(() => { if (!shuttingDown) spawnTunnel(bin); }, wait);
  });
}

// --------------------------------------------------------------------- старт
function listen(port, triesLeft) {
  server.once('error', (e) => {
    if (e.code === 'EADDRINUSE' && triesLeft > 0) {
      console.log(`⚠️  Порт ${port} занят, пробую ${port + 1}…`);
      listen(port + 1, triesLeft - 1);
    } else { console.error(`❌ ${e.message}`); process.exit(1); }
  });
  server.listen(port, cfg.host, async () => {
    listenPort = port;
    console.log(`\n🖥️  screen-tunnel · http://${cfg.host}:${port}` +
      `${cfg.auth ? ' · токен выдан' : ' · БЕЗ авторизации'}`);
    if (cfg.tls && !cfg.publicIp) {
      const ip = await detectPublicIp();
      if (ip) { cfg.publicIp = ip; console.log(`🌐 Автоопределил твой публичный IP: ${ip}`); }
      else console.log('⚠️ Не смог автоопределить публичный IP — введи его в веб-интерфейсе хоста (секция прямого доступа)');
    }
    if (cfg.publicIp && isPrivateOrCgnat(cfg.publicIp)) {
      console.log(`⚠️ ВНИМАНИЕ: ${cfg.publicIp} выглядит как СЕРЫЙ/CGNAT адрес — прямой доступ извне НЕ заработает.`);
      console.log('   Закажи белый IP у провайдера (часто бесплатно/50р) или используй Cloudflare-туннель без --no-tunnel.');
    }
    startTlsServer();
    startTunnel();
  });
}
function shutdown() {
  shuttingDown = true;
  try { tunnelChild && tunnelChild.kill(); } catch {}
  try { tlsServer && tlsServer.close(); } catch {}
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 800).unref();
}
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);

listen(cfg.port, 20);
