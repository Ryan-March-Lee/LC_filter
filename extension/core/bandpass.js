// Direct ES-module port of src/lc_filter/synth/bandpass.py.
import { synthesize_coupled } from './coupled.js';
import { C_MM_PER_S, open_end_extension_mm, synthesize_width } from './microstrip.js';
import { chebyshev_g_values } from './prototype.js';

function positive(name, value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new TypeError(`${name} must be a finite positive number, got ${value}`);
  }
}

export function j_inverters(g_values, bandwidth_fraction) {
  if (typeof bandwidth_fraction !== 'number' || !Number.isFinite(bandwidth_fraction) || bandwidth_fraction <= 0) {
    throw new TypeError('bandwidth_fraction must be positive');
  }
  const order = g_values.length - 2;
  if (order < 1) throw new Error('the prototype must contain at least one section');
  const values = [Math.sqrt(Math.PI * bandwidth_fraction / (2 * g_values[0] * g_values[1]))];
  for (let k = 1; k < order; k++) {
    values.push((Math.PI * bandwidth_fraction / 2) / Math.sqrt(g_values[k] * g_values[k + 1]));
  }
  values.push(Math.sqrt(Math.PI * bandwidth_fraction / (2 * g_values[order] * g_values[order + 1])));
  return values;
}

export function synthesize_parallel_coupled_bandpass({
  center_hz, bandwidth_fraction, er, height_mm, order = 3, ripple_db = 0.1,
  z0_ohm = 50, feed_length_mm = 5, thickness_mm = 0,
  min_spacing_mm = 0.1, max_spacing_mm = 5, min_width_mm = 0.1,
  max_width_mm = 10, open_end_correction = true,
} = {}) {
  for (const [name, value] of Object.entries({
    center_hz, bandwidth_fraction, er, height_mm, z0_ohm, feed_length_mm,
  })) positive(name, value);
  if (typeof thickness_mm !== 'number' || !Number.isFinite(thickness_mm) || thickness_mm < 0) {
    throw new TypeError(`thickness_mm must be a finite non-negative number, got ${thickness_mm}`);
  }
  if (thickness_mm >= height_mm) throw new TypeError('thickness_mm must be smaller than height_mm');
  const g_values = chebyshev_g_values(order, ripple_db);
  const inverter_values = j_inverters(g_values, bandwidth_fraction);
  const sections = inverter_values.map((j_over_z0, index) => {
    const z0e_ohm = z0_ohm * (1 + j_over_z0 + j_over_z0 ** 2);
    const z0o_ohm = z0_ohm * (1 - j_over_z0 + j_over_z0 ** 2);
    const geometry = synthesize_coupled(z0e_ohm, z0o_ohm, height_mm, er, {
      thickness_mm, frequency_hz: center_hz, min_spacing_mm, max_spacing_mm, min_width_mm, max_width_mm,
    });
    const quarter_even_mm = C_MM_PER_S / (4 * center_hz * Math.sqrt(geometry.eps_eff_even));
    const quarter_odd_mm = C_MM_PER_S / (4 * center_hz * Math.sqrt(geometry.eps_eff_odd));
    let length_mm = Math.sqrt(quarter_even_mm * quarter_odd_mm);
    if (open_end_correction) {
      length_mm -= open_end_extension_mm(geometry.width_mm, height_mm, er, { thickness_mm });
    }
    if (length_mm <= 0) throw new Error('the open-end correction exceeds the quarter-wave length');
    return {
      index, j_over_z0, z0e_ohm, z0o_ohm, width_mm: geometry.width_mm,
      spacing_mm: geometry.spacing_mm, length_mm, electrical_length_deg: 90,
      eps_eff_even: geometry.eps_eff_even, eps_eff_odd: geometry.eps_eff_odd,
    };
  });
  return {
    center_hz, bandwidth_fraction, order, ripple_db, z0_ohm, er, height_mm,
    thickness_mm, feed_length_mm, g_values, sections,
  };
}

export function feed_width_mm(design) {
  return synthesize_width(design.z0_ohm, design.height_mm, design.er, {
    thickness_mm: design.thickness_mm, frequency_hz: design.center_hz,
  });
}
