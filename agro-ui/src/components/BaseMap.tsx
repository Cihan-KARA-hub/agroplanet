import { useEffect, type ReactNode } from 'react'
import { LayersControl, MapContainer, TileLayer, useMap } from 'react-leaflet'
import L from 'leaflet'
import type { GeoJsonGeometry } from '../api/types'
import { toFeature } from '../geo'
import 'leaflet/dist/leaflet.css'

/** The region where the fields are (Amasya); if there is no other data, the map opens here. */
const DEFAULT_CENTER: [number, number] = [40.76, 35.48]

interface Props {
  children?: ReactNode
  height?: number | string
  /** Zoom so that all of these geometries are visible. */
  fitTo?: GeoJsonGeometry[]
}

/** A base map that can switch between satellite and street map. */
export function BaseMap({ children, height = 420, fitTo }: Props) {
  return (
    <MapContainer center={DEFAULT_CENTER} zoom={13} style={{ height, width: '100%' }} scrollWheelZoom>
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="Uydu">
          <TileLayer
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            attribution="Görüntü © Esri, Maxar, Earthstar Geographics"
            maxZoom={19}
          />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Harita">
          <TileLayer
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            attribution="© OpenStreetMap katkıcıları"
            maxZoom={19}
          />
        </LayersControl.BaseLayer>
      </LayersControl>
      {fitTo && fitTo.length > 0 && <FitBounds geometries={fitTo} />}
      {children}
    </MapContainer>
  )
}

function FitBounds({ geometries }: { geometries: GeoJsonGeometry[] }) {
  const map = useMap()
  const key = JSON.stringify(geometries.map((g) => g.coordinates).slice(0, 50))
  useEffect(() => {
    const bounds = L.geoJSON(geometries.map(toFeature)).getBounds()
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 17 })
    // zoom again when the geometries change in content
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key])
  return null
}
