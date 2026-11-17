import { useState, type FormEvent } from 'react'
import type { Crop, Season, SeasonInput } from '../../api/types'
import { ErrorBox, Select } from '../../components/ui'
import { toNumberOrNull, toTextOrNull } from '../../forms'
import type { ApiError } from '../../api/client'
import { CROP_LABELS, options } from '../../labels'

interface Props {
  initial?: Season
  busy: boolean
  error: ApiError | null
  onSubmit: (input: SeasonInput & { crop: Crop }) => void
  onCancel: () => void
}

/** Open / edit a season. The crop cannot be changed when editing (a server rule). */
export function SeasonForm({ initial, busy, error, onSubmit, onCancel }: Props) {
  const [crop, setCrop] = useState<Crop | null>(initial?.crop ?? null)
  const [plantingDate, setPlantingDate] = useState(initial?.plantingDate ?? '')
  const [expectedEnd, setExpectedEnd] = useState(initial?.expectedEnd ?? '')
  const [harvestDate, setHarvestDate] = useState(initial?.harvestDate ?? '')
  const [normalYield, setNormalYield] = useState(initial?.normalYieldKgDa?.toString() ?? '')
  const [actualYield, setActualYield] = useState(initial?.actualYieldKgDa?.toString() ?? '')
  const [notes, setNotes] = useState(initial?.notes ?? '')

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!crop) return
    onSubmit({
      crop,
      plantingDate,
      expectedEnd: expectedEnd || null,
      harvestDate: harvestDate || null,
      stageDays: initial?.stageDays ?? null,
      normalYieldKgDa: toNumberOrNull(normalYield),
      actualYieldKgDa: toNumberOrNull(actualYield),
      notes: toTextOrNull(notes),
    })
  }

  return (
    <form onSubmit={submit} className="form form-grid">
      {initial ? (
        <label>
          Ürün
          <input value={CROP_LABELS[initial.crop]} disabled />
        </label>
      ) : (
        <Select label="Ürün" value={crop} options={options(CROP_LABELS)} onChange={setCrop} allowEmpty="Seç…" required />
      )}
      <label>
        Ekim tarihi
        <input type="date" required value={plantingDate} onChange={(e) => setPlantingDate(e.target.value)} />
      </label>
      <label>
        Beklenen bitiş
        <input type="date" value={expectedEnd} min={plantingDate} onChange={(e) => setExpectedEnd(e.target.value)} />
      </label>
      <label>
        Hasat tarihi
        <input type="date" value={harvestDate} min={plantingDate} onChange={(e) => setHarvestDate(e.target.value)} />
      </label>
      <label>
        Normal yıl verimi (kg/da)
        <input inputMode="decimal" value={normalYield} onChange={(e) => setNormalYield(e.target.value)} />
      </label>
      <label>
        Bu yılın verimi (kg/da)
        <input inputMode="decimal" value={actualYield} onChange={(e) => setActualYield(e.target.value)} />
      </label>
      <label className="span-2">
        Notlar
        <textarea rows={2} maxLength={2000} value={notes} onChange={(e) => setNotes(e.target.value)} />
      </label>
      <div className="span-2">
        <ErrorBox error={error} />
        <div className="actions">
          <button disabled={busy}>{initial ? 'Kaydet' : 'Sezonu aç'}</button>
          <button type="button" className="secondary" onClick={onCancel}>Vazgeç</button>
        </div>
      </div>
    </form>
  )
}
