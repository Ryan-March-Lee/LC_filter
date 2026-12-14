// EasyEDA Pro extension entry. The SDK bundles entries as an IIFE exposed under
// this global name; keeping the same shape lets this project build without npm.
var edaEsbuildExportName = (() => {
  const EXTENSION_VERSION = '0.1.5';

  function activate() {
    // No background work is required until the user opens the designer.
  }

  async function openFilterDesigner() {
    const opened = await eda.sys_IFrame.openIFrame(
      '/iframe/index.html',
      560,
      760,
      'lc-filter-designer',
      {
        title: 'LC Filter 滤波器设计器',
        minimizeButton: true,
        maximizeButton: true,
        grayscaleMask: false,
      },
    );
    return { opened: opened === true };
  }

  async function selfTest() {
    return {
      ok: true,
      extension: 'lc-filter-designer',
      version: EXTENSION_VERSION,
      hasIframeApi: Boolean(eda.sys_IFrame?.openIFrame),
      hasPcbFillApi: Boolean(eda.pcb_PrimitiveFill?.create),
      hasPcbPadApi: Boolean(eda.pcb_PrimitivePad?.create),
      hasCommandGroupApi: Boolean(eda.pcb_Document?.beginCommandGroup),
    };
  }

  return { activate, openFilterDesigner, selfTest };
})();
