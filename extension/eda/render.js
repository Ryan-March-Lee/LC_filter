const MM_TO_MIL = 1 / 0.0254;
const LAYER_IDS = {
  top: 1,
  bottom: 2,
  top_silkscreen: 3,
  bottom_silkscreen: 4,
  outline: 11,
};

function requireObject(value, label) {
  if (!value) throw new Error(`${label} 创建失败`);
  return value;
}

function toMil(value) {
  return Math.round(Number(value) * MM_TO_MIL * 1e6) / 1e6;
}

function sourceFromPoints(points) {
  if (!Array.isArray(points) || points.length < 3) throw new Error('多边形至少需要 3 个顶点');
  const flat = points.flatMap(([x, y]) => [toMil(x), toMil(y)]);
  const first = points[0];
  const last = points[points.length - 1];
  if (first[0] !== last[0] || first[1] !== last[1]) {
    flat.push(toMil(first[0]), toMil(first[1]));
  }
  return [flat[0], flat[1], 'L', ...flat.slice(2)];
}

function validateLayout(layout) {
  if (!layout || layout.schema_version !== 2 || layout.units !== 'mm') {
    throw new Error('不支持的版图数据格式');
  }
  if (!Array.isArray(layout.board?.outline_mm) || !Array.isArray(layout.copper)) {
    throw new Error('版图数据缺少板框或铜皮');
  }
}

async function getCurrentProjectInfo() {
  try {
    return await eda.dmt_Project.getCurrentProjectInfo();
  } catch {
    return undefined;
  }
}

async function findCurrentPcb() {
  let info = await getCurrentProjectInfo();
  if (info?.uuid && eda.dmt_Project.waitForReady) {
    await eda.dmt_Project.waitForReady(info.uuid).catch(() => false);
    info = await getCurrentProjectInfo();
  }
  const directPcb = info?.data?.find((item) => item.itemType === 'PCB' && item.uuid);
  const boardPcb = info?.data?.find((item) => item.itemType === 'Board' && item.pcb?.uuid)?.pcb;
  const pcb = boardPcb ?? directPcb;
  if (pcb?.uuid) return { projectUuid: info.uuid, pcbUuid: pcb.uuid, created: false };

  if (info?.uuid && eda.dmt_Pcb?.getAllPcbsInfo) {
    const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
    if (pcbs[0]?.uuid) return { projectUuid: info.uuid, pcbUuid: pcbs[0].uuid, created: false };
  }
  return null;
}

async function createProjectWithPcb(projectName) {
  const friendlyName = String(projectName ?? '').trim();
  if (!friendlyName) throw new Error('工程名称不能为空');
  if (friendlyName.length > 80) throw new Error('工程名称不能超过 80 个字符');

  const projectUuid = await eda.dmt_Project.createProject(friendlyName);
  if (!projectUuid) throw new Error('创建工程失败');
  if (!(await eda.dmt_Project.openProject(projectUuid))) throw new Error('打开新工程失败');
  if (!(await eda.dmt_Project.waitForReady(projectUuid))) throw new Error('新工程未就绪');

  const pcbUuid = await eda.dmt_Pcb.createPcb();
  if (!pcbUuid) throw new Error('在新工程中创建 PCB 失败');
  if (!(await eda.dmt_Project.waitForReady(projectUuid))) throw new Error('新工程 PCB 未就绪');
  const pcb = await eda.dmt_Pcb.getPcbInfo(pcbUuid);
  if (!pcb?.uuid) throw new Error('无法读取新工程的 PCB');
  return { projectUuid, pcbUuid, created: true };
}

async function openCurrentPcb(options = {}) {
  let target = await findCurrentPcb();
  if (!target) {
    if (typeof options.requestProjectName !== 'function') {
      throw new Error('当前工程没有 PCB，请先创建或打开 PCB 文档');
    }
    options.onProgress('未找到 PCB，等待输入新工程名称…');
    const projectName = await options.requestProjectName();
    if (projectName === null || projectName === undefined) {
      const error = new Error('已取消创建工程');
      error.name = 'LCFilterCancelled';
      throw error;
    }
    options.onProgress('正在创建新工程和 PCB…');
    target = await createProjectWithPcb(projectName);
  }

  let tabId = await eda.dmt_EditorControl.openDocument(target.pcbUuid);
  if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
    throw new Error('PCB 文档未就绪');
  }

  // EasyEDA Pro 4.1.128 automatically creates a Board/Schematic/PCB set when a
  // free PCB is opened. Prefer that attached PCB and remove the empty free PCB
  // created by this extension so the new project contains exactly one PCB.
  if (target.created && eda.dmt_Board?.getAllBoardsInfo) {
    await eda.dmt_Project.waitForReady(target.projectUuid);
    const boards = await eda.dmt_Board.getAllBoardsInfo();
    const attachedPcb = boards.find((item) => item.pcb?.uuid)?.pcb;
    if (attachedPcb?.uuid && attachedPcb.uuid !== target.pcbUuid) {
      target = { ...target, pcbUuid: attachedPcb.uuid };
      const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
      for (const pcb of pcbs) {
        if (pcb.uuid !== target.pcbUuid) await eda.dmt_Pcb.deletePcb(pcb.uuid);
      }
      await eda.dmt_Project.waitForReady(target.projectUuid);

      // Open the attached PCB after cleanup so it is the active document when
      // drawing starts, even if deleting the free PCB closed the previous tab.
      tabId = await eda.dmt_EditorControl.openDocument(attachedPcb.uuid);
      if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
        throw new Error('Board PCB 文档未就绪');
      }
    }
  }

  return { ...target, tabId };
}

