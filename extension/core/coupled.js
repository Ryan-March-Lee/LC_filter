// Direct ES-module port of src/lc_filter/synth/coupled.py.
import { ETA0, analyze } from './microstrip.js';

function positive(name, value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new TypeError(`${name} must be a finite positive number, got ${value}`);
  }
}

function validateCommon(thickness_mm, height_mm, frequency_hz) {
  if (typeof thickness_mm !== 'number' || !Number.isFinite(thickness_mm) || thickness_mm < 0) {
    throw new TypeError(`thickness_mm must be a finite non-negative number, got ${thickness_mm}`);
  }
  if (thickness_mm >= height_mm) throw new TypeError('thickness_mm must be smaller than height_mm');
  if (typeof frequency_hz !== 'number' || !Number.isFinite(frequency_hz) || frequency_hz < 0) {
    throw new TypeError(`frequency_hz must be a finite non-negative number, got ${frequency_hz}`);
  }
}

function wheelerWidthRatio(z0_ohm, er) {
  const a = Math.exp(z0_ohm * Math.sqrt(er + 1) / 42.4) - 1;
  return 8 * Math.sqrt(a * ((7 + 4 / er) / 11) + (1 + 1 / er) / 0.81) / a;
}

function deltaUThicknessCoupled(u, t_h) {
  if (t_h <= 0) return 0;
  const inner = 2 + (4 * Math.PI * u - 2) / (1 + Math.exp(-100 * (u - 1 / (2 * Math.PI))));
  return 1.25 * t_h / Math.PI * (1 + Math.log(inner / t_h));
}

function fillingFactorEven(u, g, er) {
  const v = u * (20 + g * g) / (10 + g * g) + g * Math.exp(-g);
  const v2 = v * v;
  const v3 = v2 * v;
  const v4 = v2 * v2;
  const a_e = 1 + Math.log((v4 + v2 / 2704) / (v4 + 0.432)) / 49
    + Math.log(1 + v3 / 5929.741) / 18.7;
  const b_e = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053;
  return (1 + 10 / v) ** (-a_e * b_e);
}

function fillingFactorOdd(u, g, er) {
  const b_odd = 0.747 * er / (0.15 + er);
  const c_odd = b_odd - (b_odd - 0.207) * Math.exp(-0.414 * u);
  const d_odd = 0.593 + 0.694 * Math.exp(-0.562 * u);
  return Math.exp(-c_odd * g ** d_odd);
}

function deltaQThickness(u, t_h) {
  return t_h <= 0 ? 0 : 2 * Math.log(2) / Math.PI * t_h / Math.sqrt(u);
}

