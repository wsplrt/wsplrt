import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Search, Heart, Wand2, Settings as SettingsIcon, MessageCircleHeart, Play, Sparkles, ShieldCheck, FolderHeart, Layers, Palette, Accessibility, Check } from 'lucide-react';
import SearchScreen from './components/SearchScreen.jsx';
import FavoritesScreen from './components/FavoritesScreen.jsx';
import EditorScreen from './components/EditorScreen.jsx';
import SettingsScreen from './components/SettingsScreen.jsx';
import OverlayDemo from './components/OverlayDemo.jsx';
import ItemSheet from './components/ItemSheet.jsx';
import { usePersisted, DEFAULT_SETTINGS, DEFAULT_FOLDERS, uid } from './lib/store.js';
import { sendAsFile, formatSize, loadImageEl } from './lib/send.js';

function useClock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 20000);
    return () => clearInterval(t);
  }, []);
  return now.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
}

async function downscaleDataUrl(file, max = 900) {
  const url = URL.createObjectURL(file);
  const { img } = await loadImageEl(url);
  const scale = Math.min(1, max / Math.max(img.width, img.height));
  const c = document.createElement('canvas');
  c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
  URL.revokeObjectURL(url);
  return { dataUrl: c.toDataURL('image/jpeg', 0.85), w: c.width, h: c.height };
}

