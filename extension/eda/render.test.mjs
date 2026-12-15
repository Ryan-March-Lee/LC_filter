import assert from 'node:assert/strict';
import test from 'node:test';
import { renderLayout } from './render.js';

const layout = {
  schema_version: 2,
  units: 'mm',
  name: 'test',
  board: { outline_mm: [[0, 0], [25.4, 0], [25.4, 10], [0, 10]] },
  copper: [
    { layer: 'top', net: 'RF', polygon_mm: [[1, 1], [2, 1], [2, 2], [1, 2]] },
    { layer: 'top', net: 'RF', polygon_mm: [[3, 1], [4, 1], [4, 2], [3, 2]] },
  ],
  vias: [],
  pads: [{ layer: 'top', pad_number: 'P1', x_mm: 1, y_mm: 1, length_mm: 1.5, width_mm: 1.5, net: 'RF', shape: 'ELLIPSE' }],
  texts: [{ layer: 'top_silkscreen', text: 'LC', x_mm: 1, y_mm: 3, font_size_mm: 1.2, line_width_mm: 0.15 }],
  nets: ['RF'],
};

function mockEda({ failFill = false, currentPcb = true, autoBoardOnOpen = false, commandGroupAvailable = true } = {}) {
  const calls = [];
  let primitiveCounter = 0;
  const primitive = () => ({ getState_PrimitiveId: () => `primitive-${++primitiveCounter}` });
  let autoBoardCreated = false;
  globalThis.eda = {
    dmt_Project: {
      getCurrentProjectInfo: async () => currentPcb
        ? { uuid: 'project', data: [{ itemType: 'Board', pcb: { uuid: 'pcb' } }] }
        : { uuid: 'old-project', data: [] },
      waitForReady: async () => true,
      createProject: async (name) => { calls.push(['createProject', name]); return 'new-project'; },
      openProject: async (uuid) => { calls.push(['openProject', uuid]); return true; },
    },
    dmt_Pcb: {
      getAllPcbsInfo: async () => {
        if (currentPcb) return [{ uuid: 'pcb' }];
        return autoBoardCreated
          ? [{ uuid: 'new-pcb' }, { uuid: 'board-pcb', parentBoardName: 'Board1' }]
          : [];
      },
      createPcb: async () => { calls.push(['createPcb']); return 'new-pcb'; },
      getPcbInfo: async (uuid) => ({ uuid, name: 'PCB1' }),
      deletePcb: async (uuid) => { calls.push(['deletePcb', uuid]); return true; },
    },
    dmt_Board: {
      getAllBoardsInfo: async () => autoBoardCreated ? [{ pcb: { uuid: 'board-pcb' } }] : [],
    },
    dmt_EditorControl: {
      openDocument: async (uuid) => {
        calls.push(['open', uuid]);
        if (autoBoardOnOpen && uuid === 'new-pcb') autoBoardCreated = true;
        return 'tab';
      },
      waitForDocumentReady: async () => true,
    },
    pcb_Document: {
      beginCommandGroup: async (name) => { calls.push(['begin', name]); return { groupId: 'group' }; },
      commitCommandGroup: async (id) => { calls.push(['commit', id]); return true; },
      rollbackCommandGroup: async (id) => { calls.push(['rollback', id]); return true; },
      save: async () => { calls.push(['save']); return true; },
    },
    pcb_PrimitiveObject: {
      delete: async (ids) => { calls.push(['deletePrimitives', ids]); return true; },
    },
    pcb_MathPolygon: {
      createPolygon: (source) => { calls.push(['polygon', source]); return {}; },
      createComplexPolygon: (source) => { calls.push(['complex', source]); return {}; },
    },
    pcb_PrimitivePolyline: { create: async (...args) => { calls.push(['outline', ...args]); return primitive(); } },
    pcb_PrimitiveFill: { create: async (...args) => { calls.push(['fill', ...args]); if (failFill) throw new Error('fill failed'); return primitive(); } },
    pcb_PrimitiveVia: { create: async (...args) => { calls.push(['via', ...args]); return primitive(); } },
    pcb_PrimitivePad: { create: async (...args) => { calls.push(['pad', ...args]); return primitive(); } },
    pcb_PrimitiveString: { create: async (...args) => { calls.push(['text', ...args]); return primitive(); } },
  };
  if (!commandGroupAvailable) delete globalThis.eda.pcb_Document.beginCommandGroup;
  return calls;
}

