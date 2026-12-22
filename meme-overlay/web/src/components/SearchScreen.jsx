import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Search, Play, WifiOff, Flame } from 'lucide-react';
import { ImgWithFallback, FavHeart, TypeBadge, LogoMark } from './ui.jsx';
import { searchAll, DEMO_ITEMS } from '../lib/providers.js';
import { TRENDING } from '../lib/store.js';

const TYPE_FILTERS = [
  { id: 'all', label: 'Все' },
  { id: 'gif', label: 'GIF' },
  { id: 'meme', label: 'Мемы' },
  { id: 'image', label: 'Картинки' },
];

export default function SearchScreen({ settings, favs, onOpenItem, onToggleFav, onGoDemo }) {
  const [query, setQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState({});
  const [offlineDemo, setOfflineDemo] = useState(false);
  const reqRef = useRef(0);
  const favIds = useMemo(() => new Set(favs.map(f => f.item.id)), [favs]);

  useEffect(() => {
    const my = ++reqRef.current;
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await searchAll(query, settings);
        if (reqRef.current !== my) return;
        setItems(res.items);
        setStatus(res.status || {});
        setOfflineDemo(!!res.offlineDemo);
      } catch {
        if (reqRef.current !== my) return;
        setItems(DEMO_ITEMS); setOfflineDemo(true);
      } finally {
        if (reqRef.current === my) setLoading(false);
      }
    }, query ? 450 : 0);
    return () => clearTimeout(t);
  }, [query, settings.sources, settings.keys.giphy, settings.keys.tenor, settings.limit, settings.rating]);

  const visible = typeFilter === 'all' ? items : items.filter(i => i.type === typeFilter);
  const enabledSources = Object.entries(settings.sources).filter(([, v]) => v);

  return (
    <div className="pad">
      <div style={{ display: 'flex', alignItems: 'center', gap: 11, marginTop: 6 }}>
        <LogoMark />
        <div style={{ flex: 1 }}>
          <div className="h-display" style={{ fontSize: 19, fontWeight: 700, lineHeight: 1 }}>MemePop</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 3 }}>мемы и GIF поверх любого чата</div>
        </div>
        <button className="btn btn-primary btn-sm" onClick={onGoDemo}><Play size={14} fill="currentColor" /> Демо оверлея</button>
      </div>

      <div className="field" style={{ marginTop: 16 }}>
        <Search size={19} color="var(--muted)" />
        <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Найти любой мем или GIF… кот, смех, огонь" enterKeyHint="search" />
        {loading && <span className="spinner" style={{ width: 16, height: 16 }} />}
      </div>

      <div style={{ display: 'flex', gap: 7, overflowX: 'auto', padding: '12px 2px 4px', scrollbarWidth: 'none' }}>
        {TYPE_FILTERS.map(f => (
          <button key={f.id} className={`chip ${typeFilter === f.id ? 'on' : ''}`} onClick={() => setTypeFilter(f.id)}>{f.label}</button>
        ))}
        <span style={{ width: 1, background: 'var(--border)', margin: '4px 2px', flex: 'none' }} />
        {enabledSources.map(([id]) => (
          <span key={id} className="chip" style={{ pointerEvents: 'none', padding: '8px 11px', fontSize: 12 }}>
            <span style={{ width: 7, height: 7, borderRadius: 99, background: status[id]?.ok === false ? '#e11d48' : 'var(--ok)', flex: 'none' }} />
            {id === 'giphy' ? 'Giphy' : id === 'tenor' ? 'Tenor' : id === 'reddit' ? 'Reddit' : id === 'imgflip' ? 'Imgflip' : 'Openverse'}
            {status[id]?.count > 0 ? ` · ${status[id].count}` : ''}
          </span>
        ))}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 12, color: 'var(--muted)' }}>
        <Flame size={14} color="#ff6a3d" />
        <span style={{ fontSize: 12.5, fontWeight: 600 }}>Популярно:</span>
        <div style={{ display: 'flex', gap: 6, overflowX: 'auto', scrollbarWidth: 'none', padding: '2px 0' }}>
          {TRENDING.map(t => (
            <button key={t} className="chip" style={{ padding: '5px 11px', fontSize: 12.5 }} onClick={() => setQuery(t)}>{t}</button>
          ))}
        </div>
      </div>

      {offlineDemo && !loading && (
        <div className="card" style={{ display: 'flex', gap: 10, padding: '11px 14px', marginTop: 14, alignItems: 'center', background: 'var(--accentSoft)' }}>
          <WifiOff size={17} style={{ flex: 'none' }} />
          <div style={{ fontSize: 12.5, lineHeight: 1.45 }}>
            <b>Офлайн-подборка.</b> Внешние источники сейчас недоступны из браузера. В настройках можно вставить свои ключи Giphy/Tenor — поиск сразу станет живым.{' '}
            <span style={{ color: 'var(--muted)' }}>{Object.entries(status).filter(([, s]) => s && !s.ok).map(([id, s]) => `${id}: ${s.error}`).join(' · ')}</span>
          </div>
        </div>
      )}

      <div style={{ marginTop: 14 }}>
        {loading && items.length === 0 ? (
          <div className="masonry">
            {Array.from({ length: 9 }).map((_, i) => <div key={i} className="skel" style={{ height: [150, 210, 130, 180, 140, 220, 160, 190, 145][i], marginBottom: 8 }} />)}
          </div>
        ) : visible.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '48px 20px', color: 'var(--muted)' }}>
            <Search size={40} style={{ opacity: .5 }} />
            <div style={{ fontWeight: 700, color: 'var(--ink)', marginTop: 12 }}>Ничего не нашлось</div>
            <div style={{ fontSize: 13, marginTop: 5, lineHeight: 1.5 }}>Попробуй другое слово — например, «кот» или «смех» по-английски тоже работает.</div>
          </div>
        ) : (
          <div className={`masonry ${settings.gridCols === 2 ? 'cols2' : ''}`}>
            {visible.map((item, i) => (
              <div key={item.id} className="mitem" style={{ animationDelay: `${Math.min(i, 14) * 35}ms` }} onClick={() => onOpenItem(item)}>
                <ImgWithFallback src={item.preview} seedKey={item.id} alt={item.title} />
                <TypeBadge item={item} showBadges={settings.showBadges} />
                <FavHeart active={favIds.has(item.id)} onClick={() => onToggleFav(item)} />
              </div>
            ))}
          </div>
        )}
      </div>
      {loading && items.length > 0 && (
        <div style={{ display: 'flex', justifyContent: 'center', padding: 16 }}><span className="spinner" /></div>
      )}
    </div>
  );
}
