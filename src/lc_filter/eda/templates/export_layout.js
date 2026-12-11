// Export the current PCB view and Gerber to new paths chosen by Python.
// saveFileToFileSystem does not overwrite; Python rejects existing paths first.
try {
  if (!__CLI__.args.pngPath || !__CLI__.args.gerberPath || !__CLI__.args.fileName) {
    throw new Error('pngPath, gerberPath and fileName are required');
  }
  let info;
  for (let attempt = 0; attempt < 30; attempt++) {
    await new Promise(resolve => eda.sys_Timer.setTimeoutTimer(
      `lc-export-load-${Date.now()}-${attempt}`, 500, resolve));
    info = await eda.dmt_Project.getCurrentProjectInfo();
    if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
  }
  const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
  if (!pcb?.uuid) throw new Error('Current project has no PCB after waiting');
  const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
  if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
    throw new Error('PCB document not ready for export');
  }
  if (!(await eda.pcb_Document.zoomToBoardOutline())) {
    throw new Error('Could not zoom to board outline');
  }
  // Allow the viewport to repaint after zoom before capturing the current view.
  await new Promise(resolve => eda.sys_Timer.setTimeoutTimer(
    `lc-export-settle-${Date.now()}`, 1000, resolve));
  const image = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
  if (!image || image.size === 0) throw new Error('Rendered PNG is empty');
  if (image.type && image.type !== 'image/png') {
    throw new Error(`Rendered image is not PNG: ${image.type}`);
  }
  if (!(await eda.sys_FileSystem.saveFileToFileSystem(__CLI__.args.pngPath, image))) {
    throw new Error('PNG save failed (the destination must be new)');
  }
  const gerber = await eda.pcb_ManufactureData.getGerberFile(
    __CLI__.args.fileName, false, 'mm', {integerNumber: 4, decimalNumber: 6});
  if (!gerber || gerber.size === 0) throw new Error('Gerber generation returned empty data');
  if (!(await eda.sys_FileSystem.saveFileToFileSystem(__CLI__.args.gerberPath, gerber))) {
    throw new Error('Gerber save failed (the destination must be new)');
  }
  return {ok: true, pngBytes: image.size, gerberBytes: gerber.size,
    gerberName: gerber.name, tabId,
    headless: __CLI__.args.headless === true};
} catch (error) {
  return {ok: false, stageError: String(error), stack: error?.stack || 'no stack'};
}
