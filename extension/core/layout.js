// Direct ES-module port of src/lc_filter/synth/layout.py.
// The optional origin offsets translate the completed v2 layout without
// changing any of the local synthesis geometry.
import { synthesize_width } from './microstrip.js';

function r(value) {
  // Python's round(value, 6) uses nearest-even. A scaled quotient makes ties
  // deterministic too; synthesis values are rarely exactly at a half micron.
  const scaled = Number(value) * 1e6;
  const floor = Math.floor(scaled);
  const fraction = scaled - floor;
  let rounded;
  if (fraction > 0.5) rounded = floor + 1;
  else if (fraction < 0.5) rounded = floor;
  else rounded = floor % 2 === 0 ? floor : floor + 1;
  return rounded / 1e6;
}

function dedupe(points) {
  const result = [];
  for (const [x, y] of points) {
    const point = [r(x), r(y)];
    if (!result.length || result[result.length - 1][0] !== point[0]
      || result[result.length - 1][1] !== point[1]) result.push(point);
  }
  if (result.length > 1 && result[0][0] === result[result.length - 1][0]
    && result[0][1] === result[result.length - 1][1]) result.pop();
  return result;
}

function portPads({ x_in_mm, y_in_mm, x_out_mm, y_out_mm, diameter_mm, ground_x_mm, ground_y_mm, ground_diameter_mm = 1.5 }) {
  return [
    { layer: 'top', pad_number: 'P1', x_mm: r(x_in_mm), y_mm: r(y_in_mm), length_mm: r(diameter_mm), width_mm: r(diameter_mm), net: 'RF', shape: 'ELLIPSE' },
    { layer: 'top', pad_number: 'P2', x_mm: r(x_out_mm), y_mm: r(y_out_mm), length_mm: r(diameter_mm), width_mm: r(diameter_mm), net: 'RF', shape: 'ELLIPSE' },
    { layer: 'bottom', pad_number: 'GND1', x_mm: r(ground_x_mm), y_mm: r(ground_y_mm), length_mm: r(ground_diameter_mm), width_mm: r(ground_diameter_mm), net: 'GND', shape: 'ELLIPSE' },
  ];
}

function segmentsPolygon(segments, { x_offset_mm, y_center_mm }) {
  const boundaries = [x_offset_mm];
  for (const [length_mm] of segments) boundaries.push(boundaries[boundaries.length - 1] + length_mm);
  const widths = segments.map(([, width_mm]) => width_mm);
  const top = [];
  for (let i = 0; i < widths.length; i++) {
    top.push([boundaries[i], y_center_mm + widths[i] / 2]);
    top.push([boundaries[i + 1], y_center_mm + widths[i] / 2]);
  }
  const bottom = [];
  for (let i = widths.length - 1; i >= 0; i--) {
    bottom.push([boundaries[i + 1], y_center_mm - widths[i] / 2]);
    bottom.push([boundaries[i], y_center_mm - widths[i] / 2]);
  }
  return dedupe(top.concat(bottom));
}

export function stepped_strip_polygon(sections, { x_offset_mm, y_center_mm }) {
  return segmentsPolygon(sections.map(s => [s.length_mm, s.width_mm]), { x_offset_mm, y_center_mm });
}

function boardMargin(value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) {
    throw new TypeError('board_margin_mm must be a finite positive number');
  }
}

function originOffset(value, name) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw new TypeError(`${name} must be a finite number, got ${value}`);
  }
  return value;
}

function translateLayout(layout, origin_x_mm, origin_y_mm) {
  if (origin_x_mm === 0 && origin_y_mm === 0) return layout;
  const point = ([x, y]) => [r(x + origin_x_mm), r(y + origin_y_mm)];
  for (const p of layout.board.outline_mm) {
    const translated = point(p);
    p[0] = translated[0];
    p[1] = translated[1];
  }
  for (const copper of layout.copper) {
    copper.polygon_mm = copper.polygon_mm.map(point);
  }
  for (const pad of layout.pads) {
    pad.x_mm = r(pad.x_mm + origin_x_mm);
    pad.y_mm = r(pad.y_mm + origin_y_mm);
  }
  for (const text of layout.texts) {
    text.x_mm = r(text.x_mm + origin_x_mm);
    text.y_mm = r(text.y_mm + origin_y_mm);
  }
  return layout;
}

