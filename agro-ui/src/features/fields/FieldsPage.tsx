import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { fieldsApi } from '../../api/endpoints'
import { useResource } from '../../hooks/useResource'
import { BaseMap } from '../../components/BaseMap'
import { FieldsLayer } from '../../components/FieldsLayer'
import { Badge, Card, ErrorBox, Loading } from '../../components/ui'
import { IRRIGATION_LABELS, SOIL_LABELS, formatNumber } from '../../labels'

export function FieldsPage() {
  const [showArchived, setShowArchived] = useState(false)
  const fields = useResource(() => fieldsApi.list(showArchived), [showArchived])
  const navigate = useNavigate()
  const list = fields.data ?? []
  const total = list.filter((f) => !f.archivedAt).reduce((sum, f) => sum + f.areaDonum, 0)

  return (
    <>
      <div className="page-header">
        <h1>Tarlalarım</h1>
        <Link className="button" to="/fields/new">+ Tarla ekle</Link>
      </div>
      <ErrorBox error={fields.error} />
      <Card>
        <BaseMap height={440} fitTo={list.map((f) => f.geometry)}>
          <FieldsLayer fields={list} onSelect={(f) => navigate(`/fields/${f.id}`)} />
        </BaseMap>
      </Card>
      <Card
        title={`${list.length} tarla · ${formatNumber(total, 1)} dönüm`}
        actions={
          <label className="inline">
            <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
            Arşivlenenleri göster
          </label>
        }
      >
        {fields.loading && !fields.data ? (
          <Loading />
        ) : list.length === 0 ? (
          <p className="muted">Henüz tarla yok. Haritada sınırını çizerek ilk tarlanı ekle.</p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Tarla</th>
                <th className="num">Alan (dönüm)</th>
                <th>Toprak</th>
                <th>Sulama</th>
              </tr>
            </thead>
            <tbody>
              {list.map((f) => (
                <tr key={f.id}>
                  <td>
                    <Link to={`/fields/${f.id}`}>{f.name}</Link> {f.archivedAt && <Badge>arşiv</Badge>}
                  </td>
                  <td className="num">{formatNumber(f.areaDonum, 1)}</td>
                  <td>{f.soilTexture ? SOIL_LABELS[f.soilTexture] : '—'}</td>
                  <td>{f.irrigationMethod ? IRRIGATION_LABELS[f.irrigationMethod] : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  )
}
