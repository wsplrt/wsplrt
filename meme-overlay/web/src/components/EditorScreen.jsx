import React, { useMemo, useRef, useState } from 'react';
import { ImagePlus, Sticker, Type, Download, Share2, Save, Layers, Wand2, X, Upload } from 'lucide-react';
import { ImgWithFallback, Sheet, SectionTitle } from './ui.jsx';
import { DEMO_ITEMS } from '../lib/providers.js';
import { loadImageEl, fileNameOf } from '../lib/send.js';
import { uid } from '../lib/store.js';

const FONTS = [
  { id: 'Impact, "Arial Black", sans-serif', label: 'Impact — классика мемов' },
  { id: '"Unbounded", sans-serif', label: 'Unbounded — современный' },
  { id: 'Inter, sans-serif', label: 'Inter — чистый' },
  { id: '"Arial Black", sans-serif', label: 'Arial Black — жирный' },
];
const TEXT_COLORS = ['#ffffff', '#111111', '#ffd400', '#ff5a5a', '#7c3dff', '#2fb9ff', '#3ddc84', '#ff8ac2'];
const ASPECTS = { '1:1': [1, 1], '4:5': [4, 5], '9:16': [9, 16], '16:9': [16, 9] };

function strokeShadow(px, color) {
  const parts = [];
  for (let dx = -px; dx <= px; dx += Math.max(1, Math.floor(px / 2)))
    for (let dy = -px; dy <= px; dy += Math.max(1, Math.floor(px / 2)))
      parts.push(`${dx}px ${dy}px 0 ${color}`);
  return parts.join(',');
}

