import React, { useState } from 'react';
import { Send, Download, Link2, Wand2, Heart, FolderDown, Check } from 'lucide-react';
import { Sheet, ImgWithFallback } from './ui.jsx';
import { fileNameOf } from '../lib/send.js';

export default function ItemSheet({ item, folders, favs, onClose, onSend, onEdit, onToggleFav, anim }) {
  const [pickFolder, setPickFolder] = useState(false);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  if (!item) return null;
  const favEntry = favs.find(f => f.item.id === item.id);
  const isFav = !!favEntry;

  const doSend = async () => {
    setBusy(true);
    try { await onSend(item); } finally { setBusy(false); }
  };
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(item.full);
      setCopied(true); setTimeout(() => setCopied(false), 1600);
    } catch { /* noop */ }
  };

  return (
    <Sheet onClose={onClose} anim={anim}>
      <div style={{ borderRadius: 20, overflow: 'hidden', border: '1px solid var(--border)', background: 'var(--surface2)', maxHeight: 380, display: 'flex', justifyContent: 'center' }}>
        <ImgWithFallback src={item.type === 'gif' ? item.full : item.preview} seedKey={item.id} alt={item.title}
          style={{ maxWidth: '100%', maxHeight: 380, objectFit: 'contain', display: 'block' }} />
      </div>

      <div style={{ marginTop: 14, fontWeight: 800, fontSize: 17, lineHeight: 1.3 }}>{item.title}</div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
        <span className="chip" style={{ pointerEvents: 'none', padding: '5px 11px', fontSize: 12 }}>{item.sourceLabel || item.source}</span>
        <span className="chip" style={{ pointerEvents: 'none', padding: '5px 11px', fontSize: 12 }}>{item.type === 'gif' ? 'Анимированный GIF' : item.type === 'meme' ? 'Шаблон мема' : 'Картинка'}</span>
        <span className="chip" style={{ pointerEvents: 'none', padding: '5px 11px', fontSize: 12, fontFamily: 'monospace' }}>{fileNameOf(item)}</span>
      </div>

      <button className="btn btn-primary" style={{ width: '100%', marginTop: 16, padding: 15 }} onClick={doSend} disabled={busy}>
        {busy ? <span className="spinner" /> : <Send size={17} />} Отправить как файл
      </button>
      <div style={{ fontSize: 12, color: 'var(--muted)', textAlign: 'center', marginTop: 7 }}>
        Скачается/поделится именно файлом .{item.type === 'gif' ? 'gif' : 'png'} — так его видно в любом мессенджере
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8, marginTop: 14 }}>
        <button className="btn btn-ghost btn-sm" onClick={() => onEdit(item)}><Wand2 size={15} /> В редактор</button>
        <button className="btn btn-ghost btn-sm" onClick={copyLink}>{copied ? <Check size={15} /> : <Link2 size={15} />} {copied ? 'Скопировано' : 'Ссылка'}</button>
        <button className="btn btn-ghost btn-sm" onClick={() => setPickFolder(v => !v)}>
          <Heart size={15} fill={isFav ? '#e11d48' : 'none'} color={isFav ? '#e11d48' : 'inherit'} /> {isFav ? 'В папке' : 'В избранное'}
        </button>
      </div>

      {pickFolder && (
        <div style={{ marginTop: 12, animation: 'popIn .25s both' }}>
          <div className="micro" style={{ marginBottom: 8 }}>Сохранить в папку</div>
          <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>
            {folders.map(f => (
              <button key={f.id} className={`chip ${favEntry?.folderId === f.id ? 'on' : ''}`}
                onClick={() => { onToggleFav(item, f.id); setPickFolder(false); }}>
                {f.emoji} {f.name}
              </button>
            ))}
          </div>
          {isFav && (
            <button className="btn btn-sm" style={{ marginTop: 10, color: 'var(--danger)' }} onClick={() => { onToggleFav(item, favEntry.folderId); setPickFolder(false); }}>
              Убрать из избранного
            </button>
          )}
        </div>
      )}
      <div style={{ height: 4 }} />
    </Sheet>
  );
}
