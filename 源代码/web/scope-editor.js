"use strict";

const ScopeEditor = (() => {
  const groups = {body:"正文",title:"文档主标题",headings:"各级标题及编号",tables:"表格",tableCaption:"表名",images:"图片",figureCaption:"图名",margins:"页边距"};
  const toggles = {adjustTables:"tables", adjustImages:"images", adjustMargins:"margins"};
  const all = Object.keys(groups);
  let chosen = new Set(all);
  const byId = id => document.getElementById(id);
  const values = () => all.filter(key => chosen.has(key));
  function sync() {
    for (const [id,key] of Object.entries(toggles)) byId(id).checked = chosen.has(key);
    for (const input of byId("scopeChoices").querySelectorAll("input")) input.checked = chosen.has(input.value);
    for (const button of document.querySelectorAll("[data-scope-mode]")) {
      const key = button.dataset.scopeMode;
      const active = key === "all" ? chosen.size === all.length : chosen.size === 1 && chosen.has(key);
      button.setAttribute("aria-pressed", String(active));
    }
    byId("scopeStatus").textContent = chosen.size === all.length ? "全部 8 项"
      : chosen.size ? values().map(key => groups[key]).join("、") : "请选择至少一项";
  }
  function init(onChange,goToTab) {
    const container = byId("scopeChoices");
    const customize = byId("scopeCustomize");
    function showChoices(show) {
      container.hidden = !show;
      customize.setAttribute("aria-expanded",String(show));
    }
    function toggle(key,enabled) {
      if (enabled) chosen.add(key); else chosen.delete(key);
      sync();
      onChange();
    }
    for (const [key,name] of Object.entries(groups)) {
      const label = document.createElement("label"), check = document.createElement("input");
      check.type = "checkbox"; check.value = key; check.id = "scope-" + key;
      check.addEventListener("change",() => toggle(key,check.checked));
      label.append(check,document.createTextNode(name));
      container.append(label);
    }
    for (const [id,key] of Object.entries(toggles)) {
      byId(id).addEventListener("change",event => toggle(key,event.target.checked));
    }
    for (const button of document.querySelectorAll("[data-scope-mode]")) {
      button.addEventListener("click",() => {
        const key = button.dataset.scopeMode;
        chosen = new Set(key === "all" ? all : [key]);
        showChoices(false); sync(); onChange();
        if (key === "tables" || key === "body") goToTab(key === "tables" ? "tabTables" : "tabText");
      });
    }
    customize.addEventListener("click",() => showChoices(container.hidden));
    sync();
  }
  function preview(blocks,scope) {
    const keys = {body:"body",title:"title",heading:"headings",tableCaption:"tableCaption",
      figureCaption:"figureCaption",table:"tables",image:"images"};
    if (scope.length === all.length || (scope.length === 1 && scope[0] === "margins")) return blocks;
    return blocks.filter(block => scope.includes(keys[block.type]));
  }
  return {init,values,sync,preview,total:all.length};
})();
