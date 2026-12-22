import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Search, Smile, Paperclip, ArrowUp, Phone, Video, MoreVertical, X, Delete, ChevronDown, Check, CheckCheck, Wand2 } from 'lucide-react';
import { ImgWithFallback, Sheet, FavHeart } from './ui.jsx';
import { searchAll } from '../lib/providers.js';
import { fileNameOf, formatSize } from '../lib/send.js';

const KEY_ROWS = ['йцукенгшщзхъ', 'фывапролджэ', 'ячсмитьбю'];
const EMOJIS = ['😀', '😂', '❤️', '🔥', '👍', '😎', '🎉', '🐱', '💯', '👀'];

const SEED = [
  { from: 'in', text: 'Привет! Ты видел новый мем про пятницу?' },
  { from: 'in', text: 'Скинь какой-нибудь смешной GIF, умираю со скуки 😭' },
  { from: 'out', text: 'Ща, секунду — у меня тут кнопка есть 😌' },
];

async function probeSize(url) {
  try {
    const r = await fetch(url, { mode: 'cors' });
    const b = await r.ok ? await r.blob() : null;
    return b?.size || 0;
  } catch { return 0; }
}

export default function OverlayDemo({ settings, favs, onToggleFav, onEdit, onToast }) {
  const [messages, setMessages] = useState(SEED);
  const [keyboardOpen, setKeyboardOpen] = useState(false);
  const [draft, setDraft] = useState('');
  const [sheetOpen, setSheetOpen] = useState(false);
  const [q, setQ] = useState('');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [offlineDemo, setOfflineDemo] = useState(false);
  const [bubblePosPx, setBubblePosPx] = useState(null); // {x,y} при перетаскивании
  const chatRef = useRef(null);
  const bubbleRef = useRef(null);
  const dragState = useRef(null);
  const scrollRef = useRef(null);
  const favIds = useMemo(() => new Set(favs.map(f => f.item.id)), [favs]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: 99999, behavior: 'smooth' });
  }, [messages, keyboardOpen]);

  useEffect(() => {
    if (!sheetOpen) return;
    let alive = true;
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await searchAll(q, settings);
        if (!alive) return;
        setItems(res.items.slice(0, 30));
        setOfflineDemo(!!res.offlineDemo);
      } finally { if (alive) setLoading(false); }
    }, q ? 400 : 0);
    return () => { alive = false; clearTimeout(t); };
  }, [sheetOpen, q, settings.sources, settings.keys.giphy]);

  const showBubble = settings.bubbleAuto ? keyboardOpen : true;

  const openSheet = () => {
    if (settings.bubbleVibrate) navigator.vibrate?.(12);
    setSheetOpen(true);
  };

  const sendItemToChat = async (item) => {
    const size = await probeSize(item.full);
    const name = fileNameOf(item);
    setMessages(m => [...m, { from: 'out', file: item, name, size }]);
    setSheetOpen(false);
    onToast?.(`Файл ${name} «отправлен» в чат`);
  };

  const sendText = () => {
    if (!draft.trim()) return;
    setMessages(m => [...m, { from: 'out', text: draft.trim() }]);
    setDraft('');
  };

  // Перетаскивание плавающей кнопки внутри области чата
  const bubbleDown = (e) => {
    e.preventDefault();
    const box = chatRef.current?.getBoundingClientRect();
    const b = bubbleRef.current?.getBoundingClientRect();
    if (!box || !b) return;
    dragState.current = { dx: e.clientX - b.left, dy: e.clientY - b.top, boxW: box.width, boxH: box.height, startX: e.clientX, startY: e.clientY };
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const bubbleMove = (e) => {
    if (!dragState.current || !chatRef.current) return;
    const { dx, dy, boxW, boxH } = dragState.current;
    const r = chatRef.current.getBoundingClientRect();
    const size = settings.bubbleSize;
    const x = Math.min(boxW - size, Math.max(0, e.clientX - r.left - dx));
    const y = Math.min(boxH - size, Math.max(0, e.clientY - r.top - dy));
    setBubblePosPx({ x, y });
  };
  const bubbleUp = (e) => {
    const wasDrag = dragState.current;
    dragState.current = null;
    if (!wasDrag) return;
    // Если почти не двигали — это тап: открываем меню
    const dist = Math.hypot(e.clientX - wasDrag.startX, e.clientY - wasDrag.startY);
    if (dist < 9) openSheet();
  };

  const bubbleStyle = bubblePosPx
    ? { left: bubblePosPx.x, top: bubblePosPx.y, width: settings.bubbleSize, height: settings.bubbleSize, opacity: settings.bubbleOpacity / 100 }
    : {
        right: settings.bubblePos === 'right' ? 14 : 'auto',
        left: settings.bubblePos === 'left' ? 14 : 'auto',
        bottom: 16, width: settings.bubbleSize, height: settings.bubbleSize, opacity: settings.bubbleOpacity / 100,
      };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', position: 'relative' }}>
      {/* Шапка мессенджера */}
      <div style={{ flex: 'none', display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px', borderBottom: '1px solid var(--border)', background: 'var(--bg)', zIndex: 5 }}>
        <div style={{ width: 38, height: 38, borderRadius: '50%', background: 'linear-gradient(135deg,#ff9a5a,#ff5a8a)', display: 'grid', placeItems: 'center', color: '#fff', fontWeight: 800, fontSize: 15 }}>А</div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 750, fontSize: 15 }}>Анна · чат для демо</div>
          <div style={{ fontSize: 12, color: 'var(--ok)', fontWeight: 600 }}>в сети</div>
        </div>
        <Phone size={19} color="var(--muted)" />
        <Video size={21} color="var(--muted)" />
        <MoreVertical size={19} color="var(--muted)" />
      </div>

      <div style={{ padding: '8px 14px', background: 'var(--accentSoft)', borderBottom: '1px solid var(--border)', fontSize: 12.5, lineHeight: 1.45, flex: 'none', zIndex: 5 }}>
        👆 <b>Нажми на поле ввода</b> — появится клавиатура, а поверх неё всплывёт <b>кнопка MemePop</b>.
        Её можно таскать пальцем. Тап по кнопке открывает меню с поиском мемов.
      </div>

      {/* Область чата */}
      <div ref={chatRef} style={{ flex: 1, minHeight: 0, position: 'relative', display: 'flex', flexDirection: 'column' }} className="chatbg">
        <div ref={scrollRef} style={{ flex: 1, overflowY: 'auto', padding: '14px 12px 86px', display: 'flex', flexDirection: 'column', gap: 8, scrollbarWidth: 'none' }}>
          <div style={{ alignSelf: 'center', fontSize: 11, fontWeight: 700, background: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--muted)', padding: '4px 10px', borderRadius: 99 }}>Сегодня</div>
          {messages.map((m, i) => (
            <div key={i} className={`msg ${m.from === 'in' ? 'msg-in' : 'msg-out'}`} style={m.file ? { padding: 6, width: 'min(240px,72%)' } : undefined}>
              {m.file ? (
                <div>
                  <div style={{ borderRadius: 13, overflow: 'hidden' }}>
                    <ImgWithFallback src={m.file.full} seedKey={m.file.id} alt={m.file.title} style={{ width: '100%', display: 'block', maxHeight: 230, objectFit: 'cover' }} />
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 7, padding: '7px 4px 2px', fontSize: 12 }}>
                    <span style={{ fontSize: 16 }}>{m.file.type === 'gif' ? '🎬' : '🖼️'}</span>
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{m.name}</div>
                      <div style={{ opacity: .75 }}>{m.file.type === 'gif' ? 'GIF' : 'через MemePop'} · файл{formatSize(m.size) !== 'файл' ? ` · ${formatSize(m.size)}` : ''}</div>
                    </span>
                    <CheckCheck size={16} style={{ opacity: .85, flex: 'none' }} />
                  </div>
                </div>
              ) : (
                <div>
                  <div style={{ fontSize: 14.5, lineHeight: 1.4 }}>{m.text}</div>
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 3, alignItems: 'center', fontSize: 11, opacity: .7, marginTop: 3 }}>
                    21:4{i % 10} {m.from === 'out' ? <CheckCheck size={13} /> : <Check size={13} />}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Плавающая кнопка поверх мессенджера */}
        {showBubble && !sheetOpen && (
          <div
            key={`bubble-${settings.bubbleSize}-${settings.bubblePos}`}
            ref={bubbleRef}
            className="bubblefab"
            style={bubbleStyle}
            onPointerDown={bubbleDown}
            onPointerMove={bubbleMove}
            onPointerUp={bubbleUp}
            onPointerCancel={() => { dragState.current = null; }}
            title="MemePop — открыть мемы"
          >
            <span className="pulse" />
            <Smile size={Math.round(settings.bubbleSize * 0.52)} strokeWidth={2.2} />
          </div>
        )}
      </div>

      {/* Поле ввода */}
      <div style={{ flex: 'none', display: 'flex', alignItems: 'center', gap: 8, padding: '9px 12px', background: 'var(--bg)', borderTop: '1px solid var(--border)', zIndex: 5 }}>
        <button className="iconbtn" style={{ border: 'none', background: 'transparent' }} onClick={() => setKeyboardOpen(v => !v)}><Paperclip size={21} color="var(--muted)" /></button>
        <div className="field" style={{ flex: 1, minHeight: 44 }} onClick={() => setKeyboardOpen(true)}>
          <input value={draft} onChange={e => setDraft(e.target.value)}
            onFocus={() => setKeyboardOpen(true)}
            onKeyDown={e => { if (e.key === 'Enter') sendText(); }}
            placeholder="Сообщение…" />
          <Smile size={20} color="var(--muted)" />
        </div>
        <button className="iconbtn" style={{ background: 'var(--primary)', color: 'var(--primaryInk)', border: 'none' }} onClick={sendText}><ArrowUp size={19} /></button>
      </div>

      {/* Фейковая клавиатура */}
      {keyboardOpen && (
        <div className="kbd" style={{ flex: 'none' }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 8 }}>
            <button onClick={() => setKeyboardOpen(false)} style={{ background: 'none', border: 'none', color: 'var(--muted)', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 4, font: '600 12px var(--font)' }}>
              <ChevronDown size={16} /> свернуть клавиатуру
            </button>
          </div>
          {KEY_ROWS.map((row, ri) => (
            <div className="kbdrow" key={ri}>
              {row.split('').map(ch => (
                <button key={ch} className="key" onClick={() => setDraft(d => d + ch)}>{ch}</button>
              ))}
              {ri === 2 && <button className="key wide" onClick={() => setDraft(d => d.slice(0, -1))}><Delete size={17} /></button>}
            </div>
          ))}
          <div className="kbdrow">
            {EMOJIS.map(em => (
              <button key={em} className="key" style={{ fontSize: 19, background: 'transparent', border: 'none', boxShadow: 'none' }} onClick={() => setDraft(d => d + em)}>{em}</button>
            ))}
          </div>
          <div className="kbdrow" style={{ marginBottom: 0 }}>
            <button className="key wide" style={{ maxWidth: 64 }}>123</button>
            <button className="key" style={{ maxWidth: 'none', flex: 2.4 }} onClick={() => setDraft(d => d + ' ')}>пробел</button>
            <button className="key wide" style={{ maxWidth: 64 }} onClick={sendText}>отпр.</button>
          </div>
        </div>
      )}

      {/* Шторка MemePop поверх чата */}
      {sheetOpen && (
        <Sheet onClose={() => setSheetOpen(false)} anim={settings.anim} maxHeight="86%">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 11 }}>
            <div style={{ width: 34, height: 34, borderRadius: 12, background: 'linear-gradient(145deg,#7c3dff,#ff5a8a)', color: '#fff', display: 'grid', placeItems: 'center', flex: 'none' }}>
              <Smile size={19} />
            </div>
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 800, fontSize: 15, lineHeight: 1.1 }}>MemePop поверх чата</div>
              <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>{offlineDemo ? 'офлайн-подборка · ключи в настройках' : 'Giphy · Reddit · Imgflip · Openverse ищут сразу'}</div>
            </div>
            <button className="iconbtn" onClick={() => setSheetOpen(false)}><X size={17} /></button>
          </div>

          <div className="field" style={{ marginBottom: 10 }}>
            <Search size={18} color="var(--muted)" />
            <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Поиск мема или GIF… «кот», «смех», «огонь»" />
            {loading && <span className="spinner" style={{ width: 15, height: 15 }} />}
          </div>

          {loading && items.length === 0 ? (
            <div className="masonry">
              {Array.from({ length: 6 }).map((_, i) => <div key={i} className="skel" style={{ height: [140, 190, 120, 170, 130, 180][i], marginBottom: 8 }} />)}
            </div>
          ) : items.length === 0 ? (
            <div style={{ textAlign: 'center', padding: '30px 16px', color: 'var(--muted)', fontSize: 13.5 }}>Ничего не нашлось 😢 Попробуй «кот» или «funny».</div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 8, paddingBottom: 6 }}>
              {items.map((item, i) => (
                <div key={item.id} style={{ position: 'relative', borderRadius: 14, overflow: 'hidden', cursor: 'pointer', border: '1px solid var(--border)', background: 'var(--surface2)', animation: `popIn .3s ${Math.min(i, 12) * 30}ms both` }} onClick={() => sendItemToChat(item)}>
                  <ImgWithFallback src={item.preview} seedKey={item.id} alt={item.title} style={{ width: '100%', height: 108, objectFit: 'cover', display: 'block' }} />
                  <span className="badge badge-type" style={{ fontSize: 9 }}>{item.type === 'gif' ? 'GIF' : item.type === 'meme' ? 'МЕМ' : 'IMG'}</span>
                  <FavHeart active={favIds.has(item.id)} onClick={() => onToggleFav(item)} />
                  <button
                    onClick={(e) => { e.stopPropagation(); onEdit(item); }}
                    style={{ position: 'absolute', bottom: 6, right: 6, width: 30, height: 30, borderRadius: 99, border: 'none', background: 'rgba(255,255,255,.92)', display: 'grid', placeItems: 'center', cursor: 'pointer', color: '#111' }}
                    title="Сделать свой мем из этого">
                    <Wand2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
          <div style={{ fontSize: 12, color: 'var(--muted)', textAlign: 'center', padding: '8px 0 2px' }}>
            Тап по картинке = отправить <b>файлом</b> в этот чат · ❤️ сохраняет в избранное · палочка — в редактор
          </div>
        </Sheet>
      )}
    </div>
  );
}
