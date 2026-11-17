import type { GeoJsonGeometry } from './api/types'

/** Sunucunun geometrisini Leaflet'in beklediği GeoJSON Feature'a sarar. */
export function toFeature(g: GeoJsonGeometry): GeoJSON.Feature {
  return { type: 'Feature', properties: {}, geometry: g as unknown as GeoJSON.Geometry }
}
