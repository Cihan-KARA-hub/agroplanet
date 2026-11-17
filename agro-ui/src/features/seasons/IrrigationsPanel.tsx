import { useState, type FormEvent } from 'react'
import { irrigationsApi } from '../../api/endpoints'
import type { IrrigationMethod, Season } from '../../api/types'
import { useResource } from '../../hooks/useResource'
import { useSubmit } from '../../hooks/useSubmit'
import { ErrorBox, Loading, Select } from '../../components/ui'
import { confirmDelete, toNumberOrNull, toTextOrNull } from '../../forms'
import { IRRIGATION_LABELS, formatDate, formatNumber, options } from '../../labels'

const METHODS = options(IRRIGATION_LABELS).filter(([k]) => k !== 'yok')

/** A season's irrigations: list, add, delete. The amount is the gross water applied to the field (mm). */
export function IrrigationsPanel({ season, readOnly }: { season: Season; readOnly: boolean }) {
  const list = useResource(() => irrigationsApi.listForSeason(season.id), [season.id])
  const create = useSubmit()
  const remove = useSubmit()
  const [day, setDay] = useState('')
  const [mm, setMm] = useState('')
  const [method, setMethod] = useState<IrrigationMethod | null>(null)
  const [note, setNote] = useState('')

  async function add(e: FormEvent) {
    e.preventDefault()
    const grossMm = toNumberOrNull(mm)
    if (grossMm == null) return
    const ok = await create.run(() =>
      irrigationsApi.create(season.id, { day, grossMm, method, note: toTextOrNull(note) }))
    if (ok) {
      setDay('')
      setMm('')
      setNote('')
      list.reload()
    }
  }

  async function onDelete(id: number) {
    if (!confirmDelete('Sulama kaydı')) return
    if (await remove.run(() => irrigationsApi.delete(id).then(() => true))) list.reload()
  }

  const items = list.data ?? []
  const total = items.reduce((s, i) => s + i.grossMm, 0)

  return (
    <div className="panel">
      <ErrorBox error={list.error ?? remove.error} />
      {list.loading && !list.data ? (
        <Loading />
      ) : items.length === 0 ? (
        <p className="muted small">Bu sezonda sulama kaydı yok.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Tarih</th>
              <th className="num">Su (mm)</th>
              <th>Yöntem</th>
              <th>Not</th>
              {!readOnly && <th />}
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id}>
                <td>{formatDate(i.day)}</td>
                <td className="num">{formatNumber(i.grossMm)}</td>
                <td>{i.method ? IRRIGATION_LABELS[i.method] : 'tarlanın yöntemi'}</td>
                <td>{i.note ?? ''}</td>
                {!readOnly && (
                  <td className="num">
                    <button className="link danger" onClick={() => onDelete(i.id)}>sil</button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <td>Toplam ({items.length} kez)</td>
              <td className="num">{formatNumber(total)}</td>
              <td colSpan={readOnly ? 2 : 3} />
            </tr>
          </tfoot>
        </table>
      )}
      {!readOnly && (
        <form onSubmit={add} className="form form-inline">
          <label>
            Tarih
            <input type="date" required value={day} min={season.plantingDate}
                   max={season.harvestDate ?? season.expectedEnd ?? undefined}
                   onChange={(e) => setDay(e.target.value)} />
          </label>
          <label>
            Su (mm)
            <input inputMode="decimal" required value={mm} onChange={(e) => setMm(e.target.value)} size={6} />
          </label>
          <Select label="Yöntem" value={method} options={METHODS} onChange={setMethod} allowEmpty="Tarlanın yöntemi" />
          <label>
            Not
            <input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button disabled={create.busy}>Ekle</button>
          <ErrorBox error={create.error} />
        </form>
      )}
    </div>
  )
}
