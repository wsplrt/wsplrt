// ════════════════════════════════════════════════════════════════════
//  ШАБЛОН СОЦСЕТИ — клиентская логика (vanilla JS, без сборщиков)
//  Все запросы к API шлют заголовок:  Authorization: Bearer <token>
// ════════════════════════════════════════════════════════════════════

const API = '';                 // базовый путь API (пусто = тот же хост, что и фронт)
let token = localStorage.getItem('token') || null;
let me = null;
let activeChatUserId = null;
let chatTimer = null;

// ── помощник для запросов к API ──
async function api(path, method = 'GET', body = null) {
  const opts = { method, headers: {} };
  if (token) opts.headers['Authorization'] = 'Bearer ' + token;
  if (body) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(API + path, opts);
  if (res.status === 401) { logout(); return null; }   // токен протух/нет — на выход
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

const $  = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ── переключение экранов вход ⇄ приложение ──
function showAuth() { $('#auth').classList.remove('hidden'); $('#app').classList.add('hidden'); }
function showApp()  { $('#auth').classList.add('hidden');    $('#app').classList.remove('hidden'); }

function logout() {
  if (token) api('/api/auth/logout', 'POST');
  token = null; me = null;
  localStorage.removeItem('token');
  if (chatTimer) clearInterval(chatTimer);
  showAuth();
}

// ── вход / регистрация ──
$('#form-login').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = e.target;
  const r = await api('/api/auth/login', 'POST', {
    username: f.username.value, password: f.password.value
  });
  if (!r || !r.token) { $('#login-error').textContent = 'Неверный логин или пароль'; return; }
  token = r.token; localStorage.setItem('token', token); me = r.user;
  enterApp();
});

$('#form-register').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = e.target;
  const r = await api('/api/auth/register', 'POST', {
    username: f.username.value,
    email: f.email.value,                 // почта просто отправляется, без подтверждения
    password: f.password.value
  });
  if (!r || !r.token) { $('#register-error').textContent = r?.error || 'Не удалось создать аккаунт'; return; }
  token = r.token; localStorage.setItem('token', token); me = r.user;
  enterApp();
});

async function enterApp() {
  showApp();
  $('#me-name').textContent = me.username;
  switchView('feed');
}

// ── вкладки (лента / друзья / чаты) ──
$$('.nav-btn').forEach(btn => btn.addEventListener('click', () => switchView(btn.dataset.view)));
function switchView(name) {
  $$('.nav-btn').forEach(b => b.classList.toggle('active', b.dataset.view === name));
  $$('.view').forEach(v => v.classList.add('hidden'));
  $('#view-' + name).classList.remove('hidden');
  if (name === 'feed')    loadFeed();
  if (name === 'friends') loadFriends();
  if (name === 'chat')    loadDialogs();
}

// ── ЛЕНТА ──
async function loadFeed() {
  const posts = await api('/api/posts/feed');
  const box = $('#feed-list');
  box.innerHTML = '';
  for (const p of posts || []) box.appendChild(renderPost(p));
}

function renderPost(p) {
  const el = document.createElement('div');
  el.className = 'post';
  const repost = p.repost
    ? `<div class="repost">Репост от ${p.repost.authorName}: ${escapeHtml(p.repost.content)}</div>` : '';
  el.innerHTML = `
    <div class="meta">@${p.author.username} · ${new Date(p.createdAt).toLocaleString()}</div>
    <div class="content">${escapeHtml(p.content)}</div>
    ${repost}
    <div class="actions">
      <button data-like>❤ ${p.likesCount}${p.likedByMe ? ' (твой)' : ''}</button>
      <button data-repost>↻ репост</button>
    </div>`;
  el.querySelector('[data-like]').onclick = async () => {
    await api(`/api/posts/${p.id}/like`, 'POST');
    loadFeed();
  };
  el.querySelector('[data-repost]').onclick = async () => {
    await api(`/api/posts/${p.id}/repost`, 'POST');
    loadFeed();
  };
  return el;
}

