import React, { useMemo, useRef, useState } from 'react';
import { Plus, Search, Send, Wand2, FolderInput, Trash2, Pencil, X, Upload, FolderPlus, Check } from 'lucide-react';
import { ImgWithFallback, TypeBadge } from './ui.jsx';

const EMOJIS = ['❤️', '😂', '🔥', '🐱', '🎉', '💬', '⭐', '🪩', '😎', '🌈'];
const COLORS = ['#ff5a7a', '#ffb020', '#4f7cff', '#7c3dff', '#16a34a', '#ff6a3d', '#0ea5b7', '#111111'];

export default function FavoritesScreen({
  favs, folders, onOpenItem, onSend, onEdit, onRemove, onMove,
  onCreateFolder, onRenameFolder, onDeleteFolder, onUploadImages,
}) {
  const [selected, setSelected] = useState('all');
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState('');
  const [newEmoji, setNewEmoji] = useState('⭐');
  const [newColor, setNewColor] = useState(COLORS[0]);
  const [movingKey, setMovingKey] = useState(null);
  const [renaming, setRenaming] = useState(false);
  const [renameVal, setRenameVal] = useState('');
  const fileRef = useRef(null);

  const visible = selected === 'all' ? favs : favs.filter(f => f.folderId === selected);
  const activeFolder = folders.find(f => f.id === selected);
  const countOf = (id) => favs.filter(f => f.folderId === id).length;

  const create = () => {
    const name = newName.trim();
    if (!name) return;
    const id = onCreateFolder({ name, emoji: newEmoji, color: newColor });
    setNewName(''); setCreating(false); setSelected(id);
  };
  const extras = useMemo(() => [], []);

  return (
    <div className="pad">
      <div style={{ display: 'flex', alignItems: 'flex-start', marginTop: 6 }}>
        <div style={{ flex: 1 }}>
          <div className="h-display" style={{ fontSize: 21, fontWeight: 700 }}>Избранное</div>
          <div style={{ fontSize: 13, color: 'var(--muted)', marginTop: 4 }}>Папки с любимыми мемами, GIF и своими картинками</div>
        </div>
        <button className="iconbtn" title="Загрузить свои картинки" onClick={() => fileRef.current?.click()}><Upload size={18} /></button>
        <input ref={fileRef} type="file" accept="image/*" multiple hidden
          onChange={async e => { await onUploadImages(e.target.files); e.target.value = ''; }} />
      </div>

      <div style={{ display: 'flex', gap: 8, overflowX: 'auto', padding: '16px 2px 6px', scrollbarWidth: 'none' }}>
        <div className={`card foldercard ${selected === 'all' ? 'on' : ''}`} onClick={() => setSelected('all')}
          style={{ padding: '12px 16px', flex: 'none', minWidth: 104 }}>
          <div style={{ fontSize: 24 }}>🗂️</div>
          <div style={{ fontWeight: 700, fontSize: 13.5, marginTop: 5 }}>Все</div>
          <div style={{ fontSize: 12, color: 'var(--muted)' }}>{favs.length} шт.</div>
        </div>
        {folders.map(f => (
          <div key={f.id} className={`card foldercard ${selected === f.id ? 'on' : ''}`} onClick={() => setSelected(f.id)}
            style={{ padding: '12px 16px', flex: 'none', minWidth: 104, position: 'relative' }}>
            <span style={{ position: 'absolute', top: 0, left: 16, right: 16, height: 4, borderRadius: '0 0 6px 6px', background: f.color }} />
            <div style={{ fontSize: 24 }}>{f.emoji}</div>
            <div style={{ fontWeight: 700, fontSize: 13.5, marginTop: 5, maxWidth: 110, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.name}</div>
            <div style={{ fontSize: 12, color: 'var(--muted)' }}>{countOf(f.id)} шт.</div>
          </div>
        ))}
        <div className="card foldercard" onClick={() => setCreating(v => !v)}
          style={{ padding: '12px 16px', flex: 'none', minWidth: 104, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', borderStyle: 'dashed', gap: 4 }}>
          <FolderPlus size={24} />
          <div style={{ fontWeight: 700, fontSize: 13 }}>Новая папка</div>
        </div>
      </div>

      {creating && (
        <div className="card" style={{ padding: 16, marginTop: 10, animation: 'popIn .28s both' }}>
          <div className="micro" style={{ marginBottom: 10 }}>Новая папка</div>
          <input className="input" placeholder="Название, например «Реакции котов»" value={newName} onChange={e => setNewName(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && create()} autoFocus />
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 12 }}>
            {EMOJIS.map(e => (
              <button key={e} className="chip" style={{ padding: '7px 10px', fontSize: 16, ...(newEmoji === e ? { background: 'var(--primary)', color: 'var(--primaryInk)' } : {}) }} onClick={() => setNewEmoji(e)}>{e}</button>
            ))}
          </div>
          <div className="swatches" style={{ marginTop: 12 }}>
            {COLORS.map(c => (
              <button key={c} className={`swatch ${newColor === c ? 'on' : ''}`} style={{ background: c, width: 30, height: 30 }} onClick={() => setNewColor(c)} />
            ))}
          </div>
          <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
            <button className="btn btn-primary btn-sm" style={{ flex: 1 }} onClick={create} disabled={!newName.trim()}><Plus size={15} /> Создать</button>
            <button className="btn btn-ghost btn-sm" onClick={() => setCreating(false)}>Отмена</button>
          </div>
        </div>
      )}

      {activeFolder && (
        <div className="card" style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '10px 12px', marginTop: 12 }}>
          <span style={{ fontSize: 20 }}>{activeFolder.emoji}</span>
          {renaming ? (
            <>
              <input className="input" style={{ flex: 1, padding: '8px 10px' }} value={renameVal} onChange={e => setRenameVal(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') { onRenameFolder(activeFolder.id, renameVal.trim() || activeFolder.name); setRenaming(false); } }} autoFocus />
              <button className="iconbtn" style={{ width: 36, height: 36 }} onClick={() => { onRenameFolder(activeFolder.id, renameVal.trim() || activeFolder.name); setRenaming(false); }}><Check size={16} /></button>
            </>
          ) : (
            <>
              <div style={{ flex: 1, fontWeight: 700, fontSize: 14 }}>{activeFolder.name} · {countOf(activeFolder.id)}</div>
              <button className="iconbtn" style={{ width: 36, height: 36 }} title="Переименовать" onClick={() => { setRenameVal(activeFolder.name); setRenaming(true); }}><Pencil size={15} /></button>
              <button className="iconbtn" style={{ width: 36, height: 36, color: 'var(--danger)' }} title="Удалить папку (картинки останутся в «Все» — нет, удалятся вместе с папкой)"
                onClick={() => { onDeleteFolder(activeFolder.id); setSelected('all'); }}><Trash2 size={15} /></button>
            </>
          )}
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        {visible.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '44px 24px', color: 'var(--muted)' }}>
            <div style={{ fontSize: 44 }}>{selected === 'all' ? '🫥' : activeFolder?.emoji}</div>
            <div style={{ fontWeight: 700, color: 'var(--ink)', marginTop: 10 }}>Здесь пока пусто</div>
            <div style={{ fontSize: 13, marginTop: 5, lineHeight: 1.55 }}>
              Нажми ❤️ на любом меме в поиске, сделай свой в редакторе или загрузи картинки кнопкой выше.
            </div>
            <button className="btn btn-soft btn-sm" style={{ marginTop: 14 }} onClick={() => fileRef.current?.click()}><Upload size={14} /> Загрузить свои картинки</button>
          </div>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            {visible.map((entry, i) => (
              <div key={entry.key + i} className="card" style={{ overflow: 'hidden', animation: 'popIn .3s both', animationDelay: `${Math.min(i, 10) * 40}ms` }}>
                <div style={{ position: 'relative', cursor: 'pointer' }} onClick={() => onOpenItem(entry.item)}>
                  <ImgWithFallback src={entry.item.preview} seedKey={entry.item.id} alt={entry.item.title} style={{ width: '100%', height: 132, objectFit: 'cover', display: 'block' }} />
                  <TypeBadge item={entry.item} />
                  {entry.item.custom && <span className="badge" style={{ top: 7, right: 7, background: '#7c3dff', color: '#fff' }}>МОЁ ✨</span>}
                </div>
                <div style={{ padding: '9px 10px 10px' }}>
                  <div style={{ fontSize: 12.5, fontWeight: 650, lineHeight: 1.3, minHeight: 32, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{entry.item.title}</div>
                  <div style={{ display: 'flex', gap: 5, marginTop: 7 }}>
                    <button className="btn btn-primary btn-sm" style={{ flex: 1, padding: '8px 4px' }} onClick={() => onSend(entry.item)}><Send size={14} /> Отправить</button>
                    <button className="iconbtn" style={{ width: 36, height: 36 }} title="В редактор" onClick={() => onEdit(entry.item)}><Wand2 size={15} /></button>
                    <button className="iconbtn" style={{ width: 36, height: 36 }} title="Переместить в папку" onClick={() => setMovingKey(movingKey === entry.key + i ? null : entry.key + i)}><FolderInput size={15} /></button>
                    <button className="iconbtn" style={{ width: 36, height: 36, color: 'var(--danger)' }} title="Удалить" onClick={() => onRemove(entry.key)}><X size={15} /></button>
                  </div>
                  {movingKey === entry.key + i && (
                    <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', marginTop: 8, animation: 'popIn .2s both' }}>
                      {folders.filter(f => f.id !== entry.folderId).map(f => (
                        <button key={f.id} className="chip" style={{ padding: '5px 10px', fontSize: 12 }} onClick={() => { onMove(entry.key, f.id); setMovingKey(null); }}>
                          {f.emoji} {f.name}
                        </button>
                      ))}
                      {folders.length <= 1 && <span style={{ fontSize: 12, color: 'var(--muted)' }}>Создай ещё папку выше</span>}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
      {extras}
    </div>
  );
}
