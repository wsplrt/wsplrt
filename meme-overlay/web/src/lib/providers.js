// ── Провайдеры поиска мемов / GIF / картинок ──────────────────────────────
// Каждый источник возвращает нормализованные карточки:
// { id, title, preview, full, type: 'gif'|'image'|'meme', source, pageUrl, w, h }

const DEMO_GIFS = [
  { file: 'lol.gif', title: 'СМЕШНО!', tags: 'смех lol ржака шутка настроение' },
  { file: 'wow.gif', title: 'ВАУ!', tags: 'удивление wow шок вау' },
  { file: 'fire.gif', title: 'ОГОНЬ!', tags: 'огонь fire круто пушка' },
  { file: 'love.gif', title: 'ЛЮБОВЬ', tags: 'любовь love сердце милое' },
  { file: 'rocket.gif', title: 'ПОЛЕТЕЛИ!', tags: 'ракета rocket полетели вверх' },
  { file: 'ok.gif', title: 'ЗАШИБИСЬ', tags: 'ок ok отлично 👍 хорошо' },
];

export const DEMO_ITEMS = [
  ...DEMO_GIFS.map((g, i) => ({
    id: `demo-gif-${g.file}`,
    title: g.title,
    preview: `/demo/${g.file}`,
    full: `/demo/${g.file}`,
    type: 'gif',
    source: 'demo',
    sourceLabel: 'MemePop DEMO',
    pageUrl: '#',
    tags: g.tags,
    w: 480, h: 480,
  })),
  // Картинки — picsum как стабильный офлайн-источник «картинок из интернета»
  ...Array.from({ length: 18 }, (_, i) => ({
    id: `demo-img-${i + 1}`,
    title: ['Кот дня', 'Пейзаж мечты', 'Настроение', 'Крутой кадр', 'Вау-эффект', 'Летняя vibes'][i % 6] + ` #${i + 1}`,
    preview: `https://picsum.photos/seed/memepop${i + 7}/560/${i % 3 === 0 ? 680 : i % 3 === 1 ? 420 : 560}`,
    full: `https://picsum.photos/seed/memepop${i + 7}/1000/${i % 3 === 0 ? 1200 : i % 3 === 1 ? 750 : 1000}`,
    type: i % 4 === 0 ? 'meme' : 'image',
    source: 'demo',
    sourceLabel: 'MemePop DEMO',
    pageUrl: 'https://picsum.photos',
    tags: 'картинка фото природа город настроение',
    w: 560, h: 560,
  })),
  // Популярные GIF с CDN Giphy (если недоступны — ImgWithFallback подменит picsum)
  ...[
    ['3o7TKzD7byCTuL0P8I', 'Танцующий кот'],
    ['l41lUjcuZFxTxYCZa', 'Смешной момент'],
    ['26FLdmIp6wJr91JAI', 'Реакция — огонь'],
    ['xT9IgZCyPI2iRPfW6I', 'Милое чудовище'],
    ['26BRv0ThflsHCqDrS', 'Пятница!'],
    ['3xz2BLBOtZLaBlL34A', 'Взрыв эмоций'],
  ].map(([id, title]) => ({
    id: `giphy-cdn-${id}`,
    title,
    preview: `https://media.giphy.com/media/${id}/giphy.gif`,
    full: `https://media.giphy.com/media/${id}/giphy.gif`,
    type: 'gif',
    source: 'giphy',
    sourceLabel: 'Giphy',
    pageUrl: `https://giphy.com/gifs/${id}`,
    tags: 'gif реакция',
    w: 480, h: 480,
  })),
];

const RU_EN_QUERY = {
  'смех': 'funny laughing', 'смешной': 'funny cat', 'кот': 'funny cat', 'коты': 'cats',
  'любовь': 'love hearts', 'поздравляю': 'happy birthday congratulations', 'огонь': 'fire flames',
  'удивление': 'wow surprised', 'грусть': 'sad crying', 'танцы': 'dancing', 'собака': 'funny dog',
  'пятница': 'friday party', 'доброе утро': 'good morning coffee', 'спасибо': 'thank you',
  'привет': 'hello hi', 'пока': 'bye goodbye', 'да': 'yes ok', 'нет': 'nope', 'круто': 'cool awesome',
};

export function translateQuery(q) {
  const clean = (q || '').trim().toLowerCase();
  if (!clean) return '';
  for (const [ru, en] of Object.entries(RU_EN_QUERY)) {
    if (clean.includes(ru)) return en;
  }
  return q.trim();
}

