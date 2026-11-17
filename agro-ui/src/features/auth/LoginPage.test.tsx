import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { CurrentUserContext } from '../../auth/currentUser'
import { MemoryRouter } from 'react-router'
import { LoginPage } from './LoginPage'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function renderWith(signIn: (id: number) => void) {
  render(
    <CurrentUserContext.Provider value={{ userId: null, signIn, signOut: () => {} }}>
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    </CurrentUserContext.Provider>,
  )
}

describe('LoginPage', () => {
  it('var olan kullanıcıyla girer', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: 3, email: 'c@x', fullName: 'Cihan' }), { status: 200 })))
    const signIn = vi.fn()
    renderWith(signIn)
    fireEvent.change(screen.getByLabelText('Kullanıcı numarası'), { target: { value: '3' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gir' }))
    await waitFor(() => expect(signIn).toHaveBeenCalledWith(3))
  })

  it('kullanıcı yoksa hatayı gösterir, giriş yapmaz', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ status: 404, detail: 'Kullanıcı bulunamadı: 9' }), { status: 404 })))
    const signIn = vi.fn()
    renderWith(signIn)
    fireEvent.change(screen.getByLabelText('Kullanıcı numarası'), { target: { value: '9' } })
    fireEvent.click(screen.getByRole('button', { name: 'Gir' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Kullanıcı bulunamadı: 9')
    expect(signIn).not.toHaveBeenCalled()
  })
})
