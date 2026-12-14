import type { GeoJsonGeometry } from '@/types'

export type Extent = [minLon: number, minLat: number, maxLon: number, maxLat: number]
export type PolygonGeometry = { type: 'Polygon'; coordinates: number[][][] }

/** Axis-aligned square around a [lon, lat] centre, `halfKm` from centre to each side. */
export function squareAround(center: [number, number], halfKm: number): Extent {
  const [lon, lat] = center
  const dLat = halfKm / 111.32
  const dLon = halfKm / (111.32 * Math.cos((lat * Math.PI) / 180))
  return [lon - dLon, lat - dLat, lon + dLon, lat + dLat]
}

export function extentPolygon([minLon, minLat, maxLon, maxLat]: Extent): PolygonGeometry {
  return {
    type: 'Polygon',
    coordinates: [
      [
        [minLon, minLat],
        [maxLon, minLat],
        [maxLon, maxLat],
        [minLon, maxLat],
        [minLon, minLat],
      ],
    ],
  }
}

function walk(coords: unknown, visit: (lon: number, lat: number) => void) {
  if (!Array.isArray(coords)) return
  if (typeof coords[0] === 'number') visit(coords[0] as number, coords[1] as number)
  else coords.forEach((c) => walk(c, visit))
}

/** Bounding box of any GeoJSON geometry. */
export function extentOf(geometry: GeoJsonGeometry | { type: string; coordinates: unknown }): Extent | null {
  let minLon = Infinity
  let minLat = Infinity
  let maxLon = -Infinity
  let maxLat = -Infinity
  walk(geometry.coordinates, (lon, lat) => {
    minLon = Math.min(minLon, lon)
    maxLon = Math.max(maxLon, lon)
    minLat = Math.min(minLat, lat)
    maxLat = Math.max(maxLat, lat)
  })
  return Number.isFinite(minLon) ? [minLon, minLat, maxLon, maxLat] : null
}

/** Split an extent into `n` equal west-to-east strips. */
export function splitStrips(extent: Extent, n: number): PolygonGeometry[] {
  const [minLon, minLat, maxLon, maxLat] = extent
  const w = (maxLon - minLon) / n
  return Array.from({ length: n }, (_, i) => extentPolygon([minLon + i * w, minLat, minLon + (i + 1) * w, maxLat]))
}

/** Approximate area of an extent in km2. */
export function extentAreaKm2([minLon, minLat, maxLon, maxLat]: Extent): number {
  const midLat = (minLat + maxLat) / 2
  const h = (maxLat - minLat) * 111.32
  const w = (maxLon - minLon) * 111.32 * Math.cos((midLat * Math.PI) / 180)
  return h * w
}
