import { renderLayout } from '../eda/render.js';

const $ = (id) => document.getElementById(id);
const fields = [
  'topology', 'cutoffGHz', 'centerGHz', 'fbwPercent', 'order', 'rippleDb',
  'z0', 'zHigh', 'zLow', 'er', 'heightMm', 'thicknessMm', 'feedMm',
  'boardMarginMm', 'minGapMm', 'maxGapMm', 'originXmm', 'originYmm', 'addOutline',
];

let currentResult = null;
let busy = false;

function setBusy(value) {
  busy = value;
  $('previewBtn').disabled = value;
  $('generateBtn').disabled = value;
  $('status').dataset.state = value ? 'busy' : 'idle';
}

function setStatus(message, state = 'idle') {
  $('statusText').textContent = message;
  $('status').dataset.state = state;
}

function requestProjectName() {
  return new Promise((resolve) => {
    const dialog = $('projectDialog');
    const input = $('projectName');
    const confirmButton = $('confirmProjectBtn');
    const cancelButton = $('cancelProjectBtn');
    const now = new Date();
    const stamp = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}-${String(now.getHours()).padStart(2, '0')}${String(now.getMinutes()).padStart(2, '0')}`;
    input.value = `LC-Filter-${stamp}`;

    const finish = (value) => {
      dialog.hidden = true;
      confirmButton.onclick = null;
      cancelButton.onclick = null;
      input.onkeydown = null;
      dialog.onclick = null;
      resolve(value);
    };
    const confirm = () => finish(input.value.trim());
    const cancel = () => finish(null);

    confirmButton.onclick = confirm;
    cancelButton.onclick = cancel;
    input.onkeydown = (event) => {
      if (event.key === 'Enter') {
        event.preventDefault();
        confirm();
      } else if (event.key === 'Escape') {
        event.preventDefault();
        cancel();
      }
    };
    dialog.onclick = (event) => {
      if (event.target === dialog) cancel();
    };

    dialog.hidden = false;
    input.focus();
    input.select();
  });
}

function number(id) {
  const raw = $(id).value.trim();
  const value = Number(raw);
  if (!raw || !Number.isFinite(value)) throw new Error(`${$(id).labels[0].textContent} 必须是有效数字`);
  return value;
}

function readParams() {
  const topology = $('topology').value;
  const params = {
    topology,
    order: Math.round(number('order')),
    ripple_db: number('rippleDb'),
    z0_ohm: number('z0'),
    er: number('er'),
    height_mm: number('heightMm'),
    thickness_mm: number('thicknessMm'),
    feed_length_mm: number('feedMm'),
    board_margin_mm: number('boardMarginMm'),
    origin_x_mm: number('originXmm'),
    origin_y_mm: number('originYmm'),
  };
  if (topology === 'lowpass') {
    params.cutoff_hz = number('cutoffGHz') * 1e9;
    params.z_high_ohm = number('zHigh');
    params.z_low_ohm = number('zLow');
  } else {
    params.center_hz = number('centerGHz') * 1e9;
    params.fbw = number('fbwPercent') / 100;
    params.min_gap_mm = number('minGapMm');
    params.max_gap_mm = number('maxGapMm');
  }
  return params;
}

function updateTopology() {
  const lowpass = $('topology').value === 'lowpass';
  $('lowpassFields').hidden = !lowpass;
  $('bandpassFields').hidden = lowpass;
}

function formatMm(value) {
  return `${Number(value).toFixed(3)} mm`;
}

function renderSummary(result) {
  const { report, summary } = result;
  const filter = report.filter;
  const rows = [
    ['拓扑', filter.type === 'stepped_impedance_lowpass' ? '阶跃阻抗低通' : '平行耦合带通'],
    ['阶数', String(filter.order)],
    ['总长', formatMm(summary.total_length_mm)],
    ['最大线宽', formatMm(summary.max_width_mm)],
  ];
  if (filter.type === 'stepped_impedance_lowpass') {
    rows.push(['截止频率', `${(filter.cutoff_hz / 1e9).toFixed(3)} GHz`]);
    rows.push(['最大段电长度', `${summary.max_section_angle_deg.toFixed(2)}°`]);
  } else {
    rows.push(['中心频率', `${(filter.center_hz / 1e9).toFixed(3)} GHz`]);
    rows.push(['相对带宽', `${(filter.bandwidth_fraction * 100).toFixed(2)}%`]);
    rows.push(['最小间距', formatMm(summary.min_spacing_mm)]);
  }
  $('summary').replaceChildren(...rows.map(([label, value]) => {
    const item = document.createElement('div');
    item.className = 'summary-item';
    const key = document.createElement('span');
    key.textContent = label;
    const val = document.createElement('strong');
    val.textContent = value;
    item.append(key, val);
    return item;
  }));
}

function renderPreview(layout) {
  const points = layout.board.outline_mm;
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const pad = Math.max(maxX - minX, maxY - minY) * 0.06;
  const svg = $('previewSvg');
  svg.setAttribute('viewBox', `${minX - pad} ${minY - pad} ${maxX - minX + 2 * pad} ${maxY - minY + 2 * pad}`);
  const ns = 'http://www.w3.org/2000/svg';
  svg.replaceChildren();
  const addPolygon = (coords, className) => {
    const polygon = document.createElementNS(ns, 'polygon');
    polygon.setAttribute('points', coords.map(([x, y]) => `${x},${y}`).join(' '));
    polygon.setAttribute('class', className);
    svg.append(polygon);
  };
  for (const copper of layout.copper.filter((item) => item.layer === 'bottom')) {
    addPolygon(copper.polygon_mm, 'copper-bottom');
  }
  for (const copper of layout.copper.filter((item) => item.layer === 'top')) {
    addPolygon(copper.polygon_mm, 'copper-top');
  }
  addPolygon(points, 'board-outline');
  for (const pad of layout.pads) {
    const ellipse = document.createElementNS(ns, 'ellipse');
    ellipse.setAttribute('cx', pad.x_mm);
    ellipse.setAttribute('cy', pad.y_mm);
    ellipse.setAttribute('rx', pad.length_mm / 2);
    ellipse.setAttribute('ry', pad.width_mm / 2);
    ellipse.setAttribute('class', 'pad');
    svg.append(ellipse);
  }
  $('previewEmpty').hidden = true;
  svg.hidden = false;
}

async function synthesize(params) {
  const { synthesizeFilter } = await import('../core/index.js');
  return synthesizeFilter(params);
}

async function preview() {
  if (busy) return;
  setBusy(true);
  try {
    setStatus('正在综合滤波器…', 'busy');
    const result = await synthesize(readParams());
    currentResult = result;
    renderSummary(result);
    renderPreview(result.layout);
    setStatus('预览已更新。确认参数后点击“生成到 PCB”。', 'success');
  } catch (error) {
    currentResult = null;
    setStatus(error instanceof Error ? error.message : String(error), 'error');
  } finally {
    setBusy(false);
  }
}

async function generate() {
  if (busy) return;
  setBusy(true);
  try {
    setStatus('正在综合滤波器…', 'busy');
    const result = await synthesize(readParams());
    currentResult = result;
    renderSummary(result);
    renderPreview(result.layout);
    setStatus('正在检查 PCB 并准备生成版图…', 'busy');
    const rendered = await renderLayout(result.layout, {
      addOutline: $('addOutline').checked,
      requestProjectName,
      onProgress: (message) => setStatus(message, 'busy'),
    });
    const prefix = rendered.created ? '新工程已创建并生成成功' : '生成成功';
    setStatus(`${prefix}：${rendered.counts.fills} 块铜皮、${rendered.counts.pads} 个焊盘、${rendered.counts.texts} 条丝印。`, 'success');
  } catch (error) {
    if (error?.name === 'LCFilterCancelled') {
      setStatus('已取消创建工程，未生成任何内容。');
    } else {
      setStatus(error instanceof Error ? error.message : String(error), 'error');
    }
  } finally {
    setBusy(false);
  }
}

for (const id of fields) {
  $(id).addEventListener('input', () => {
    if (!busy) setStatus('参数已修改，请重新预览或生成。');
  });
}
$('topology').addEventListener('change', updateTopology);
$('previewBtn').addEventListener('click', preview);
$('generateBtn').addEventListener('click', generate);
updateTopology();
