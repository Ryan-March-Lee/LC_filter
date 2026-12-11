// args: { "pngPath": "D:/.../preview.png", "gerberPath": "D:/.../gerber.zip" }
let info;
for (let attempt = 0; attempt < 30; attempt++) {
  await new Promise(resolve => eda.sys_Timer.setTimeoutTimer('stage1-export-load-' + Date.now() + '-' + attempt, 500, resolve));
  info = await eda.dmt_Project.getCurrentProjectInfo();
  if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
}
const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
if (!pcb?.uuid) throw new Error('Current project has no PCB after waiting');
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
  throw new Error('PCB document not ready');
}
await eda.pcb_Document.zoomToBoardOutline();
await new Promise(resolve => eda.sys_Timer.setTimeoutTimer('stage1-export-' + Date.now(), 1500, resolve));
const image = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
if (!image || image.size === 0) throw new Error('Rendered image is empty');
if (!(await eda.sys_FileSystem.saveFileToFileSystem(__CLI__.args.pngPath, image))) {
  throw new Error('PNG save failed');
}
const gerber = await eda.pcb_ManufactureData.getGerberFile('lc-stage1-minimal', false, 'mm',
  {integerNumber: 4, decimalNumber: 6});
if (!gerber || gerber.size === 0) throw new Error('Gerber generation returned empty data');
if (!(await eda.sys_FileSystem.saveFileToFileSystem(__CLI__.args.gerberPath, gerber))) {
  throw new Error('Gerber save failed');
}
return {pngBytes: image.size, gerberBytes: gerber.size, pngPath: __CLI__.args.pngPath,
  gerberPath: __CLI__.args.gerberPath, gerberName: gerber.name};
