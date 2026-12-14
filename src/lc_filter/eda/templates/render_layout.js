// Consume the internal mil render plan produced by translator.py.
// args: { "planPath": "D:/.../render-plan.json" }
try {
  const planPath = __CLI__.args.planPath;
  if (!planPath) throw new Error('planPath is required');
  const file = await eda.sys_FileSystem.readFileFromFileSystem(planPath);
  if (!file) throw new Error(`Cannot read ${planPath}`);
  const plan = JSON.parse(await file.text());
  if (plan.schema_version !== 1 || plan.units !== 'mil') {
    throw new Error('Unsupported render plan version or units');
  }
  const requireObject = (object, label) => {
    if (!object) throw new Error(`${label} returned undefined`);
    return object;
  };
  // Local 4.1.128 verification: polygon sources use the same positive-Y-up
  // convention as other PCB APIs. Negating Y (per the online SVG-path note)
  // creates a phantom Fill whose state getters fail. Keep the public Y-up
  // convention unchanged and record this runtime/document discrepancy.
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
      `lc-render-load-${Date.now()}-${attempt}`, 500, resolve));
    info = await eda.dmt_Project.getCurrentProjectInfo();
    if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
  }
  const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
  if (!pcb?.uuid) throw new Error('Current project has no PCB after waiting');
  const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
  if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
    throw new Error('PCB document not ready');
  }
  const existing = {
    polylines: await eda.pcb_PrimitivePolyline.getAll(),
    fills: await eda.pcb_PrimitiveFill.getAll(),
    vias: await eda.pcb_PrimitiveVia.getAll(),
    pads: await eda.pcb_PrimitivePad.getAll(),
    texts: await eda.pcb_PrimitiveString.getAll()
  };
  if (Object.values(existing).some(items => items.length)) {
    throw new Error('PCB is not empty; use a fresh project');
  }

  console.log('stage2: creating outline');
  const outlinePrimitive = requireObject(await eda.pcb_PrimitivePolyline.create(
    '', plan.board.outline_layer,
    eda.pcb_MathPolygon.createPolygon(plan.board.outline_source),
    plan.board.outline_width_mil, false
  ), 'Board outline');

  const fills = [];
  for (const item of plan.copper) {
    // 4.1.128 rejects implicitly closed L paths in complex Fill polygons;
    // explicit closure works. Axis-aligned rectangles use the verified R form.
    // Runtime failures are reported, never silently approximated.
    const source = rectangleSource(item.source) || closedSource(item.source);
    const complexPolygon = eda.pcb_MathPolygon.createComplexPolygon([source]);
    if (!complexPolygon) throw new Error(`Invalid copper polygon for ${item.net}`);
    const fill = requireObject(await eda.pcb_PrimitiveFill.create(
      item.layer, complexPolygon, item.net, item.fill_mode, item.line_width_mil, false
    ), `Copper ${item.net}`);
    fills.push({
      id: fill.getState_PrimitiveId(), net: fill.getState_Net(),
      layer: fill.getState_Layer(), source
    });
  }

  const vias = [];
  for (const item of plan.vias) {
    if (item.type !== 'through') throw new Error(`Unsupported via type ${item.type}`);
    // Native Via, not a pad with a hole. Omitted viaType defaults to through.
    const via = requireObject(await eda.pcb_PrimitiveVia.create(
      item.net, item.x_mil, item.y_mil, item.hole_diameter_mil, item.diameter_mil
    ), `Via ${item.net}`);
    vias.push({
      id: via.getState_PrimitiveId(), net: via.getState_Net(),
      x: via.getState_X(), y: via.getState_Y(),
      holeDiameter: via.getState_HoleDiameter(), diameter: via.getState_Diameter()
    });
  }

  const pads = [];
  for (const item of plan.pads) {
    const pad = requireObject(await eda.pcb_PrimitivePad.create(
      item.layer, item.pad_number, item.x_mil, item.y_mil, item.rotation,
      [item.shape, item.length_mil, item.width_mil],
      item.net, null, 0, 0, 0, false, 0
    ), `Pad ${item.pad_number}`);
    pads.push({
      id: pad.getState_PrimitiveId(), padNumber: pad.getState_PadNumber(),
      net: pad.getState_Net(), layer: pad.getState_Layer(),
      x: pad.getState_X(), y: pad.getState_Y()
    });
  }

  const texts = [];
  for (const item of plan.texts) {
    const text = requireObject(await eda.pcb_PrimitiveString.create(
      item.layer, item.x_mil, item.y_mil, item.text, 'default',
      item.font_size_mil, item.line_width_mil, 1, item.rotation, false, 0, false, false
    ), `Text ${item.text}`);
    texts.push({
      id: text.getState_PrimitiveId(), text: text.getState_Text(),
      layer: text.getState_Layer(), x: text.getState_X(), y: text.getState_Y()
    });
  }
  if (!(await eda.pcb_Document.save())) throw new Error('PCB save failed');
  return {
    ok: true, saved: true, projectUuid: info.uuid, pcbUuid: pcb.uuid, tabId,
    counts: {outline: 1, fills: fills.length, vias: vias.length, pads: pads.length, texts: texts.length},
    outline: {id: outlinePrimitive.getState_PrimitiveId(), layer: plan.board.outline_layer,
      source: outlinePrimitive.getState_Polygon().getSource()},
    fills, vias, pads, texts
  };
} catch (error) {
  return {ok: false, stageError: String(error), stack: error?.stack || 'no stack'};
}