$('#form-post').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = e.target;
  await api('/api/posts', 'POST', { content: f.content.value });
  f.content.value = '';
  loadFeed();
});

// ── ДРУЗЬЯ ──
async function loadFriends() {
  const [reqs, friends] = await Promise.all([
    api('/api/friends/requests'),
    api('/api/friends')
  ]);

  const rbox = $('#requests-list'); rbox.innerHTML = '';
  for (const r of reqs || []) {
    const el = document.createElement('div');
    el.innerHTML = `<span>Заявка от @${r.requester.username}</span>`;
    const btn = document.createElement('button');
    btn.textContent = 'Принять';
    btn.onclick = async () => { await api('/api/friends/accept', 'POST', { friendshipId: r.id }); loadFriends(); };
    el.appendChild(btn);
    rbox.appendChild(el);
  }

  const fbox = $('#friends-list'); fbox.innerHTML = '';
  for (const u of friends || []) {
    const el = document.createElement('div');
    el.innerHTML = `<span>@${u.username}</span>`;
    const btn = document.createElement('button');
    btn.textContent = 'Написать';
    btn.onclick = () => { switchView('chat'); openChat(u.id); };
    el.appendChild(btn);
    fbox.appendChild(el);
  }
}

$('#form-search').addEventListener('submit', async (e) => {
  e.preventDefault();
  const q = e.target.q.value;
  const users = await api('/api/friends/search?q=' + encodeURIComponent(q));
  const box = $('#search-list'); box.innerHTML = '';
  for (const u of users || []) {
    const el = document.createElement('div');
    el.innerHTML = `<span>@${u.username}</span>`;
    const btn = document.createElement('button');
    btn.textContent = 'В друзья';
    btn.onclick = async () => { await api('/api/friends/request', 'POST', { userId: u.id }); btn.textContent = 'Заявка отправлена'; };
    el.appendChild(btn);
    box.appendChild(el);
  }
});

// ── ЧАТЫ ──
async function loadDialogs() {
  const convos = await api('/api/messages');
  const box = $('#dialogs'); box.innerHTML = '';
  for (const c of convos || []) {
    const el = document.createElement('div');
    el.textContent = 'Диалог #' + c.otherId + ': ' + c.content.slice(0, 20);
    el.onclick = () => openChat(c.otherId);
    box.appendChild(el);
  }
}

async function openChat(userId) {
  activeChatUserId = userId;
  if (chatTimer) clearInterval(chatTimer);
  await loadMessages(userId);
  chatTimer = setInterval(() => loadMessages(userId), 3000); // опрос новых сообщений
}

async function loadMessages(userId) {
  const msgs = await api('/api/messages/' + userId);
  const box = $('#chat-messages'); box.innerHTML = '';
  for (const m of msgs || []) {
    const el = document.createElement('div');
    el.className = m.outgoing ? 'out' : 'in';
    el.textContent = m.content;
    box.appendChild(el);
  }
  box.scrollTop = box.scrollHeight;
}

$('#form-message').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = e.target;
  if (!activeChatUserId) return;
  await api('/api/messages', 'POST', { recipientId: activeChatUserId, content: f.content.value });
  f.content.value = '';
  loadMessages(activeChatUserId);
});

// ── утилиты ──
function escapeHtml(s) {
  return (s || '').replace(/[&<>"']/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
}

// ── кнопки переключения форм и выхода ──
$('#logout-btn').addEventListener('click', logout);

$('#tab-login').addEventListener('click', () => {
  $('#tab-login').classList.add('active'); $('#tab-register').classList.remove('active');
  $('#form-login').classList.remove('hidden'); $('#form-register').classList.add('hidden');
});
$('#tab-register').addEventListener('click', () => {
  $('#tab-register').classList.add('active'); $('#tab-login').classList.remove('active');
  $('#form-register').classList.remove('hidden'); $('#form-login').classList.add('hidden');
});

// ── старт: если в localStorage есть токен — сразу в приложение ──
(async function init() {
  if (token) {
    me = await api('/api/auth/me');
    if (me) { enterApp(); return; }
    logout();
  }
  showAuth();
})();
