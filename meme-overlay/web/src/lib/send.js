// Отправка картинки/GIF именно как ФАЙЛА (не ссылкой):
// 1) пробуем Web Share API с файлом (мобильный share-sheet),
// 2) иначе скачиваем файл на устройство,
// 3) ссылка на оригинал копируется в буфер как запасной вариант.

export function fileNameOf(item) {
  const ext = item.type === 'gif' ? 'gif' : (item.full?.match(/\.(png|jpe?g|webp|gif)(?:\?|$)/i)?.[1] || 'png').replace('jpeg', 'jpg');
  const slug = (item.title || 'meme').toLowerCase().replace(/[^a-z0-9а-яё]+/gi, '-').slice(0, 40) || 'meme';
  return `memepop-${slug}.${ext}`;
}

export async function sendAsFile(item) {
  const name = fileNameOf(item);
  try {
    const res = await fetch(item.full, { mode: 'cors' });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const type = blob.type || (item.type === 'gif' ? 'image/gif' : 'image/png');
    const file = new File([blob], name, { type });
    if (navigator.canShare?.({ files: [file] })) {
      await navigator.share({ files: [file], title: item.title || 'Мем' });
      return { mode: 'share', name, size: blob.size };
    }
    // Десктоп: скачиваем файл + кладём картинку в буфер обмена, если можно
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    try {
      if (type.startsWith('image/') && window.ClipboardItem) {
        await navigator.clipboard.write([new ClipboardItem({ [type]: blob })]);
      }
    } catch { /* буфер может быть запрещён — файл уже скачан */ }
    return { mode: 'download', name, size: blob.size };
  } catch (e) {
    // CORS закрыл доступ к байтам — отдаём прямую загрузку по URL
    const a = document.createElement('a');
    a.href = item.full; a.download = name; a.target = '_blank'; a.rel = 'noreferrer';
    a.click();
    return { mode: 'direct', name, size: 0, error: e.message };
  }
}

export function formatSize(bytes) {
  if (!bytes) return 'файл';
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} КБ`;
  return `${(bytes / 1024 / 1024).toFixed(1)} МБ`;
}

export async function loadImageEl(src) {
  const res = await fetch(src, { mode: 'cors' }).catch(() => null);
  const url = res?.ok ? URL.createObjectURL(await res.blob()) : src;
  const img = new Image();
  if (res?.ok) img.src = url; else { img.crossOrigin = 'anonymous'; img.src = src; }
  await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = reject; });
  return { img, objectUrl: res?.ok ? url : null };
}
