import { createContext, useContext } from 'react'

export interface CurrentUserValue {
  userId: number | null
  signIn: (id: number) => void
  signOut: () => void
}

export const CurrentUserContext = createContext<CurrentUserValue | null>(null)

export function useCurrentUser(): CurrentUserValue {
  const ctx = useContext(CurrentUserContext)
  if (!ctx) throw new Error('useCurrentUser, CurrentUserProvider içinde kullanılmalı')
  return ctx
}
