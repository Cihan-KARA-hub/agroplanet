import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import L from 'leaflet'
import '@geoman-io/leaflet-geoman-free'
import '@geoman-io/leaflet-geoman-free/dist/leaflet-geoman.css'
import type { GeoJsonGeometry } from '../api/types'
import { BaseMap } from './BaseMap'
import { toFeature } from '../geo'

interface Props {
  value: GeoJsonGeometry | null
  onChange: (geometry: GeoJsonGeometry | null) => void
  /** Other fields are shown faded as a reference when drawing a new field. */
  context?: GeoJsonGeometry[]
}

/** Drawing and editing the field boundary on the map (by dragging the corners). */
export function BoundaryEditor({ value, onChange, context = [] }: Props) {
  const fitTo = value ? [value] : context
  return (
    <BaseMap height={460} fitTo={fitTo}>
      <ContextLayers geometries={context} />
      <Draw value={value} onChange={onChange} />
    </BaseMap>
  )
}

function ContextLayers({ geometries }: { geometries: GeoJsonGeometry[] }) {
  const map = useMap()
  useEffect(() => {
    const layer = L.geoJSON(geometries.map(toFeature), {
      style: { color: '#ffffff', weight: 1, dashArray: '4 4', fillOpacity: 0.05 },
      interactive: false,
      pmIgnore: true,
    } as L.GeoJSONOptions)
    layer.addTo(map)
    return () => {
      layer.remove()
    }
  }, [map, geometries])
  return null
}

function Draw({ value, onChange }: Props) {
  const map = useMap()
  const group = useRef<L.FeatureGroup | null>(null)
  const lastEmitted = useRef<GeoJsonGeometry | null>(null)
  const changeRef = useRef(onChange)
  useEffect(() => {
    changeRef.current = onChange
  })

  // toolbar and events: once
  useEffect(() => {
    const g = L.featureGroup().addTo(map)
    group.current = g
    map.pm.setLang('tr')
    map.pm.addControls({
      position: 'topleft',
      drawPolygon: true,
      editMode: true,
      removalMode: true,
      drawMarker: false, drawCircleMarker: false, drawPolyline: false, drawRectangle: false,
      drawCircle: false, drawText: false, dragMode: false, cutPolygon: false, rotateMode: false,
    })
    map.pm.setGlobalOptions({ snappable: true, allowSelfIntersection: false })

    const emit = (geometry: GeoJsonGeometry | null) => {
      lastEmitted.current = geometry
      changeRef.current(geometry)
    }
    const geometryOf = (layer: L.Layer) =>
      (layer as L.Polygon).toGeoJSON().geometry as unknown as GeoJsonGeometry

    const onCreate = (e: { layer: L.Layer }) => {
      g.clearLayers()                 // single boundary: a new drawing replaces the old one
      e.layer.remove()
      g.addLayer(e.layer)
      e.layer.on('pm:edit', () => emit(geometryOf(e.layer)))
      emit(geometryOf(e.layer))
    }
    const onRemove = () => {
      g.clearLayers()                 // there was a single boundary and it was deleted
      emit(null)
    }
    map.on('pm:create', onCreate)
    map.on('pm:remove', onRemove)
    return () => {
      map.off('pm:create', onCreate)
      map.off('pm:remove', onRemove)
      map.pm.removeControls()
      g.remove()
    }
  }, [map])

  // if the value from outside (e.g. the existing field) changed, rebuild the layer;
  // if the value is already this component's own drawing, do not touch it (so that edit mode is not broken)
  useEffect(() => {
    const g = group.current
    if (!g || value === lastEmitted.current) return
    g.clearLayers()
    if (value) {
      L.geoJSON(toFeature(value), { style: { color: '#ffd24d', weight: 3, fillOpacity: 0.2 } })
        .eachLayer((layer) => {
          g.addLayer(layer)
          layer.on('pm:edit', () => {
            const geometry = (layer as L.Polygon).toGeoJSON().geometry as unknown as GeoJsonGeometry
            lastEmitted.current = geometry
            changeRef.current(geometry)
          })
        })
    }
    lastEmitted.current = value
  }, [value])

  return null
}
