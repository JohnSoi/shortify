/**
 * Утилиты скачивания файлов в браузере.
 */

/**
 * Запускает скачивание Blob-файла через временную ссылку.
 *
 * @param blob Содержимое файла.
 * @param filename Имя файла для сохранения.
 * @returns Ничего не возвращает.
 * @remarks Освобождает object URL после завершения скачивания.
 * @example
 * triggerBlobDownload(blob, 'shortify-code.png')
 */
export function triggerBlobDownload(blob: Blob, filename: string): void {
  const objectUrl: string = URL.createObjectURL(blob)
  const anchor: HTMLAnchorElement = document.createElement('a')
  anchor.href = objectUrl
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
}