export default function EditorScreen({ initialItem, folders, favs, onSaveCreation, onCreateFolder, onToast, anim }) {
  const [base, setBase] = useState(initialItem || DEMO_ITEMS[0]);
  const [aspect, setAspect] = useState('1:1');
  const [topText, setTopText] = useState('КОГДА СКАЧАЛ');
  const [bottomText, setBottomText] = useState('И УВИДЕЛ ЭТО');
  const [customText, setCustomText] = useState('');
  const [customPos, setCustomPos] = useState({ x: 50, y: 50 });
  const [customSize, setCustomSize] = useState(11);
  const [textColor, setTextColor] = useState('#ffffff');
  const [stroke, setStroke] = useState(5);
  const [font, setFont] = useState(FONTS[0].id);
  const [sticker, setSticker] = useState(null);
  const [stickerPos, setStickerPos] = useState({ x: 70, y: 68 });
  const [stickerScale, setStickerScale] = useState(38);
  const [stickerRot, setStickerRot] = useState(0);
  const [picker, setPicker] = useState(null); // 'base' | 'sticker'
  const [pickerQuery, setPickerQuery] = useState('');
  const [saveFolder, setSaveFolder] = useState(folders[0]?.id || 'fav');
  const [newFolderName, setNewFolderName] = useState('');
  const [busy, setBusy] = useState(false);
  const boxRef = useRef(null);
  const dragRef = useRef(null);
  const uploadRef = useRef(null);
  const uploadTarget = useRef('base');

  const [aw, ah] = ASPECTS[aspect];
  const boxStyle = { aspectRatio: `${aw}/${ah}`, maxHeight: aspect === '9:16' ? 430 : undefined };

  const pickerItems = useMemo(() => {
    const pool = [...favs.map(f => f.item), ...DEMO_ITEMS];
    const seen = new Set();
    const uniq = pool.filter(i => !seen.has(i.id) && seen.add(i.id));
    if (!pickerQuery.trim()) return uniq.slice(0, 30);
    const q = pickerQuery.toLowerCase();
    const hit = uniq.filter(i => (i.title + ' ' + (i.tags || '')).toLowerCase().includes(q));
    return (hit.length ? hit : uniq).slice(0, 30);
  }, [favs, pickerQuery]);

  const pickFromPicker = (item) => {
    if (picker === 'base') { setBase(item); onToast?.('Фон заменён'); }
    if (picker === 'sticker') { setSticker(item); onToast?.('Стикер добавлен — тяни его по картинке'); }
    setPicker(null);
  };

  const onUpload = async (files) => {
    const file = files?.[0]; if (!file) return;
    const url = URL.createObjectURL(file);
    const item = { id: `upload-${uid()}`, title: file.name.replace(/\.[^.]+$/, ''), preview: url, full: url, type: 'image', source: 'upload', sourceLabel: 'Моё фото', custom: true, w: 800, h: 800 };
    if (uploadTarget.current === 'sticker') setSticker(item); else setBase(item);
    onToast?.('Картинка загружена');
  };

  const applyPreset = (name) => {
    if (name === 'classic') { setTopText('КОГДА СКАЧАЛ'); setBottomText('И УВИДЕЛ ЭТО'); setSticker(null); setCustomText(''); }
    if (name === 'sticker') { setTopText(''); setBottomText(''); setSticker(DEMO_ITEMS.find(i => i.file?.includes('lol')) || DEMO_ITEMS[1]); setStickerPos({ x: 70, y: 68 }); }
    if (name === 'text') { setTopText(''); setBottomText(''); setSticker(null); setCustomText('СВОЙ ТЕКСТ ✦'); setCustomPos({ x: 50, y: 50 }); }
    if (name === 'duo') { setSticker(base.id !== DEMO_ITEMS[2].id ? DEMO_ITEMS[2] : DEMO_ITEMS[3]); setTopText(''); setBottomText(''); }
  };

  // ── Перетаскивание слоёв ──
  const onPointerDown = (e, kind) => {
    e.preventDefault();
    dragRef.current = kind;
    e.currentTarget.setPointerCapture?.(e.pointerId);
  };
  const onPointerMove = (e) => {
    if (!dragRef.current || !boxRef.current) return;
    const r = boxRef.current.getBoundingClientRect();
    const x = Math.min(96, Math.max(4, ((e.clientX - r.left) / r.width) * 100));
    const y = Math.min(96, Math.max(4, ((e.clientY - r.top) / r.height) * 100));
    if (dragRef.current === 'sticker') setStickerPos({ x, y });
    if (dragRef.current === 'custom') setCustomPos({ x, y });
  };
  const endDrag = () => { dragRef.current = null; };

  // ── Экспорт: рисуем всё на canvas 1080px ──
  async function renderCanvas(maxW = 1080) {
    const W = maxW, H = Math.round((maxW * ah) / aw);
    const c = document.createElement('canvas'); c.width = W; c.height = H;
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H);
    const drawCover = async (src) => {
      const { img } = await loadImageEl(src);
      const s = Math.max(W / img.width, H / img.height);
      ctx.drawImage(img, (W - img.width * s) / 2, (H - img.height * s) / 2, img.width * s, img.height * s);
    };
    await drawCover(base.full);
    if (sticker) {
      const { img } = await loadImageEl(sticker.full);
      const w = (W * stickerScale) / 100, h = (w * img.height) / img.width;
      ctx.save();
      ctx.translate((stickerPos.x / 100) * W, (stickerPos.y / 100) * H);
      ctx.rotate((stickerRot * Math.PI) / 180);
      ctx.drawImage(img, -w / 2, -h / 2, w, h);
      ctx.restore();
    }
    const memeText = (text, y, anchor) => {
      if (!text.trim()) return;
      ctx.font = `900 ${Math.round(W * 0.085)}px ${font}`;
      ctx.textAlign = 'center'; ctx.textBaseline = anchor;
      ctx.lineJoin = 'round';
      ctx.strokeStyle = textColor === '#ffffff' ? '#000000' : '#00000088';
      ctx.lineWidth = Math.max(2, (stroke / 5) * W * 0.012);
      const lines = text.toUpperCase().split('\n');
      lines.forEach((line, i) => {
        const ly = y + i * W * 0.1;
        if (stroke > 0) ctx.strokeText(line, W / 2, ly);
        ctx.fillStyle = textColor;
        ctx.fillText(line, W / 2, ly);
      });
    };
    memeText(topText, H * 0.045, 'top');
    if (bottomText.trim()) {
      ctx.font = `900 ${Math.round(W * 0.085)}px ${font}`;
      const lines = bottomText.toUpperCase().split('\n');
      memeText(bottomText, H - H * 0.045 - lines.length * W * 0.095, 'top');
    }
    if (customText.trim()) {
      ctx.font = `900 ${Math.round(W * customSize / 100)}px ${font}`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
      ctx.strokeStyle = '#000'; ctx.lineWidth = Math.max(2, (stroke / 5) * W * 0.01);
      const x = (customPos.x / 100) * W, y = (customPos.y / 100) * H;
      if (stroke > 0) ctx.strokeText(customText.toUpperCase(), x, y);
      ctx.fillStyle = textColor; ctx.fillText(customText.toUpperCase(), x, y);
    }
    return c;
  }

  const exportBlob = async () => {
    setBusy(true);
    try {
      const canvas = await renderCanvas(1080);
      const blob = await new Promise(r => canvas.toBlob(r, 'image/png'));
      return { canvas, blob };
    } catch {
      onToast?.('Не удалось обработать картинку (сайт запретил доступ). Попробуй другую.');
      return null;
    } finally { setBusy(false); }
  };

  const downloadPng = async () => {
    const out = await exportBlob(); if (!out) return;
    const url = URL.createObjectURL(out.blob);
    const a = document.createElement('a'); a.href = url; a.download = 'memepop-meme.png'; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    onToast?.('Мем сохранён файлом memepop-meme.png');
  };

  const sharePng = async () => {
    const out = await exportBlob(); if (!out) return;
    const file = new File([out.blob], 'memepop-meme.png', { type: 'image/png' });
    if (navigator.canShare?.({ files: [file] })) {
      try { await navigator.share({ files: [file], title: 'Мой мем из MemePop' }); return; } catch { return; }
    }
    downloadPng();
  };

  const saveToFolder = async () => {
    setBusy(true);
    try {
      const canvas = await renderCanvas(720);
      const dataUrl = canvas.toDataURL('image/png');
      const item = {
        id: `creation-${uid()}`, title: customText || topText || 'Мой мем',
        preview: dataUrl, full: dataUrl, type: 'image',
        source: 'editor', sourceLabel: 'Мой мем ✦', custom: true, w: 720, h: Math.round(720 * ah / aw),
      };
      let targetFolder = saveFolder;
      const wanted = newFolderName.trim();
      if (wanted && onCreateFolder) {
        targetFolder = onCreateFolder({ name: wanted, emoji: '🎨', color: '#7c3dff' });
        setNewFolderName('');
      }
      onSaveCreation(item, targetFolder);
    } catch {
      onToast?.('Нельзя сохранить эту картинку напрямую (CORS). Загрузи своё фото или выбери другую.');
    } finally { setBusy(false); }
  };

  const textStyleClassic = {
    fontFamily: font, color: textColor, fontSize: 'clamp(18px,8.5cqw,42px)',
    textShadow: stroke > 0 ? strokeShadow(Math.max(1, Math.round(stroke / 2)), textColor === '#ffffff' ? '#000' : 'rgba(0,0,0,.65)') : 'none',
    WebkitTextStroke: stroke > 0 ? `${Math.max(0.6, stroke / 3.2)}px ${textColor === '#ffffff' ? '#000' : 'rgba(0,0,0,.8)'}` : undefined,
    paintOrder: 'stroke fill',
  };

  return (
    <div className="pad" onPointerMove={onPointerMove} onPointerUp={endDrag} onPointerCancel={endDrag}>
      <div style={{ marginTop: 6 }}>
        <div className="h-display" style={{ fontSize: 21, fontWeight: 700 }}>Редактор мемов</div>
        <div style={{ fontSize: 13, color: 'var(--muted)', marginTop: 4 }}>Комбинируй картинки и GIF, добавляй текст и стикеры</div>
      </div>

      <div style={{ display: 'flex', gap: 7, overflowX: 'auto', padding: '14px 2px 4px', scrollbarWidth: 'none' }}>
        {[['classic', 'Классический мем'], ['sticker', 'GIF-стикер'], ['duo', 'Две картинки'], ['text', 'Свой текст']].map(([id, label]) => (
          <button key={id} className="chip" onClick={() => applyPreset(id)}><Wand2 size={13} /> {label}</button>
        ))}
      </div>

      {/* Холст */}
      <div style={{ containerType: 'inline-size', marginTop: 12 }}>
        <div ref={boxRef} className="canvasbox" style={boxStyle}>
          <ImgWithFallback src={base.full} seedKey={base.id} alt="" className="base" />
          {topText && <div className="layer-text" style={{ ...textStyleClassic, top: '7%', left: '50%' }}>{topText.split('\n').map((l, i) => <div key={i}>{l}</div>)}</div>}
          {bottomText && <div className="layer-text" style={{ ...textStyleClassic, bottom: '5%', top: 'auto', left: '50%', transform: 'translate(-50%,0)' }}>{bottomText.split('\n').map((l, i) => <div key={i}>{l}</div>)}</div>}
          {sticker && (
            <img src={sticker.preview} alt=""
              data-drag="sticker"
              onPointerDown={e => onPointerDown(e, 'sticker')}
              className="sticker-el"
              style={{ left: `${stickerPos.x}%`, top: `${stickerPos.y}%`, width: `${stickerScale}%`, transform: `translate(-50%,-50%) rotate(${stickerRot}deg)` }}
              draggable={false} />
          )}
          {customText && (
            <div className="layer-text" data-drag="custom"
              onPointerDown={e => onPointerDown(e, 'custom')}
              style={{ left: `${customPos.x}%`, top: `${customPos.y}%`, fontFamily: font, color: textColor, fontSize: `${customSize}cqw`, cursor: 'grab', touchAction: 'none', pointerEvents: 'auto', textShadow: stroke > 0 ? strokeShadow(Math.max(1, Math.round(stroke / 2)), '#000') : 'none' }}>
              {customText}
            </div>
          )}
        </div>
      </div>
      <div style={{ fontSize: 12, color: 'var(--muted)', textAlign: 'center', marginTop: 7 }}>✋ Тяни стикер и свой текст прямо по картинке</div>

      <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
        <button className="btn btn-ghost btn-sm" style={{ flex: 1 }} onClick={() => setPicker('base')}><ImagePlus size={15} /> Фон из поиска</button>
        <button className="btn btn-ghost btn-sm" style={{ flex: 1 }} onClick={() => { uploadTarget.current = 'base'; uploadRef.current?.click(); }}><Upload size={15} /> Своё фото</button>
        <button className="btn btn-ghost btn-sm" style={{ flex: 1 }} onClick={() => setPicker('sticker')}><Sticker size={15} /> Стикер</button>
        <input ref={uploadRef} type="file" accept="image/*" hidden onChange={e => { onUpload(e.target.files); e.target.value = ''; }} />
      </div>
      {sticker && (
        <button className="btn btn-sm" style={{ width: '100%', marginTop: 8, color: 'var(--danger)' }} onClick={() => setSticker(null)}><X size={14} /> Убрать стикер «{sticker.title?.slice(0, 24)}»</button>
      )}

      <SectionTitle><Type size={12} style={{ verticalAlign: -2, marginRight: 4 }} /> Текст сверху и снизу</SectionTitle>
      <div className="card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 9 }}>
        <input className="input" placeholder="Верхний текст (классический мем)" value={topText} onChange={e => setTopText(e.target.value)} />
        <input className="input" placeholder="Нижний текст" value={bottomText} onChange={e => setBottomText(e.target.value)} />
        <input className="input" placeholder="Мой текст — появится где потянешь" value={customText} onChange={e => setCustomText(e.target.value)} />
        <select className="input" value={font} onChange={e => setFont(e.target.value)}>
          {FONTS.map(f => <option key={f.id} value={f.id}>{f.label}</option>)}
        </select>
        <div>
          <div className="micro" style={{ marginBottom: 8 }}>Цвет текста</div>
          <div className="swatches">
            {TEXT_COLORS.map(c => <button key={c} className={`swatch ${textColor === c ? 'on' : ''}`} style={{ background: c }} onClick={() => setTextColor(c)} />)}
          </div>
        </div>
        <label style={{ fontSize: 13, fontWeight: 600 }}>Размер моего текста <span style={{ color: 'var(--muted)' }}>· {customSize}%</span></label>
        <input type="range" min={5} max={22} value={customSize} onChange={e => setCustomSize(+e.target.value)} />
        <label style={{ fontSize: 13, fontWeight: 600 }}>Обводка <span style={{ color: 'var(--muted)' }}>· {stroke}</span></label>
        <input type="range" min={0} max={12} value={stroke} onChange={e => setStroke(+e.target.value)} />
      </div>

      {sticker && (
        <>
          <SectionTitle right={<span style={{ fontSize: 12, color: 'var(--muted)' }}>или тяни по холсту</span>}>Стикер</SectionTitle>
          <div className="card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
            <label style={{ fontSize: 13, fontWeight: 600 }}>Размер <span style={{ color: 'var(--muted)' }}>· {stickerScale}%</span></label>
            <input type="range" min={12} max={90} value={stickerScale} onChange={e => setStickerScale(+e.target.value)} />
            <label style={{ fontSize: 13, fontWeight: 600 }}>Поворот <span style={{ color: 'var(--muted)' }}>· {stickerRot}°</span></label>
            <input type="range" min={-180} max={180} value={stickerRot} onChange={e => setStickerRot(+e.target.value)} />
          </div>
        </>
      )}

      <SectionTitle>Формат</SectionTitle>
      <div className="seg">
        {Object.keys(ASPECTS).map(a => (
          <button key={a} className={aspect === a ? 'on' : ''} onClick={() => setAspect(a)}>{a}</button>
        ))}
      </div>

      <SectionTitle><Layers size={12} style={{ verticalAlign: -2, marginRight: 4 }} /> Сохранить мой мем</SectionTitle>
      <div className="card" style={{ padding: 14 }}>
        <div style={{ display: 'flex', gap: 7, flexWrap: 'wrap' }}>
          {folders.map(f => (
            <button key={f.id} className={`chip ${saveFolder === f.id ? 'on' : ''}`} onClick={() => setSaveFolder(f.id)}>{f.emoji} {f.name}</button>
          ))}
        </div>
        <div style={{ display: 'flex', gap: 8, marginTop: 10 }}>
          <input className="input" style={{ flex: 1 }} placeholder="…или новая папка из этого мема" value={newFolderName} onChange={e => setNewFolderName(e.target.value)} />
        </div>
        <button className="btn btn-primary" style={{ width: '100%', marginTop: 12 }} onClick={saveToFolder} disabled={busy}>
          {busy ? <span className="spinner" /> : <Save size={16} />} Сохранить в избранное
        </button>
        <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 7, textAlign: 'center' }}>Если напишешь название новой папки — мем создаст её сам</div>
      </div>

      <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
        <button className="btn btn-ghost" style={{ flex: 1 }} onClick={downloadPng} disabled={busy}><Download size={16} /> Скачать PNG</button>
        <button className="btn btn-soft" style={{ flex: 1 }} onClick={sharePng} disabled={busy}><Share2 size={16} /> Поделиться файлом</button>
      </div>
      <div style={{ fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.55, marginTop: 12, padding: '0 4px' }}>
        💡 Анимированный GIF в редакторе красиво анимируется для просмотра, но при экспорте PNG останется первый кадр.
        Если нужен именно живой GIF — отправляй оригинал без изменений кнопкой «Отправить как файл» в поиске.
      </div>

      {picker && (
        <Sheet onClose={() => setPicker(null)} anim={anim} maxHeight="82%">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
            <div style={{ flex: 1, fontWeight: 800, fontSize: 16 }}>{picker === 'base' ? 'Фоновая картинка' : 'Стикер / вторая картинка'}</div>
            <button className="iconbtn" onClick={() => setPicker(null)}><X size={17} /></button>
          </div>
          <input className="input" placeholder="Поиск по своим и демо-картинкам…" value={pickerQuery} onChange={e => setPickerQuery(e.target.value)} style={{ marginBottom: 12 }} />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 8 }}>
            {pickerItems.map(i => (
              <div key={i.id} onClick={() => pickFromPicker(i)} style={{ borderRadius: 14, overflow: 'hidden', border: '1px solid var(--border)', cursor: 'pointer', background: 'var(--surface2)' }}>
                <ImgWithFallback src={i.preview} seedKey={i.id} alt={i.title} style={{ width: '100%', height: 102, objectFit: 'cover', display: 'block' }} />
              </div>
            ))}
          </div>
          <button className="btn btn-ghost" style={{ width: '100%', marginTop: 14 }} onClick={() => { uploadTarget.current = picker; uploadRef.current?.click(); }}>
            <Upload size={16} /> Загрузить своё фото с телефона
          </button>
        </Sheet>
      )}
    </div>
  );
}
