// Direct ES-module port of src/lc_filter/synth/microstrip.py.
// Lengths are millimetres and frequencies are hertz throughout.
export const ETA0 = 376.730313668;
export const C_MM_PER_S = 299_792_458_000.0;

function positive(name, value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new TypeError(`${name} must be a finite positive number, got ${value}`);
  }
}

function nonNegative(name, value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) {
    throw new TypeError(`${name} must be a finite non-negative number, got ${value}`);
  }
}

function validateThickness(thickness_mm, height_mm) {
  nonNegative('thickness_mm', thickness_mm);
  if (thickness_mm >= height_mm) throw new TypeError('thickness_mm must be smaller than height_mm');
}

function effectiveWidthRatio(width_mm, height_mm, er, thickness_mm) {
  const u = width_mm / height_mm;
  if (thickness_mm <= 0) return u;
  const t_h = thickness_mm / height_mm;
  const delta_u_1 = (t_h / Math.PI) * Math.log(
    1 + 4 * Math.E * Math.tanh(Math.sqrt(6.517 * u)) ** 2 / t_h,
  );
  const delta_u_r = 0.5 * delta_u_1 * (1 + 1 / Math.cosh(Math.sqrt(er - 1)));
  return u + delta_u_r;
}

function staticParameters(width_mm, height_mm, er, thickness_mm) {
  const u = effectiveWidthRatio(width_mm, height_mm, er, thickness_mm);
  let eps_eff;
  if (u <= 1) {
    const narrow = (1 + 12 / u) ** -0.5 + 0.04 * (1 - u) ** 2;
    eps_eff = (er + 1) / 2 + (er - 1) / 2 * narrow;
  } else {
    eps_eff = (er + 1) / 2 + (er - 1) / 2 * (1 + 12 / u) ** -0.5;
  }
  const shape = 6 + (2 * Math.PI - 6) * Math.exp(-((30.666 / u) ** 0.7528));
  const z0 = ETA0 / (2 * Math.PI) * Math.log(shape / u + Math.sqrt(1 + (2 / u) ** 2));
  return [z0 / Math.sqrt(eps_eff), eps_eff];
}

function dispersion(width_mm, height_mm, er, frequency_hz, z0_0, eps_0) {
  const u = width_mm / height_mm;
  const f_n = frequency_hz * height_mm / 1e9;
  const p_1 = 0.27488 + u * (0.6315 + 0.525 / (1 + 0.0157 * f_n) ** 20)
    - 0.065683 * Math.exp(-8.7513 * u);
  const p_2 = 0.33622 * (1 - Math.exp(-0.03442 * er));
  const p_3 = 0.0363 * Math.exp(-4.6 * u) * (1 - Math.exp(-((f_n / 38.7) ** 4.97)));
  const p_4 = 1 + 2.751 * (1 - Math.exp(-((er / 15.916) ** 8)));
  const p = p_1 * p_2 * ((p_3 * p_4 + 0.1844) * f_n) ** 1.5763;
  const eps_f = er - (er - eps_0) / (1 + p);

  const r_1 = 0.03891 * er ** 1.4;
  const r_2 = 0.267 * u ** 7;
  const r_3 = 4.766 * Math.exp(-3.228 * u ** 0.641);
  const r_4 = 0.016 + (0.0514 * er) ** 4.524;
  const r_5 = (f_n / 28.843) ** 12;
  const r_6 = 22.2 * u ** 1.92;
  const r_7 = 1.206 - 0.3144 * Math.exp(-r_1) * (1 - Math.exp(-r_2));
  const r_8 = 1 + 1.275 * (1 - Math.exp(-0.004625 * r_3 * er ** 1.674 * (f_n / 18.365) ** 2.745));
  const r_9 = 5.086 * r_4 * (r_5 / (0.3838 + 0.386 * r_4))
    * (Math.exp(-r_6) / (1 + 1.2992 * r_5))
    * ((er - 1) ** 6 / (1 + 10 * (er - 1) ** 6));
  const r_10 = 0.00044 * er ** 2.136 + 0.0184;
  const r_11 = (f_n / 19.47) ** 6 / (1 + 0.0962 * (f_n / 19.47) ** 6);
  const r_12 = 1 / (1 + 0.00245 * u * u);
  const r_13 = 0.9408 * eps_f ** r_8 - 0.9603;
  const r_14 = (0.9408 - r_9) * eps_0 ** r_8 - 0.9603;
  const r_15 = 0.707 * r_10 * (f_n / 12.3) ** 1.097;
  const r_16 = 1 + 0.0503 * er * er * r_11 * (1 - Math.exp(-((u / 15) ** 6)));
  const r_17 = r_7 * (1 - 1.1241 * (r_12 / r_16) * Math.exp(-0.026 * f_n ** 1.15656 - r_15));
  if (r_14 <= 0 || r_13 <= 0) return [z0_0, eps_f];
  return [z0_0 * (r_13 / r_14) ** r_17, eps_f];
}

