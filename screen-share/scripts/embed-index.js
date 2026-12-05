#!/usr/bin/env node
'use strict';
/**
 * Встраивает public/index.html в server.js как base64.
 * Запускается перед pkg-сборкой (в CI и локально): бинарник тогда вообще
 * не зависит от pkg-снапшота ассетов и всегда стартует.
 * В репозитории server.js лежит с плейсхолдером — dev-запуск читает файл.
 */
const fs = require('node:fs');
const path = require('node:path');

const root = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'public', 'index.html'));
const b64 = html.toString('base64');

const srvPath = path.join(root, 'server.js');
let srv = fs.readFileSync(srvPath, 'utf8');
const re = /const EMBEDDED_INDEX_B64 = '[^']*';/;
if (!re.test(srv)) {
  console.error('❌ placeholder EMBEDDED_INDEX_B64 не найден в server.js');
  process.exit(1);
}
srv = srv.replace(re, `const EMBEDDED_INDEX_B64 = '${b64}';`);
fs.writeFileSync(srvPath, srv);
console.log(`✅ embedded index.html: ${html.length} байт -> base64 ${b64.length} символов`);
