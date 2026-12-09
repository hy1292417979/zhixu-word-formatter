"""Heading and caption formatting without replacing Word runs or field codes."""

from collections import defaultdict
import math
import re


FIGURE = "figureCaption"
TABLE = "tableCaption"
LABEL = {FIGURE: "图", TABLE: "表"}
KEYS = ("title", *(f"h{i}" for i in range(1, 10)), FIGURE, TABLE)
NUMBER = r"(?:[A-Z][.－-]?)?[0-9０-９一二三四五六七八九十百]+(?:[.－-][0-9０-９]+)*"
LABELED = re.compile(rf"^(附?[图表]|fig(?:ure)?\.?|table)\s*({NUMBER})(.*)$", re.I)
SEQ = re.compile(r'\bSEQ\s+"?(图|表|figure|table)(?=["\s\\]|$)', re.I)
PROSE = re.compile(r"^(?:所示|显示|说明了|表明|中所|中的|给出|所列|列出了|展示了|中，|为本|是本)")


def _group(raw, key):
    value = raw.get(key, {})
    if not isinstance(value, dict):
        raise ValueError("标题或题注的设置格式有误。")
    return value


def _measure(rule, key, low, high):
    value = rule[key]
    if (type(value) not in (float, int) or not low <= value <= high
            or not math.isfinite(value)):
        raise ValueError(f"标题和题注的字号、段距需在 {low} 到 {high} 磅内。")


def options(raw, base):
    custom = _group(raw, "textStyles")
    result = {}
    size = base["fontSize"]
    for key in KEYS:
        align, bold, font = "left", True, base["headingFont"]
        if key.startswith("h"):
            level = int(key[1:])
            extra = (4 if base["preset"] == "report" else 2) if level == 1 else (
                (2 if base["preset"] == "report" else 1) if level == 2 else 0)
            points = size + extra
            before = [12, 9, 6, 6, 3, 3, 3, 3, 3][level - 1]
            after = [6, 4, 3, 3, 3, 3, 3, 3, 3][level - 1]
        elif key == "title":
            points, align, before, after = size + 6, "center", 6, 12
        else:
            points, align, bold, font = 10.5, "center", False, "宋体"
            before, after = (6, 3) if key == TABLE else (3, 6)
        rule = dict(font=font, size=points, bold=bold, align=align, before=before, after=after)
        supplied = _group(custom, key)
        rule.update({k: supplied[k] for k in rule if k in supplied})
        if (not isinstance(rule["font"], str) or not re.fullmatch(
                r"[^\x00-\x1f\ud800-\udfff\ufffe\uffff]{1,80}", rule["font"].strip())):
            raise ValueError("标题或题注需要有效的字体名称。")
        rule["font"] = rule["font"].strip()
        if rule["align"] not in ("left", "center", "right", "both") or type(rule["bold"]) is not bool:
            raise ValueError("标题或题注的对齐方式、字重有误。")
        for prop, low, high in (("size", 6, 96), ("before", 0, 144), ("after", 0, 144)):
            _measure(rule, prop, low, high)
        result[key] = rule
    captions = dict(tablePosition="keep", figurePosition="keep", addTableCaptions=False, addFigureCaptions=False)
    overrides = _group(raw, "captionOptions")
    for key in captions:
        if key in overrides:
            captions[key] = overrides[key]
        if key.endswith("Position") and captions[key] not in ("above", "below", "keep"):
            raise ValueError("图名或表名的位置无效。")
        if key.startswith("add") and type(captions[key]) is not bool:
            raise ValueError("补充题注的开关无效。")
    return {"textStyles": result, "captionOptions": captions}