export function analyze(width_mm, height_mm, er, { thickness_mm = 0, frequency_hz = 0 } = {}) {
  positive('width_mm', width_mm);
  positive('height_mm', height_mm);
  positive('er', er);
  validateThickness(thickness_mm, height_mm);
  nonNegative('frequency_hz', frequency_hz);
  const [z0_static_ohm, eps_eff_static] = staticParameters(width_mm, height_mm, er, thickness_mm);
  const [z0_ohm, effective_permittivity] = frequency_hz > 0
    ? dispersion(width_mm, height_mm, er, frequency_hz, z0_static_ohm, eps_eff_static)
    : [z0_static_ohm, eps_eff_static];
  return {
    width_mm, height_mm, relative_permittivity: er,
    z0_ohm, effective_permittivity, thickness_mm, frequency_hz,
    z0_static_ohm, eps_eff_static,
  };
}

export function effective_permittivity(width_mm, height_mm, er, { thickness_mm = 0 } = {}) {
  return analyze(width_mm, height_mm, er, { thickness_mm }).effective_permittivity;
}

export function characteristic_impedance(width_mm, height_mm, er, { thickness_mm = 0 } = {}) {
  return analyze(width_mm, height_mm, er, { thickness_mm }).z0_ohm;
}

export function synthesize_width(z0_ohm, height_mm, er, {
  thickness_mm = 0, frequency_hz = 0, relative_tolerance = 1e-9, max_iterations = 300,
} = {}) {
  positive('z0_ohm', z0_ohm);
  positive('height_mm', height_mm);
  positive('er', er);
  validateThickness(thickness_mm, height_mm);
  nonNegative('frequency_hz', frequency_hz);
  if (!(relative_tolerance > 0 && relative_tolerance < 1)) {
    throw new RangeError('relative_tolerance must be between 0 and 1');
  }
  if (!Number.isInteger(max_iterations) || max_iterations < 1) {
    throw new TypeError('max_iterations must be a positive integer');
  }
  const impedance = width => analyze(width, height_mm, er, { thickness_mm, frequency_hz }).z0_ohm;
  let lo = height_mm * 1e-6;
  let hi = height_mm;
  while (impedance(hi) > z0_ohm) {
    hi *= 2;
    if (hi > height_mm * 1e12) throw new Error(`could not bracket z0_ohm=${z0_ohm}: impedance too low`);
  }
  while (impedance(lo) < z0_ohm) {
    lo *= 0.5;
    if (lo < height_mm * 1e-12) throw new Error(`could not bracket z0_ohm=${z0_ohm}: impedance too high`);
  }
  const target = relative_tolerance * z0_ohm;
  for (let i = 0; i < max_iterations; i++) {
    const mid = 0.5 * (lo + hi);
    const z_mid = impedance(mid);
    if (Math.abs(z_mid - z0_ohm) <= target) return mid;
    if (z_mid > z0_ohm) lo = mid;
    else hi = mid;
    if (hi - lo <= 1e-12 * height_mm) break;
  }
  return 0.5 * (lo + hi);
}

export function guided_wavelength_mm(frequency_hz, eps_eff) {
  positive('frequency_hz', frequency_hz);
  positive('eps_eff', eps_eff);
  return C_MM_PER_S / (frequency_hz * Math.sqrt(eps_eff));
}

function phaseConstant(frequency_hz, eps_eff) {
  positive('frequency_hz', frequency_hz);
  positive('eps_eff', eps_eff);
  return 2 * Math.PI * frequency_hz * Math.sqrt(eps_eff) / C_MM_PER_S;
}

export function electrical_length_deg_to_mm(length_deg, frequency_hz, eps_eff) {
  if (typeof length_deg !== 'number' || !Number.isFinite(length_deg)) {
    throw new TypeError(`length_deg must be finite, got ${length_deg}`);
  }
  return length_deg * Math.PI / 180 / phaseConstant(frequency_hz, eps_eff);
}

export function physical_length_mm_to_deg(length_mm, frequency_hz, eps_eff) {
  if (typeof length_mm !== 'number' || !Number.isFinite(length_mm)) {
    throw new TypeError(`length_mm must be finite, got ${length_mm}`);
  }
  return phaseConstant(frequency_hz, eps_eff) * length_mm * 180 / Math.PI;
}

export function open_end_extension_mm(width_mm, height_mm, er, { thickness_mm = 0 } = {}) {
  const eps_eff = effective_permittivity(width_mm, height_mm, er, { thickness_mm });
  const u = effectiveWidthRatio(width_mm, height_mm, er, thickness_mm);
  return 0.412 * (eps_eff + 0.3) * (u + 0.264)
    / ((eps_eff - 0.258) * (u + 0.8)) * height_mm;
}
