import React, { useState } from 'react';
import { Heart, SmilePlus } from 'lucide-react';

export function ImgWithFallback({ src, alt = '', className, style, seedKey }) {
  const [err, setErr] = useState(false);
  const fallback = `https://picsum.photos/seed/${encodeURIComponent(seedKey || src || 'memepop')}/600/600`;
  return (
    <img
      src={err ? fallback : src}
      alt={alt}
      className={className}
      style={style}
      loading="lazy"
      onError={() => setErr(true)}
      draggable={false}
    />
  );
}

export function Toggle({ value, onChange, label, desc }) {
  return (
    <div className="rowline" style={{ width: '100%' }}>
      <div style={{ flex: 1, minWidth: 0 }}>
        {label && <div style={{ fontWeight: 600, fontSize: 14.5 }}>{label}</div>}
        {desc && <div style={{ fontSize: 12.5, color: 'var(--muted)', marginTop: 2, lineHeight: 1.45 }}>{desc}</div>}
      </div>
      <button type="button" className={`switch ${value ? 'on' : ''}`} onClick={() => onChange(!value)} aria-label={label} />
    </div>
  );
}

export function Sheet({ children, onClose, anim, maxHeight }) {
  return (
    <div className="sheetwrap">
      <div className="scrim" onClick={onClose} />
      <div className={`sheet ${anim ? '' : 'anim-off'}`} style={maxHeight ? { maxHeight } : undefined}>
        <div className="handle" />
        {children}
      </div>
    </div>
  );
}

export function FavHeart({ active, onClick }) {
  return (
    <button
      className={`favheart ${active ? 'on' : ''}`}
      onClick={(e) => { e.stopPropagation(); onClick?.(); }}
      aria-label="В избранное"
    >
      <Heart size={17} fill={active ? 'currentColor' : 'none'} strokeWidth={2.4} />
    </button>
  );
}

export function TypeBadge({ item, showBadges = true }) {
  const label = item.type === 'gif' ? 'GIF' : item.type === 'meme' ? 'МЕМ' : 'IMG';
  return (
    <>
      <span className="badge badge-type">{item.type === 'gif' ? '✦ ' : ''}{label}</span>
      {showBadges && <span className="badge badge-src">{item.sourceLabel || item.source}</span>}
    </>
  );
}

export function LogoMark({ size = 40 }) {
  return (
    <div style={{ width: size, height: size, borderRadius: size * 0.32, background: 'var(--primary)', color: 'var(--primaryInk)', display: 'grid', placeItems: 'center', flex: 'none', boxShadow: 'var(--shadow)' }}>
      <SmilePlus size={size * 0.55} strokeWidth={2.2} />
    </div>
  );
}

export function SectionTitle({ children, right }) {
  return (
    <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', margin: '22px 0 10px' }}>
      <div className="micro">{children}</div>
      {right}
    </div>
  );
}
