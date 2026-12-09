"use strict";

const iconPaths = {
  book: '<path d="M3 5c3-1 6-1 9 1 3-2 6-2 9-1v13c-3-1-6-1-9 1-3-2-6-2-9-1z"/><path d="M12 6v13"/>',
  sliders: '<path d="M4 6h7m4 0h5M4 12h2m4 0h10M4 18h9m4 0h3"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="15" cy="18" r="2"/>',
  reset: '<path d="M3 5v5h5M4 10a8 8 0 1 1 .5 6"/>',
  "arrow-up-right": '<path d="M6 18 18 6M7 6h11v11"/>',
  "file-up": '<path d="M6 3h8l4 4v14H6zM14 3v5h4m-6 10v-7m-3 3 3-3 3 3"/>',
  "file-check": '<path d="M6 3h8l4 4v14H6zM14 3v5h4m-9 7 2 2 4-5"/>',
  swap: '<path d="M4 8h15l-3-3m4 11H5l3 3"/>', x: '<path d="m6 6 12 12M18 6 6 18"/>',
  landmark: '<path d="m3 9 9-6 9 6zM4 20h16M6 18v-7m4 7v-7m4 7v-7m4 7v-7"/>',
  briefcase: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5c0-1 1-2 2-2h4c1 0 2 1 2 2v2M3 11c5 3 13 3 18 0m-10 1v3h2v-3"/>',
  chart: '<path d="M5 3h11l3 3v15H5zM15 3v4h4M8.5 17v-3m3 3v-6m3 6v-4"/>',
  "circle-check": '<circle cx="12" cy="12" r="10"/><path d="m7.5 12 3 3 6-6"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  copy: '<path d="M8 4V2h12v15h-2M4 6h12v15H4z"/>',
  layout: '<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M8 7h8M8 11h3m-3 4h3m3-4h2m-2 4h2"/>',
  file: '<path d="M6 3h8l4 4v14H6zM14 3v5h4"/>',
  minus: '<path d="M5 12h14"/>', plus: '<path d="M5 12h14m-7-7v14"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9" r="1.5"/><path d="m4 18 5-5 3 3 4-6 5 7"/>'
};
document.getElementById("updateSettingsButton")?.addEventListener("click", async () => {
  try {
    const response = await fetch("/api/update-settings", {method: "POST", headers: {"X-Zhixu-Action": "update"}});
    if (!response.ok) throw new Error((await response.json()).error);
  } catch (error) {
    window.alert(error.message);
  }
});

