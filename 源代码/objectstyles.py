"""Table and inline-picture rules for the local Word formatter."""

import re


ALIGNMENTS = ("preserve", "left", "center", "right")
TABLE_ORDERS = {
    "tbl": "tblPr tblGrid",
    "tr": "tblPrEx trPr",
    "tc": "tcPr",
    "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription tblPrChange",
    "trPr": "cnfStyle divId gridBefore gridAfter wBefore wAfter cantSplit trHeight tblHeader tblCellSpacing jc hidden ins del trPrChange",
    "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark headers cellIns cellDel cellMerge tcPrChange",
    "tblBorders": "top start left bottom end right insideH insideV",
    "tcBorders": "top start left bottom end right insideH insideV tl2br tr2bl",
}


def _number(options, key, default, low, high, label):
    value = options.get(key, default)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not low <= value <= high:
        raise ValueError(f"{label}须为 {low} 至 {high} 之间的数字。")
    return value


def _choice(options, key, default, choices, label):
    value = options.get(key, default)
    if value not in choices:
        raise ValueError(f"{label}选项无效。")
    return value


def _color(options, key, default):
    value = options.get(key, default)
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("表格颜色须使用六位 RGB 色值。")
    return value.upper()


def object_settings(options, base):
    table = options.get("tableStyle", {})
    image = options.get("imageStyle", {})
    if not isinstance(table, dict) or not isinstance(image, dict):
        raise ValueError("表格和图片样式的设置无效。")
    font = table.get("font", base["bodyFont"])
    if not isinstance(font, str) or not re.fullmatch(r"[^\x00-\x1f\ud800-\udfff\ufffe\uffff]{1,80}", font.strip()):
        raise ValueError("请输入有效的表格字体。")
    table_style = dict(
        mode=_choice(table, "mode", "preserve", ("preserve", "grid", "threeLine", "headerBand"), "表格样式"),
        font=font.strip(), size=_number(table, "size", min(12, base["fontSize"]), 6, 72, "表格字号"),
        align=_choice(table, "align", "preserve", ALIGNMENTS, "单元格对齐"),
        tableAlign=_choice(table, "tableAlign", "preserve", ALIGNMENTS, "表格对齐"),
        headerFill=_color(table, "headerFill", "#E8EDF3"),
        borderColor=_color(table, "borderColor", "#4A5058"),
        borderWidth=_number(table, "borderWidth", 0.75, .25, 3, "表格线宽"),
    )
    for key in ("header", "repeatHeader"):
        if key in table and not isinstance(table[key], bool):
            raise ValueError("表头开关的值无效。")
        # Old clients had no controls for header/repetition. Leave those flags intact.
        table_style[key] = table.get(key, True if "tableStyle" in options else None)
    image_style = dict(
        align=_choice(image, "align", "center", ALIGNMENTS, "图片对齐"),
        widthMode=_choice(image, "widthMode", "fit", ("fit", "original", "fixed"), "图片宽度模式"),
        widthCm=_number(image, "widthCm", 12, 1, 30, "图片宽度（厘米）"),
        border=_choice(image, "border", "preserve", ("preserve", "none", "thin"), "图片边框"),
        before=_number(image, "before", 3, 0, 96, "图片段前距（磅）"),
        after=_number(image, "after", 3, 0, 96, "图片段后距（磅）"),
    )
    return {"tableStyle": table_style, "imageStyle": image_style}


def _property_node(parent, name):
    """Insert a table property in schema order, including optional missing *Pr nodes."""
    import wordfmt as w
    found = w._child(parent, name)
    if found is not None:
        return found
    order = TABLE_ORDERS.get(parent.localName, "").split()
    later = order[order.index(name) + 1:] if name in order else []
    found = parent.ownerDocument.createElementNS(
        parent.namespaceURI, (parent.ownerDocument.documentElement.prefix or "w") + ":" + name)
    for sibling in w._children(parent):
        if sibling.namespaceURI == parent.namespaceURI and (sibling.localName in later or sibling.localName not in order):
            parent.insertBefore(found, sibling)
            break
    else:
        parent.appendChild(found)
    return found


