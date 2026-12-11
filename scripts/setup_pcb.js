// Open the PCB created with the project skeleton.
let info;
for (let attempt = 0; attempt < 30; attempt++) {
  await new Promise(resolve => eda.sys_Timer.setTimeoutTimer('stage1-load-' + Date.now() + '-' + attempt, 500, resolve));
  info = await eda.dmt_Project.getCurrentProjectInfo();
  if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
}
if (!info?.data?.length) throw new Error('No project documents after waiting');
const board = info.data.find(item => item.itemType === 'Board');
const pcb = board?.pcb;
if (!pcb?.uuid) throw new Error('Project has no PCB after waiting: ' + JSON.stringify(info.data.map(item => ({type:item.itemType, name:item.name}))));
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
  throw new Error('PCB document not ready');
}
if (!(await eda.pcb_Document.save())) throw new Error('Initial PCB save failed');
return {projectUuid: info.uuid, boardName: board.name, pcbUuid: pcb.uuid, tabId};
