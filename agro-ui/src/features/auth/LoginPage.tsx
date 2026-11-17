import { useState, type FormEvent } from 'react'
import { Navigate } from 'react-router'
import { usersApi } from '../../api/endpoints'
import { useCurrentUser } from '../../auth/currentUser'
import { useSubmit } from '../../hooks/useSubmit'
import { Card, ErrorBox } from '../../components/ui'

/**
 * TEMPORARY login screen: while there is no authentication, sign in with a user number or create a new
 * user. It will be replaced by e-mail/password login when Spring Security arrives.
 */
export function LoginPage() {
  const { userId, signIn } = useCurrentUser()
  const existing = useSubmit()
  const created = useSubmit()
  const [id, setId] = useState('')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')

  async function enter(e: FormEvent) {
    e.preventDefault()
    // verify that the user exists before signing in
    const user = await existing.run(() => usersApi.find(Number(id)))
    if (user) signIn(user.id)
  }

  async function register(e: FormEvent) {
    e.preventDefault()
    const user = await created.run(() => usersApi.create({ email, fullName }))
    if (user) signIn(user.id)
  }

  if (userId != null) return <Navigate to="/fields" replace />

  return (
    <div className="login">
      <h1>Tarla Takip</h1>
      <p className="muted">Geliştirme sürümü: kimlik doğrulama henüz yok.</p>
      <div className="grid-2">
        <Card title="Giriş">
          <form onSubmit={enter} className="form">
            <label>
              Kullanıcı numarası
              <input type="number" min={1} required value={id} onChange={(e) => setId(e.target.value)} />
            </label>
            <ErrorBox error={existing.error} />
            <button disabled={existing.busy}>Gir</button>
          </form>
        </Card>
        <Card title="Yeni kullanıcı">
          <form onSubmit={register} className="form">
            <label>
              Ad soyad
              <input required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </label>
            <label>
              E-posta
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <ErrorBox error={created.error} />
            <button disabled={created.busy}>Oluştur ve gir</button>
          </form>
        </Card>
      </div>
    </div>
  )
}
