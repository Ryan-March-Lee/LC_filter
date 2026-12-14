// Read back the reopened project and compare it with the internal render plan.
// args: { "planPath": "D:/.../render-plan.json" }
try {
  const planPath = __CLI__.args.planPath;
  if (!planPath) throw new Error('planPath is required');
  const near = (a, b) => Math.abs(Number(a) - Number(b)) <= 0.051;
  // Native vias are quantized to 0.1 mil; 4.1.128 truncates some dimensions,
  // so allow one full step plus read-back noise.
  const nearVia = (a, b) => Math.abs(Number(a) - Number(b)) <= 0.101;
  // SMD pads are quantized to 0.1 mil as well.
  const nearPad = (a, b) => Math.abs(Number(a) - Number(b)) <= 0.101;
  // Match the locally verified positive-Y-up polygon-source convention.
  const sourcePoints = source => {
    if (source[0] === 'R') {
      const [, x, y, width, height] = source;
      return [[x, y], [x + width, y], [x + width, y - height], [x, y - height]];
    }
    const points = [];
    for (let i = 0; i < source.length; i++) {
      if (typeof source[i] === 'string') continue;
      if (typeof source[i + 1] === 'number') {
        points.push([Number(source[i]), Number(source[i + 1])]);
        i++;
      }
    }
    if (points.length > 1 && points[0][0] === points.at(-1)[0] && points[0][1] === points.at(-1)[1]) {
      points.pop();
    }
    return points;
  };
  const samePolygon = (actual, expected) => {
    const a = sourcePoints(actual), b = sourcePoints(expected);
    if (a.length !== b.length) return false;
    for (let offset = 0; offset < b.length; offset++) {
      const rotated = [...b.slice(offset), ...b.slice(0, offset)];
      if (rotated.every((point, i) => near(a[i][0], point[0]) && near(a[i][1], point[1])) ||
          rotated.every((point, i) => near(a[i][0], rotated[(rotated.length - i) % rotated.length][0]) &&
            near(a[i][1], rotated[(rotated.length - i) % rotated.length][1]))) return true;
    }
    return false;
  };
  const closedSource = source => {
    if (typeof source[0] === 'string') return source;
    const first = [source[0], source[1]];
    const last = [source[source.length - 2], source[source.length - 1]];
    return first[0] === last[0] && first[1] === last[1]
      ? source : [...source, ...first];
  };
  const rectangleSource = source => {
    source = closedSource(source);
    if (typeof source[0] === 'string' || source.length < 10) return null;
    const points = [];
    for (let i = 0; i < source.length - 2; i += 2) points.push([source[i], source[i + 1]]);
    if (points.length !== 4) return null;
    const xs = points.map(p => p[0]);
    const ys = points.map(p => p[1]);
    if (new Set(points.map(p => p.join(','))).size !== 4) return null;
    const x = Math.min(...xs), y = Math.max(...ys);
    const width = Math.max(...xs) - x, height = y - Math.min(...ys);
    if (!points.every(([px, py]) => (px === x || px === x + width) && (py === y || py === y - height))) {
      return null;
    }
    return ['R', x, y, width, height, 0, 0];
  };
  let info;
  for (let attempt = 0; attempt < 30; attempt++) {
    await new Promise(resolve => eda.sys_Timer.setTimeoutTimer(
      `lc-verify-load-${Date.now()}-${attempt}`, 500, resolve));
    info = await eda.dmt_Project.getCurrentProjectInfo();
    if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
  }
  const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
  if (!pcb?.uuid) throw new Error('Reopened project has no PCB after waiting');
  const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
  if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
    throw new Error('Reopened PCB not ready');
  }
  // Read only after the reopened document is active; immediate file access can
  // race project activation on 4.1.128.
  const file = await eda.sys_FileSystem.readFileFromFileSystem(planPath);
  if (!file) throw new Error(`Cannot read ${planPath}`);
  const plan = JSON.parse(await file.text());
  const polylines = await eda.pcb_PrimitivePolyline.getAll();
  const fills = await eda.pcb_PrimitiveFill.getAll();
  const vias = await eda.pcb_PrimitiveVia.getAll();
  const pads = await eda.pcb_PrimitivePad.getAll();
  const texts = await eda.pcb_PrimitiveString.getAll();
  const expectedCounts = {outline: 1, fills: plan.copper.length, vias: plan.vias.length,
    pads: plan.pads.length, texts: plan.texts.length};
  const actualCounts = {outline: polylines.length, fills: fills.length, vias: vias.length,
    pads: pads.length, texts: texts.length};
  if (JSON.stringify(actualCounts) !== JSON.stringify(expectedCounts)) {
    throw new Error(`Count mismatch: ${JSON.stringify({expected: expectedCounts, actual: actualCounts})}`);
  }

  const outline = polylines[0];
  const outlineSource = outline.getState_Polygon().getSource();
  if (outline.getState_Layer() !== plan.board.outline_layer ||
      !near(outline.getState_LineWidth(), plan.board.outline_width_mil) ||
      !samePolygon(outlineSource, plan.board.outline_source)) {
    throw new Error(`Outline mismatch: ${JSON.stringify(outlineSource)}`);
  }
  const usedFills = new Set();
  for (const item of plan.copper) {
    const expectedSource = rectangleSource(item.source) || closedSource(item.source);
    const index = fills.findIndex((fill, i) => !usedFills.has(i) &&
      fill.getState_Layer() === item.layer && fill.getState_Net() === item.net &&
      fill.getState_FillMode() === item.fill_mode &&
      samePolygon(Array.isArray(fill.getState_ComplexPolygon().getSource()[0])
        ? fill.getState_ComplexPolygon().getSource()[0] : fill.getState_ComplexPolygon().getSource(),
        expectedSource));
    if (index < 0) throw new Error(`Missing or mismatched fill on layer ${item.layer}, net ${item.net}`);
    usedFills.add(index);
  }
  const usedVias = new Set();
  for (const item of plan.vias) {
    const index = vias.findIndex((via, i) => !usedVias.has(i) && via.getState_Net() === item.net &&
      nearVia(via.getState_X(), item.x_mil) && nearVia(via.getState_Y(), item.y_mil) &&
      nearVia(via.getState_HoleDiameter(), item.hole_diameter_mil) &&
      nearVia(via.getState_Diameter(), item.diameter_mil));
    if (index < 0) throw new Error(`Missing or mismatched via at ${item.x_mil}, ${item.y_mil}`);
    usedVias.add(index);
  }
  const usedPads = new Set();
  for (const item of plan.pads) {
    const index = pads.findIndex((pad, i) => !usedPads.has(i) &&
      pad.getState_PadNumber() === item.pad_number && pad.getState_Net() === item.net &&
      pad.getState_Layer() === item.layer &&
      nearPad(pad.getState_X(), item.x_mil) && nearPad(pad.getState_Y(), item.y_mil));
    if (index < 0) throw new Error(`Missing or mismatched pad ${item.pad_number}`);
    const shape = pads[index].getState_Pad();
    if (shape?.[0] !== item.shape || !nearPad(Number(shape[1]), item.length_mil) ||
        !nearPad(Number(shape[2]), item.width_mil)) {
      throw new Error(`Pad ${item.pad_number} shape mismatch: ${JSON.stringify(shape)}`);
    }
    usedPads.add(index);
  }
  const usedTexts = new Set();
  for (const item of plan.texts) {
    const index = texts.findIndex((text, i) => !usedTexts.has(i) &&
      text.getState_Layer() === item.layer && text.getState_Text() === item.text &&
      near(text.getState_X(), item.x_mil) && near(text.getState_Y(), item.y_mil) &&
      near(text.getState_FontSize(), item.font_size_mil) &&
      near(text.getState_LineWidth(), item.line_width_mil) &&
      Math.abs(Number(text.getState_Rotation()) - item.rotation) <= 0.001);
    if (index < 0) throw new Error(`Missing or mismatched text ${item.text}`);
    usedTexts.add(index);
  }
  if (!(await eda.pcb_Document.save())) throw new Error('Verification save failed');
  return {ok: true, reopened: true, verified: true, counts: actualCounts,
    toleranceMil: {geometry: 0.051, via: 0.101, pad: 0.101}, projectUuid: info.uuid, pcbUuid: pcb.uuid};
} catch (error) {
  return {ok: false, stageError: String(error), stack: error?.stack || 'no stack'};
}
