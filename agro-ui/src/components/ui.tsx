// Küçük, yeniden kullanılan arayüz parçaları.
import type { ReactNode } from 'react'
import { ApiError } from '../api/client'

export function Loading({ text = 'Yükleniyor…' }: { text?: string }) {
  return <p className="muted">{text}</p>
}

export function ErrorBox({ error }: { error: Error | null }) {
  if (!error) return null
  const fieldErrors = error instanceof ApiError ? Object.entries(error.fieldErrors) : []
  return (
    <div className="error" role="alert">
      <strong>{error.message}</strong>
      {fieldErrors.length > 0 && (
        <ul>
          {fieldErrors.map(([field, msg]) => (
            <li key={field}>
              <code>{field}</code>: {msg}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function Card({ title, actions, children }: { title?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-header">
          {title && <h2>{title}</h2>}
          {actions && <div className="actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  )
}

export function Badge({ tone = 'neutral', children }: { tone?: 'neutral' | 'good' | 'warn'; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

interface SelectProps<K extends string> {
  label: string
  value: K | null
  options: [K, string][]
  onChange: (v: K | null) => void
  allowEmpty?: string
  required?: boolean
}

export function Select<K extends string>({ label, value, options, onChange, allowEmpty, required }: SelectProps<K>) {
  return (
    <label>
      {label}
      <select
        value={value ?? ''}
        required={required}
        onChange={(e) => onChange(e.target.value === '' ? null : (e.target.value as K))}
      >
        {allowEmpty !== undefined && <option value="">{allowEmpty}</option>}
        {options.map(([k, l]) => (
          <option key={k} value={k}>
            {l}
          </option>
        ))}
      </select>
    </label>
  )
}
