"use strict";

const StyleEditor = (() => {
  const $ = id => document.getElementById(id);
  const fonts = ["宋体","仿宋","黑体","楷体","微软雅黑","等线","方正小标宋简体","华文中宋","Times New Roman","Arial"];
  const alignments = {left:"左对齐",center:"居中",right:"右对齐"};
  const levels = ["一","二","三","四","五","六","七","八","九"];
  const samples = ["关于档案整理工作的通知","一、工作安排","（一）实施计划","1. 资料归档","1.1.1.1 移交要求"];
  const namedSizes = new Map([[9,"小五"],[10.5,"五号"],[12,"小四"],[14,"四号"],[15,"小三"],[16,"三号"],[18,"小二"],[22,"二号"],[24,"小一"],[26,"一号"],[36,"小初"],[42,"初号"]]);
  let active;
  let onChange;
  let onFocusPreview;
  const controls = new Map();

  function options(select, values) {
    select.replaceChildren();
    for (const [id,label] of Object.entries(values)) select.add(new Option(label,id));
  }
  function field(section,prefix,key,label,kind,values) {
    const container = document.createElement("label");
    const caption = document.createElement("span");
    caption.textContent = label;
    const input = document.createElement(kind === "select" ? "select" : "input");
    input.id = prefix + key[0].toUpperCase() + key.slice(1);
    if (kind === "select") options(input,values);
    else {
      input.type = kind;
      if (kind === "number") [input.min,input.max,input.step] = values;
    }
    container.append(caption,input);
    $(section).append(container);
    controls.set(input,{prefix,key,kind});
    input.addEventListener("input",() => updateField(input));
    input.addEventListener("change",() => updateField(input));
    input.addEventListener("blur",() => {
      if (input.type === "number" && !input.validity.valid) input.reportValidity();
    });
    if (kind === "number") input.required = true;
    if (key === "size") input.setAttribute("list","wordSizes");
    return input;
  }
  function group(prefix) {
    if (prefix === "heading") return active.textStyles[$("headingLevel").value];
    if (prefix === "caption") return active.textStyles[$("captionRole").value];
    return active[prefix + "Style"];
  }
  function updateField(input) {
    if (!active || !input.validity.valid) return;
    const {prefix,key,kind} = controls.get(input);
    const target = group(prefix);
    target[key] = kind === "number" ? input.valueAsNumber : key === "bold" ? input.value === "true" : input.value;
    updateDependents();
    onChange();
  }
  function setInput(input,value) {
    if (input.tagName === "SELECT" && !Array.from(input.options).some(option => option.value === String(value))) {
      input.add(new Option(String(value),String(value)));
    }
    input.value = String(value);
  }
  function sync() {
    if (!active) return;
    controls.forEach(({prefix,key},input) => setInput(input,group(prefix)[key]));
    const figure = $("captionRole").value === "figureCaption";
    $("captionPosition").value = active.captionOptions[figure ? "figurePosition" : "tablePosition"];
    $("addCaption").checked = active.captionOptions[figure ? "addFigureCaptions" : "addTableCaptions"];
    $("addCaptionLabel").textContent = figure ? "为缺少图名的图片补编号" : "为缺少表名的表格补编号";
    $("tableHeader").checked = active.tableStyle.header;
    $("tableRepeat").checked = active.tableStyle.repeatHeader;
    $("tableModes").querySelectorAll("input").forEach(input => { input.checked = input.value === active.tableStyle.mode; });
    updateDependents();
  }
  function updateDependents() {
    if (!active) return;
    for (const prefix of ["heading","caption","table"]) {
      const size = $(prefix + "Size");
      const name = namedSizes.get(size.valueAsNumber);
      size.previousElementSibling.textContent = name ? "字号（磅） · " + name : "字号（磅）";
    }
    $("tableControls").disabled = !$("adjustTables").checked;
    $("imageControls").disabled = !$("adjustImages").checked;
    $("imageWidthCm").disabled = active.imageStyle.widthMode !== "fixed";
    $("tableBorderWidth").disabled = $("tableBorderColor").disabled = active.tableStyle.mode === "preserve";
    $("tableHeaderFill").disabled = !(active.tableStyle.mode === "headerBand" && active.tableStyle.header);
    $("tableRepeat").disabled = !active.tableStyle.header;
    const key = $("headingLevel").value;
    const rule = active.textStyles[key];
    const sample = $("headingSpecimen");
    const level = key === "title" ? 0 : Number(key.slice(1));
    const example = samples[level] || Array(level).fill("1").join(".") + " 资料移交";
    sample.textContent = HeadingReview.specimen(example,level);
    sample.style.fontFamily = '"' + rule.font + '",' + (/黑|微软雅黑|等线|Arial/.test(rule.font) ? "sans-serif" : "serif");
    sample.style.fontWeight = rule.bold ? "700" : "400";
    sample.style.fontSize = Math.min(34,Math.max(11,rule.size * 1.16)) + "px";
    sample.style.textAlign = rule.align === "both" ? "justify" : rule.align;
  }
  function textFields(prefix) {
    const section = prefix + "Fields";
    field(section,prefix,"font","字体","select",Object.fromEntries(fonts.map(name => [name,name])));
    field(section,prefix,"size","字号（磅）","number",[6,72,0.5]);
    field(section,prefix,"bold","字重","select",{true:"加粗",false:"常规"});
    field(section,prefix,"align","对齐方式","select",{...alignments,both:"两端对齐"});
    field(section,prefix,"before","段前（磅）","number",[0,72,0.5]);
    field(section,prefix,"after","段后（磅）","number",[0,72,0.5]);
  }
  function tableModes() {
    const modes = {preserve:"保留原样",grid:"全网格",threeLine:"三线表",headerBand:"色带表头"};
    for (const [mode,name] of Object.entries(modes)) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = "tableMode";
      input.value = mode;
      input.id = "tableMode-" + mode;
      const shape = document.createElement("span");
      shape.setAttribute("aria-hidden","true");
      shape.className = "table-glyph " + mode;
      for(let i=0;i<9;i++) shape.append(document.createElement("i"));
      const text = document.createElement("span");
      text.textContent = name;
      label.append(input,shape,text);
      $("tableModes").append(label);
      input.addEventListener("change",() => {
        if (!input.checked) return;
        active.tableStyle.mode = mode;
        updateDependents();
        onChange();
      });
    }
  }
  function init(change,focus) {
    const wordSizes = document.createElement("datalist");
    wordSizes.id = "wordSizes";
    namedSizes.forEach((label,value) => wordSizes.append(new Option(label,String(value))));
    document.body.append(wordSizes);
    onChange = change;
    onFocusPreview = focus;
    options($("headingLevel"),{title:"文档主标题",...Object.fromEntries(levels.map((name,i) => ["h"+(i+1),name+"级标题"]))});
    $("headingLevel").value = "h1";
    options($("captionPosition"),{keep:"保持原位置",above:"置于上方",below:"置于下方"});
    for (const key of ["heading","caption"]) textFields(key);
    const fontOptions = Object.fromEntries(fonts.map(name => [name,name]));
    tableModes();
    field("tableFields","table","font","表内字体","select",fontOptions);
    field("tableFields","table","size","字号（磅）","number",[6,72,0.5]);
    field("tableFields","table","borderWidth","线宽（磅）","number",[0.25,3,0.125]);
    field("tableFields","table","align","单元格对齐","select",{preserve:"沿用原对齐",...alignments});
    field("tableFields","table","tableAlign","整表对齐","select",{preserve:"沿用原对齐",...alignments});
    field("tableFields","table","borderColor","线条颜色","color");
    field("tableFields","table","headerFill","表头底色","color");
    field("imageFields","image","widthMode","宽度模式","select",{fit:"过宽时缩至版心",original:"保留原宽度",fixed:"指定宽度"});
    field("imageFields","image","widthCm","图片宽度（厘米）","number",[1,30,0.1]);
    field("imageFields","image","align","图片对齐","select",{preserve:"沿用原对齐",...alignments});
    field("imageFields","image","border","图片边框","select",{preserve:"保留原边框",none:"无边框",thin:"细实线"});
    field("imageFields","image","before","段前（磅）","number",[0,72,0.5]);
    field("imageFields","image","after","段后（磅）","number",[0,72,0.5]);
    ["headingLevel","captionRole"].forEach(id => $(id).addEventListener("change",() => { sync(); onChange(); onFocusPreview(); }));
    $("captionPosition").addEventListener("change",event => {
      const key = $("captionRole").value === "figureCaption" ? "figurePosition" : "tablePosition";
      active.captionOptions[key] = event.target.value;
      onChange();
    });
    $("addCaption").addEventListener("change",event => {
      const key = $("captionRole").value === "figureCaption" ? "addFigureCaptions" : "addTableCaptions";
      active.captionOptions[key] = event.target.checked;
      onChange();
    });
    $("tableHeader").addEventListener("change",event => {
      active.tableStyle.header = event.target.checked;
      updateDependents();
      onChange();
    });
    $("tableRepeat").addEventListener("change",event => { active.tableStyle.repeatHeader = event.target.checked; onChange(); });
  }
  function set(preset) {
    active = structuredClone({
      textStyles:preset.textStyles,captionOptions:preset.captionOptions,
      tableStyle:preset.tableStyle,imageStyle:preset.imageStyle
    });
    sync();
  }
  function values() {
    const data = structuredClone(active);
    if (!data.tableStyle.header) data.tableStyle.repeatHeader = false;
    return data;
  }
  function showCounts(doc) {
    for (const option of $("headingLevel").options) {
      if (option.value === "title") continue;
      const index = Number(option.value.slice(1));
      option.label = levels[index-1] + "级标题" + (doc ? " · " + (doc.headingLevels?.[index] || 0) + " 处" : "");
    }
    $("captionRole").options[0].label = "图名" + (doc ? " · " + (doc.figureCaptions || 0) + " 处" : "");
    $("captionRole").options[1].label = "表名" + (doc ? " · " + (doc.tableCaptions || 0) + " 处" : "");
  }
  return {init,set,values,updateDependents,showCounts,fonts};
})();
