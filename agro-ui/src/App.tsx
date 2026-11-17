import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes } from 'react-router'
import { CurrentUserProvider } from './auth/CurrentUserProvider'
import { useCurrentUser } from './auth/currentUser'
import { usersApi } from './api/endpoints'
import { useResource } from './hooks/useResource'
import { LoginPage } from './features/auth/LoginPage'
import { FieldsPage } from './features/fields/FieldsPage'
import { FieldFormPage } from './features/fields/FieldFormPage'
import { FieldDetailPage } from './features/fields/FieldDetailPage'
import { SeasonAnalysisPage } from './features/analysis/SeasonAnalysisPage'

export default function App() {
  return (
    <CurrentUserProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<RequireUser />}>
            <Route element={<Layout />}>
              <Route path="/fields" element={<FieldsPage />} />
              <Route path="/fields/new" element={<FieldFormPage />} />
              <Route path="/fields/:id" element={<FieldDetailPage />} />
              <Route path="/fields/:id/edit" element={<FieldFormPage />} />
              <Route path="/seasons/:id" element={<SeasonAnalysisPage />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/fields" replace />} />
        </Routes>
      </BrowserRouter>
    </CurrentUserProvider>
  )
}

function RequireUser() {
  const { userId } = useCurrentUser()
  return userId == null ? <Navigate to="/login" replace /> : <Outlet />
}

function Layout() {
  const { userId, signOut } = useCurrentUser()
  const me = useResource(() => usersApi.me(), [userId])
  return (
    <>
      <header className="topbar">
        <NavLink to="/fields" className="brand">Tarla Takip</NavLink>
        <nav>
          <NavLink to="/fields">Tarlalarım</NavLink>
        </nav>
        <div className="user">
          <span>{me.data?.fullName ?? ''}</span>
          <button className="link" onClick={signOut}>Çıkış</button>
        </div>
      </header>
      <main className="container">
        <Outlet />
      </main>
    </>
  )
}
