"use strict";

const HeadingReview = (() => {
  const $ = id => document.getElementById(id);
  const levels = ["正文","一级标题","二级标题","三级标题","四级标题","五级标题","六级标题","七级标题","八级标题","九级标题"];
  const pageSize = 20;
  let matches = [];
  let bodyRows = [];
  let bodyLimited = false;
  let bodyPage = 0;
  let selectedBody = null;
  let overrides = new Map();
  let outputs = new Map();
  let page = 0;
  let limited = false;
  let onChange;

  function chineseNumber(value) {
    const digits = "零一二三四五六七八九";
    const units = ["","十","百","千"];
    if (value >= 10000) {
      const rest = value % 10000;
      return chineseNumber(Math.floor(value / 10000)) + "万" +
        (rest ? (rest < 1000 ? "零" : "") + chineseNumber(rest) : "");
    }
    let result = "", zero = false;
    const chars = String(value);
    for (let i = 0; i < chars.length; i++) {
      const n = Number(chars[i]), power = chars.length - i - 1;
      if (n === 0) { zero = Boolean(result); continue; }
      if (zero) result += "零";
      if (!(power === 1 && n === 1 && !result)) result += digits[n];
      result += units[power];
      zero = false;
    }
    return result || "零";
  }
  function letterRule() {
    const level = Number($("headingLetterLevel").value);
    return $("headingNumbering").value === "preserve" || !level ? null : {level,format:$("headingLetterFormat").value};
  }
  function letterLabel(value, format) {
    const first = format.startsWith("upper") ? 65 : 97;
    let letters = "";
    while (value > 0) {
      value--;
      letters = String.fromCharCode(first + value % 26) + letters;
      value = Math.floor(value / 26);
    }
    if (format.endsWith("Dot")) return letters + ".";
    if (format.endsWith("Paren")) return letters + "）";
    if (format.endsWith("Wrapped")) return "（" + letters + "）";
    return letters;
  }
  function nextLabel(counters, level, mode, letter) {
    counters.length = Math.min(counters.length,level);
    // Word consumes the implicit parent counter when a list starts at a deeper level.
    while (counters.length < level - 1) counters.push(1);
    const value = (counters[level-1] || 0) + 1;
    counters[level-1] = value;
    if (letter && level === letter.level) return letterLabel(value,letter.format);
    if (mode === "chinese") {
      if (level === 1) return chineseNumber(value) + "、";
      if (level === 2) return "（" + chineseNumber(value) + "）";
      if (level === 3) return value + ".";
      if (level === 4) return "（" + value + "）";
    }
    return counters.join(".");
  }
  function formatRows(rows, mode, edits) {
    const counters = [];
    const result = new Map();
    const letter = letterRule();
    for (const m of rows) {
      const level = edits.get(String(m.id)) ?? m.level;
      const original = m.autoLabel ? m.autoLabel + " " + m.text : m.text;
      let output = original;
      if (level && m.editable !== false && mode !== "preserve") {
        const label = nextLabel(counters,level,mode,letter);
        const title = Array.from(m.text).slice(m.start || 0).join("").trimStart();
        output = label + " " + title;
      } else if (level === 0 && edits.has(String(m.id)) && m.generatedNumbering) {
        output = m.text;
      }
      result.set(String(m.id),{level,text:output,original});
    }
    return result;
  }
  function pending(m) { return m.confidence === "review" && !overrides.has(String(m.id)); }
  function showList(focusId) {
    const review = $("headingReview");
    if (review.hidden) return;
    const count = matches.filter(pending).length;
    $("headingReviewSummary").textContent = matches.length + " 处" + (count ? " · " + count + " 处待核对" : "");
    if (!review.open) return;
    const filter = $("reviewFilter");
    $("reviewFilterLabel").hidden = !count && !filter.checked;
    const rows = filter.checked ? matches.filter(pending) : matches;
    const pages = Math.max(1,Math.ceil(rows.length / pageSize));
    page = Math.max(0,Math.min(page,pages-1));
    const notice = $("headingReviewNotice");
    notice.textContent = !rows.length ? (filter.checked ? "待核对项已处理完毕。" : "未识别出候选标题。")
      : limited ? "这里列出前 " + matches.length + " 个候选段落。" : "";
    notice.hidden = !notice.textContent;
    const list = $("headingReviewList");
    const fragment = document.createDocumentFragment();
    for (const m of rows.slice(page * pageSize,(page + 1) * pageSize)) {
      const id = String(m.id), row = document.createElement("li");
      const output = outputs.get(id);
      const copy = document.createElement("div");
      const title = document.createElement("strong");
      title.textContent = output.original;
      const note = document.createElement("small");
      const status = pending(m) ? "待核对" : overrides.has(id) ? "已手动指定" : "";
      const numberInfo = m.nativeNumbering && !m.autoLabel ? "Word 自动编号" : "";
      const protectedInfo = m.editable === false ? "复杂内容沿用原编号" : "";
      note.textContent = [status,"识别为" + levels[m.level],m.reason,numberInfo,protectedInfo].filter(Boolean).join(" · ");
      note.classList.toggle("needs-review",pending(m));
      copy.append(title,note);
      if ($("headingNumbering").value !== "preserve" && output.level && m.editable !== false) {
        const normalized = document.createElement("span");
        normalized.className = "outline-export-text";
        normalized.textContent = "导出为　" + output.text;
        copy.append(normalized);
      }
      const select = document.createElement("select");
      select.dataset.headingId = id;
      select.setAttribute("aria-label","指定“" + title.textContent + "”的层级");
      select.add(new Option(m.manual ? "撤销补选" : "自动 · " + levels[m.level],"auto"));
      levels.forEach((label,level) => select.add(new Option(label,String(level))));
      select.value = overrides.has(id) ? String(overrides.get(id)) : "auto";
      select.disabled = m.editable === false;
      select.addEventListener("change",() => {
        if (m.manual && (select.value === "auto" || select.value === "0")) {
          overrides.delete(id);
          matches = matches.filter(item => item !== m);
        } else if (select.value === "auto") overrides.delete(id);
        else overrides.set(id,Number(select.value));
        refresh(id);
      });
      row.append(copy,select);
      fragment.append(row);
    }
    list.replaceChildren(fragment);
    $("reviewPaging").hidden = pages <= 1;
    $("reviewPage").textContent = "第 " + (page+1) + " / " + pages + " 页";
    $("reviewPrev").disabled = page === 0;
    $("reviewNext").disabled = page === pages-1;
    if (focusId) {
      const field = Array.from(list.querySelectorAll("select")).find(sel => sel.dataset.headingId === focusId);
      (field || filter).focus({preventScroll:true});
    }
  }
  function refresh(focusId) {
    $("headingLetterFields").hidden = $("headingNumbering").value === "preserve";
    $("headingLetterFormatField").hidden = !$("headingLetterLevel").value;
    outputs = formatRows(matches,$("headingNumbering").value,overrides);
    showList(focusId);
    onChange();
  }
  function renderBodyRows() {
    const query = $("bodyPickerSearch").value.trim().toLocaleLowerCase();
    const added = new Set(matches.filter(m => m.manual).map(m => String(m.id)));
    const rows = bodyRows.filter(m => !added.has(String(m.id)) && m.text.toLocaleLowerCase().includes(query));
    const pages = Math.max(1,Math.ceil(rows.length / 10));
    bodyPage = Math.min(bodyPage,pages-1);
    const visible = rows.slice(bodyPage*10,bodyPage*10+10);
    if (!visible.includes(selectedBody)) selectedBody = null;
    $("bodyPickerCount").textContent = rows.length ? rows.length + " 个可选段落" + (bodyLimited ? "（检索前 3000 个可补选段落）" : "") : "没有匹配的段落，可换一个关键词。";
    $("bodyPickerRows").replaceChildren();
    for (const m of visible) {
      const label = document.createElement("label"), radio = document.createElement("input");
      radio.type = "radio"; radio.name = "bodyParagraph"; radio.value = m.id; radio.checked = m === selectedBody;
      radio.addEventListener("change",() => { selectedBody = m; $("bodyPickerApply").disabled = false; });
      label.append(radio,document.createTextNode(m.text));
      $("bodyPickerRows").append(label);
    }
    $("bodyPickerPages").hidden = pages <= 1;
    $("bodyPickerPrev").disabled = bodyPage === 0;
    $("bodyPickerNext").disabled = bodyPage >= pages-1;
    $("bodyPickerPage").textContent = (bodyPage+1) + " / " + pages;
    $("bodyPickerScope").hidden = ScopeEditor.values().includes("headings");
    $("bodyPickerApply").disabled = !selectedBody;
  }
  function init(callback) {
    onChange = callback;
    levels.slice(1).forEach((label,i) => $("headingLetterLevel").add(new Option(label,String(i+1))));
    levels.slice(1).forEach((label,i) => $("bodyPickerLevel").add(new Option(label,String(i+1))));
    $("pickBodyHeading").addEventListener("click",() => {
      bodyPage = 0; selectedBody = null;
      $("bodyPickerSearch").value = "";
      const key = $("headingLevel").value;
      $("bodyPickerLevel").value = key.startsWith("h") ? key.slice(1) : "1";
      renderBodyRows(); $("bodyHeadingDialog").showModal(); $("bodyPickerSearch").focus();
    });
    $("closeBodyPicker").addEventListener("click",() => $("bodyHeadingDialog").close());
    $("bodyPickerSearch").addEventListener("input",() => { bodyPage=0; renderBodyRows(); });
    $("bodyPickerPrev").addEventListener("click",() => { bodyPage--; renderBodyRows(); });
    $("bodyPickerNext").addEventListener("click",() => { bodyPage++; renderBodyRows(); });
    $("bodyPickerApply").addEventListener("click",() => {
      if (!selectedBody) return;
      const m = {...selectedBody, level:0, start:0, reason:"从正文补选", manual:true};
      matches.push(m); matches.sort((a,b) => Number(a.id)-Number(b.id));
      overrides.set(String(m.id),Number($("bodyPickerLevel").value));
      $("reviewFilter").checked = false; page = Math.floor(matches.indexOf(m)/pageSize);
      $("bodyHeadingDialog").close();
      refresh(String(m.id));
    });
    $("headingNumbering").addEventListener("change",() => refresh());
    $("headingLetterLevel").addEventListener("change",() => refresh());
    $("headingLetterFormat").addEventListener("change",() => refresh());
    $("headingReview").addEventListener("toggle",() => showList());
    $("reviewFilter").addEventListener("change",() => { page = 0; showList(); });
    $("reviewPrev").addEventListener("click",() => {page--;showList();});
    $("reviewNext").addEventListener("click",() => {page++;showList();});
  }
  function setDocument(doc) {
    matches = Array.isArray(doc?.headingMatches) ? [...doc.headingMatches] : [];
    bodyRows = doc?.headingParagraphs || [];
    bodyLimited = Boolean(doc?.headingParagraphsLimited);
    $("pickBodyHeading").disabled = !bodyRows.length;
    overrides = new Map();
    page = 0;
    limited = Boolean(doc?.headingScanLimited);
    $("reviewFilter").checked = false;
    $("headingReview").hidden = !doc;
    $("headingReview").open = false;
    refresh();
  }
  function reset() {
    overrides.clear();
    matches = matches.filter(m => !m.manual);
    $("headingNumbering").value = "preserve";
    $("headingLetterLevel").value = "";
    $("headingLetterFormat").value = "lowerDot";
    refresh();
  }
  function preview(blocks,isDemo) {
    let results = outputs;
    if (isDemo) {
      const samples = blocks.flatMap((b,i) => {
        if (b.type !== "heading") return [];
        const prefix = b.text.match(/^(?:第[一二三四五六七八九十]+章|[一二三四五六七八九十]+、|（[一二三四五六七八九十A-Za-z]+）|[A-Za-z][.）)]|[A-Za-z](?=\s)|\d+\.)\s*/);
        return [{id:String(i),text:b.text,level:b.level || 1,start:prefix?.[0].length || 0}];
      });
      results = formatRows(samples,$("headingNumbering").value,new Map());
    }
    return blocks.map((b,i) => {
      const output = results.get(String(isDemo ? i : b.id));
      if (!output) return b;
      return {...b,text:output.text,level:output.level,type:output.level ? "heading" : "body"};
    });
  }
  function counts(doc) {
    if (!doc || !overrides.size) return doc;
    const headingLevels = {...doc.headingLevels};
    for (const m of matches) {
      const id = String(m.id);
      if (!overrides.has(id)) continue;
      if (m.level) headingLevels[m.level] = (headingLevels[m.level] || 0)-1;
      const resolved = overrides.get(id);
      if (resolved) headingLevels[resolved] = (headingLevels[resolved] || 0)+1;
    }
    return {...doc,headingLevels};
  }
  function values() {
    return {headingNumbering:$("headingNumbering").value,headingLetter:letterRule(),headingOverrides:Object.fromEntries(overrides)};
  }
  function specimen(title,level) {
    const mode = $("headingNumbering").value;
    if (!level || mode === "preserve") return title;
    const plain = title.replace(/^(?:[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）|\d+(?:\.\d+)*\.?)\s*/,"");
    return nextLabel([],level,mode,letterRule()) + " " + plain;
  }
  return {init,setDocument,reset,preview,counts,values,specimen};
})();
