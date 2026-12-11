// Stage 1 only: deliberately minimal, no schema validation or general translator.
// args: { "jsonPath": "D:/.../layout.json", "pngPath": "D:/.../preview.png" }
try {
const jsonPath = __CLI__.args.jsonPath;
const mm = 1000 / 25.4;
const close = (a, b) => Math.abs(a - b) <= 1e-6;
const polygonSource = points => [
  points[0][0] * mm, points[0][1] * mm, 'L', ...points.slice(1).flat().map(v => v * mm)
];
const requireObject = (object, label) => {
  if (!object) throw new Error(`${label} returned undefined`);
  return object;
};

const file = await eda.sys_FileSystem.readFileFromFileSystem(jsonPath);
if (!file) throw new Error(`Cannot read ${jsonPath}`);
const layout = JSON.parse(await file.text());
if (layout.units !== 'mm') throw new Error('Stage 1 sample must use mm');
let info;
for (let attempt = 0; attempt < 30; attempt++) {
  await new Promise(resolve => eda.sys_Timer.setTimeoutTimer('stage1-render-load-' + Date.now() + '-' + attempt, 500, resolve));
  info = await eda.dmt_Project.getCurrentProjectInfo();
  if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
}
const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
if (!pcb?.uuid) throw new Error('Current project has no PCB after waiting');
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
  throw new Error('PCB document not ready');
}

// Refuse to draw into a non-empty board, making retries safe.
const existing = {
  polylines: await eda.pcb_PrimitivePolyline.getAll(),
  fills: await eda.pcb_PrimitiveFill.getAll(),
  pads: await eda.pcb_PrimitivePad.getAll(),
  texts: await eda.pcb_PrimitiveString.getAll()
};
if (Object.values(existing).some(items => items.length)) {
  throw new Error('PCB is not empty; use a fresh project');
}

const outline = layout.board.outline_mm;
if (outline.length !== 4) throw new Error('Stage 1 requires a rectangle outline');
console.log('stage1: creating outline');
const outlinePrimitive = requireObject(await eda.pcb_PrimitivePolyline.create(
  '', 11, eda.pcb_MathPolygon.createPolygon(polygonSource(outline)), 10, false
), 'Board outline');
console.log('stage1: outline created', outlinePrimitive.getState_PrimitiveId());

const fills = [];
for (const item of layout.copper) {
  if (item.polygon_mm.length !== 4) throw new Error('Stage 1 requires rectangular copper');
  const xs = item.polygon_mm.map(p => p[0]);
  const ys = item.polygon_mm.map(p => p[1]);
  // 4.1.128 Fill's L-source path fails internally; documented R-source works.
  const source = ['R', Math.min(...xs) * mm, Math.min(...ys) * mm,
    (Math.max(...xs) - Math.min(...xs)) * mm, (Math.max(...ys) - Math.min(...ys)) * mm, 0, 0];
  const complexPolygon = eda.pcb_MathPolygon.createComplexPolygon([source]);
  if (!complexPolygon) throw new Error(`Invalid copper polygon for ${item.net}`);
  console.log('stage1: creating fill', item.net);
  const fill = requireObject(await eda.pcb_PrimitiveFill.create(
    item.layer, complexPolygon, item.net, 0, 10, false
  ), `Copper ${item.net}`);
  console.log('stage1: fill created');
  fills.push({id: fill.getState_PrimitiveId(), net: fill.getState_Net(),
    layer: fill.getState_Layer(), fillMode: fill.getState_FillMode(),
    inputSource: source});
}

const pads = [];
for (const port of layout.ports) {
  console.log('stage1: creating pad', port.name);
  const pad = requireObject(await eda.pcb_PrimitivePad.create(
    port.layer, port.name, port.x_mm * mm, port.y_mm * mm, 0,
    [port.shape || 'ELLIPSE', port.pad_length_mm * mm, port.pad_width_mm * mm],
    port.net, null, 0, 0, 0, false, 0
  ), `Port ${port.name}`);
  console.log('stage1: pad created');
  pads.push({id: pad.getState_PrimitiveId(), name: pad.getState_PadNumber(),
    net: pad.getState_Net(), layer: pad.getState_Layer(),
    x: pad.getState_X(), y: pad.getState_Y(), shape: pad.getState_Pad()});
}

const texts = [];
for (const item of layout.texts) {
  const text = requireObject(await eda.pcb_PrimitiveString.create(
    item.layer, item.x_mm * mm, item.y_mm * mm, item.text, 'default',
    item.font_size_mm * mm, item.line_width_mm * mm, 1, 0, false, 0, false, false
  ), `Text ${item.text}`);
  texts.push({id: text.getState_PrimitiveId(), text: text.getState_Text(),
    layer: text.getState_Layer(), x: text.getState_X(), y: text.getState_Y()});
}

const saved = await eda.pcb_Document.save();
if (!saved) throw new Error('PCB save failed');

// Export is optional; PNG requires a real render and is tested separately.
let pngSaved = false;
if (__CLI__.args.pngPath) {
  await eda.dmt_EditorControl.zoomToAllPrimitives(tabId);
  await new Promise(resolve => eda.sys_Timer.setTimeoutTimer('stage1-render-' + Date.now(), 1500, resolve));
  const image = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
  if (!image || image.size === 0) throw new Error('Rendered image is empty');
  pngSaved = await eda.sys_FileSystem.saveFileToFileSystem(__CLI__.args.pngPath, image);
  if (!pngSaved) throw new Error('PNG save failed');
}

return {
  projectUuid: info.uuid, pcbUuid: pcb.uuid, tabId, saved, pngSaved,
  outline: {id: outlinePrimitive.getState_PrimitiveId(), layer: 11,
    source: outlinePrimitive.getState_Polygon().getSource()},
  fills, pads, texts,
  coordinateConvention: 'mm JSON is multiplied by 39.37007874; Y sign is checked after reopening'
};
} catch (error) {
  return {stageError: String(error), stack: error?.stack || 'no stack'};
}
