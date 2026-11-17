// TEMPORARY, for development: the selected user is stored in the browser and added to every request as X-User-Id.
// When authentication (Spring Security) is added to the server, this file will change with the login flow.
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
    // if the browser blocks storage, the session lives only in this tab
  }
}

// the API client reads the identity from here on every request (independent of render, synchronously up to date)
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