function staticCoupled(width_mm, spacing_mm, height_mm, er, thickness_mm) {
  const u = width_mm / height_mm;
  const g = spacing_mm / height_mm;
  const t_h = thickness_mm / height_mm;
  // The reference single line is deliberately zero-thickness.
  const single = analyze(width_mm, height_mm, er);
  const { z0_ohm: z0_single, effective_permittivity: eps_single } = single;
  let delta_u_e = 0;
  let delta_u_o = 0;
  if (t_h > 0) {
    const delta_u = deltaUThicknessCoupled(u, t_h);
    const delta_t = t_h / (g * er);
    delta_u_e = delta_u * (1 - 0.5 * Math.exp(-0.69 * delta_u / delta_t));
    delta_u_o = delta_u_e + delta_t;
  }
  const u_e = u + delta_u_e;
  const u_o = u + delta_u_o;
  const q_e = fillingFactorEven(u_e, g, er) - deltaQThickness(u_e, t_h);
  const q_o = fillingFactorOdd(u_o, g, er) - deltaQThickness(u_o, t_h);
  const eps_e0 = 0.5 * (er + 1) + 0.5 * (er - 1) * q_e;
  const a_o = 0.7287 * (eps_single - 0.5 * (er + 1)) * (1 - Math.exp(-0.179 * u_o));
  const eps_o0 = (0.5 * (er + 1) + a_o - eps_single) * q_o + eps_single;
  if (eps_e0 <= 0 || eps_o0 <= 0) throw new Error('coupled-line effective permittivity is not physical');

  const q_1 = 0.8695 * u_e ** 0.194;
  const q_2 = 1 + 0.7519 * g + 0.189 * g ** 2.31;
  const q_3 = 0.1975 + (16.6 + (8.4 / g) ** 6) ** -0.387
    + Math.log(g ** 10 / (1 + (g / 3.4) ** 10)) / 241;
  const q_4 = 2 * q_1 / (q_2 * (Math.exp(-g) * u_e ** q_3 + (2 - Math.exp(-g)) * u_e ** -q_3));
  const denominator_e = 1 - Math.sqrt(eps_single) * q_4 * z0_single / ETA0;
  if (denominator_e <= 0) throw new Error('even-mode impedance is not physical for this geometry');
  const z0e0 = z0_single * Math.sqrt(eps_single / eps_e0) / denominator_e;

  const q_5 = 1.794 + 1.14 * Math.log(1 + 0.638 / (g + 0.517 * g ** 2.43));
  const q_6 = 0.2305 + Math.log(g ** 10 / (1 + (g / 5.8) ** 10)) / 281.3
    + Math.log(1 + 0.598 * g ** 1.154) / 5.1;
  const q_7 = (10 + 190 * g * g) / (1 + 82.3 * g ** 3);
  const q_8 = Math.exp(-6.5 - 0.95 * Math.log(g) - (g / 0.15) ** 5);
  const q_9 = Math.log(q_7) * (q_8 + 1 / 16.5);
  const q_10 = (q_2 * q_4 - q_5 * Math.exp(Math.log(u_o) * q_6 * u_o ** -q_9)) / q_2;
  const denominator_o = 1 - Math.sqrt(eps_single) * q_10 * z0_single / ETA0;
  if (denominator_o <= 0) throw new Error('odd-mode impedance is not physical for this geometry');
  const z0o0 = z0_single * Math.sqrt(eps_single / eps_o0) / denominator_o;
  return [z0e0, z0o0, eps_e0, eps_o0, z0_single, eps_single];
}