export default function App() {
  const [settings, setSettings] = usePersisted('settings', DEFAULT_SETTINGS);
  const [folders, setFolders] = usePersisted('folders', DEFAULT_FOLDERS);
  const [favs, setFavs] = usePersisted('favs', []);
  const [tab, setTab] = useState('search');
  const [sheetItem, setSheetItem] = useState(null);
  const [editorInit, setEditorInit] = useState(null);
  const [editorNonce, setEditorNonce] = useState(0);
  const [toast, setToast] = useState(null);
  const toastTimer = useRef(null);
  const time = useClock();

  const showToast = useCallback((msg) => {
    setToast(msg);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 2800);
  }, []);

  const updateSettings = useCallback((patch) => {
    setSettings(prev => ({ ...prev, ...patch }));
  }, [setSettings]);

  const isFav = useCallback((item) => favs.some(f => f.item.id === item.id), [favs]);

  const toggleFav = useCallback((item, folderId = 'fav') => {
    setFavs(prev => {
      const idx = prev.findIndex(f => f.item.id === item.id);
      if (idx >= 0) {
        if (folderId && prev[idx].folderId !== folderId) {
          const copy = [...prev]; copy[idx] = { ...copy[idx], folderId };
          return copy;
        }
        return prev.filter((_, i) => i !== idx);
      }
      return [{ key: `${item.id}__${uid()}`, item, folderId, addedAt: Date.now() }, ...prev];
    });
    showToast(isFav(item) ? 'Убрано из избранного' : 'Сохранено в папку');
  }, [setFavs, isFav, showToast]);

  const createFolder = useCallback(({ name, emoji, color }) => {
    const id = `folder-${uid()}`;
    setFolders(prev => [...prev, { id, name, emoji: emoji || '⭐', color: color || '#7c3dff' }]);
    showToast(`Папка «${name}» создана`);
    return id;
  }, [setFolders, showToast]);

  const renameFolder = useCallback((id, name) => {
    setFolders(prev => prev.map(f => f.id === id ? { ...f, name } : f));
    showToast('Папка переименована');
  }, [setFolders, showToast]);

  const deleteFolder = useCallback((id) => {
    const fallback = folders.find(f => f.id !== id)?.id || 'fav';
    setFolders(prev => prev.filter(f => f.id !== id));
    setFavs(prev => prev.map(f => f.folderId === id ? { ...f, folderId: fallback } : f));
    showToast('Папка удалена, картинки перенесены в другую');
  }, [setFolders, setFavs, folders, showToast]);

  const moveFav = useCallback((key, folderId) => {
    setFavs(prev => prev.map(f => f.key === key ? { ...f, folderId } : f));
    const f = folders.find(x => x.id === folderId);
    showToast(f ? `Перемещено в «${f.name}»` : 'Перемещено');
  }, [setFavs, folders, showToast]);

  const removeFav = useCallback((key) => {
    setFavs(prev => prev.filter(f => f.key !== key));
    showToast('Удалено из коллекции');
  }, [setFavs, showToast]);

  const sendItem = useCallback(async (item) => {
    const r = await sendAsFile(item);
    if (r.mode === 'share') showToast(`Файл ${r.name} отправлен через системное меню`);
    else if (r.mode === 'download') showToast(`Файл ${r.name}${formatSize(r.size) !== 'файл' ? ` (${formatSize(r.size)})` : ''} скачан — прикрепи его в чат`);
    else showToast(`Открыл оригинал ${r.name} — сохрани и прикрепи файлом в чат`);
    return r;
  }, [showToast]);

  const openEditor = useCallback((item) => {
    setSheetItem(null);
    setEditorInit(item || null);
    setEditorNonce(n => n + 1);
    setTab('editor');
  }, []);

  const saveCreation = useCallback((item, folderId) => {
    setFavs(prev => [{ key: `${item.id}__${uid()}`, item, folderId: folderId || 'fav', addedAt: Date.now() }, ...prev]);
    const f = folders.find(x => x.id === folderId);
    showToast(f ? `Мем сохранён в «${f.name}»` : 'Мем сохранён');
    setTab('favs');
  }, [setFavs, folders, showToast]);

  const uploadImages = useCallback(async (fileList) => {
    const files = [...(fileList || [])].filter(f => f.type.startsWith('image/'));
    if (!files.length) return;
    let folderId = folders.find(f => f.id === 'mine')?.id;
    if (!folderId) {
      folderId = 'mine';
      setFolders(prev => [...prev, { id: 'mine', name: 'Мои картинки', emoji: '📸', color: '#0ea5b7' }]);
    }
    const entries = [];
    for (const file of files.slice(0, 12)) {
      try {
        const { dataUrl, w, h } = await downscaleDataUrl(file);
        entries.push({
          key: `upload-${uid()}`, folderId, addedAt: Date.now(),
          item: {
            id: `my-${uid()}`, title: file.name.replace(/\.[^.]+$/, ''),
            preview: dataUrl, full: dataUrl, type: 'image',
            source: 'upload', sourceLabel: 'Моё фото', custom: true, w, h,
          },
        });
      } catch { /* пропускаем битые файлы */ }
    }
    if (entries.length) {
      setFavs(prev => [...entries, ...prev]);
      showToast(`Загружено картинок: ${entries.length} — в папку «📸 Мои картинки»`);
    }
  }, [folders, setFolders, setFavs, showToast]);

  const exportData = useCallback(() => {
    const blob = new Blob([JSON.stringify({ settings, folders, favs }, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = 'memepop-collection.json'; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    showToast('Коллекция экспортирована в JSON');
  }, [settings, folders, favs, showToast]);

  const importData = useCallback(async (file) => {
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      if (data.settings) setSettings({ ...DEFAULT_SETTINGS, ...data.settings });
      if (Array.isArray(data.folders) && data.folders.length) setFolders(data.folders);
      if (Array.isArray(data.favs)) setFavs(data.favs);
      showToast('Коллекция импортирована');
    } catch { showToast('Не удалось прочитать файл — нужен экспорт MemePop'); }
  }, [setSettings, setFolders, setFavs, showToast]);

  const resetAll = useCallback(() => {
    if (!window.confirm('Сбросить всё? Избранное, папки и настройки будут удалены из браузера.')) return;
    setSettings(DEFAULT_SETTINGS);
    setFolders(DEFAULT_FOLDERS);
    setFavs([]);
    showToast('Всё сброшено к начальным настройкам');
  }, [setSettings, setFolders, setFavs, showToast]);

  const favCountBadge = favs.length;

  const tabs = [
    { id: 'search', label: 'Поиск', icon: Search },
    { id: 'favs', label: 'Избранное', icon: Heart, badge: favCountBadge },
    { id: 'editor', label: 'Редактор', icon: Wand2 },
    { id: 'demo', label: 'Оверлей', icon: MessageCircleHeart },
    { id: 'settings', label: 'Настройки', icon: SettingsIcon },
  ];

  return (
    <div className="stage">
      {/* ── Левая десктоп-панель ── */}
      <aside className="side">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div className="logo-badge"><Sparkles size={26} /></div>
          <div>
            <div style={{ fontWeight: 900, fontSize: 18, letterSpacing: '-.02em' }}>MemePop</div>
            <div style={{ fontSize: 12, color: '#71716b', fontWeight: 600 }}>design · openui style</div>
          </div>
        </div>
        <h1>Мемы поверх<br />любого чата.</h1>
        <p>
          Плавающая кнопка появляется, когда ты печатаешь в мессенджере. Один тап — и снизу
          плавно выезжает меню, где по слову находится <b>любой мем или GIF</b> из Giphy, Reddit,
          Imgflip и Openverse. Отправка — настоящим <b>файлом</b>, а не ссылкой.
        </p>
        <div style={{ display: 'flex', gap: 9, flexWrap: 'wrap', margin: '18px 0 6px' }}>
          <button className="btn" style={{ background: '#0a0a0a', color: '#fff' }} onClick={() => setTab('demo')}>
            <Play size={16} fill="currentColor" /> Попробовать демо оверлея
          </button>
          <button className="btn" style={{ background: '#fff', borderColor: '#d8d8d2', color: '#0a0a0a' }} onClick={() => setTab('search')}>
            <Search size={16} /> Сразу к поиску
          </button>
        </div>
        <div style={{ marginTop: 26 }}>
          <div className="step"><b className="n">1</b><div><h4>Включи доступность</h4><p>На Android: «Специальные возможности» → MemePop. Сервис видит, когда открыта клавиатура.</p></div></div>
          <div className="step"><b className="n">2</b><div><h4>Печатай как обычно</h4><p>Над клавиатурой Telegram, WhatsApp или VK всплывает круглая кнопка — любого размера и цвета.</p></div></div>
          <div className="step"><b className="n">3</b><div><h4>Тап — и мем уже файлом в чате</h4><p>Поиск по всем источникам, избранное по папкам и свой редактор с текстом и стикерами.</p></div></div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 22 }}>
          <span className="pilltag"><Accessibility size={13} /> Android AccessibilityService</span>
          <span className="pilltag"><ShieldCheck size={13} /> без сбора сообщений</span>
          <span className="pilltag">Giphy · Tenor · Reddit · Imgflip · Openverse</span>
        </div>
      </aside>

      {/* ── Телефон ── */}
      <div className={`phone ${settings.anim ? '' : 'anim-off'}`} data-theme={settings.theme}>
        <div className="statusbar">
          <span>{time}</span>
          <span className="dots">
            <span style={{ display: 'inline-flex', gap: 2, alignItems: 'flex-end' }}>
              {[5, 8, 11, 14].map(h => <span key={h} style={{ width: 3, height: h, borderRadius: 2, background: 'currentColor', opacity: .85 }} />)}
            </span>
            <span style={{ fontSize: 11, fontWeight: 700 }}>5G</span>
            <span style={{ width: 24, height: 12, borderRadius: 4, border: '1.6px solid currentColor', position: 'relative', opacity: .9 }}>
              <span style={{ position: 'absolute', inset: 1.5, right: 7, borderRadius: 2, background: 'currentColor' }} />
            </span>
          </span>
        </div>

        <div className="screen" key={tab === 'editor' ? `editor-${editorNonce}` : tab}>
          {tab === 'search' && (
            <SearchScreen settings={settings} favs={favs}
              onOpenItem={setSheetItem}
              onToggleFav={(item) => toggleFav(item)}
              onGoDemo={() => setTab('demo')} />
          )}
          {tab === 'favs' && (
            <FavoritesScreen favs={favs} folders={folders}
              onOpenItem={setSheetItem} onSend={sendItem} onEdit={openEditor}
              onRemove={removeFav} onMove={moveFav}
              onCreateFolder={createFolder} onRenameFolder={renameFolder} onDeleteFolder={deleteFolder}
              onUploadImages={uploadImages} />
          )}
          {tab === 'editor' && (
            <EditorScreen key={editorNonce} initialItem={editorInit} folders={folders} favs={favs}
              onSaveCreation={saveCreation} onCreateFolder={createFolder} onToast={showToast} anim={settings.anim} />
          )}
          {tab === 'demo' && (
            <OverlayDemo settings={settings} favs={favs}
              onToggleFav={(item) => toggleFav(item)}
              onEdit={openEditor} onToast={showToast} />
          )}
          {tab === 'settings' && (
            <SettingsScreen settings={settings} onChange={updateSettings}
              favCount={favs.length} folderCount={folders.length}
              onExport={exportData} onImport={importData} onReset={resetAll} />
          )}
        </div>

        <nav className="tabbar">
          {tabs.slice(0, 2).map(t => (
            <button key={t.id} className={`tab ${tab === t.id ? 'on' : ''}`} onClick={() => setTab(t.id)}>
              <t.icon size={22} />{t.label}
              {t.badge > 0 && <span className="tabcount">{t.badge > 99 ? '99+' : t.badge}</span>}
            </button>
          ))}
          <button className="tab-fab" onClick={() => openEditor(null)} aria-label="Редактор мемов"><Wand2 size={24} /></button>
          {tabs.slice(2).map(t => (
            <button key={t.id} className={`tab ${tab === t.id ? 'on' : ''}`} onClick={() => setTab(t.id)}>
              <t.icon size={22} />{t.label}
            </button>
          ))}
        </nav>

        {sheetItem && (
          <ItemSheet item={sheetItem} folders={folders} favs={favs}
            onClose={() => setSheetItem(null)} onSend={sendItem} onEdit={openEditor}
            onToggleFav={toggleFav} anim={settings.anim} />
        )}
        {toast && <div className="toast">{toast}</div>}
      </div>

      {/* ── Правая десктоп-панель ── */}
      <aside className="side right">
        <div className="micro" style={{ color: '#71716b' }}>Что внутри</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 14 }}>
          {[
            { icon: Search, title: 'Поиск из 5 источников', text: 'Giphy, Tenor, Reddit, Imgflip и Openverse переключаются в настройках. Ключи вставляются прямо в приложении.' },
            { icon: FolderHeart, title: 'Папки и своё', text: 'Избранное по папкам со своими эмодзи и цветами, загрузка фото с телефона и папка «Мои картинки».' },
            { icon: Layers, title: 'Редактор комбинаций', text: 'Фон + GIF-стикер + текст сверху, снизу или где потянешь. Пресеты, шрифты, обводка, экспорт файлом.' },
            { icon: Palette, title: 'Темы в стиле OpenUI', text: 'Светлая и тёмная фирменные темы + 4 цветные палитры. Размер, прозрачность и сторона плавающей кнопки.' },
            { icon: Accessibility, title: 'Настоящий Android', text: 'Рядом в репозитории — нативный Kotlin-проект: AccessibilityService показывает кнопку только при наборе.' },
          ].map((f, i) => (
            <div key={i} style={{ background: '#fff', border: '1px solid #e0e0da', borderRadius: 20, padding: 16, display: 'flex', gap: 13 }}>
              <div style={{ width: 40, height: 40, flex: 'none', borderRadius: 13, background: '#0a0a0a', color: '#fff', display: 'grid', placeItems: 'center' }}><f.icon size={19} /></div>
              <div>
                <div style={{ fontWeight: 800, fontSize: 14.5 }}>{f.title}</div>
                <div style={{ fontSize: 13, color: '#6b6b66', lineHeight: 1.55, marginTop: 3 }}>{f.text}</div>
              </div>
            </div>
          ))}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 16, fontSize: 13, color: '#71716b' }}>
          <Check size={15} color="#16a34a" /> Это живое приложение: поиск, папки, редактор и настройки реально работают.
        </div>
      </aside>
    </div>
  );
}
