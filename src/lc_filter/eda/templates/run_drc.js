// Run a detailed, non-interactive PCB DRC on the active, reopened document.
// The complete result is persisted by Python as drc.json.
try {
  let info;
  for (let attempt = 0; attempt < 30; attempt++) {
    await new Promise(resolve => eda.sys_Timer.setTimeoutTimer(
      `lc-drc-load-${Date.now()}-${attempt}`, 500, resolve));
    info = await eda.dmt_Project.getCurrentProjectInfo();
    if (info?.data?.some(item => item.itemType === 'Board' && item.pcb?.uuid)) break;
  }
  const pcb = info?.data?.find(item => item.itemType === 'Board')?.pcb;
  if (!pcb?.uuid) throw new Error('Current project has no PCB after waiting');
  const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
  if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId))) {
    throw new Error('PCB document not ready for DRC');
  }
  if (!(await eda.pcb_Document.save())) throw new Error('Save before DRC failed');
  let ruleConfigurationName;
  try {
    ruleConfigurationName = await eda.pcb_Drc.getCurrentRuleConfigurationName();
  } catch (error) {
    ruleConfigurationName = `unavailable: ${String(error)}`;
  }
  // checkDetailed throws INCOMPLETE_RESULT if any rule failed to execute.
  // Such a result must never be reported as DRC passed.
  const result = await eda.pcb_Drc.checkDetailed({includeGroups: true});
  if (!result || !['passed', 'failed'].includes(result.state)) {
    throw new Error(`DRC returned an incomplete state: ${JSON.stringify(result)}`);
  }
  return {...result, ruleConfigurationName, projectUuid: info.uuid, pcbUuid: pcb.uuid};
} catch (error) {
  return {ok: false, stageError: String(error), stack: error?.stack || 'no stack'};
}