function dispersion(u, g, er, f_n, eps_e0, eps_o0, z0e0, z0o0, z0_single_f, eps_single_f, eps_single_0) {
  const p_1 = 0.27488 + u * (0.6315 + 0.525 / (1 + 0.0157 * f_n) ** 20)
    - 0.065683 * Math.exp(-8.7513 * u);
  const p_2 = 0.33622 * (1 - Math.exp(-0.03442 * er));
  const p_3 = 0.0363 * Math.exp(-4.6 * u) * (1 - Math.exp(-((f_n / 38.7) ** 4.97)));
  const p_4 = 1 + 2.751 * (1 - Math.exp(-((er / 15.916) ** 8)));

  const p_5 = 0.334 * Math.exp(-3.3 * (er / 15) ** 3) + 0.746;
  const p_6 = p_5 * Math.exp(-((f_n / 18) ** 0.368));
  const p_7 = 1 + 4.069 * p_6 * g ** 0.479 * Math.exp(-1.347 * g ** 0.595 - 0.17 * g ** 2.5);
  const f_e = p_1 * p_2 * ((p_3 * p_4 + 0.1844 * p_7) * f_n) ** 1.5763;
  const eps_e = er - (er - eps_e0) / (1 + f_e);

  const p_8 = 0.7168 * (1 + 1.076 / (1 + 0.0576 * (er - 1)));
  const p_9 = p_8 - 0.7913 * (1 - Math.exp(-((f_n / 20) ** 1.424))) * Math.atan(2.481 * (er / 8) ** 0.946);
  const p_10 = 0.242 * (er - 1) ** 0.55;
  const p_11 = 0.6366 * (Math.exp(-0.3401 * f_n) - 1) * Math.atan(1.263 * (u / 3) ** 1.629);
  const p_12 = p_9 + (1 - p_9) / (1 + 1.183 * u ** 1.376);
  const p_13 = 1.695 * p_10 / (0.414 + 1.605 * p_10);
  const p_14 = 0.8928 + 0.1072 * (1 - Math.exp(-0.42 * (f_n / 20) ** 3.215));
  const p_15 = Math.abs(1 - 0.8928 * (1 + p_11) * p_12 * Math.exp(-p_13 * g ** 1.092) / p_14);
  const f_o = p_1 * p_2 * ((p_3 * p_4 + 0.1844) * f_n * p_15) ** 1.5763;
  const eps_o = er - (er - eps_o0) / (1 + f_o);

  const q_11 = 0.893 * (1 - 0.3 / (1 + 0.7 * (er - 1)));
  const q_12 = 2.121 * ((f_n / 20) ** 4.91 / (1 + q_11 * (f_n / 20) ** 4.91))
    * Math.exp(-2.87 * g) * g ** 0.902;
  const q_13 = 1 + 0.038 * (er / 8) ** 5.1;
  const q_14 = 1 + 1.203 * (er / 15) ** 4 / (1 + (er / 15) ** 4);
  const q_15 = 1.887 * Math.exp(-1.5 * g ** 0.84) * g ** q_14
    / (1 + 0.41 * (f_n / 15) ** 3 * u ** (2 / q_13) / (0.125 + u ** (1.626 / q_13)));
  const q_16 = (1 + 9 / (1 + 0.403 * (er - 1) ** 2)) * q_15;
  const q_17 = 0.394 * (1 - Math.exp(-1.47 * (u / 7) ** 0.672))
    * (1 - Math.exp(-4.25 * (f_n / 20) ** 1.87));
  const q_18 = 0.61 * (1 - Math.exp(-2.13 * (u / 8) ** 1.593)) / (1 + 6.544 * g ** 4.17);
  const q_19 = 0.21 * g ** 4 / ((1 + 0.18 * g ** 4.9) * (1 + 0.1 * u * u) * (1 + (f_n / 24) ** 3));
  const q_20 = (0.09 + 1 / (1 + 0.1 * (er - 1) ** 2.7)) * q_19;
  const q_21 = Math.abs(1 - 42.54 * g ** 0.133 * Math.exp(-0.812 * g) * u ** 2.5 / (1 + 0.033 * u ** 2.5));

  const r_e = (f_n / 28.843) ** 12;
  const q_e = 0.016 + (0.0514 * er * q_21) ** 4.524;
  const p_e = 4.766 * Math.exp(-3.228 * u ** 0.641);
  const d_e = 5.086 * q_e * (r_e / (0.3838 + 0.386 * q_e))
    * (Math.exp(-22.2 * u ** 1.92) / (1 + 1.2992 * r_e))
    * ((er - 1) ** 6 / (1 + 10 * (er - 1) ** 6));
  const c_e = 1 + 1.275 * (1 - Math.exp(-0.004625 * p_e * er ** 1.674 * (f_n / 18.365) ** 2.745))
    - q_12 + q_16 - q_17 + q_18 + q_20;

  const r_1 = 0.03891 * er ** 1.4;
  const r_2 = 0.267 * u ** 7;
  const r_7 = 1.206 - 0.3144 * Math.exp(-r_1) * (1 - Math.exp(-r_2));
  const r_10 = 0.00044 * er ** 2.136 + 0.0184;
  let tmp = (f_n / 19.47) ** 6;
  const r_11 = tmp / (1 + 0.0962 * tmp);
  const r_12 = 1 / (1 + 0.00245 * u * u);
  const r_15 = 0.707 * r_10 * (f_n / 12.3) ** 1.097;
  const r_16 = 1 + 0.0503 * er * er * r_11 * (1 - Math.exp(-((u / 15) ** 6)));
  const q_0 = r_7 * (1 - 1.1241 * (r_12 / r_16) * Math.exp(-0.026 * f_n ** 1.15656 - r_15));
  const numerator = 0.9408 * eps_single_f ** c_e - 0.9603;
  const denominator = (0.9408 - d_e) * eps_single_0 ** c_e - 0.9603;
  const z0e = numerator <= 0 || denominator <= 0
    ? z0e0 : z0e0 * (numerator / denominator) ** q_0;

  const q_29 = 15.16 / (1 + 0.196 * (er - 1) ** 2);
  tmp = (er - 1) ** 3;
  const q_28 = 0.149 * tmp / (94.5 + 0.038 * tmp);
  tmp = (er - 1) ** 1.5;
  const q_27 = 0.4 * g ** 0.84 * (1 + 2.5 * tmp / (5 + tmp));
  tmp = ((er - 1) / 13) ** 12;
  const q_26 = 30 - 22.2 * (tmp / (1 + 3 * tmp)) - q_29;
  tmp = (er - 1) * (er - 1);
  const q_25 = 0.3 * f_n * f_n / (10 + f_n * f_n) * (1 + 2.333 * tmp / (5 + tmp));
  const q_24 = 2.506 * q_28 * u ** 0.894 * ((1 + 1.3 * u) * f_n / 99.25) ** 4.29 / (3.575 + u ** 0.894);
  const q_23 = 1 + 0.005 * f_n * q_27 / ((1 + 0.812 * (f_n / 15) ** 1.9) * (1 + 0.025 * u * u));
  const q_22 = 0.925 * (f_n / q_26) ** 1.536 / (1 + 0.3 * (f_n / 30) ** 1.536);
  const z0o = q_26 <= 0 ? z0o0
    : z0_single_f + (z0o0 * (eps_o / eps_o0) ** q_22 - z0_single_f * q_23)
      / (1 + q_24 + (0.46 * g) ** 2.2 * q_25);
  return [z0e, z0o, eps_e, eps_o];
}