function icon(name, extra = "") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon " + extra);
  svg.innerHTML = iconPaths[name] || "";
  return svg;
}
document.querySelectorAll("[data-icon]").forEach(el => el.replaceWith(icon(el.dataset.icon, el.className)));
const $ = id => document.getElementById(id);
const paper = $("paper");
const stage = $("previewStage");
const labels = {official: "公文", bid: "投标文件", report: "报告"};
let presets = null;
const margins = {official:[3.7,3.5,2.8,2.6], bid:[2.54,2.54,3,2.5], report:[2.54,2.54,2.54,2.54]};
const switches = ["adjustTables","adjustImages","adjustMargins"];
const numberFields = ["fontSize","lineSpacing","firstLineIndent"];
const fonts = StyleEditor.fonts;
const fallbackFonts = {仿宋:'"FangSong","STFangsong",serif',宋体:'"SimSun","Songti SC",serif',黑体:'"SimHei","Heiti SC",sans-serif',楷体:'"KaiTi","STKaiti",serif',微软雅黑:'"Microsoft YaHei","PingFang SC",sans-serif',等线:'"DengXian","Microsoft YaHei",sans-serif'};
const demo = {
  official: [
    {type:"letterhead",text:"综合办公室文件"},{type:"number",text:"综办发〔2026〕12 号"},
    {type:"title",text:"关于开展年度档案整理工作的通知"},{type:"other",text:"各部门、各项目组："},
    {type:"body",text:"为规范年度档案管理，完善文件归档工作，现将有关事项通知如下。"},
    {type:"heading",text:"一、工作安排"},{type:"body",text:"请各部门按下表完成材料汇总与复核，并统一提交至综合办公室。"},
    {type:"table",rows:[["工作事项","负责部门","完成时间"],["材料汇总","各业务部门","12 月 15 日"],["归档复核","综合办公室","12 月 20 日"]]}
  ],
  bid: [
    {type:"title",text:"社区公共空间改造项目投标文件"},{type:"heading",text:"第一章　项目实施方案"},
    {type:"body",text:"本项目拟对社区公共活动空间进行改造，实施内容包括场地整理、设施安装与环境改善。"},
    {type:"heading",text:"一、施工进度安排"},{type:"body",text:"项目按准备、实施和验收三个阶段开展，主要工作内容见下表。"},
    {type:"table",rows:[["阶段","主要工作","工期"],["准备阶段","现场勘查与计划确认","5 天"],["实施阶段","设施安装与场地整理","20 天"],["验收阶段","联合验收与资料移交","5 天"]]},
    {type:"heading",text:"二、质量管理措施"},{type:"body",text:"各工序完成后进行检查，记录检查结果并及时复核整改情况。"}
  ],
  report: [
    {type:"title",text:"社区阅读活动开展情况报告"},{type:"heading",text:"一、活动概况"},
    {type:"body",text:"本季度，社区阅览室围绕亲子阅读、主题分享与志愿服务开展系列活动。"},
    {type:"heading",text:"二、参与情况"},{type:"body",text:"活动参与人数稳步增加，各类活动统计情况如下。"},
    {type:"table",rows:[["活动类型","场次","参与人次"],["亲子阅读","6","92"],["主题分享","4","68"],["志愿服务","3","35"]]},
    {type:"heading",text:"三、后续安排"},{type:"body",text:"下一季度将优化场次设置，继续收集参与者建议，调整活动内容。"}
  ]
};
for (const [name,blocks] of Object.entries(demo)) {
  const index = blocks.findIndex(block => block.type === "table");
  const info = {official:"材料归档进度",bid:"项目阶段安排",report:"各类活动统计"}[name];
  blocks.splice(index,0,{type:"tableCaption",text:"表 1　" + info});
  blocks.splice(index,0,{type:"heading",level:2,text:"（一）" + info});
  const detailHeading = {official:"1. 分月统计",bid:"A. 月度工作量",report:"a）分月统计"}[name];
  blocks.push({type:"heading",level:3,text:detailHeading},{type:"image",demo:true,widthCm:12},
      {type:"figureCaption",text:"图 1　月度" + (name === "report" ? "活动参与人次" : "工作量")});
}
let preset = "official";
let currentFile = null;
let analysis = null;
let loadRequest = 0;
let abortLoad = null;
let loading = false;
let exporting = false;
let zoom = 1;
let previewFrame = 0;

function addOptions(id, choices) {
  choices.forEach(choice => {
    const [value, label] = Array.isArray(choice) ? choice : [choice, choice];
    $(id).add(new Option(label, String(value)));
  });
}
addOptions("bodyFont",fonts);
addOptions("fontSize",[[9,"小五 · 9 磅"],[10.5,"五号 · 10.5 磅"],[12,"小四 · 12 磅"],[14,"四号 · 14 磅"],[15,"小三 · 15 磅"],[16,"三号 · 16 磅"],[18,"小二 · 18 磅"],[22,"二号 · 22 磅"]]);
addOptions("lineSpacing",[[1,"单倍"],[1.25,"1.25 倍"],[1.5,"1.5 倍"],[1.75,"1.75 倍"],[2,"2 倍"],...([20,22,24,28,30].map(n => ["pt"+n,"固定 "+n+" 磅"]))]);
addOptions("firstLineIndent",[[0,"无缩进"],[1,"1 字符"],[2,"2 字符"],[3,"3 字符"],[4,"4 字符"]]);
addOptions("normalizeColor",[["black","统一为黑色"],["keep","保留原色"]]);

