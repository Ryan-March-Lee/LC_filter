// Direct ES-module port of src/lc_filter/synth/prototype.py.
export function chebyshev_g_values(order, ripple_db) {
  if (!Number.isInteger(order) || order < 1) throw new TypeError('order must be at least 1');
  if (typeof ripple_db !== 'number' || !Number.isFinite(ripple_db) || ripple_db <= 0) {
    throw new TypeError(`ripple_db must be a finite positive number, got ${ripple_db}`);
  }
  const beta = Math.log(1 / Math.tanh(ripple_db / 17.37));
  const gamma = Math.sinh(beta / (2 * order));
  const a = Array.from({ length: order }, (_, i) => Math.sin((2 * i + 1) * Math.PI / (2 * order)));
  const b = Array.from({ length: order }, (_, i) => gamma ** 2 + Math.sin((i + 1) * Math.PI / order) ** 2);
  const g = [1, 2 * a[0] / gamma];
  for (let k = 2; k <= order; k++) {
    g.push(4 * a[k - 2] * a[k - 1] / (b[k - 2] * g[k - 1]));
  }
  g.push(order % 2 === 1 ? 1 : 1 / Math.tanh(beta / 4) ** 2);
  return g;
}

export function butterworth_g_values(order) {
  if (!Number.isInteger(order) || order < 1) throw new TypeError('order must be at least 1');
  const g = [1];
  for (let k = 1; k <= order; k++) g.push(2 * Math.sin((2 * k - 1) * Math.PI / (2 * order)));
  g.push(1);
  return g;
}
