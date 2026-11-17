// Form değerleri için küçük yardımcılar.

/** Boş metin -> null, aksi halde sayı. */
export function toNumberOrNull(v: string): number | null {
  if (v.trim() === '') return null
  const n = Number(v.replace(',', '.'))
  return Number.isFinite(n) ? n : null
}

export function toTextOrNull(v: string): string | null {
  return v.trim() === '' ? null : v.trim()
}

export function confirmDelete(what: string): boolean {
  return window.confirm(`${what} silinsin mi? Bu işlem geri alınamaz.`)
}
