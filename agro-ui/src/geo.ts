import type { GeoJsonGeometry } from './api/types'

/** Wraps the server's geometry into the GeoJSON Feature that Leaflet expects. */
export function toFeature(g: GeoJsonGeometry): GeoJSON.Feature {
  return { type: 'Feature', properties: {}, geometry: g as unknown as GeoJSON.Geometry }
}