def _remove(parent, names):
    import wordfmt as w
    if parent is not None:
        for child in list(w._children(parent)):
            if child.namespaceURI == parent.namespaceURI and child.localName in names:
                parent.removeChild(child).unlink()


def _border(borders, name, show, rule):
    import wordfmt as w
    attrs = {"val": "single", "sz": max(2, round(rule["borderWidth"] * 8)),
             "color": rule["borderColor"][1:], "space": 0} if show else {"val": "nil"}
    w._put(_property_node(borders, name), attrs)


def style_table(table, rows, rule):
    import wordfmt as w
    mode = rule["mode"]
    if mode == "preserve" and rule["tableAlign"] == "preserve" and rule["repeatHeader"] is None:
        return
    props = _property_node(table, "tblPr")
    if rule["tableAlign"] != "preserve" and w._child(props, "tblpPr") is None:
        w._put(_property_node(props, "jc"), {"val": rule["tableAlign"]})
    if mode != "preserve":
        # Direct cell overrides and conditional styles both outrank inherited borders.
        # Define table-level grid edges so Word respects horizontal and vertical merges.
        _remove(props, ("tblStyle", "tblBorders", "shd", "tblCellSpacing"))
        w._put(_property_node(props, "tblLook"), dict(val="0600", firstRow=0, lastRow=0,
                firstColumn=0, lastColumn=0, noHBand=1, noVBand=1))
        borders = _property_node(props, "tblBorders")
        sides = ("start", "end") if table.namespaceURI == w.STRICT_W else ("left", "right")
        for edge in ("top", sides[0], "bottom", sides[1], "insideH", "insideV"):
            _border(borders, edge, mode != "threeLine" or edge in ("top", "bottom"), rule)
    for index, row in enumerate(rows):
        first_header = index == 0 and rule["header"]
        row_props = w._child(row, "trPr")
        if rule["repeatHeader"] is not None and (index == 0 or w._child(row_props, "tblHeader") is not None):
            marker = _property_node(_property_node(row, "trPr"), "tblHeader")
            w._put(marker, {"val": int(bool(first_header and rule["repeatHeader"]))})
        if mode == "preserve":
            continue
        _remove(w._child(row, "tblPrEx"), ("tblBorders", "shd", "tblCellSpacing", "tblLook"))
        _remove(row_props, ("tblCellSpacing",))
        for cell in w._table_children(row, "tc"):
            cell_props = _property_node(cell, "tcPr")
            _remove(cell_props, ("tcBorders", "shd"))
            fill = rule["headerFill"][1:] if first_header and mode == "headerBand" else "FFFFFF"
            w._put(_property_node(cell_props, "shd"), {"val": "clear", "color": "auto", "fill": fill})
            if mode == "threeLine" and first_header and len(rows) > 1:
                _border(_property_node(cell_props, "tcBorders"), "bottom", True, rule)


