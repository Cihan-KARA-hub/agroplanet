import { GeoJSON, Tooltip } from 'react-leaflet'
import type { Field } from '../api/types'
import { toFeature } from '../geo'

interface Props {
  fields: Field[]
  selectedId?: number
  onSelect?: (field: Field) => void
}

/** Draws the field boundaries; the name on hover, selection on click. */
export function FieldsLayer({ fields, selectedId, onSelect }: Props) {
  return (
    <>
      {fields.map((f) => (
        <GeoJSON
          key={`${f.id}-${f.id === selectedId}`}
          data={toFeature(f.geometry)}
          style={{
            color: f.id === selectedId ? '#ffd24d' : '#7fe07f',
            weight: f.id === selectedId ? 3 : 2,
            fillOpacity: 0.15,
          }}
          eventHandlers={onSelect ? { click: () => onSelect(f) } : undefined}
        >
          <Tooltip sticky>{f.name}</Tooltip>
        </GeoJSON>
      ))}
    </>
  )
}