export function analyze_coupled(width_mm, spacing_mm, height_mm, er, {
  thickness_mm = 0, frequency_hz = 0,
} = {}) {
  positive('width_mm', width_mm);
  positive('spacing_mm', spacing_mm);
  positive('height_mm', height_mm);
  positive('er', er);
  validateCommon(thickness_mm, height_mm, frequency_hz);
  const u = width_mm / height_mm;
  const g = spacing_mm / height_mm;
  const [z0e0, z0o0, eps_e0, eps_o0, z0_single, eps_single] = staticCoupled(
    width_mm, spacing_mm, height_mm, er, thickness_mm,
  );
  let z0e_ohm = z0e0;
  let z0o_ohm = z0o0;
  let eps_eff_even = eps_e0;
  let eps_eff_odd = eps_o0;
  if (frequency_hz > 0) {
    const single = analyze(width_mm, height_mm, er, { frequency_hz });
    [z0e_ohm, z0o_ohm, eps_eff_even, eps_eff_odd] = dispersion(
      u, g, er, frequency_hz * height_mm / 1e9,
      eps_e0, eps_o0, z0e0, z0o0, single.z0_ohm, single.effective_permittivity, eps_single,
    );
  }
  return {
    width_mm, spacing_mm, height_mm, er, thickness_mm, frequency_hz,
    z0e_ohm, z0o_ohm, eps_eff_even, eps_eff_odd,
    z0e_static_ohm: z0e0, z0o_static_ohm: z0o0,
    eps_eff_even_static: eps_e0, eps_eff_odd_static: eps_o0,
  };
}

