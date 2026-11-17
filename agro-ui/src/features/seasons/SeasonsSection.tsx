import { useState } from 'react'
import { Link } from 'react-router'
import { seasonsApi } from '../../api/endpoints'
import type { Season } from '../../api/types'
import { useResource } from '../../hooks/useResource'
import { useSubmit } from '../../hooks/useSubmit'
import { Badge, Card, ErrorBox, Loading } from '../../components/ui'
import { confirmDelete } from '../../forms'
import { CROP_LABELS, formatDate, formatNumber } from '../../labels'
import { SeasonForm } from './SeasonForm'
import { IrrigationsPanel } from './IrrigationsPanel'

export function SeasonsSection({ fieldId, readOnly }: { fieldId: number; readOnly: boolean }) {
  const seasons = useResource(() => seasonsApi.listForField(fieldId), [fieldId])
  const [adding, setAdding] = useState(false)
  const create = useSubmit()

  return (
    <Card
      title="Sezonlar"
      actions={!readOnly && !adding && <button onClick={() => setAdding(true)}>+ Sezon aç</button>}
    >
      {adding && (
        <div className="subcard">
          <SeasonForm
            busy={create.busy}
            error={create.error}
            onCancel={() => {
              setAdding(false)
              create.clearError()
            }}
            onSubmit={async (input) => {
              if (await create.run(() => seasonsApi.create(fieldId, input))) {
                setAdding(false)
                seasons.reload()
              }
            }}
          />
        </div>
      )}
      <ErrorBox error={seasons.error} />
      {seasons.loading && !seasons.data ? (
        <Loading />
      ) : seasons.data?.length === 0 ? (
        <p className="muted">Henüz sezon yok. Ekim yaptığında bir sezon aç; sulama ve öneriler sezona bağlıdır.</p>
      ) : (
        seasons.data?.map((s) => <SeasonItem key={s.id} season={s} readOnly={readOnly} onChanged={seasons.reload} />)
      )}
    </Card>
  )
}

function SeasonItem({ season: s, readOnly, onChanged }: { season: Season; readOnly: boolean; onChanged: () => void }) {
  const [editing, setEditing] = useState(false)
  const [open, setOpen] = useState(s.open)
  const update = useSubmit()
  const remove = useSubmit()

  async function onDelete() {
    if (!confirmDelete('Sezon')) return
    if (await remove.run(() => seasonsApi.delete(s.id).then(() => true))) onChanged()
  }

  if (editing) {
    return (
      <div className="subcard">
        <SeasonForm
          initial={s}
          busy={update.busy}
          error={update.error}
          onCancel={() => setEditing(false)}
          onSubmit={async ({ crop: _crop, ...input }) => {
            if (await update.run(() => seasonsApi.update(s.id, input))) {
              setEditing(false)
              onChanged()
            }
          }}
        />
      </div>
    )
  }

  return (
    <div className="subcard">
      <div className="row">
        <div>
          <strong>{CROP_LABELS[s.crop]}</strong> {s.open ? <Badge tone="good">devam ediyor</Badge> : <Badge>tamamlandı</Badge>}
          <div className="muted small">
            Ekim {formatDate(s.plantingDate)}
            {s.harvestDate ? ` · Hasat ${formatDate(s.harvestDate)}` : s.expectedEnd ? ` · Beklenen bitiş ${formatDate(s.expectedEnd)}` : ''}
            {s.actualYieldKgDa != null && ` · Verim ${formatNumber(s.actualYieldKgDa)} kg/da`}
            {s.normalYieldKgDa != null && ` (normal ${formatNumber(s.normalYieldKgDa)})`}
          </div>
          {s.notes && <div className="small">{s.notes}</div>}
        </div>
        <div className="actions">
          <Link className="button" to={`/seasons/${s.id}`}>Analiz</Link>
          <button className="secondary" onClick={() => setOpen(!open)}>{open ? 'Sulamaları gizle' : 'Sulamalar'}</button>
          {!readOnly && <button className="secondary" onClick={() => setEditing(true)}>Düzenle</button>}
          {!readOnly && <button className="danger" onClick={onDelete} disabled={remove.busy}>Sil</button>}
        </div>
      </div>
      <ErrorBox error={remove.error} />
      {open && <IrrigationsPanel season={s} readOnly={readOnly} />}
    </div>
  )
}