async function fetchJson(url, timeout = 9000) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeout);
  try {
    const r = await fetch(url, { signal: ctrl.signal });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } finally { clearTimeout(t); }
}

// ── Giphy ───────────────────────────────────────────────────────────────────
async function fromGiphy(q, s) {
  const key = (s.keys.giphy || '').trim();
  if (!key) throw new Error('Нет API-ключа Giphy');
  const enQ = translateQuery(q);
  const url = enQ
    ? `https://api.giphy.com/v1/gifs/search?api_key=${key}&q=${encodeURIComponent(enQ)}&limit=${s.limit}&rating=${s.rating}&lang=en&offset=0`
    : `https://api.giphy.com/v1/gifs/trending?api_key=${key}&limit=${s.limit}&rating=${s.rating}`;
  const j = await fetchJson(url);
  return (j.data || []).map(g => ({
    id: `giphy-${g.id}`,
    title: g.title || 'GIF',
    preview: g.images?.downsized?.url || g.images?.fixed_height?.url || g.images?.original?.url,
    full: g.images?.original?.url || g.images?.downsized_large?.url,
    type: 'gif',
    source: 'giphy',
    sourceLabel: 'Giphy',
    pageUrl: g.url,
    w: +g.images?.original?.width || 480,
    h: +g.images?.original?.height || 480,
  })).filter(x => x.full);
}

// ── Tenor ───────────────────────────────────────────────────────────────────
async function fromTenor(q, s) {
  const key = (s.keys.tenor || '').trim();
  if (!key) throw new Error('Вставьте ключ Tenor в настройках');
  const enQ = translateQuery(q) || 'funny';
  const j = await fetchJson(`https://tenor.googleapis.com/v2/search?q=${encodeURIComponent(enQ)}&key=${key}&client_key=memepop&limit=${s.limit}&media_filter=gif,tinygif&contentfilter=${s.rating === 'r' ? 'high' : 'medium'}`);
  return (j.results || []).map(g => {
    const gif = g.media_formats?.gif || g.media_formats?.tinygif;
    return {
      id: `tenor-${g.id}`,
      title: g.content_description || 'GIF из Tenor',
      preview: g.media_formats?.tinygif?.url || gif?.url,
      full: gif?.url,
      type: 'gif',
      source: 'tenor',
      sourceLabel: 'Tenor',
      pageUrl: g.itemurl,
      w: gif?.dims?.[0] || 480, h: gif?.dims?.[1] || 480,
    };
  }).filter(x => x.full);
}

// ── Reddit (ключи не нужны) ─────────────────────────────────────────────────
async function fromReddit(q, s) {
  const enQ = translateQuery(q) || 'funny';
  const subs = ['memes', 'dankmemes', 'funny', 'aww'];
  const sub = subs[Math.abs([...q].reduce((a, c) => a + c.charCodeAt(0), 0)) % subs.length];
  const j = await fetchJson(`https://www.reddit.com/r/${sub}/search.json?q=${encodeURIComponent(enQ)}&restrict_sr=1&sort=relevance&limit=${Math.min(s.limit, 25)}`);
  const out = [];
  for (const p of j?.data?.children || []) {
    const d = p.data;
    let url = d.url_overridden_by_dest || d.url || '';
    url = url.replace(/&amp;/g, '&');
    if (url.includes('v.redd.it') || url.endsWith('.gifv')) continue;
    const isGif = /\.gif($|\?)/i.test(url);
    const preview = d.preview?.images?.[0]?.source?.url?.replace(/&amp;/g, '&') || url;
    if (!/\.(gif|png|jpe?g|webp)($|\?)/i.test(url) && !isGif) continue;
    out.push({
      id: `reddit-${d.id}`,
      title: d.title?.slice(0, 90) || 'Мем с Reddit',
      preview,
      full: url,
      type: isGif ? 'gif' : 'meme',
      source: 'reddit',
      sourceLabel: `Reddit r/${d.subreddit}`,
      pageUrl: `https://www.reddit.com${d.permalink}`,
      w: d.preview?.images?.[0]?.source?.width || 600,
      h: d.preview?.images?.[0]?.source?.height || 600,
    });
  }
  return out;
}

