import { authHeaders, getBase } from './api';

const imageTypes = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/bmp']);
const imageExtensions = /\.(jpe?g|png|webp|gif|bmp)$/i;
export const attachmentAccept = '.jpg,.jpeg,.png,.webp,.gif,.bmp,.txt,.md,.csv,.pdf,.docx';

export interface PreparedAttachments {
  text: string;
  images?: string[];
}

async function prepareImage(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  try {
    const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext('2d', { alpha: false });
    if (!context) throw new Error('Conversion de l’image indisponible.');
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.88).split(',')[1];
  } finally {
    bitmap.close();
  }
}

async function prepareDocument(file: File, limit: number): Promise<string> {
  const form = new FormData();
  form.append('file', file);
  const response = await fetch(getBase() + '/v1/connectors/upload/preview', {
    method: 'POST',
    body: form,
    headers: authHeaders(),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Document illisible.');
  const excerpt = result.truncated || result.text.length > limit;
  return 'Fichier ' + JSON.stringify(file.name) + (excerpt ? ' (extrait)' : '') +
    '\n' + result.text.slice(0, limit);
}

export async function prepareChatAttachments(files: File[]): Promise<PreparedAttachments> {
  const images: string[] = [];
  const documents: string[] = [];
  const isImage = (file: File) => imageTypes.has(file.type) || imageExtensions.test(file.name);
  const count = files.filter((file) => !isImage(file)).length;
  const limit = Math.min(8000, Math.floor(16000 / Math.max(1, count)));

  for (const file of files) {
    try {
      if (!file.size) throw new Error('Fichier vide.');
      if (file.size > 10 * 1024 * 1024) throw new Error('Taille maximale : 10 Mo.');
      if (isImage(file)) images.push(await prepareImage(file));
      else documents.push(await prepareDocument(file, limit));
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Fichier illisible.';
      throw new Error(file.name + ' — ' + message);
    }
  }
  return { text: documents.join('\n\n'), images: images.length ? images : undefined };
}
