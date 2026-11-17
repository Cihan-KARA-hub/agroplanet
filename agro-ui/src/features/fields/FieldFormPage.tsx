import { useMemo, useState, type FormEvent } from 'react'
import { useNavigate, useParams } from 'react-router'
import { fieldsApi } from '../../api/endpoints'
import type { Field, GeoJsonGeometry, IrrigationMethod, SoilTexture } from '../../api/types'
import { useResource } from '../../hooks/useResource'
import { useSubmit } from '../../hooks/useSubmit'
import { BoundaryEditor } from '../../components/BoundaryEditor'
import { Card, ErrorBox, Loading, Select } from '../../components/ui'
import { IRRIGATION_LABELS, SOIL_LABELS, options } from '../../labels'

/** New field (/fields/new) or editing an existing field (/fields/:id/edit). */
export function FieldFormPage() {
  const { id } = useParams()
  const editing = id !== undefined
  const fieldId = Number(id)
  const existing = useResource(() => (editing ? fieldsApi.get(fieldId) : Promise.resolve(null)), [editing, fieldId])
  const others = useResource(() => fieldsApi.list(), [])

  const context = useMemo(
    () => (others.data ?? []).filter((f) => f.id !== fieldId).map((f) => f.geometry),
    [others.data, fieldId],
  )

  if (existing.loading) return <Loading />
  if (existing.error) return <ErrorBox error={existing.error} />
  // the form starts with the loaded field; if another field is switched to, it is rebuilt from scratch thanks to the key
  return <FieldForm key={existing.data?.id ?? 'new'} initial={existing.data} context={context} />
}

function FieldForm({ initial, context }: { initial: Field | null; context: GeoJsonGeometry[] }) {
  const navigate = useNavigate()
  const submit = useSubmit()
  const [name, setName] = useState(initial?.name ?? '')
  const [geometry, setGeometry] = useState<GeoJsonGeometry | null>(initial?.geometry ?? null)
  const [soil, setSoil] = useState<SoilTexture | null>(initial?.soilTexture ?? null)
  const [method, setMethod] = useState<IrrigationMethod | null>(initial?.irrigationMethod ?? null)

  async function save(e: FormEvent) {
    e.preventDefault()
    if (!geometry) return
    const input = { name, geometry, soilTexture: soil, irrigationMethod: method }
    const saved = await submit.run(() => (initial ? fieldsApi.update(initial.id, input) : fieldsApi.create(input)))
    if (saved) navigate(`/fields/${saved.id}`)
  }

  return (
    <>
      <h1>{initial ? 'Tarlayı düzenle' : 'Yeni tarla'}</h1>
      <div className="grid-map">
        <Card title="Sınır">
          <p className="muted small">
            Sol üstteki çokgen aracıyla tarlanın köşelerine sırayla tıkla, ilk noktaya tıklayarak kapat.
            Düzenleme aracıyla köşeleri sürükleyebilirsin. Diğer tarlaların kesikli çizgiyle görünür.
          </p>
          <BoundaryEditor value={geometry} onChange={setGeometry} context={context} />
        </Card>
        <Card title="Bilgiler">
          <form onSubmit={save} className="form">
            <label>
              Tarla adı
              <input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <Select label="Toprak bünyesi" value={soil} options={options(SOIL_LABELS)} onChange={setSoil}
                    allowEmpty="Bilmiyorum" />
            <Select label="Sulama yöntemi" value={method} options={options(IRRIGATION_LABELS)} onChange={setMethod}
                    allowEmpty="Seçilmedi" />
            {!geometry && <p className="muted small">Kaydetmek için haritada sınırı çiz.</p>}
            <ErrorBox error={submit.error} />
            <div className="actions">
              <button disabled={submit.busy || !geometry}>{initial ? 'Kaydet' : 'Tarlayı ekle'}</button>
              <button type="button" className="secondary" onClick={() => navigate(-1)}>Vazgeç</button>
            </div>
          </form>
        </Card>
      </div>
    </>
  )
}