function getOptions() {
  const scope = ScopeEditor.values();
  const result = {preset, scope, ...StyleEditor.values(), ...HeadingReview.values(),bodyFont:$("bodyFont").value};
  if (!scope.includes("headings")) Object.assign(result,{headingNumbering:"preserve",headingOverrides:{},headingLetter:null});
  if (!scope.includes("figureCaption")) Object.assign(result.captionOptions,{addFigureCaptions:false,figurePosition:"keep"});
  if (!scope.includes("tableCaption")) Object.assign(result.captionOptions,{addTableCaptions:false,tablePosition:"keep"});
  for (const id of numberFields) result[id] = Number($(id).value);
  const spacing = $("lineSpacing").value;
  if (spacing.startsWith("pt")) {
    result.lineSpacing = presets[preset].lineSpacing;
    result.lineSpacingPt = Number(spacing.slice(2));
  }
  result.normalizeColor = $("normalizeColor").value === "black";
  for (const id of switches) result[id] = $(id).checked;
  return result;
}
function setPreset(name) {
  preset = name;
  if (!presets) return;
  const settings = presets[name];
  for (const id of ["bodyFont",...numberFields]) $(id).value = String(settings[id]);
  if (settings.lineSpacingPt) $("lineSpacing").value = "pt" + settings.lineSpacingPt;
  $("normalizeColor").value = settings.normalizeColor === false ? "keep" : "black";
  ScopeEditor.sync();
  StyleEditor.set(settings);
  const [top,bottom,left,right] = margins[name];
  $("marginHint").textContent = "上 " + top + "、下 " + bottom + "、左 " + left + "、右 " + right + " 厘米";
  document.querySelectorAll("[data-preset]").forEach(button => {
    const active = button.dataset.preset === name;
    button.classList.toggle("selected",active);
    button.setAttribute("aria-checked",String(active));
    button.tabIndex = active ? 0 : -1;
  });
  if (!loading) setFeedback("");
  renderPreview();
}
function setFeedback(message, error = false) {
  $("feedback").textContent = message;
  $("feedback").classList.toggle("error",error);
  $("feedback").hidden = !message;
}
function element(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}
function styleText(node,rule,pt) {
  node.style.fontFamily = fontFamily(rule.font);
  node.style.fontSize = (rule.size * pt) + "px";
  node.style.fontWeight = rule.bold ? "700" : "400";
  node.style.textAlign = rule.align === "both" ? "justify" : rule.align;
  node.style.lineHeight = "1.48";
  node.style.margin = (rule.before * pt) + "px 0 " + (rule.after * pt) + "px";
}
function setBlockAlignment(el,align) {
  if (align === "center") { el.style.marginLeft="auto"; el.style.marginRight="auto"; }
  if (align === "right") { el.style.marginLeft="auto"; el.style.marginRight="0"; }
}
function renderTable(block,options,metrics) {
  const table = element("table","");
  table.dataset.role = "table";
  const settings = options.tableStyle;
  const format = options.adjustTables;
  const mode = format ? settings.mode : "preserve";
  table.dataset.mode = mode;
  table.style.width = block.widthCm ? block.widthCm * metrics.cm + "px" : "100%";
  table.style.maxWidth = "100%";
  if (!format || settings.tableAlign === "preserve") setBlockAlignment(table,block.align);
  if (format) {
    table.style.fontFamily = fontFamily(settings.font);
    table.style.fontSize = settings.size * metrics.pt + "px";
    table.style.setProperty("--rule",Math.max(.55,settings.borderWidth * metrics.pt) + "px solid " + settings.borderColor);
    table.style.setProperty("--band",settings.headerFill);
    const rgb = settings.headerFill.replace("#","").match(/../g).map(n => parseInt(n,16));
    table.style.setProperty("--band-text", (rgb[0]*.299+rgb[1]*.587+rgb[2]*.114) < 145 ? "#fff" : "#181818");
    if (settings.tableAlign !== "preserve") {
      if (!block.widthCm && !currentFile) table.style.width = "94%";
      setBlockAlignment(table,settings.tableAlign);
    }
  }
  const tbody = element("tbody","");
  (block.rows || []).forEach((row,index) => {
    const tr = element("tr","");
    row.forEach(text => {
      const header = index === 0 && (format ? settings.header : true);
      const cell = element(header ? "th" : "td","",String(text));
      if (format && settings.align !== "preserve") cell.style.textAlign = settings.align;
      tr.append(cell);
    });
    tbody.append(tr);
  });
  table.append(tbody);
  return table;
}
function renderImage(block,options,metrics) {
  let node;
  if (block.src && /^data:image\/(?:png|jpeg|gif|webp);base64,/i.test(block.src)) {
    node = element("img","doc-image");
    node.src = block.src;
    node.alt = block.text || "文档图片";
  } else if (block.demo) {
    node = element("div","example-chart");
    for (const [month,value] of [["九月",78],["十月",102],["十一月",126]]) {
      const row = element("div","chart-row");
      const bar = element("i","");
      bar.style.width = value * .53 + "%";
      row.append(element("span","",month),bar,element("small","",String(value)));
      node.append(row);
    }
  } else {
    node = element("div","doc-graphic");
    node.append(icon("image"),document.createTextNode("文档图片 · 位置示意"));
  }
  node.dataset.role = "image";
  const settings = options.imageStyle;
  const format = options.adjustImages && !block.floating;
  const widthCm = format && settings.widthMode === "fixed" ? settings.widthCm : block.widthCm;
  node.style.width = widthCm ? widthCm * metrics.cm + "px" : "85%";
  node.style.maxWidth = "100%";
  node.style.margin = format && !block.mixed ? (settings.before*metrics.pt + "px 0 " + settings.after*metrics.pt + "px") : ".6em 0";
  if (format && settings.border === "thin") node.style.border = "1px solid #4a4a4a";
  if (format && settings.border === "none") node.style.border = "none";
  if (!block.mixed) setBlockAlignment(node,format && settings.align !== "preserve" ? settings.align : block.align);
  return node;
}
function captionLayout(source,config) {
  const blocks = source.slice();
  for (const [role,caption,position,autofill,label] of [
    ["table","tableCaption",config.tablePosition,config.addTableCaptions,"表"],
    ["image","figureCaption",config.figurePosition,config.addFigureCaptions,"图"]
  ]) {
    let count = 0;
    const used = new Set();
    for (const object of source.filter(b => b.type === role)) {
      count++;
      if (object.floating || object.mixed) continue;
      const at = blocks.indexOf(object);
      const before = blocks[at-1], after = blocks[at+1];
      const expectAbove = role === "table";
      const nearby = (expectAbove ? [before,after] : [after,before]).find(b => b?.type === caption && !used.has(b));
      if (!nearby && !autofill) continue;
      if (nearby) used.add(nearby);
      if (nearby && position === "keep") continue;
      if (nearby) blocks.splice(blocks.indexOf(nearby),1);
      const above = position === "above" || (position === "keep" && expectAbove);
      const inserted = nearby || {type:caption,text:label + " " + count};
      blocks.splice(blocks.indexOf(object) + (above ? 0 : 1),0,inserted);
      used.add(inserted);
    }
  }
  return blocks;
}
function appendBlock(parent,block,options,metrics) {
  const content = String(block.text || "");
  if (block.type === "table") { parent.append(renderTable(block,options,metrics)); return; }
  if (block.type === "image") { parent.append(renderImage(block,options,metrics)); return; }
  if (block.type === "letterhead") {
    const head = element("div","document-letterhead",content);
    head.style.fontSize = metrics.body * 1.75 + "px";
    parent.append(head); return;
  }
  if (block.type === "number") {
    const num = element("div","document-number",content);
    num.style.fontSize = metrics.body * .72 + "px";
    parent.append(num,element("div","document-rule")); return;
  }
  const rule = block.type === "heading" ? "h" + (block.level || 1) : block.type;
  const node = element(rule === "title" ? "h3" : block.type === "heading" ? "h4" : "p","doc-" + block.type,content);
  node.dataset.role = rule;
  if (options.textStyles[rule]) styleText(node,options.textStyles[rule],metrics.pt);
  else if (block.type === "body") {
    node.style.textIndent = options.firstLineIndent + "em";
    node.style.marginBottom = (preset === "report" ? 6 * metrics.pt : 0) + "px";
  }
  parent.append(node);
}
function fontFamily(name) { return '"' + name + '",' + (fallbackFonts[name] || "serif"); }
function renderPreview() {
  if (!presets) return;
  cancelAnimationFrame(previewFrame);
  previewFrame = requestAnimationFrame(() => {
    const options = getOptions();
    const availableWidth = Math.max(180,stage.clientWidth - (stage.clientWidth > 440 ? 58 : 44));
    const width = Math.round(Math.min(availableWidth,560) * zoom);
    const [top,bottom,left,right] = options.adjustMargins ? margins[preset] : [2.54,2.54,2.54,2.54];
    const cm = width / 21;
    const pt = cm * 2.54 / 72;
    const metrics = {pt,cm,width,body:options.fontSize * pt};
    paper.style.width = width + "px";
    paper.style.minHeight = Math.round(width * 29.7 / 21) + "px";
    paper.style.padding = [top,right,bottom,left].map(n => n * cm + "px").join(" ");
    const lineHeight = options.lineSpacingPt ? (options.lineSpacingPt * pt) + "px" : options.lineSpacing;
    paper.style.font = metrics.body + "px/" + lineHeight + " " + fontFamily(options.bodyFont);
    $("paperHolder").style.minWidth = (width + 44) + "px";
    const body = element("div","paper-content");
    const blocks = currentFile ? analysis?.preview : demo[preset];
    if (Array.isArray(blocks) && blocks.length) {
      const numbered = options.scope.includes("headings") ? HeadingReview.preview(blocks,!currentFile) : blocks;
      const visible = ScopeEditor.preview(captionLayout(numbered,options.captionOptions),options.scope);
      visible.forEach(b => appendBlock(body,b,options,metrics));
      if (!visible.length) body.append(element("p","doc-caption",options.scope.length ? "当前节选中没有所选项目。" : "请选择需要处理的项目。"));
    }
    else body.append(element("p","doc-caption","当前文档没有可预览的段落。"));
    paper.replaceChildren(body);
    $("previewKind").textContent = options.scope.length < ScopeEditor.total ? "所选项目示意" : currentFile ? "原文节选" : "模板示例";
    $("previewStatus").querySelector("span").textContent = currentFile ? "文档排版示意" : labels[preset] + "模板";
    $("zoomReset").textContent = Math.round(zoom*100) + "%";
    $("zoomOut").disabled = zoom <= .8;
    $("zoomIn").disabled = zoom >= 1.5;
  });
}
function useTab(target, focus = false) {
  document.querySelectorAll(".settings-tabs button").forEach(button => {
    const selected = button.id === target;
    button.setAttribute("aria-selected",String(selected));
    button.tabIndex = selected ? 0 : -1;
    $(button.getAttribute("aria-controls")).hidden = !selected;
    if (selected && focus) button.focus();
  });
  focusPreview();
}
document.querySelectorAll("[data-preset]").forEach(button => {
  button.addEventListener("click",() => { if (preset !== button.dataset.preset) setPreset(button.dataset.preset); });
  button.addEventListener("keydown",event => {
    if (!["ArrowRight","ArrowDown","ArrowLeft","ArrowUp","Home","End"].includes(event.key)) return;
    event.preventDefault();
    const keys = Object.keys(labels);
    const offset = ["ArrowRight","ArrowDown"].includes(event.key) ? 1 : -1;
    const next = event.key === "Home" ? keys[0] : event.key === "End" ? keys.at(-1) : keys[(keys.indexOf(preset)+offset+keys.length)%keys.length];
    setPreset(next); document.querySelector('[data-preset="' + next + '"]').focus();
  });
});
document.querySelectorAll(".settings-tabs button").forEach(button => {
  button.addEventListener("click",() => useTab(button.id));
  button.addEventListener("keydown",event => {
    if (!["ArrowRight","ArrowLeft","Home","End"].includes(event.key)) return;
    event.preventDefault();
    const ids = Array.from(document.querySelectorAll(".settings-tabs button"), b => b.id);
    const step = event.key === "ArrowRight" ? 1 : -1;
    const next = event.key === "Home" ? ids[0] : event.key === "End" ? ids.at(-1) : ids[(ids.indexOf(button.id)+step+ids.length)%ids.length];
    useTab(next,true);
  });
});
for (const id of ["bodyFont",...numberFields,...switches,"normalizeColor"]) $(id).addEventListener("change",() => { setFeedback(""); StyleEditor.updateDependents(); renderPreview(); });
$("resetButton").addEventListener("click",() => { HeadingReview.reset(); setPreset(preset); setFeedback("已恢复" + labels[preset] + "模板的默认设置。"); });
$("zoomIn").addEventListener("click",() => { zoom = Math.min(1.5,Math.round((zoom+.1)*10)/10); renderPreview(); });
$("zoomOut").addEventListener("click",() => { zoom = Math.max(.8,Math.round((zoom-.1)*10)/10); renderPreview(); });
$("zoomReset").addEventListener("click",() => { zoom = 1; stage.scrollTo(0,0); renderPreview(); });
if ("ResizeObserver" in window) new ResizeObserver(renderPreview).observe(stage);
else window.addEventListener("resize",renderPreview);

