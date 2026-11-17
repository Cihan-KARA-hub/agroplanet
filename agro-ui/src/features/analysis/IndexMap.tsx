import { ImageOverlay } from 'react-leaflet'
import type { AnalysisImage, Field } from '../../api/types'
import { BaseMap } from '../../components/BaseMap'
import { FieldsLayer } from '../../components/FieldsLayer'
import { useBlobUrl } from '../../hooks/useBlobUrl'

/** Tek bir görüntüyü (indeks ya da sararma haritası) tarlanın üstüne koyan harita. */
export function IndexMap({ field, image, height = 340 }:
  { field: Pick<Field, 'id' | 'name' | 'geometry'>; image: AnalysisImage | null; height?: number }) {
  const url = useBlobUrl(image?.url ?? null)
  return (
    <BaseMap height={height} fitTo={[field.geometry]}>
      <FieldsLayer fields={[field as Field]} />
      {url && image?.bounds && <ImageOverlay key={url} url={url} bounds={image.bounds} opacity={0.95} />}
    </BaseMap>
  )
}