function baseLayout(name, board_width_mm, board_height_mm, copper, pads, label) {
  return {
    schema_version: 2,
    units: 'mm',
    name,
    board: { outline_mm: [[0, 0], [r(board_width_mm), 0], [r(board_width_mm), r(board_height_mm)], [0, r(board_height_mm)]] },
    copper,
    vias: [],
    pads,
    texts: [{
      layer: 'top_silkscreen', text: label, x_mm: 0, y_mm: 0,
      font_size_mm: 1.2, line_width_mm: 0.15,
    }],
    nets: ['RF', 'GND'],
  };
}

function groundPolygon(board_width_mm, board_height_mm, ground_margin_mm) {
  return [
    [r(ground_margin_mm), r(ground_margin_mm)],
    [r(board_width_mm - ground_margin_mm), r(ground_margin_mm)],
    [r(board_width_mm - ground_margin_mm), r(board_height_mm - ground_margin_mm)],
    [r(ground_margin_mm), r(board_height_mm - ground_margin_mm)],
  ];
}

export function build_stepped_layout(design, {
  name = 'lc-stepped-lowpass', board_margin_mm = 2, ground_margin_mm = 0.5,
  text = null, origin_x_mm = 0, origin_y_mm = 0,
} = {}) {
  boardMargin(board_margin_mm);
  if (typeof ground_margin_mm !== 'number' || !Number.isFinite(ground_margin_mm) || ground_margin_mm <= 0) {
    throw new TypeError('ground_margin_mm must be a finite positive number');
  }
  originOffset(origin_x_mm, 'origin_x_mm');
  originOffset(origin_y_mm, 'origin_y_mm');
  const strip_length_mm = design.sections.reduce((sum, section) => sum + section.length_mm, 0);
  const board_width_mm = strip_length_mm + 2 * board_margin_mm;
  const board_height_mm = Math.max(...design.sections.map(s => s.width_mm)) + 2 * board_margin_mm;
  const y_center_mm = board_height_mm / 2;
  const strip = stepped_strip_polygon(design.sections, { x_offset_mm: board_margin_mm, y_center_mm });
  const label = text ?? `LPF n=${design.order} fc=${(design.cutoff_hz / 1e9).toFixed(2)}GHz Z0=${design.z0_ohm.toFixed(0)}`;
  const feed_width = synthesize_width(design.z0_ohm, design.height_mm, design.er, {
    thickness_mm: design.thickness_mm, frequency_hz: design.cutoff_hz,
  });
  const pads = portPads({
    x_in_mm: board_margin_mm, y_in_mm: y_center_mm,
    x_out_mm: board_width_mm - board_margin_mm, y_out_mm: y_center_mm,
    diameter_mm: Math.max(feed_width + 0.4, 1.5),
    ground_x_mm: board_margin_mm, ground_y_mm: board_margin_mm,
  });
  const layout = baseLayout(
    name, board_width_mm, board_height_mm,
    [{ layer: 'top', net: 'RF', polygon_mm: strip }, { layer: 'bottom', net: 'GND', polygon_mm: groundPolygon(board_width_mm, board_height_mm, ground_margin_mm) }],
    pads, label,
  );
  layout.texts[0].x_mm = r(board_margin_mm);
  layout.texts[0].y_mm = r(board_height_mm - board_margin_mm / 2);
  return translateLayout(layout, origin_x_mm, origin_y_mm);
}

export function design_report(design) {
  const sections = design.sections;
  const reactive = sections.filter(s => s.kind !== 'feed');
  return {
    filter: {
      type: 'stepped_impedance_lowpass', order: design.order, ripple_db: design.ripple_db,
      cutoff_hz: design.cutoff_hz, z0_ohm: design.z0_ohm, er: design.er, height_mm: design.height_mm,
      thickness_mm: r(design.thickness_mm), z_high_ohm: design.z_high_ohm, z_low_ohm: design.z_low_ohm,
    },
    prototype_g_values: design.g_values.map(r),
    sections: sections.map((section, index) => ({
      index, kind: section.kind, z0_ohm: r(section.z0_ohm), width_mm: r(section.width_mm),
      length_mm: r(section.length_mm), electrical_length_deg: r(section.electrical_length_deg),
      element_value: section.element_value,
    })),
    totals: {
      total_length_mm: r(sections.reduce((sum, s) => sum + s.length_mm, 0)),
      max_width_mm: r(Math.max(...sections.map(s => s.width_mm))),
      max_section_angle_deg: r(Math.max(...reactive.map(s => s.electrical_length_deg))),
    },
  };
}
