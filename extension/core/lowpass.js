// Direct ES-module port of src/lc_filter/synth/lowpass.py.
import {
  C_MM_PER_S, analyze, electrical_length_deg_to_mm, synthesize_width,
} from './microstrip.js';
import { chebyshev_g_values } from './prototype.js';

function positive(name, value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new TypeError(`${name} must be a finite positive number, got ${value}`);
  }
}

export function synthesize_stepped_lowpass({
  cutoff_hz, er, height_mm, order = 3, ripple_db = 0.1,
  z0_ohm = 50, z_high_ohm = 100, z_low_ohm = 25, feed_length_mm = 5,
  thickness_mm = 0, min_width_mm = 0.1, max_width_mm = 10, max_angle_deg = 60,
}) {
  for (const [name, value] of Object.entries({
    cutoff_hz, er, height_mm, z0_ohm, z_high_ohm, z_low_ohm,
    feed_length_mm, min_width_mm, max_width_mm, max_angle_deg,
  })) positive(name, value);
  if (typeof thickness_mm !== 'number' || !Number.isFinite(thickness_mm) || thickness_mm < 0) {
    throw new TypeError(`thickness_mm must be a finite non-negative number, got ${thickness_mm}`);
  }
  if (thickness_mm >= height_mm) throw new TypeError('thickness_mm must be smaller than height_mm');
  if (!(z_low_ohm < z0_ohm && z0_ohm < z_high_ohm)) {
    throw new Error('impedances must satisfy z_low_ohm < z0_ohm < z_high_ohm');
  }
  const g_values = chebyshev_g_values(order, ripple_db);
  const omega = 2 * Math.PI * cutoff_hz;
  const feedSection = () => {
    const width_mm = synthesize_width(z0_ohm, height_mm, er, { thickness_mm, frequency_hz: cutoff_hz });
    const eps_eff = analyze(width_mm, height_mm, er, { thickness_mm, frequency_hz: cutoff_hz }).effective_permittivity;
    const beta = 2 * Math.PI * cutoff_hz * Math.sqrt(eps_eff) / C_MM_PER_S;
    return {
      kind: 'feed', z0_ohm, width_mm, length_mm: feed_length_mm,
      electrical_length_deg: beta * feed_length_mm * 180 / Math.PI, element_value: 0,
    };
  };
  const sections = [feedSection()];
  for (let k = 1; k <= order; k++) {
    let element, angle, z_section, kind;
    if (k % 2 === 1) {
      element = g_values[k] * z0_ohm / omega;
      angle = Math.atan(omega * element / z_high_ohm);
      z_section = z_high_ohm;
      kind = 'series';
    } else {
      element = g_values[k] / (z0_ohm * omega);
      angle = Math.atan(omega * element * z_low_ohm);
      z_section = z_low_ohm;
      kind = 'shunt';
    }
    const width_mm = synthesize_width(z_section, height_mm, er, { thickness_mm, frequency_hz: cutoff_hz });
    const eps_eff = analyze(width_mm, height_mm, er, { thickness_mm, frequency_hz: cutoff_hz }).effective_permittivity;
    const length_mm = electrical_length_deg_to_mm(angle * 180 / Math.PI, cutoff_hz, eps_eff);
    const electrical_length_deg = angle * 180 / Math.PI;
    if (!(min_width_mm <= width_mm && width_mm <= max_width_mm)) {
      throw new Error(`section ${k} needs width ${width_mm.toFixed(4)} mm, outside [${min_width_mm}, ${max_width_mm}] mm; adjust z_high_ohm/z_low_ohm`);
    }
    if (electrical_length_deg > max_angle_deg) {
      throw new Error(`section ${k} needs ${electrical_length_deg.toFixed(1)} deg, above ${max_angle_deg} deg; widen the impedance ratio or lower the order`);
    }
    sections.push({
      kind, z0_ohm: z_section, width_mm, length_mm, electrical_length_deg, element_value: element,
    });
  }
  sections.push(feedSection());
  return {
    cutoff_hz, order, ripple_db, z0_ohm, er, height_mm, z_high_ohm, z_low_ohm,
    thickness_mm, g_values, sections,
  };
}
