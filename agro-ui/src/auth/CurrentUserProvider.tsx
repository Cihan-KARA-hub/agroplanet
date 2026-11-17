// GEÇİCİ, geliştirme için: seçilen kullanıcı tarayıcıda saklanır ve her isteğe X-User-Id olarak eklenir.
// Sunucuya kimlik doğrulama (Spring Security) eklendiğinde bu dosya giriş akışıyla değişecek.
import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { setUserIdProvider } from '../api/client'
import { CurrentUserContext } from './currentUser'

const STORAGE_KEY = 'agro.userId'

function readStored(): number | null {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    return v ? Number(v) : null
  } catch {
    return null
  }
}

function writeStored(id: number | null): void {
  try {
    if (id == null) localStorage.removeItem(STORAGE_KEY)
    else localStorage.setItem(STORAGE_KEY, String(id))
  } catch {
    // tarayıcı depolamayı engelliyorsa oturum yalnızca bu sekmede yaşar
  }
}

// API istemcisi kimliği her istekte buradan okur (render'dan bağımsız, eşzamanlı güncel)
let current: number | null = readStored()
setUserIdProvider(() => current)

export function CurrentUserProvider({ children }: { children: ReactNode }) {
  const [userId, setUserId] = useState<number | null>(current)

  const signIn = useCallback((id: number) => {
    current = id
    writeStored(id)
    setUserId(id)
  }, [])
  const signOut = useCallback(() => {
    current = null
    writeStored(null)
    setUserId(null)
  }, [])

  const value = useMemo(() => ({ userId, signIn, signOut }), [userId, signIn, signOut])
  return <CurrentUserContext.Provider value={value}>{children}</CurrentUserContext.Provider>
}