// ── Imgflip: шаблоны мемов (ключи не нужны) ─────────────────────────────────
let imgflipCache = null;
async function fromImgflip(q, s) {
  if (!imgflipCache) {
    const j = await fetchJson('https://api.imgflip.com/get_memes');
    imgflipCache = j?.data?.memes || [];
  }
  const needle = translateQuery(q).toLowerCase();
  let list = imgflipCache;
  if (needle) {
    const filtered = list.filter(m => m.name.toLowerCase().includes(needle.split(' ')[0]));
    if (filtered.length) list = filtered;
  }
  return list.slice(0, s.limit).map(m => ({
    id: `imgflip-${m.id}`,
    title: m.name,
    preview: m.url,
    full: m.url,
    type: 'meme',
    source: 'imgflip',
    sourceLabel: 'Imgflip',
    pageUrl: 'https://imgflip.com',
    w: m.width, h: m.height,
  }));
}

// ── Openverse: картинки из интернета (ключи не нужны) ──────────────────────
async function fromOpenverse(q, s) {
  const enQ = translateQuery(q) || 'funny';
  const j = await fetchJson(`https://api.openverse.org/v1/images/?q=${encodeURIComponent(enQ)}&page_size=${Math.min(s.limit, 20)}&license_type=all&filter_dead=false`);
  return (j.results || []).map(im => ({
    id: `openverse-${im.id}`,
    title: im.title || 'Картинка',
    preview: im.thumbnail || im.url,
    full: im.url,
    type: 'image',
    source: 'openverse',
    sourceLabel: 'Openverse',
    pageUrl: im.foreign_landing_url || im.url,
    w: im.width || 600, h: im.height || 600,
  })).filter(x => x.full);
}

const PROVIDERS = { giphy: fromGiphy, tenor: fromTenor, reddit: fromReddit, imgflip: fromImgflip, openverse: fromOpenverse };
export const SOURCE_META = [
  { id: 'giphy', name: 'Giphy', desc: 'Самый большой каталог GIF. Нужен бесплатный ключ с developers.giphy.com — демо-ключ уже вставлен.' },
  { id: 'tenor', name: 'Tenor', desc: 'GIF, которые подтягивает Google Клавиатура. Нужен ключ с developers.google.com/tenor.' },
  { id: 'reddit', name: 'Reddit', desc: 'Живые мемы из r/memes, r/dankmemes, r/funny. Без ключа.' },
  { id: 'imgflip', name: 'Imgflip', desc: 'Классические шаблоны мемов для редактора. Без ключа.' },
  { id: 'openverse', name: 'Openverse', desc: 'Открытые картинки из интернета (CC). Без ключа.' },
];

export async function searchAll(query, settings) {
  const status = {};
  const enabled = Object.keys(PROVIDERS).filter(id => settings.sources[id]);
  const results = await Promise.allSettled(
    enabled.map(id => PROVIDERS[id](query, settings))
  );
  const buckets = [];
  results.forEach((r, i) => {
    const id = enabled[i];
    if (r.status === 'fulfilled') {
      status[id] = { ok: true, count: r.value.length };
      buckets.push(r.value);
    } else {
      status[id] = { ok: false, error: r.reason?.message || 'ошибка' };
      buckets.push([]);
    }
  });
  // Чередуем источники — выдача выглядит смешанной, как в настоящих GIF-клавиатурах
  const mixed = [];
  const max = Math.max(0, ...buckets.map(b => b.length));
  const seen = new Set();
  for (let i = 0; i < max; i++) {
    for (const b of buckets) {
      const item = b[i];
      if (item && !seen.has(item.id)) { seen.add(item.id); mixed.push(item); }
    }
  }
  const anyOk = Object.values(status).some(s => s.ok && s.count > 0);
  if (!anyOk) {
    const enQ = translateQuery(query).toLowerCase();
    const demo = !query.trim()
      ? DEMO_ITEMS
      : DEMO_ITEMS.filter(d => (d.title + ' ' + (d.tags || '')).toLowerCase().includes(enQ.split(' ')[0]));
    return { items: demo.length ? demo : DEMO_ITEMS, status, offlineDemo: true };
  }
  return { items: mixed, status, offlineDemo: false };
}

export function demoSearch(query) {
  const enQ = translateQuery(query).toLowerCase();
  if (!enQ) return DEMO_ITEMS;
  const hit = DEMO_ITEMS.filter(d => (d.title + ' ' + (d.tags || '') + ' ' + d.type).toLowerCase().includes(enQ.split(' ')[0]));
  return hit.length ? hit : DEMO_ITEMS;
}