def apply_style(p, key, settings):
    import wordfmt as w
    rule = settings["textStyles"][key]
    props = w._ensure(p.node, "pPr")
    w._property(props, "jc", val=rule["align"])
    w._spacing(props, settings["lineSpacing"] if key not in LABEL else 1.15,
               round(rule["before"] * 20), round(rule["after"] * 20))
    if not p.listed:
        w._indent(props, 0)
    if key not in LABEL:
        w._property(props, "keepNext", val="1")
        if key.startswith("h"):
            w._property(props, "outlineLvl", val=int(key[1:]) - 1)
    black = (settings["normalizeColor"] and not p.link_field
             and not any(w._shaded(w._child(v, "shd")) for v in p.properties))
    w._new_font(w._ensure(props, "rPr"), rule["font"], rule["size"], rule["bold"], black)
    for run in p.runs:
        if w._child(run, "t") is None:
            continue
        run_props = w._child(run, "rPr")
        if w._child(run_props, "vertAlign") is not None:
            continue
        fonts = w._child(run_props, "rFonts")
        if any(re.search(r"symbol|wingdings|webdings|cambria math", w._attr(fonts, k), re.I)
               for k in ("ascii", "hAnsi", "eastAsia")):
            continue
        color = black and not w._is_hyperlink(run) and not w._shaded(w._child(run_props, "shd"))
        w._new_font(w._ensure(run, "rPr"), rule["font"], rule["size"], rule["bold"], color)


def _kind(label):
    return TABLE if label.casefold() in ("表", "附表", "table") else FIGURE


def _caption(p):
    import wordfmt as w
    if p.toc or p.has_graphic or w._protected_front_matter(p.node):
        return None
    if any(s.startswith(("toc", "目录")) for s in p.names):
        return None
    instr = "".join(w._string(it) for it in p.node.getElementsByTagNameNS(p.node.namespaceURI, "instrText"))
    simple = p.node.getElementsByTagNameNS(p.node.namespaceURI, "fldSimple")
    instr += " " + " ".join(w._attr(it, "instr") for it in simple)
    seq = SEQ.search(instr)
    if seq:
        return _kind(seq.group(1))
    if any(any(k in s for k in ("表名", "表题", "表注标题", "tablecaption")) for s in p.names):
        return TABLE
    if any(any(k in s for k in ("图名", "图题", "figurecaption")) for s in p.names):
        return FIGURE
    generic = any("caption" in s or "题注" in s for s in p.names)
    if (not generic and (p.listed or p.effective("outlineLvl") in tuple(map(str, range(9)))
                         or any(w._named_level(s) for s in p.names))):
        return None
    m = LABELED.match(p.text)
    if m and (generic or (len(p.text) <= 100 and not PROSE.match(m.group(3).strip())
                          and not re.search(r"[。；！？]\s*$", p.text))):
        return _kind(m.group(1))
    named = re.match(r"^(图名|图题|表名|表题)\s*[：:]", p.text)
    if named:
        return FIGURE if named.group(1)[0] == "图" else TABLE
    # An unnumbered standalone exhibit name needs a neighboring object to confirm
    # its role. Keep prose references and actual heading paragraphs out of this path.
    if (len(p.text) <= 40 and not re.search(r"[，,。；;：:！？!?]", p.text)
            and (p.align == "center" or not p.align)):
        if re.search(r"(?:统计表|对照表|明细表|进度表|一览表|汇总表|参数表|清单表)$", p.text):
            return "candidateTable"
        if re.search(r"(?:流程图|示意图|布置图|结构图|趋势图|统计图|平面图|效果图)$", p.text):
            return "candidateFigure"
    return "generic" if generic else None


def _new_caption(body, text, styles):
    import wordfmt as w
    doc = body.ownerDocument
    p = doc.createElementNS(body.namespaceURI, (doc.documentElement.prefix or "w") + ":p")
    style = next((sid for sid, (name, _, _) in styles.items()
                  if name.casefold() in ("caption", "题注")), None)
    if style:
        w._property(w._ensure(p, "pPr"), "pStyle", val=style)
    w._ensure(w._ensure(p, "r"), "t").appendChild(doc.createTextNode(text))
    return p