export async function renderLayout(layout, options = {}) {
  validateLayout(layout);
  const { addOutline = true, onProgress = () => {} } = options;
  onProgress('正在检查当前 PCB…');
  const target = await openCurrentPcb({ ...options, onProgress });
  onProgress('正在创建板框…');
  let group = null;
  try {
    group = await eda.pcb_Document.beginCommandGroup?.('LC Filter 生成版图');
  } catch (error) {
    console.warn('LC Filter command group unavailable, using direct drawing', error);
  }
  if (group && !group.groupId) group = null;

  const counts = { outline: 0, fills: 0, vias: 0, pads: 0, texts: 0 };
  const createdIds = [];
  const createPrimitive = async (value, label) => {
    const primitive = requireObject(await value, label);
    const id = primitive.getState_PrimitiveId?.();
    if (id) createdIds.push(id);
    return primitive;
  };
  let committed = false;
  try {
    if (addOutline) {
      const polygon = requireObject(
        eda.pcb_MathPolygon.createPolygon(sourceFromPoints(layout.board.outline_mm)),
        '板框',
      );
      await createPrimitive(
        eda.pcb_PrimitivePolyline.create('', LAYER_IDS.outline, polygon, 10, false),
        '板框',
      );
      counts.outline = 1;
    }

    for (let index = 0; index < layout.copper.length; index++) {
      const item = layout.copper[index];
      if (!LAYER_IDS[item.layer]) throw new Error(`未知铜层：${item.layer}`);
      onProgress(`正在创建铜皮 ${index + 1}/${layout.copper.length}…`);
      const complexPolygon = requireObject(
        eda.pcb_MathPolygon.createComplexPolygon([sourceFromPoints(item.polygon_mm)]),
        `铜皮 ${item.net}`,
      );
      await createPrimitive(
        eda.pcb_PrimitiveFill.create(LAYER_IDS[item.layer], complexPolygon, item.net, 0, 10, false),
        `铜皮 ${item.net}`,
      );
      counts.fills++;
    }

    for (const item of layout.vias || []) {
      if (item.type !== 'through') throw new Error(`不支持的过孔类型：${item.type}`);
      await createPrimitive(
        eda.pcb_PrimitiveVia.create(
          item.net,
          toMil(item.x_mm),
          toMil(item.y_mm),
          toMil(item.hole_diameter_mm),
          toMil(item.diameter_mm),
        ),
        `过孔 ${item.net}`,
      );
      counts.vias++;
    }

    for (const item of layout.pads || []) {
      if (!LAYER_IDS[item.layer]) throw new Error(`未知焊盘层：${item.layer}`);
      if (item.shape !== 'ELLIPSE') throw new Error(`不支持的焊盘外形：${item.shape}`);
      await createPrimitive(
        eda.pcb_PrimitivePad.create(
          LAYER_IDS[item.layer],
          item.pad_number,
          toMil(item.x_mm),
          toMil(item.y_mm),
          item.rotation || 0,
          ['ELLIPSE', toMil(item.length_mm), toMil(item.width_mm)],
          item.net,
          null,
          0,
          0,
          0,
          false,
          0,
        ),
        `焊盘 ${item.pad_number}`,
      );
      counts.pads++;
    }

    for (const item of layout.texts || []) {
      const layer = LAYER_IDS[item.layer];
      if (!layer) throw new Error(`未知文本层：${item.layer}`);
      await createPrimitive(
        eda.pcb_PrimitiveString.create(
          layer,
          toMil(item.x_mm),
          toMil(item.y_mm),
          item.text,
          'default',
          toMil(item.font_size_mm),
          toMil(item.line_width_mm),
          1,
          item.rotation || 0,
          false,
          0,
          false,
          false,
        ),
        `丝印 ${item.text}`,
      );
      counts.texts++;
    }

    if (group) {
      onProgress('正在提交绘图命令组…');
      if (!(await eda.pcb_Document.commitCommandGroup(group.groupId))) {
        throw new Error('提交绘图命令组失败');
      }
      committed = true;
    }

    onProgress('正在保存 PCB…');
    if (!(await eda.pcb_Document.save())) throw new Error('PCB 保存失败');
    return { ok: true, saved: true, ...target, counts, usedCommandGroup: Boolean(group) };
  } catch (error) {
    if (!committed) {
      if (group?.groupId) {
        try {
          await eda.pcb_Document.rollbackCommandGroup(group.groupId);
        } catch (rollbackError) {
          console.error('LC Filter rollback failed', rollbackError);
        }
      } else if (createdIds.length && eda.pcb_PrimitiveObject?.delete) {
        try {
          await eda.pcb_PrimitiveObject.delete(createdIds);
        } catch (rollbackError) {
          console.error('LC Filter direct rollback failed', rollbackError);
        }
      }
    }
    throw error;
  }
}