function updateFileUI() {
  const reviewed = HeadingReview.counts(analysis);
  StyleEditor.showCounts(reviewed);
  $("fileCard").hidden = !currentFile;
  $("uploadZone").hidden = !!currentFile;
  $("sampleButton").disabled = loading || exporting;
  const scope = ScopeEditor.values();
  $("downloadButton").disabled = !presets || !scope.length || loading || exporting;
  $("downloadButton").querySelector("span").textContent = exporting ? "正在生成文档…" : scope.length === ScopeEditor.total ? "导出排版文档" : "按所选范围导出";
  $("removeButton").disabled = exporting;
  $("uploadZone").disabled = exporting;
  $("replaceButton").disabled = exporting;
  if (currentFile) {
    $("fileName").textContent = currentFile.name;
    $("fileName").title = currentFile.name;
    const headingCount = reviewed.headingLevels
      ? Object.values(reviewed.headingLevels).reduce((sum,n) => sum+n,0) : reviewed.headings || 0;
    $("fileStats").textContent = [headingCount + " 个分级标题",String(analysis.tables ?? 0) + " 张表格",String(analysis.images ?? 0) + " 幅图片"].join(" · ");
  }
}
async function errorFrom(response, fallback) {
  try {
    const payload = await response.json();
    if (typeof payload.error === "string" && payload.error.trim()) return payload.error;
    if (typeof payload.message === "string" && payload.message.trim()) return payload.message;
  } catch {}
  return fallback;
}
function validate(file) {
  if (!file || !/\.docx$/i.test(file.name)) return "请选择 .docx 文档。旧版 .doc 文件可先在 Word 中另存为 .docx。";
  if (file.size === 0) return "所选文件为空，请重新选择文档。";
  if (file.size > 64*1024*1024) return "文档超过 64 MB，请缩小文件后重试。";
  return "";
}
async function loadFile(file, sample = false) {
  if (exporting) return;
  const request = ++loadRequest;
  if (abortLoad) abortLoad.abort();
  abortLoad = new AbortController();
  const signal = abortLoad.signal;
  loading = true; updateFileUI(); setFeedback(sample ? "正在打开示例文档…" : "正在读取文档…");
  try {
    if (sample) {
      const response = await fetch("/api/sample",{signal,cache:"no-store"});
      if (!response.ok) throw new Error(await errorFrom(response,"示例文档读取失败。"));
      file = new File([await response.blob()],"栖桥社区阅览室试运行报告.docx",{type:"application/vnd.openxmlformats-officedocument.wordprocessingml.document"});
    }
    const problem = validate(file);
    if (problem) throw new Error(problem);
    const response = await fetch("/api/analyze",{method:"POST",body:file,signal});
    if (!response.ok) throw new Error(await errorFrom(response,"文档读取失败，请确认文件可在 Word 中打开。"));
    const result = await response.json();
    if (request !== loadRequest) return;
    currentFile = file; analysis = result; zoom = 1;
    HeadingReview.setDocument(result);
    if (sample) setPreset("report");
    setFeedback(""); stage.scrollTo(0,0); renderPreview();
  } catch (error) {
    if (request === loadRequest && error.name !== "AbortError") setFeedback(error instanceof TypeError ? "无法连接本机排版服务，请重新启动工具后再试。" : String(error.message || "文档读取失败。"),true);
  } finally {
    if (request === loadRequest) {loading = false; abortLoad = null; updateFileUI();}
  }
}
function removeFile() {
  if (exporting) return;
  loadRequest++; if (abortLoad) abortLoad.abort();
  currentFile = null; analysis = null; abortLoad = null; loading = false; zoom = 1;
  HeadingReview.setDocument(null);
  $("fileInput").value = ""; stage.scrollTo(0,0); setFeedback(""); updateFileUI(); renderPreview();
  $("uploadZone").focus();
}
$("fileInput").addEventListener("change",event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (file) loadFile(file);
});
[$("uploadZone"),$("replaceButton")].forEach(button => button.addEventListener("click",() => $("fileInput").click()));
$("removeButton").addEventListener("click",removeFile);
$("sampleButton").addEventListener("click",() => loadFile(null,true));
[$("uploadZone"),$("fileCard")].forEach(zone => {
  zone.addEventListener("dragover",event => { event.preventDefault(); if (!exporting) zone.classList.add("is-over"); });
  zone.addEventListener("dragleave",event => { if (!zone.contains(event.relatedTarget)) zone.classList.remove("is-over"); });
  zone.addEventListener("drop",event => {
    event.preventDefault(); zone.classList.remove("is-over");
    if (event.dataTransfer.files.length > 1) { setFeedback("请一次选择一个 Word 文档。",true); return; }
    if (event.dataTransfer.files[0]) loadFile(event.dataTransfer.files[0]);
  });
});
for (const type of ["dragover","drop"]) window.addEventListener(type,event => { if (Array.from(event.dataTransfer?.types || []).includes("Files")) event.preventDefault(); });

