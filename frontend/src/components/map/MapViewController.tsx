import { useEffect } from 'react'
import type { LatLngBoundsExpression, LatLngExpression } from 'leaflet'
import { useMap } from 'react-leaflet'

export interface MapViewTarget {
  /** Change this value to re-trigger the camera move even when bounds/center are unchanged. */
  key: number
  bounds?: LatLngBoundsExpression
  center?: LatLngExpression
  zoom?: number
}

/** Must be rendered inside <ChennaiMap>. Animates the camera whenever `target` changes. */
export function MapViewController({ target }: { target: MapViewTarget | null }) {
  const map = useMap()

  useEffect(() => {
    if (!target) return
    // Leaflet needs a correct container size (the map may have just been laid out).
    map.invalidateSize()
    if (target.bounds) {
      map.flyToBounds(target.bounds, { padding: [40, 40], maxZoom: 16, duration: 0.8 })
    } else if (target.center) {
      map.flyTo(target.center, target.zoom ?? 15, { duration: 0.8 })
    }
  }, [map, target])

  return null
}