export function synthesize_coupled(z0e_ohm, z0o_ohm, height_mm, er, {
  thickness_mm = 0, frequency_hz = 0, min_spacing_mm = null, max_spacing_mm = null,
  min_width_mm = null, max_width_mm = null, tolerance = 1e-7, max_iterations = 200,
} = {}) {
  positive('z0e_ohm', z0e_ohm);
  positive('z0o_ohm', z0o_ohm);
  positive('height_mm', height_mm);
  positive('er', er);
  if (z0e_ohm <= z0o_ohm) throw new Error('z0e_ohm must be greater than z0o_ohm');
  validateCommon(thickness_mm, height_mm, frequency_hz);
  if (!(tolerance > 0 && tolerance < 1)) throw new RangeError('tolerance must be between 0 and 1');
  if (!Number.isInteger(max_iterations) || max_iterations < 1) {
    throw new TypeError('max_iterations must be a positive integer');
  }
  for (const [name, value] of Object.entries({ min_spacing_mm, max_spacing_mm, min_width_mm, max_width_mm })) {
    if (value !== null) positive(name, value);
  }

  const w_h_se = wheelerWidthRatio(z0e_ohm / 2, er);
  const w_h_so = wheelerWidthRatio(z0o_ohm / 2, er);
  const ce = Math.cosh(0.5 * Math.PI * w_h_se);
  const co = Math.cosh(0.5 * Math.PI * w_h_so);
  const denominator = co - ce;
  if (denominator <= 0) throw new Error('could not form an initial coupled-line guess');
  let s_h = 2 / Math.PI * Math.acosh((ce + co - 2) / denominator);
  let w_h = Math.acosh((ce * co - 1) / denominator) / Math.PI - s_h / 2;
  if (s_h <= 0 || w_h <= 0) throw new Error('initial coupled-line guess is not physical');

  const residual = (s_norm, w_norm) => {
    const result = analyze_coupled(w_norm * height_mm, s_norm * height_mm, height_mm, er, {
      thickness_mm, frequency_hz,
    });
    return [result.z0e_ohm - z0e_ohm, result.z0o_ohm - z0o_ohm];
  };
  let converged = false;
  for (let iteration = 0; iteration < max_iterations; iteration++) {
    const [f1, f2] = residual(s_h, w_h);
    const norm = Math.hypot(f1, f2);
    if (norm <= tolerance) {
      converged = true;
      break;
    }
    const step = 1e-6;
    const [ft1, ft2] = residual(s_h + step, w_h);
    const j11 = (ft1 - f1) / step;
    const j21 = (ft2 - f2) / step;
    const [fw1, fw2] = residual(s_h, w_h + step);
    const j12 = (fw1 - f1) / step;
    const j22 = (fw2 - f2) / step;
    const determinant = j11 * j22 - j21 * j12;
    if (Math.abs(determinant) < 1e-15) throw new Error('coupled-line Newton iteration is singular');
    const delta_s = (-f1 * j22 + f2 * j12) / determinant;
    const delta_w = (-f2 * j11 + f1 * j21) / determinant;
    let damping = 1;
    let accepted = false;
    for (let attempt = 0; attempt < 40; attempt++) {
      const next_s = s_h + damping * delta_s;
      const next_w = w_h + damping * delta_w;
      if (next_s > 0 && next_w > 0) {
        const [nf1, nf2] = residual(next_s, next_w);
        if (Math.hypot(nf1, nf2) < norm) {
          s_h = next_s;
          w_h = next_w;
          accepted = true;
          break;
        }
      }
      damping *= 0.5;
    }
    if (!accepted) break;
  }
  if (!converged) {
    const [f1, f2] = residual(s_h, w_h);
    if (Math.hypot(f1, f2) > 1e-5) throw new Error('coupled-line synthesis did not converge');
  }
  const width_mm = w_h * height_mm;
  const spacing_mm = s_h * height_mm;
  for (const [name, value, lower, upper] of [
    ['spacing_mm', spacing_mm, min_spacing_mm, max_spacing_mm],
    ['width_mm', width_mm, min_width_mm, max_width_mm],
  ]) {
    if (lower !== null && value < lower) throw new Error(`${name}=${value.toFixed(4)} mm is below the minimum ${lower} mm`);
    if (upper !== null && value > upper) throw new Error(`${name}=${value.toFixed(4)} mm is above the maximum ${upper} mm`);
  }
  const geometry = analyze_coupled(width_mm, spacing_mm, height_mm, er, { thickness_mm, frequency_hz });
  return {
    z0e_ohm, z0o_ohm, width_mm, spacing_mm, height_mm, er, thickness_mm, frequency_hz,
    eps_eff_even: geometry.eps_eff_even, eps_eff_odd: geometry.eps_eff_odd,
    z0e_static_ohm: geometry.z0e_static_ohm, z0o_static_ohm: geometry.z0o_static_ohm,
  };
}