async function download() {
  if (!presets || loading || exporting) return;
  const selected = ScopeEditor.values();
  if (!selected.length) { setFeedback("请选择至少一项处理范围。",true); return; }
  const activeGroup = {
    tableSettings:"tables", imageSettings:"images", textSettings:"body",
    headingSettings:$("headingLevel").value === "title" ? "title" : "headings",
    captionSettings:$("captionRole").value
  };
  const invalid = Array.from(document.querySelectorAll(".editor-panel input:invalid:not(:disabled)"))
    .find(input => selected.includes(activeGroup[input.closest('[role="tabpanel"]').id]));
  if (invalid) {
    useTab(invalid.closest('[role="tabpanel"]').getAttribute("aria-labelledby"));
    invalid.reportValidity(); return;
  }
  if (!currentFile) { setFeedback("请先选择需要整理的 Word 文档。"); $("fileInput").click(); return; }
  const name = currentFile.name.replace(/\.docx$/i,"") + "_已排版.docx";
  exporting = true; updateFileUI(); setFeedback("正在生成排版文档…");
  try {
    const options = JSON.stringify(getOptions());
    const encoded = encodeURIComponent(options);
    const request = encoded.length > 24000
      ? {headers:{"Content-Type":"application/vnd.zhixu.format-job"},body:new Blob([options,"\n",currentFile])}
      : {headers:{"X-Format-Options":encoded},body:currentFile};
    const response = await fetch("/api/format",{method:"POST",...request});
    if (!response.ok) throw new Error(await errorFrom(response,"文档生成失败，请检查文档后重试。"));
    const blob = await response.blob();
    if (!blob.size) throw new Error("收到的文档为空，请重试。");
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = name; document.body.append(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url),60000);
    setFeedback("已生成“" + name + "”，可在浏览器下载中查看。");
  } catch (error) {
    setFeedback(error instanceof TypeError ? "无法连接本机排版服务，请重新启动工具后再试。" : String(error.message || "导出失败。"),true);
  } finally { exporting = false; updateFileUI(); }
}
$("downloadButton").addEventListener("click",download);
const helpDialog = $("helpDialog");
$("helpButton").addEventListener("click",() => helpDialog.showModal());
$("closeHelp").addEventListener("click",() => helpDialog.close());
helpDialog.addEventListener("click",event => {
  const r = helpDialog.getBoundingClientRect();
  if (event.target === helpDialog && (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom)) helpDialog.close();
});
function keepAlive() { fetch("/api/health",{cache:"no-store"}).catch(() => {}); }
setInterval(keepAlive,90000);
document.addEventListener("visibilitychange",keepAlive);
function focusPreview() {
  requestAnimationFrame(() => {
    const selection = document.querySelector(".settings-tabs [aria-selected=true]").id;
    const role = {tabHeadings:$("headingLevel").value,tabCaptions:$("captionRole").value,tabTables:"table",tabImages:"image",tabText:"body"}[selection];
    const item = paper.querySelector('[data-role="' + role + '"]');
    if (!item) return;
    const top = item.getBoundingClientRect().top - stage.getBoundingClientRect().top + stage.scrollTop;
    stage.scrollTo({top:Math.max(0,top-40)});
  });
}
async function initialRules() {
  const tabs = document.querySelector(".form-content");
  tabs.inert = true;
  try {
    const response = await fetch("/api/presets",{cache:"no-store"});
    if (!response.ok) throw new Error("presets");
    const data = await response.json();
    for (const key of Object.keys(labels)) {
      if (!data[key]?.textStyles?.h9 || !data[key].tableStyle || !data[key].imageStyle || !data[key].captionOptions) throw new Error("rules");
    }
    presets = data;
    $("rulesError").hidden = true;
    setPreset(preset);
  } catch {
    presets = null;
    $("rulesError").hidden = false;
  } finally {
    tabs.inert = false;
    document.querySelectorAll(".editor-panel,.templates,.settings-tabs").forEach(section => {section.inert = !presets;});
    $("resetButton").disabled = !presets;
    updateFileUI();
  }
}
StyleEditor.init(() => { setFeedback(""); renderPreview(); },focusPreview);
HeadingReview.init(() => {
  updateFileUI();
  StyleEditor.updateDependents();
  setFeedback("");
  renderPreview();
});
$("retryRules").addEventListener("click",initialRules);
ScopeEditor.init(() => {
  StyleEditor.updateDependents();
  updateFileUI();
  setFeedback("");
  renderPreview();
},useTab);
updateFileUI();
initialRules();