test('renderLayout creates current-PCB primitives in mil and commits', async () => {
  const calls = mockEda();
  const result = await renderLayout(layout);
  assert.equal(result.saved, true);
  assert.equal(result.pcbUuid, 'pcb');
  assert.equal(result.created, false);
  assert.deepEqual(result.counts, { outline: 1, fills: 2, vias: 0, pads: 1, texts: 1 });
  const outline = calls.find(([name]) => name === 'outline');
  assert.equal(outline[1], '');
  assert.equal(outline[2], 11);
  assert.equal(outline[4], 10);
  const polygon = calls.find(([name]) => name === 'polygon')[1];
  assert.equal(polygon[0], 0);
  assert.equal(polygon[2], 'L');
  assert.ok(polygon.includes(1000));
  const pad = calls.find(([name]) => name === 'pad');
  assert.equal(pad[1], 1);
  // render.js rounds mil output to 6 decimal places.
  assert.ok(Math.abs(pad[3] - 1000 / 25.4) < 1e-6);
  assert.ok(Math.abs(pad[6][1] - 1500 / 25.4) < 1e-6);
  assert.ok(calls.some(([name, id]) => name === 'commit' && id === 'group'));
  assert.ok(calls.findIndex(([name]) => name === 'commit') < calls.findIndex(([name]) => name === 'save'));
});

test('renderLayout can omit the board outline', async () => {
  const calls = mockEda();
  const result = await renderLayout(layout, { addOutline: false });
  assert.equal(result.counts.outline, 0);
  assert.ok(!calls.some(([name]) => name === 'outline'));
});

test('renderLayout accepts the canonical bottom silkscreen layer', async () => {
  const calls = mockEda();
  const bottomTextLayout = {
    ...layout,
    texts: [{ ...layout.texts[0], layer: 'bottom_silkscreen' }],
  };
  const result = await renderLayout(bottomTextLayout, { addOutline: false });
  assert.equal(result.counts.texts, 1);
  const text = calls.find(([name]) => name === 'text');
  assert.equal(text[1], 4);
  assert.ok(calls.some(([name]) => name === 'commit'));
  assert.ok(!calls.some(([name]) => name === 'rollback'));
});

test('renderLayout rolls back the command group when creation fails', async () => {
  const calls = mockEda({ failFill: true });
  await assert.rejects(renderLayout(layout), /fill failed/);
  assert.ok(calls.some(([name, id]) => name === 'rollback' && id === 'group'));
  assert.ok(!calls.some(([name]) => name === 'commit'));
});

test('renderLayout draws directly and removes created primitives when command groups are unavailable', async () => {
  const calls = mockEda({ failFill: true, commandGroupAvailable: false });
  await assert.rejects(renderLayout(layout), /fill failed/);
  assert.ok(!calls.some(([name]) => name === 'begin'));
  const deletion = calls.find(([name]) => name === 'deletePrimitives');
  assert.ok(deletion);
  assert.deepEqual(deletion[1], ['primitive-1']);
});

test('renderLayout creates a named project and PCB when none is open', async () => {
  const calls = mockEda({ currentPcb: false });
  let requested = false;
  const result = await renderLayout(layout, {
    requestProjectName: async () => {
      requested = true;
      return 'My RF Filter';
    },
  });
  assert.equal(requested, true);
  assert.equal(result.created, true);
  assert.equal(result.projectUuid, 'new-project');
  assert.equal(result.pcbUuid, 'new-pcb');
  assert.ok(calls.some(([name, value]) => name === 'createProject' && value === 'My RF Filter'));
  assert.ok(calls.some(([name, uuid]) => name === 'openProject' && uuid === 'new-project'));
  assert.ok(calls.some(([name]) => name === 'createPcb'));
  assert.ok(calls.some(([name, uuid]) => name === 'open' && uuid === 'new-pcb'));
});

test('renderLayout uses the attached Board PCB and removes the empty free PCB', async () => {
  const calls = mockEda({ currentPcb: false, autoBoardOnOpen: true });
  const result = await renderLayout(layout, {
    requestProjectName: async () => 'My RF Filter',
  });
  assert.equal(result.pcbUuid, 'board-pcb');
  assert.ok(calls.some(([name, uuid]) => name === 'open' && uuid === 'board-pcb'));
  assert.ok(calls.some(([name, uuid]) => name === 'deletePcb' && uuid === 'new-pcb'));
});

test('renderLayout does not create anything when the project prompt is cancelled', async () => {
  const calls = mockEda({ currentPcb: false });
  await assert.rejects(
    renderLayout(layout, { requestProjectName: async () => null }),
    (error) => error.name === 'LCFilterCancelled',
  );
  assert.ok(!calls.some(([name]) => name === 'createProject'));
  assert.ok(!calls.some(([name]) => name === 'begin'));
});
