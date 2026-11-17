import { useState, type FormEvent } from 'react'
import { eventsApi } from '../../api/endpoints'
import type { FieldEventKind } from '../../api/types'
import { useResource } from '../../hooks/useResource'
import { useSubmit } from '../../hooks/useSubmit'
import { Card, ErrorBox, Loading, Select } from '../../components/ui'
import { confirmDelete, toTextOrNull } from '../../forms'
import { EVENT_LABELS, formatDate, options } from '../../labels'

/**
 * What is seen or done in the field: hail, disease, spraying, tillage… The model's detections
 * are compared with these, so entering every event with a known date improves the model.
 */
export function EventsSection({ fieldId, readOnly }: { fieldId: number; readOnly: boolean }) {
  const events = useResource(() => eventsApi.listForField(fieldId), [fieldId])
  const create = useSubmit()
  const remove = useSubmit()
  const [kind, setKind] = useState<FieldEventKind | null>(null)
  const [day, setDay] = useState('')
  const [detail, setDetail] = useState('')
  const [product, setProduct] = useState('')
  const [severity, setSeverity] = useState('')
  const [note, setNote] = useState('')

  async function add(e: FormEvent) {
    e.preventDefault()
    if (!kind) return
    const ok = await create.run(() =>
      eventsApi.create(fieldId, {
        kind, day, dayEnd: null, seasonId: null,
        detail: toTextOrNull(detail), product: toTextOrNull(product),
        severity: severity ? Number(severity) : null, note: toTextOrNull(note),
      }))
    if (ok) {
      setKind(null)
      setDay('')
      setDetail('')
      setProduct('')
      setSeverity('')
      setNote('')
      events.reload()
    }
  }

  async function onDelete(id: number) {
    if (!confirmDelete('Olay')) return
    if (await remove.run(() => eventsApi.delete(id).then(() => true))) events.reload()
  }

  const items = [...(events.data ?? [])].reverse()   // newest on top

  return (
    <Card title="Saha olayları">
      <ErrorBox error={events.error ?? remove.error} />
      {events.loading && !events.data ? (
        <Loading />
      ) : items.length === 0 ? (
        <p className="muted">Kayıtlı olay yok.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Tarih</th>
              <th>Olay</th>
              <th>Ayrıntı</th>
              <th>Şiddet</th>
              <th>Not</th>
              {!readOnly && <th />}
            </tr>
          </thead>
          <tbody>
            {items.map((ev) => (
              <tr key={ev.id}>
                <td>{formatDate(ev.day)}</td>
                <td>{EVENT_LABELS[ev.kind]}</td>
                <td>{[ev.detail, ev.product].filter(Boolean).join(' · ')}</td>
                <td>{ev.severity ? '●'.repeat(ev.severity) : ''}</td>
                <td>{ev.note ?? ''}</td>
                {!readOnly && (
                  <td className="num">
                    <button className="link danger" onClick={() => onDelete(ev.id)}>sil</button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {!readOnly && (
        <form onSubmit={add} className="form form-inline">
          <Select label="Olay" value={kind} options={options(EVENT_LABELS)} onChange={setKind} allowEmpty="Seç…" required />
          <label>
            Tarih
            <input type="date" required value={day} onChange={(e) => setDay(e.target.value)} />
          </label>
          <label>
            Ayrıntı
            <input placeholder="ör. sarı pas" value={detail} maxLength={200} onChange={(e) => setDetail(e.target.value)} />
          </label>
          <label>
            İlaç / gübre
            <input value={product} maxLength={200} onChange={(e) => setProduct(e.target.value)} />
          </label>
          <label>
            Şiddet
            <select value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="">—</option>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <label>
            Not
            <input value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button disabled={create.busy}>Ekle</button>
          <ErrorBox error={create.error} />
        </form>
      )}
    </Card>
  )
}
