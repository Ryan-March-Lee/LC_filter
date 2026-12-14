import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import {
  ETA0, C_MM_PER_S, analyze, characteristic_impedance, effective_permittivity,
  synthesize_width, guided_wavelength_mm, electrical_length_deg_to_mm,
  physical_length_mm_to_deg, open_end_extension_mm, chebyshev_g_values,
  butterworth_g_values, analyze_coupled, synthesize_coupled, j_inverters,
  synthesize_stepped_lowpass, synthesize_parallel_coupled_bandpass, feed_width_mm,
  synthesizeFilter, build_stepped_layout, build_bandpass_layout,
} from '../core/index.js';

const fixture = name => JSON.parse(readFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), 'utf8'));

function close(actual, expected, path = '', { rel = 1e-8, abs = 1e-12 } = {}) {
  if (typeof expected === 'number') {
    assert.equal(typeof actual, 'number', `${path}: expected a number`);
    assert.ok(Number.isFinite(actual), `${path}: expected finite, got ${actual}`);
    const tolerance = Math.max(abs, rel * Math.abs(expected));
    assert.ok(Math.abs(actual - expected) <= tolerance,
      `${path}: expected ${expected}, got ${actual} (tolerance ${tolerance})`);
  } else if (Array.isArray(expected)) {
    assert.ok(Array.isArray(actual), `${path}: expected an array`);
    assert.equal(actual.length, expected.length, `${path}: array length`);
    expected.forEach((value, index) => close(actual[index], value, `${path}[${index}]`, { rel, abs }));
  } else if (expected && typeof expected === 'object') {
    assert.ok(actual && typeof actual === 'object', `${path}: expected an object`);
    assert.deepEqual(Object.keys(actual).sort(), Object.keys(expected).sort(), `${path}: keys`);
    for (const [key, value] of Object.entries(expected)) close(actual[key], value, `${path}.${key}`, { rel, abs });
  } else {
    assert.equal(actual, expected, path);
  }
}

function assertLayoutV2(layout) {
  assert.equal(layout.schema_version, 2);
  assert.equal(layout.units, 'mm');
  assert.equal(layout.board.outline_mm.length, 4);
  assert.deepEqual(layout.nets, ['RF', 'GND']);
  assert.deepEqual(layout.vias, []);
  assert.equal(layout.copper.at(-1).layer, 'bottom');
  assert.equal(layout.copper.at(-1).net, 'GND');
  assert.ok(layout.copper.slice(0, -1).every(c => c.layer === 'top' && c.net === 'RF'));
  assert.equal(layout.pads.length, 3);
  assert.deepEqual(layout.pads.map(p => p.pad_number), ['P1', 'P2', 'GND1']);
  assert.ok(layout.texts.length > 0);
  for (const polygon of [layout.board.outline_mm, ...layout.copper.map(c => c.polygon_mm)]) {
    assert.ok(polygon.length >= 3);
    for (const [x, y] of polygon) {
      assert.ok(Number.isFinite(x) && Number.isFinite(y));
    }
  }
}

test('microstrip constants and analysis match Python fixtures at rel 1e-8', () => {
  const data = fixture('formulas');
  close(ETA0, data.constants.ETA0);
  close(C_MM_PER_S, data.constants.C_MM_PER_S);
  data.microstrip.forEach((point, index) => {
    const { width_mm, height_mm, relative_permittivity, thickness_mm, frequency_hz } = point;
    const actual = analyze(width_mm, height_mm, relative_permittivity, { thickness_mm, frequency_hz });
    const staticKeys = ['characteristic_impedance_static', 'effective_permittivity_static', 'open_end_extension_mm', 'synthesized_width_mm'];
    close(actual, Object.fromEntries(Object.entries(point).filter(([key]) => !staticKeys.includes(key))), `microstrip[${index}]`);
    close(characteristic_impedance(width_mm, height_mm, relative_permittivity, { thickness_mm }), point.characteristic_impedance_static);
    close(effective_permittivity(width_mm, height_mm, relative_permittivity, { thickness_mm }), point.effective_permittivity_static);
    close(open_end_extension_mm(width_mm, height_mm, relative_permittivity, { thickness_mm }), point.open_end_extension_mm);
    close(synthesize_width(point.z0_ohm, height_mm, relative_permittivity, { thickness_mm, frequency_hz }), point.synthesized_width_mm);
  });
});

