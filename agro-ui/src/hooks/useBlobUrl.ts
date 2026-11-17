import { useEffect, useState } from 'react'
import { fetchBlob } from '../api/client'

/** Kimlik gerektiren bir görseli indirip geçici bir URL'ye çevirir; bileşen kapanınca serbest bırakır. */
export function useBlobUrl(path: string | null): string | null {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (!path) return
    let active = true
    let created: string | null = null
    fetchBlob(path)
      .then((blob) => {
        if (!active) return
        created = URL.createObjectURL(blob)
        setUrl(created)
      })
      .catch(() => {
        if (active) setUrl(null)
      })
    return () => {
      active = false
      if (created) URL.revokeObjectURL(created)
    }
  }, [path])
  return path ? url : null
}