def prepare_captions(body, styles, settings):
    import wordfmt as w
    by_kind = defaultdict(set)
    roles, objects, empty, unsafe, stack = {}, {}, set(), set(), []
    blocks = list(w._blocks(body))
    # Only cross ordinary empty paragraphs. Bookmarks, sections, fields and revisions
    # can span multiple paragraphs and must keep their original boundaries.
    for i, block in enumerate(blocks):
        if w._protected_front_matter(block):
            continue
        if block.localName == "tbl":
            if block.parentNode is body and not stack and w._child(w._child(block, "tblPr"), "tblpPr") is None:
                objects[i] = TABLE
            continue
        in_field = bool(stack)
        p = w.Paragraph(block, styles, stack)
        kind = _caption(p)
        if kind:
            roles[i] = kind
            number = LABELED.match(p.text)
            if number and number.group(2).isdecimal() and len(number.group(2)) < 10:
                by_kind[_kind(number.group(1))].add(int(number.group(2)))
        if (not p.text and not p.has_graphic and not p.page_break and not in_field and not stack
                and all(c.localName == "pPr" for c in w._children(block))):
            empty.add(i)
        if (block.parentNode is body and len(p.inlines) == 1 and p.images == 1 and not p.text
                and not p.page_break and not in_field and not stack
                and not block.getElementsByTagNameNS("*", "anchor")):
            objects[i] = FIGURE
        if (p.toc or p.page_break or in_field or stack or block.parentNode is not body
                or any(el.localName in ("bookmarkStart", "bookmarkEnd", "commentRangeStart",
                                        "commentRangeEnd", "permStart", "permEnd", "ins", "del",
                                        "moveFrom", "moveTo", "fldChar", "fldSimple", "pPrChange")
                       for el in block.getElementsByTagNameNS("*", "*"))):
            unsafe.add(i)
    def neighbor(i, step):
        j = i + step
        while j in empty and abs(j - i) <= 2:
            j += step
        if 0 <= j < len(blocks) and blocks[i].parentNode is blocks[j].parentNode:
            return j
        return None

    assigned, taken = {}, set()
    # First match conventional pairs across the whole document so an object does not
    # steal the caption of an adjacent same-kind object lacking its own caption.
    for preferred in (True, False):
        for i, kind in objects.items():
            if i in assigned:
                continue
            step = -1 if kind == TABLE else 1
            j = neighbor(i, step if preferred else -step)
            candidate = "candidateTable" if kind == TABLE else "candidateFigure"
            if j is not None and j not in taken and roles.get(j) in (kind, "generic", candidate):
                roles[j] = kind
                assigned[i] = j
                taken.add(j)

    captions = {blocks[i]: k for i, k in roles.items() if k in LABEL}
    stats = dict(addedTableCaptions=0, addedFigureCaptions=0, movedCaptions=0)
    if not settings:
        return captions, stats
    counts = {FIGURE: 1, TABLE: 1}
    config = settings["captionOptions"]
    for i, kind in objects.items():
        if kind not in settings["scope"]:
            continue
        obj = blocks[i]
        label = "Figure" if kind == FIGURE else "Table"
        position = config[label.lower() + "Position"]
        j = assigned.get(i)
        if j is None:
            if not config["add" + label + "Captions"] or i in unsafe:
                continue
            while counts[kind] in by_kind[kind]:
                counts[kind] += 1
            cap = _new_caption(body, f"{LABEL[kind]} {counts[kind]}", styles)
            counts[kind] += 1
            captions[cap] = kind
            stats["added" + label + "Captions"] += 1
            above = position == "above" or (position == "keep" and kind == TABLE)
        else:
            cap = blocks[j]
            above = (j < i) if position == "keep" else position == "above"
            if above == (j < i) or j in unsafe or i in unsafe:
                above = j < i
                if j not in unsafe:
                    w._property(w._ensure(cap, "pPr"), "keepNext", val=int(above))
                if kind == FIGURE and settings["adjustImages"] and i not in unsafe:
                    w._property(w._ensure(obj, "pPr"), "keepNext", val=int(not above))
                continue
            stats["movedCaptions"] += 1
        if above:
            body.insertBefore(cap, obj)
        elif obj.nextSibling:
            body.insertBefore(cap, obj.nextSibling)
        else:
            body.appendChild(cap)
        w._property(w._ensure(cap, "pPr"), "keepNext", val=int(above))
        if kind == FIGURE and settings["adjustImages"]:
            w._property(w._ensure(obj, "pPr"), "keepNext", val=int(not above))
    return captions, stats
