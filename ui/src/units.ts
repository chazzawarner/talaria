/** The library puts the unit in each name: `peak_stroke_m`. This is the one place that reads it. */
import { titled } from './format'

/** Longest first where one ends with another. */
const UNITS: [string, string][] = [
  ['_m3_s2', 'm³/s²'], ['_m2_s4', 'm²/s⁴'], ['_kg_m3', 'kg/m³'], ['_kg_m2', 'kg m²'], ['_n_s_m', 'N s/m'], ['_n_m_s_rad', 'N m s/rad'], ['_n_m_rad', 'N m/rad'], ['_n_m_s', 'N m s'], ['_deg_s2', '°/s²'], ['_deg_s', '°/s'], ['_rad_s', 'rad/s'], ['_m_s2', 'm/s²'], ['_kg_s', 'kg/s'], ['_per_s', '1/s'],
  ['_m_s', 'm/s'], ['_n_s', 'N s'], ['_n_m', 'N m'], ['_deg', '°'], ['_kg', 'kg'], ['_us', 'µs'], ['_ms', 'ms'], ['_n', 'N'], ['_m', 'm'], ['_s', 's'], ['_j', 'J'],
]
/** Names that end like another, and are not in its unit. */
const EXCEPT: Record<string, string> = { stiffness_n_m: 'N/m', slew_n_s: 'N/s' }

/** Names that only make sense with their unit beside them. */
const NAMES: Record<string, string> = {
  layout: 'Thrusters', contact_lateral_m: 'Contact Lateral Offset', contact_lateral_m_s: 'Contact Lateral Speed', contact_closing_m_s: 'Contact Closing Speed',
  contact_pitch_yaw_deg: 'Contact Pitch And Yaw', contact_pitch_yaw_rate_deg_s: 'Contact Pitch And Yaw Rate', contact_time_s: 'First Contact', rcs: 'RCS',
}

export const label = (s: string) => titled(s.replace(/(?<=[a-z])(?=[A-Z])/g, ' '))
export function naming(key: string) {
  const [suffix, unit] = UNITS.find(([s]) => key.endsWith(s)) ?? ['', '']
  return { key, label: NAMES[key] ?? label(key.slice(0, key.length - suffix.length)), unit: EXCEPT[key] ?? unit }
}

const ENU = ['East', 'North', 'Up']
/** What a vector's three parts are called, along the axes of a frame. */
export const axes = (frame: string) => (frame.endsWith('_enu') ? ENU : ['x', 'y', 'z'])
