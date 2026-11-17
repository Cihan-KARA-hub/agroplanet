import { Link, useNavigate, useParams } from 'react-router'
import { fieldsApi } from '../../api/endpoints'
import { useResource } from '../../hooks/useResource'
import { useSubmit } from '../../hooks/useSubmit'
import { BaseMap } from '../../components/BaseMap'
import { FieldsLayer } from '../../components/FieldsLayer'
import { Badge, Card, ErrorBox, Loading } from '../../components/ui'
import { IRRIGATION_LABELS, SOIL_LABELS, formatDate, formatNumber } from '../../labels'
import { SeasonsSection } from '../seasons/SeasonsSection'
import { EventsSection } from '../events/EventsSection'

export function FieldDetailPage() {
  const fieldId = Number(useParams().id)
  const field = useResource(() => fieldsApi.get(fieldId), [fieldId])
  const archive = useSubmit()
  const navigate = useNavigate()

  async function onArchive() {
    if (!window.confirm('Tarla arşivlensin mi? Listelerden kalkar, verileri korunur.')) return
    const done = await archive.run(() => fieldsApi.archive(fieldId).then(() => true))
    if (done) navigate('/fields')
  }

  if (field.loading && !field.data) return <Loading />
  if (field.error || !field.data) return <ErrorBox error={field.error ?? new Error('Tarla bulunamadı')} />
  const f = field.data

  return (
    <>
      <div className="page-header">
        <div>
          <Link to="/fields" className="muted small">← Tarlalarım</Link>
          <h1>
            {f.name} {f.archivedAt && <Badge>arşiv</Badge>}
          </h1>
        </div>
        {!f.archivedAt && (
          <div className="actions">
            <Link className="button secondary" to={`/fields/${f.id}/edit`}>Düzenle</Link>
            <button className="danger" onClick={onArchive} disabled={archive.busy}>Arşivle</button>
          </div>
        )}
      </div>
      <ErrorBox error={archive.error} />

      <div className="grid-map">
        <Card>
          <BaseMap height={360} fitTo={[f.geometry]}>
            <FieldsLayer fields={[f]} selectedId={f.id} />
          </BaseMap>
        </Card>
        <Card title="Tarla">
          <dl className="facts">
            <dt>Alan</dt>
            <dd>{formatNumber(f.areaDonum, 1)} dönüm ({formatNumber(f.areaM2)} m²)</dd>
            <dt>Toprak</dt>
            <dd>{f.soilTexture ? SOIL_LABELS[f.soilTexture] : 'Belirtilmedi'}</dd>
            <dt>Sulama</dt>
            <dd>{f.irrigationMethod ? IRRIGATION_LABELS[f.irrigationMethod] : 'Belirtilmedi'}</dd>
            <dt>Eklendi</dt>
            <dd>{formatDate(f.createdAt.slice(0, 10))}</dd>
          </dl>
          <p className="muted small">
            Uydu, radar, su dengesi ve hastalık analizleri her sezonun "Analiz" sayfasında. Geçmiş
            sezonları da ekleyebilirsin: analiz motoru onları da aynı şekilde işler.
          </p>
        </Card>
      </div>

      <SeasonsSection fieldId={f.id} readOnly={!!f.archivedAt} />
      <EventsSection fieldId={f.id} readOnly={!!f.archivedAt} />
    </>
  )
}
