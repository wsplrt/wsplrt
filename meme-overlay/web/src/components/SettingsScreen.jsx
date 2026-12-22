import React, { useRef } from 'react';
import { Smile, KeyRound, Download, Upload, Trash2, Palette, CircleDot, Database } from 'lucide-react';
import { Toggle, SectionTitle } from './ui.jsx';
import { SOURCE_META } from '../lib/providers.js';
import { THEMES } from '../lib/store.js';

export default function SettingsScreen({ settings, onChange, favCount, folderCount, onExport, onImport, onReset }) {
  const set = (patch) => onChange(patch);
  const setSource = (id, v) => onChange({ sources: { ...settings.sources, [id]: v } });
  const setKey = (id, v) => onChange({ keys: { ...settings.keys, [id]: v } });
  const importRef = useRef(null);
  const bubbleSize = settings.bubbleSize;

  return (
    <div className="pad">
      <div style={{ marginTop: 6 }}>
        <div className="h-display" style={{ fontSize: 21, fontWeight: 700 }}>Настройки</div>
        <div style={{ fontSize: 13, color: 'var(--muted)', marginTop: 4 }}>Источники, плавающая кнопка, темы и данные</div>
      </div>

      <SectionTitle right={<KeyRound size={14} color="var(--muted)" />}>Откуда берутся мемы и GIF</SectionTitle>
      <div className="card" style={{ padding: '4px 14px' }}>
        {SOURCE_META.map(src => (
          <div key={src.id}>
            <Toggle label={src.name} desc={src.desc} value={!!settings.sources[src.id]} onChange={v => setSource(src.id, v)} />
            {src.id === 'giphy' && settings.sources.giphy && (
              <div style={{ padding: '2px 0 12px' }}>
                <input className="input" placeholder="API-ключ Giphy" value={settings.keys.giphy || ''}
                  onChange={e => setKey('giphy', e.target.value)} autoComplete="off" />
                <div style={{ fontSize: 11.5, color: 'var(--muted)', marginTop: 5 }}>Демо-ключ dc6zaTOx… работает из коробки. Свой бесплатный ключ — на developers.giphy.com</div>
              </div>
            )}
            {src.id === 'tenor' && settings.sources.tenor && (
              <div style={{ padding: '2px 0 12px' }}>
                <input className="input" placeholder="API-ключ Tenor (Google)" value={settings.keys.tenor || ''}
                  onChange={e => setKey('tenor', e.target.value)} autoComplete="off" />
                <div style={{ fontSize: 11.5, color: 'var(--muted)', marginTop: 5 }}>Получить: developers.google.com/tenor — бесплатно за минуту</div>
              </div>
            )}
          </div>
        ))}
        <div style={{ padding: '12px 0 14px' }}>
          <label style={{ fontSize: 13, fontWeight: 600 }}>Сколько результатов с каждого источника <span style={{ color: 'var(--muted)' }}>· {settings.limit}</span></label>
          <input type="range" min={12} max={48} step={6} value={settings.limit} onChange={e => set({ limit: +e.target.value })} style={{ marginTop: 8 }} />
          <label style={{ fontSize: 13, fontWeight: 600, display: 'block', marginTop: 14 }}>Фильтр контента</label>
          <div className="seg" style={{ marginTop: 7 }}>
            {['g', 'pg', 'pg-13', 'r'].map(r => (
              <button key={r} className={settings.rating === r ? 'on' : ''} onClick={() => set({ rating: r })}>{r}</button>
            ))}
          </div>
        </div>
      </div>

      <SectionTitle right={<CircleDot size={14} color="var(--muted)" />}>Плавающая кнопка поверх чатов</SectionTitle>
      <div className="card" style={{ padding: 14 }}>
        <div className="micro" style={{ marginBottom: 10 }}>Живой предпросмотр</div>
        <div style={{ position: 'relative', height: 132, borderRadius: 18, background: 'var(--bg2)', border: '1px solid var(--border)', overflow: 'hidden' }}>
          <div style={{ position: 'absolute', left: 12, top: 12, padding: '7px 11px', borderRadius: 14, background: 'var(--surface)', border: '1px solid var(--border)', fontSize: 12, maxWidth: '62%' }}>Привет! Скинь мем 😄</div>
          <div style={{ position: 'absolute', right: 12, top: 52, padding: '7px 11px', borderRadius: 14, background: 'var(--primary)', color: 'var(--primaryInk)', fontSize: 12 }}>щас, секунду</div>
          <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, display: 'flex', gap: 4, padding: 7, background: 'var(--surface2)', borderTop: '1px solid var(--border)' }}>
            {Array.from({ length: 10 }).map((_, i) => <div key={i} style={{ flex: 1, height: 26, borderRadius: 6, background: 'var(--surface)', border: '1px solid var(--border)' }} />)}
          </div>
          <div style={{
            position: 'absolute', bottom: 40, [settings.bubblePos === 'right' ? 'right' : 'left']: 14,
            width: bubbleSize, height: bubbleSize, borderRadius: '50%', opacity: settings.bubbleOpacity / 100,
            background: 'linear-gradient(145deg,#7c3dff,#ff5a8a)', color: '#fff', display: 'grid', placeItems: 'center',
            border: '2.5px solid rgba(255,255,255,.9)', boxShadow: '0 10px 24px rgba(124,61,255,.4)', transition: 'all .25s cubic-bezier(.22,1.3,.36,1)',
          }}>
            <Smile size={Math.round(bubbleSize * 0.48)} />
          </div>
        </div>

        <div style={{ marginTop: 16 }}>
          <label style={{ fontSize: 13, fontWeight: 600 }}>Размер кнопки <span style={{ color: 'var(--muted)' }}>· {bubbleSize}px</span></label>
          <input type="range" min={44} max={88} value={bubbleSize} onChange={e => set({ bubbleSize: +e.target.value })} style={{ marginTop: 8 }} />
        </div>
        <label style={{ fontSize: 13, fontWeight: 600, display: 'block', marginTop: 12 }}>Сторона экрана</label>
        <div className="seg" style={{ marginTop: 7 }}>
          <button className={settings.bubblePos === 'right' ? 'on' : ''} onClick={() => set({ bubblePos: 'right' })}>Справа</button>
          <button className={settings.bubblePos === 'left' ? 'on' : ''} onClick={() => set({ bubblePos: 'left' })}>Слева</button>
        </div>
        <div style={{ marginTop: 14 }}>
          <label style={{ fontSize: 13, fontWeight: 600 }}>Прозрачность <span style={{ color: 'var(--muted)' }}>· {settings.bubbleOpacity}%</span></label>
          <input type="range" min={45} max={100} value={settings.bubbleOpacity} onChange={e => set({ bubbleOpacity: +e.target.value })} style={{ marginTop: 8 }} />
        </div>
        <Toggle label="Показывать только при открытой клавиатуре" desc="На Android это делает AccessibilityService («спец. возможности»): кнопка всплывает, когда ты печатаешь в любом приложении"
          value={settings.bubbleAuto} onChange={v => set({ bubbleAuto: v })} />
        <Toggle label="Вибрация при нажатии" desc="Короткий haptic-отклик, как в Telegram" value={settings.bubbleVibrate} onChange={v => set({ bubbleVibrate: v })} />
        <Toggle label="Плавные анимации шторки" desc="Меню выезжает снизу с пружинкой, кнопка «выпрыгивает» при появлении" value={settings.anim} onChange={v => set({ anim: v })} />
      </div>

      <SectionTitle right={<Palette size={14} color="var(--muted)" />}>Тема и палитры</SectionTitle>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 9 }}>
        {THEMES.map(t => (
          <div key={t.id} className={`card thecard ${settings.theme === t.id ? 'on' : ''}`} onClick={() => set({ theme: t.id })} style={{ padding: 12 }}>
            <div style={{ display: 'flex', gap: 5, marginBottom: 8 }}>
              {t.swatches.map(c => <span key={c} style={{ width: 22, height: 22, borderRadius: 8, background: c, border: '1px solid var(--border)' }} />)}
            </div>
            <div style={{ fontWeight: 700, fontSize: 13.5, lineHeight: 1.25 }}>{t.name}</div>
            <div style={{ fontSize: 11.5, color: 'var(--muted)', marginTop: 3, lineHeight: 1.4 }}>{t.desc}</div>
          </div>
        ))}
      </div>
      <SectionTitle>Внешний вид поиска</SectionTitle>
      <div className="card" style={{ padding: '4px 14px' }}>
        <Toggle label="Плотность плитки" desc="3 колонки — компактно, 2 — крупно и с подписями провайдеров"
          value={settings.gridCols === 2} onChange={v => set({ gridCols: v ? 2 : 3 })} />
        <Toggle label="Бейджи источников" desc="Подписи Giphy / Reddit / Imgflip на каждой карточке" value={settings.showBadges} onChange={v => set({ showBadges: v })} />
      </div>

      <SectionTitle right={<Database size={14} color="var(--muted)" />}>Мои данные</SectionTitle>
      <div className="card" style={{ padding: '4px 14px' }}>
        <div className="rowline">
          <div style={{ flex: 1, fontSize: 13.5 }}>В коллекции: <b>{favCount}</b> картинок · <b>{folderCount}</b> папок</div>
        </div>
        <div style={{ display: 'flex', gap: 8, padding: '12px 0' }}>
          <button className="btn btn-ghost btn-sm" style={{ flex: 1 }} onClick={onExport}><Download size={14} /> Экспорт JSON</button>
          <button className="btn btn-ghost btn-sm" style={{ flex: 1 }} onClick={() => importRef.current?.click()}><Upload size={14} /> Импорт</button>
          <input ref={importRef} type="file" accept="application/json" hidden onChange={async e => { await onImport(e.target.files?.[0]); e.target.value = ''; }} />
        </div>
        <button className="btn btn-sm" style={{ width: '100%', color: 'var(--danger)', marginBottom: 12 }} onClick={onReset}>
          <Trash2 size={14} /> Сбросить всё (настройки, папки, избранное)
        </button>
      </div>

      <div style={{ fontSize: 12, color: 'var(--muted)', lineHeight: 1.6, marginTop: 16, padding: '0 4px' }}>
        MemePop хранит коллекцию локально на устройстве. GIF и картинки в чаты уходят файлами, а не ссылками —
        так их видно даже там, где внешние ссылки не превьюятся.
      </div>
    </div>
  );
}