test('microstrip width synthesis matches Python at static and dispersive impedances', () => {
  const data = fixture('formulas');
  for (const point of data.microstrip_synthesis) {
    const width = synthesize_width(point.target_ohm, 0.8, 4.4, { thickness_mm: 0.035, frequency_hz: 2.4e9 });
    close(width, point.width_mm);
    close(analyze(width, 0.8, 4.4, { thickness_mm: 0.035, frequency_hz: 2.4e9 }).z0_ohm, point.target_ohm);
  }
});

test('length utilities match Python fixtures', () => {
  for (const point of fixture('formulas').length_utilities) {
    close(guided_wavelength_mm(point.frequency_hz, point.eps_eff), point.guided_wavelength_mm);
    close(electrical_length_deg_to_mm(point.length_deg, point.frequency_hz, point.eps_eff), point.electrical_length_deg_to_mm);
    close(physical_length_mm_to_deg(point.length_mm, point.frequency_hz, point.eps_eff), point.physical_length_mm_to_deg);
  }
});

test('Chebyshev, Butterworth and Cohn inverter values match Python', () => {
  const data = fixture('formulas');
  for (const point of data.prototype) {
    if (point.chebyshev) close(chebyshev_g_values(point.order, point.ripple_db), point.chebyshev);
    if (point.butterworth) close(butterworth_g_values(point.order), point.butterworth);
  }
  for (const point of data.inverters) {
    close(j_inverters(chebyshev_g_values(point.order, 0.1), point.fbw), point.values);
  }
});

test('coupled-line analysis matches Python across thickness and dispersion', () => {
  fixture('formulas').coupled_analysis.forEach((point, index) => {
    close(analyze_coupled(point.width_mm, point.spacing_mm, point.height_mm, point.er, {
      thickness_mm: point.thickness_mm, frequency_hz: point.frequency_hz,
    }), point, `coupled_analysis[${index}]`);
  });
});

test('coupled-line synthesis matches Python width and gap at rel 1e-8', () => {
  for (const point of fixture('formulas').coupled_synthesis) {
    close(synthesize_coupled(point.z0e_ohm, point.z0o_ohm, point.height_mm, point.er, {
      thickness_mm: point.thickness_mm, frequency_hz: point.frequency_hz,
    }), point);
  }
});

test('default lowpass design, layout, report and summary match Python', () => {
  const data = fixture('lowpass');
  const result = synthesizeFilter(data.params);
  const design = synthesize_stepped_lowpass({
    cutoff_hz: data.params.cutoff_hz, er: data.params.er, height_mm: data.params.height_mm,
    order: data.params.order, ripple_db: data.params.ripple_db, z0_ohm: data.params.z0_ohm,
    z_high_ohm: data.params.z_high_ohm, z_low_ohm: data.params.z_low_ohm,
    feed_length_mm: data.params.feed_length_mm, thickness_mm: data.params.thickness_mm,
  });
  close(design, data.design, 'lowpass.design');
  close(result.report, data.report, 'lowpass.report');
  close(result.summary, data.summary, 'lowpass.summary');
  close(result.layout, data.layout, 'lowpass.layout', { rel: 1e-5, abs: 1e-5 });
  assertLayoutV2(result.layout);
});

test('default bandpass design, layout, report and summary match Python', () => {
  const data = fixture('bandpass');
  const result = synthesizeFilter(data.params);
  const design = synthesize_parallel_coupled_bandpass({
    center_hz: data.params.center_hz, bandwidth_fraction: data.params.fbw,
    er: data.params.er, height_mm: data.params.height_mm, order: data.params.order,
    ripple_db: data.params.ripple_db, z0_ohm: data.params.z0_ohm,
    feed_length_mm: data.params.feed_length_mm, thickness_mm: data.params.thickness_mm,
    min_spacing_mm: data.params.min_gap_mm, max_spacing_mm: data.params.max_gap_mm,
  });
  const { feed_width_mm: python_feed_width, ...python_design } = data.design;
  close(design, python_design, 'bandpass.design');
  // feed_width_mm lives outside the Python dataclass but is part of this port's API.
  close(feed_width_mm(design), python_feed_width);
  close(result.report, data.report, 'bandpass.report');
  close(result.summary, data.summary, 'bandpass.summary');
  close(result.layout, data.layout, 'bandpass.layout', { rel: 1e-5, abs: 1e-5 });
  assertLayoutV2(result.layout);
});

