import L from 'leaflet'

export const BRAND_PURPLE = '#782B90'
export const BRAND_YELLOW = '#FFF200'

/** Numbered brand pin (yellow fill, purple ring). */
export const numberedIcon = (n: number | string, active = false) =>
  L.divIcon({
    className: '',
    html: `<div style="width:${active ? 36 : 30}px;height:${active ? 36 : 30}px;border-radius:9999px;background:${BRAND_YELLOW};border:3px solid ${BRAND_PURPLE};color:${BRAND_PURPLE};font-weight:800;font-size:13px;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 6px rgba(58,21,72,.45)">${n}</div>`,
    iconSize: active ? [36, 36] : [30, 30],
    iconAnchor: active ? [18, 18] : [15, 15],
  })
