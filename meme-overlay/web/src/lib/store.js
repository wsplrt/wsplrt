import { useEffect, useState } from 'react';

export function usePersisted(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(`memepop_${key}`);
      if (!raw) return initial;
      const parsed = JSON.parse(raw);
      if (Array.isArray(initial)) return Array.isArray(parsed) ? parsed : initial;
      if (Array.isArray(parsed)) return initial;
      return { ...initial, ...parsed };
    } catch { return initial; }
  });
  useEffect(() => {
    try { localStorage.setItem(`memepop_${key}`, JSON.stringify(value)); } catch { /* переполнение — молча */ }
  }, [key, value]);
  return [value, setValue];
}

export const DEFAULT_SETTINGS = {
  sources: { giphy: true, tenor: false, reddit: true, imgflip: true, openverse: true },
  keys: { giphy: 'dc6zaTOxFJmzC', tenor: '' },
  rating: 'pg-13',
  limit: 24,
  bubbleSize: 62,
  bubblePos: 'right',
  bubbleOpacity: 100,
  bubbleAuto: true,
  bubbleVibrate: true,
  anim: true,
  theme: 'openui-light',
  gridCols: 3,
  showBadges: true,
};

export const DEFAULT_FOLDERS = [
  { id: 'fav', name: 'Избранное', emoji: '❤️', color: '#ff5a7a' },
  { id: 'funny', name: 'Смешные', emoji: '😂', color: '#ffb020' },
  { id: 'chats', name: 'Для чатов', emoji: '💬', color: '#4f7cff' },
];

export const THEMES = [
  { id: 'openui-light', name: 'OpenUI Светлая', desc: 'Классика openui.com: белый, чёрный, тонкие линии', swatches: ['#ffffff', '#0a0a0a', '#e7e7e7', '#8b8b93'] },
  { id: 'openui-dark', name: 'OpenUI Тёмная', desc: 'Ночной режим в фирменном стиле', swatches: ['#101014', '#f5f5f7', '#26262e', '#9a9aa5'] },
  { id: 'violet', name: 'Фиолетовый поп', desc: 'Яркий акцент для мемов', swatches: ['#f6f2ff', '#7c3dff', '#2a1052', '#b39dff'] },
  { id: 'ocean', name: 'Океан', desc: 'Спокойный сине-голубой', swatches: ['#eef7fb', '#0e7fb8', '#062b3f', '#7fd1f2'] },
  { id: 'sunset', name: 'Закат', desc: 'Тёплый оранжево-розовый градиент настроения', swatches: ['#fff3ec', '#ff6a3d', '#3d1400', '#ffb199'] },
  { id: 'lime', name: 'Лайм', desc: 'Кислотный вайб, как стикеры в Telegram', swatches: ['#f4ffe8', '#65a30d', '#162600', '#bef264'] },
];

export const TRENDING = ['смешной кот', 'смех', 'любовь', 'огонь', 'удивление', 'танцы', 'привет', 'поздравляю', 'круто', 'грусть'];

export const uid = () => Math.random().toString(36).slice(2, 9);
export const itemKey = (item) => item.id;