def _luminance(rgb):
    values = [int(rgb[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(weight * v for weight, v in zip((.2126, .7152, .0722), linear))


def style_cell_text(p, rule, index, settings, shaded_cell, original_header=False):
    import wordfmt as w
    header = original_header if rule["header"] is None else index == 0 and rule["header"]
    keep_visual = rule["mode"] == "preserve"
    band = rule["mode"] == "headerBand" and header
    cell_options = dict(settings, bodyFont=rule["font"], cellSize=rule["size"])
    w._format_text(p, "cell", 0, cell_options, header, shaded_cell if keep_visual else band)
    props = w._ensure(p.node, "pPr")
    if rule["align"] != "preserve":
        w._property(props, "jc", val=rule["align"])
    if keep_visual:
        return
    # Explicit new fills can make old white text invisible, even with "keep colors".
    target = "FFFFFF" if band and _luminance(rule["headerFill"][1:]) < .179 else "000000"
    text_props = [w._ensure(props, "rPr")]
    text_props.extend(w._ensure(run, "rPr") for run in p.runs if w._child(run, "t") is not None)
    for run_props in text_props:
        if w._shaded(w._child(run_props, "shd")) or w._child(run_props, "highlight") is not None:
            continue
        val = w._attr(w._child(run_props, "color"), "val")
        if band or (re.fullmatch("[0-9a-fA-F]{6}", val) and _luminance(val) > .55):
            w._property(run_props, "color", val=target, themeColor=None, themeTint=None, themeShade=None)


def _direct(parent, name):
    if parent is not None:
        return next((n for n in parent.childNodes if n.nodeType == n.ELEMENT_NODE and n.localName == name), None)
    return None


def _picture_border(shape, graphic, mode):
    if mode == "preserve":
        return
    namespace = graphic.namespaceURI
    prefix = graphic.prefix or "a"
    doc = shape.ownerDocument
    def drawing_node(name):
        return doc.createElementNS(namespace, prefix + ":" + name)
    line = drawing_node("ln")
    if not graphic.prefix:
        line.setAttribute("xmlns:" + prefix, namespace)
    if mode == "thin":
        line.setAttribute("w", "9525")
        fill = drawing_node("solidFill")
        color = drawing_node("srgbClr")
        color.setAttribute("val", "65717A")
        fill.appendChild(color)
    else:
        fill = drawing_node("noFill")
    line.appendChild(fill)
    old = _direct(shape, "ln")
    if old is not None:
        shape.replaceChild(line, old).unlink()
        return
    for child in shape.childNodes:
        if child.nodeType == child.ELEMENT_NODE and child.localName in ("effectLst", "effectDag", "scene3d", "sp3d", "extLst"):
            shape.insertBefore(line, child)
            return
    shape.appendChild(line)


def style_images(p, available_twips, rule):
    """Style ordinary inline pictures. Drawing canvases, charts and anchors are separate objects."""
    import wordfmt as w
    if not p.inlines:
        return 0
    count = resized = 0
    for inline in p.inlines:
        graphic = _direct(inline, "graphic")
        pic = _direct(_direct(graphic, "graphicData"), "pic")
        extent = _direct(inline, "extent")
        shape = _direct(pic, "spPr")
        if shape is None or extent is None or not (pic.namespaceURI or "").endswith("/picture"):
            continue
        count += 1
        _picture_border(shape, graphic, rule["border"])
        width = w._number(extent.getAttribute("cx"), 0)
        height = w._number(extent.getAttribute("cy"), 0)
        if rule["widthMode"] == "original" or width <= 0 or height <= 0:
            continue
        desired = round(rule["widthCm"] * 360000) if rule["widthMode"] == "fixed" else width
        # Unmeasured cells can still be styled and downsized without expanding their grid.
        maximum = max(1, round(available_twips * 635)) if available_twips else width
        new_width = min(desired, maximum)
        if new_width == width:
            continue
        ratio = new_width / width
        extent.setAttribute("cx", str(new_width))
        extent.setAttribute("cy", str(max(1, round(height * ratio))))
        local_extent = _direct(_direct(shape, "xfrm"), "ext")
        if local_extent is not None:
            for dim in ("cx", "cy"):
                value = w._number(local_extent.getAttribute(dim), 0)
                if value > 0:
                    local_extent.setAttribute(dim, str(max(1, round(value * ratio))))
        resized += 1
    if count == len(p.inlines) and not p.text and not p.listed and not p.node.getElementsByTagNameNS("*", "anchor"):
        props = w._ensure(p.node, "pPr")
        if rule["align"] != "preserve":
            w._property(props, "jc", val=rule["align"])
            w._indent(props, 0)
        w._spacing(props, 1, round(rule["before"] * 20), round(rule["after"] * 20))
    return resized