test('origin offsets translate every positioned layout object only', () => {
  for (const name of ['lowpass', 'bandpass']) {
    const data = fixture(name);
    const ox = 12.345678;
    const oy = -7.654321;
    const translated = synthesizeFilter({ ...data.params, origin_x_mm: ox, origin_y_mm: oy }).layout;
    assertLayoutV2(translated);
    const delta = (a, b) => [a[0] - b[0], a[1] - b[1]];
    translated.board.outline_mm.forEach((point, i) => {
      const [dx, dy] = delta(point, data.layout.board.outline_mm[i]);
      close(dx, ox, 'origin outline dx', { abs: 1e-5 });
      close(dy, oy, 'origin outline dy', { abs: 1e-5 });
    });
    translated.copper.forEach((copper, i) => copper.polygon_mm.forEach((point, j) => {
      const [dx, dy] = delta(point, data.layout.copper[i].polygon_mm[j]);
      close(dx, ox, 'origin copper dx', { abs: 1e-5 });
      close(dy, oy, 'origin copper dy', { abs: 1e-5 });
    }));
    translated.pads.forEach((pad, i) => {
      close(pad.x_mm - data.layout.pads[i].x_mm, ox, 'origin pad x', { abs: 1e-5 });
      close(pad.y_mm - data.layout.pads[i].y_mm, oy, 'origin pad y', { abs: 1e-5 });
      assert.deepEqual({ ...pad, x_mm: data.layout.pads[i].x_mm, y_mm: data.layout.pads[i].y_mm }, data.layout.pads[i]);
    });
    translated.texts.forEach((text, i) => {
      close(text.x_mm - data.layout.texts[i].x_mm, ox, 'origin text x', { abs: 1e-5 });
      close(text.y_mm - data.layout.texts[i].y_mm, oy, 'origin text y', { abs: 1e-5 });
    });
    assert.deepEqual(synthesizeFilter({ ...data.params, origin_x_mm: ox, origin_y_mm: oy }).layout, translated);
  }
});

test('standalone layout builders accept Python-shaped design objects', () => {
  const data = fixture('lowpass');
  close(build_stepped_layout(data.design), data.layout, 'build_stepped_layout', { rel: 1e-5, abs: 1e-5 });
  const bp = fixture('bandpass');
  close(build_bandpass_layout(bp.design), bp.layout, 'build_bandpass_layout', { rel: 1e-5, abs: 1e-5 });
});

test('invalid inputs produce useful errors', () => {
  const base = { topology: 'lowpass', cutoff_hz: 2e9, er: 4.4, height_mm: 0.8 };
  assert.throws(() => synthesizeFilter({ ...base, topology: 'unknown' }), /topology/);
  assert.throws(() => synthesizeFilter({ ...base, cutoff_hz: 0 }), /cutoff_hz/);
  assert.throws(() => synthesizeFilter({ ...base, height_mm: Number.NaN }), /height_mm/);
  assert.throws(() => synthesizeFilter({ ...base, thickness_mm: -1 }), /thickness_mm/);
  assert.throws(() => synthesizeFilter({ ...base, thickness_mm: 0.8 }), /smaller than height_mm/);
  assert.throws(() => synthesizeFilter({ ...base, z_low_ohm: 60 }), /impedances/);
  assert.throws(() => synthesizeFilter({ ...base, board_margin_mm: 0 }), /board_margin_mm/);
  assert.throws(() => synthesizeFilter({ ...base, origin_x_mm: Infinity }), /origin_x_mm/);
  assert.throws(() => synthesizeFilter({ topology: 'bandpass', center_hz: 2.4e9, fbw: 0, er: 4.4, height_mm: 0.8 }), /bandwidth_fraction/);
  assert.throws(() => synthesizeFilter({ topology: 'bandpass', center_hz: 2.4e9, fbw: 0.1, er: 4.4, height_mm: 0.8, min_gap_mm: 1 }), /below the minimum/);
  assert.throws(() => chebyshev_g_values(0, 0.1), /order/);
  assert.throws(() => chebyshev_g_values(3, 0), /ripple_db/);
  assert.throws(() => analyze_coupled(1, 0, 0.8, 4.4), /spacing_mm/);
  assert.throws(() => synthesize_coupled(40, 60, 0.8, 4.4), /greater than/);
  assert.throws(() => synthesize_width(50, 0.8, 4.4, { relative_tolerance: 1 }), /relative_tolerance/);
});
