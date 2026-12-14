import * as lowpass from './lowpass.js';
import * as coupled from './coupled.js';
import * as bandpass from './bandpass.js';
import * as layoutCore from './layout.js';

export * from './microstrip.js';
export * from './prototype.js';
export * from './lowpass.js';
export * from './coupled.js';
export * from './bandpass.js';
export * from './layout.js';

/**
 * Synthesize a complete filter and translate its layout to the board origin.
 * Defaults follow `python -m lc_filter.synth`; all dimensional inputs are mm.
 */
export function synthesizeFilter(params = {}) {
  if (params === null || typeof params !== 'object' || Array.isArray(params)) {
    throw new TypeError('params must be an object');
  }
  const topology = params.topology ?? 'lowpass';
  if (topology !== 'lowpass' && topology !== 'bandpass') {
    throw new TypeError("topology must be 'lowpass' or 'bandpass'");
  }
  const shared = {
    er: params.er,
    height_mm: params.height_mm,
    order: params.order ?? 3,
    ripple_db: params.ripple_db ?? 0.1,
    z0_ohm: params.z0_ohm ?? 50,
    feed_length_mm: params.feed_length_mm ?? 5,
    thickness_mm: params.thickness_mm ?? 0.035,
  };
  let design;
  let layout;
  let report;
  let summary;
  if (topology === 'lowpass') {
    design = lowpass.synthesize_stepped_lowpass({
      ...shared,
      cutoff_hz: params.cutoff_hz,
      z_high_ohm: params.z_high_ohm ?? 100,
      z_low_ohm: params.z_low_ohm ?? 25,
    });
    layout = layoutCore.build_stepped_layout(design, {
      board_margin_mm: params.board_margin_mm ?? 2,
      origin_x_mm: params.origin_x_mm ?? 0,
      origin_y_mm: params.origin_y_mm ?? 0,
    });
    report = layoutCore.design_report(design);
    const round2 = value => Math.round(value * 100) / 100;
    const round4 = value => Math.round(value * 1e4) / 1e4;
    summary = {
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
  } else {
    design = bandpass.synthesize_parallel_coupled_bandpass({
      ...shared,
      center_hz: params.center_hz,
      bandwidth_fraction: params.fbw ?? 0.1,
      min_spacing_mm: params.min_gap_mm ?? 0.1,
      max_spacing_mm: params.max_gap_mm ?? 5,
    });
    layout = layoutCore.build_bandpass_layout(design, {
      board_margin_mm: params.board_margin_mm ?? 2,
      origin_x_mm: params.origin_x_mm ?? 0,
      origin_y_mm: params.origin_y_mm ?? 0,
    });
    report = layoutCore.bandpass_report(design);
    const round2 = value => Math.round(value * 100) / 100;
    const round4 = value => Math.round(value * 1e4) / 1e4;
    summary = {
      ok: true,
      topology: 'parallel_coupled_bandpass',
      layout: 'layout.json',
      report: 'report.json',
      order: design.order,
      center_hz: design.center_hz,
      bandwidth_fraction: design.bandwidth_fraction,
      thickness_mm: design.thickness_mm,
      sections: design.sections.length,
      total_length_mm: round4(design.sections.reduce((sum, s) => sum + s.length_mm, 0)),
      max_width_mm: round4(Math.max(...design.sections.map(s => s.width_mm))),
      min_spacing_mm: round4(Math.min(...design.sections.map(s => s.spacing_mm))),
      max_spacing_mm: round4(Math.max(...design.sections.map(s => s.spacing_mm))),
    };
  }
  return { layout, report, summary };
}
