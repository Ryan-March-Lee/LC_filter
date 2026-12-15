import * as lowpass from './lowpass.js';
import * as layoutCore from './layout.js';

export * from './microstrip.js';
export * from './prototype.js';
export * from './lowpass.js';
export * from './layout.js';

function describeValue(value) {
  // The topology rejection must stay a TypeError even when the caller passes an
  // object whose type conversion throws (null prototype, hostile toPrimitive).
  try {
    return String(value);
  } catch {
    return `an unprintable ${typeof value}`;
  }
}

/**
 * Synthesize the stepped-impedance lowpass and translate its layout to the board origin.
 * Defaults follow `python -m lc_filter.synth lowpass`; all dimensional inputs are mm.
 * The topology selector is intentionally gone: omitting it, or passing `undefined`
 * or `'lowpass'`, synthesizes a lowpass; every other value is rejected.
 */
export function synthesizeFilter(params = {}) {
  if (params === null || typeof params !== 'object' || Array.isArray(params)) {
    throw new TypeError('params must be an object');
  }
  const topology = params.topology;
  if (topology !== undefined && topology !== 'lowpass') {
    throw new TypeError(`topology must be 'lowpass' when provided, got ${describeValue(topology)}`);
  }
  const design = lowpass.synthesize_stepped_lowpass({
    er: params.er,
    height_mm: params.height_mm,
    order: params.order ?? 3,
    ripple_db: params.ripple_db ?? 0.1,
    z0_ohm: params.z0_ohm ?? 50,
    feed_length_mm: params.feed_length_mm ?? 5,
    thickness_mm: params.thickness_mm ?? 0.035,
    cutoff_hz: params.cutoff_hz,
    z_high_ohm: params.z_high_ohm ?? 100,
    z_low_ohm: params.z_low_ohm ?? 25,
  });
  const layout = layoutCore.build_stepped_layout(design, {
    board_margin_mm: params.board_margin_mm ?? 2,
    origin_x_mm: params.origin_x_mm ?? 0,
    origin_y_mm: params.origin_y_mm ?? 0,
  });
  const report = layoutCore.design_report(design);
  const round2 = value => Math.round(value * 100) / 100;
  const round4 = value => Math.round(value * 1e4) / 1e4;
  const summary = {
    ok: true,
    topology: 'stepped_lowpass',
    layout: 'layout.json',
    report: 'report.json',
    order: design.order,
    cutoff_hz: design.cutoff_hz,
    thickness_mm: design.thickness_mm,
    total_length_mm: round4(design.sections.reduce((sum, s) => sum + s.length_mm, 0)),
    max_width_mm: round4(Math.max(...design.sections.map(s => s.width_mm))),
    max_section_angle_deg: round2(Math.max(...design.sections.filter(s => s.kind !== 'feed').map(s => s.electrical_length_deg))),
  };
  return { layout, report, summary };
}
