// Read back the reopened project; throw if any stage 1 acceptance item differs.
// args: { "jsonPath": "D:/.../layout.json" }
const mm = 1000 / 25.4;
// 4.1.128 pads are quantized to 0.1 mil; polylines keep four decimals.
const near = (a, b) => Math.abs(a - b) <= 0.051;
let info;
for (let attempt = 0; attempt < 30; attempt++) {
  await new Promise(resolve => eda.sys_Timer.setTimeoutTimer('stage1-verify-load-' + Date.now() + '-' + attempt, 500, resolve));
  info = await eda.dmt_Project.getCurrentProjectInfo();
  if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
}
const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
if (!pcb?.uuid) throw new Error('Reopened project has no PCB after waiting');
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
  throw new Error('Reopened PCB not ready');
}
const file = await eda.sys_FileSystem.readFileFromFileSystem(__CLI__.args.jsonPath);
if (!file) throw new Error('Cannot read layout JSON');
const layout = JSON.parse(await file.text());

const polylines = await eda.pcb_PrimitivePolyline.getAll();
const fills = await eda.pcb_PrimitiveFill.getAll();
const pads = await eda.pcb_PrimitivePad.getAll();
const texts = await eda.pcb_PrimitiveString.getAll();
if (polylines.length !== 1) throw new Error(`Expected 1 outline, got ${polylines.length}`);
if (fills.length !== layout.copper.length) throw new Error(`Fill count mismatch: ${fills.length}`);
if (pads.length !== layout.ports.length) throw new Error(`Pad count mismatch: ${pads.length}`);
if (texts.length !== layout.texts.length) throw new Error(`Text count mismatch: ${texts.length}`);

const outline = polylines[0];
const outlineSource = outline.getState_Polygon().getSource();
const expectedOutline = [layout.board.outline_mm[0][0] * mm, layout.board.outline_mm[0][1] * mm,
  'L', ...layout.board.outline_mm.slice(1).flat().map(v => v * mm)];
const numericOutline = v => typeof v === 'number' ? v : Number(v);
if (outline.getState_Layer() !== 11) throw new Error('Outline layer mismatch');
if (outlineSource.length !== expectedOutline.length ||
    !outlineSource.every((v, i) => typeof expectedOutline[i] === 'number'
      ? near(numericOutline(v), expectedOutline[i]) : v === expectedOutline[i])) {
  throw new Error(`Outline mismatch: ${JSON.stringify(outlineSource)}`);
}

const fill = fills[0];
if (fill.getState_Layer() !== layout.copper[0].layer ||
    fill.getState_Net() !== layout.copper[0].net || fill.getState_FillMode() !== 0) {
  throw new Error('Fill layer/net/mode mismatch');
}
const fillSource = fill.getState_ComplexPolygon().getSource();
const points = layout.copper[0].polygon_mm;
const xs = points.map(p => p[0]);
const ys = points.map(p => p[1]);
const expectedFill = ['R', Math.min(...xs) * mm, Math.min(...ys) * mm,
  (Math.max(...xs) - Math.min(...xs)) * mm, (Math.max(...ys) - Math.min(...ys)) * mm, 0, 0];
const actualFill = Array.isArray(fillSource[0]) ? fillSource[0] : fillSource;
if (actualFill.length !== expectedFill.length || !actualFill.every((v, i) =>
    typeof expectedFill[i] === 'number' ? near(numericOutline(v), expectedFill[i]) : v === expectedFill[i])) {
  throw new Error(`Fill geometry mismatch: ${JSON.stringify(fillSource)}`);
}

const padResults = [];
for (const port of layout.ports) {
  const pad = pads.find(p => p.getState_PadNumber() === port.name);
  if (!pad) throw new Error(`Missing pad ${port.name}`);
  if (pad.getState_Net() !== port.net || pad.getState_Layer() !== port.layer ||
      !near(pad.getState_X(), port.x_mm * mm) || !near(pad.getState_Y(), port.y_mm * mm)) {
    throw new Error(`Pad ${port.name} net/layer/position mismatch: ` + JSON.stringify(
      {net: pad.getState_Net(), layer: pad.getState_Layer(), x: pad.getState_X(), y: pad.getState_Y(),
       expected: {net: port.net, layer: port.layer, x: port.x_mm * mm, y: port.y_mm * mm}}));
  }
  const shape = pad.getState_Pad();
  if (shape?.[0] !== (port.shape || 'ELLIPSE') || !near(Number(shape[1]), port.pad_length_mm * mm) ||
      !near(Number(shape[2]), port.pad_width_mm * mm)) {
    throw new Error(`Pad ${port.name} shape mismatch: ${JSON.stringify(shape)}`);
  }
  padResults.push({name: port.name, net: pad.getState_Net(), layer: pad.getState_Layer(),
    x: pad.getState_X(), y: pad.getState_Y(), shape});
}

const text = texts[0];
const expectedText = layout.texts[0];
if (text.getState_Text() !== expectedText.text || text.getState_Layer() !== expectedText.layer ||
    !near(text.getState_X(), expectedText.x_mm * mm) || !near(text.getState_Y(), expectedText.y_mm * mm)) {
  throw new Error('Silkscreen mismatch');
}

const saved = await eda.pcb_Document.save();
if (!saved) throw new Error('Verification save failed');
return {
  reopened: true, projectUuid: info.uuid, pcbUuid: pcb.uuid,
  counts: {outline: polylines.length, fills: fills.length, pads: pads.length, texts: texts.length},
  outline: {layer: outline.getState_Layer(), source: outlineSource},
  fill: {net: fill.getState_Net(), layer: fill.getState_Layer(), source: fillSource},
  pads: padResults,
  text: {text: text.getState_Text(), layer: text.getState_Layer(), x: text.getState_X(), y: text.getState_Y()},
  units: 'mil', yDirection: 'positive Y is upward on screen; canvas coordinates increase downward'
};
