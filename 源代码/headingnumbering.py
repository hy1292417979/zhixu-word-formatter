"""Write Word-native multilevel numbers for the selected heading paragraphs."""

import posixpath
from urllib.parse import quote, unquote
from xml.dom import Node, minidom

import wordfmt as w


REL = "http://schemas.openxmlformats.org/package/2006/relationships"
REL_BASE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
STRICT_REL_BASE = "http://purl.oclc.org/ooxml/officeDocument/relationships/"
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"
XML = "http://www.w3.org/XML/1998/namespace"
MARKER = "Zhixu Heading Outline v1 "
LETTER_FORMS = {
    case + kind: ("lowerLetter" if case == "lower" else "upperLetter", pattern)
    for case in ("lower", "upper")
    for kind, pattern in (("Dot", "%s."), ("Paren", "%s）"), ("Wrapped", "（%s）"), ("Plain", "%s"))
}


def validated_letter(value):
    if value is None:
        return None
    if (not isinstance(value, dict) or type(value.get("level")) is not int
            or not 1 <= value["level"] <= 9 or not isinstance(value.get("format"), str)
            or value["format"] not in LETTER_FORMS):
        raise ValueError("请选择一至九级中的字母编号层级和有效的字母格式。")
    return {"level": value["level"], "format": value["format"]}


def _prefix_edit(p):
    """Return literal text/tab pieces to trim. None means leave this heading intact."""
    from headingmatch import prefix

    ns = p.namespaceURI
    props = w._child(p, "pPr")
    num = w._child(props, "numPr")
    if (w._child(props, "pPrChange") is not None or w._child(num, "numberingChange") is not None
            or w._child(num, "ins") is not None):
        return None
    parent = p
    while parent and parent.nodeType == Node.ELEMENT_NODE:
        if parent.localName in ("ins", "del", "moveFrom", "moveTo"):
            return None
        parent = parent.parentNode
    pieces = []
    offsets = []
    length = 0
    for child in w._children(p):
        if child.namespaceURI != ns:
            break
        if child.localName in ("pPr", "bookmarkStart", "bookmarkEnd", "proofErr",
                                "commentRangeStart", "commentRangeEnd"):
            if child.localName in ("bookmarkEnd", "commentRangeEnd"):
                offsets.append(length)
            continue
        if child.localName != "r":
            break
        blocked = False
        for token in w._children(child):
            if token.namespaceURI == ns and token.localName == "rPr":
                continue
            if token.namespaceURI == ns and token.localName in ("t", "tab"):
                value = w._string(token) if token.localName == "t" else "\t"
                if value:
                    pieces.append((token, value))
                    length += len(value)
            else:
                blocked = True
                break
        if blocked:
            break
    # Include field results and hyperlink text for identification, never in edits.
    parts = []
    for item in w._walk_words(p):
        if item.localName == "t":
            parts.append(w._string(item))
        elif item.localName in ("tab", "br"):
            parts.append("\t" if item.localName == "tab" else "\n")
    visible = "".join(parts)
    if not visible.strip():
        return None
    safe = "".join(value for _, value in pieces)
    match = prefix(visible)
    if match is None:
        return [] if safe.strip() else None
    remaining = match.end
    if (not 0 < remaining <= len(safe) or not visible[remaining:].strip()
            or any(0 < pos <= remaining for pos in offsets)):
        return None
    edits = []
    for token, value in pieces:
        if remaining <= 0:
            break
        consumed = min(remaining, len(value))
        edits.append((token, value[consumed:]))
        remaining -= consumed
    return edits


def can_number(node):
    return _prefix_edit(node) is not None


def _trim(edits):
    for token, text in edits:
        if token.localName == "tab":
            token.parentNode.removeChild(token).unlink()
        else:
            while token.firstChild:
                token.removeChild(token.firstChild).unlink()
            if text:
                token.appendChild(token.ownerDocument.createTextNode(text))
                if text != text.strip():
                    token.setAttributeNS(XML, "xml:space", "preserve")


def _element(parent, name, attrs=None, word=True):
    ns = parent.namespaceURI
    prefix = parent.prefix or ("w" if word else "")
    tag = prefix + ":" + name if prefix else name
    node = parent.ownerDocument.createElementNS(ns, tag)
    for key, val in (attrs or {}).items():
        if word:
            node.setAttributeNS(ns, prefix + ":" + key, str(val))
        else:
            node.setAttribute(key, val)
    parent.appendChild(node)
    return node


def _new_doc(ns, name, prefix=""):
    tag = prefix + ":" + name if prefix else name
    doc = minidom.getDOMImplementation().createDocument(ns, tag, None)
    doc.documentElement.setAttribute("xmlns:" + prefix if prefix else "xmlns", ns)
    return doc


def _serialize(doc):
    return doc.toxml(encoding="UTF-8")


def _free_id(values, start=1):
    while str(start) in values:
        start += 1
    return str(start)


def _get_part(source, main, ns, changed, role="numbering"):
    base = posixpath.dirname(main)
    rel_path = posixpath.join(base, "_rels", posixpath.basename(main) + ".rels")
    if rel_path in changed or rel_path in source.NameToInfo:
        rels = w._read_xml(changed[rel_path] if rel_path in changed else source.read(rel_path))
    else:
        rels = _new_doc(REL, "Relationships")
    try:
        root = rels.documentElement
        rels_list = list(w._children(root))
        part_rels = [node for node in rels_list if node.getAttribute("Type").endswith("/" + role)]
        if len(part_rels) > 1 or any(node.getAttribute("TargetMode") == "External" for node in part_rels):
            raise ValueError("文档的样式或编号关系有冲突，请先在 Word 中另存为新文件。")
        if part_rels:
            path = w._part(main, part_rels[0].getAttribute("Target"))
            if path.startswith(("../", "/")) or path not in source.NameToInfo:
                raise ValueError("原文档的样式或编号部件缺失，请用 Word 修复后再试。")
            return path, w._read_xml(source.read(path))
        filename = role + ".xml"
        i = 1
        while posixpath.join(base, filename) in source.NameToInfo or posixpath.join(base, filename) in changed:
            filename = f"{role}{i}.xml"
            i += 1
        ids = {node.getAttribute("Id") for node in rels_list}
        rel_id = "rId" + _free_id({v[3:] for v in ids if v.startswith("rId")})
        rel_type = STRICT_REL_BASE if ns == w.STRICT_W else REL_BASE
        _element(root, "Relationship", {"Type": rel_type + role, "Id": rel_id,
                                         "Target": filename}, word=False)
        changed[rel_path] = _serialize(rels)
        path = posixpath.join(base, filename)
    finally:
        rels.unlink()
    types = w._read_xml(changed["[Content_Types].xml"] if "[Content_Types].xml" in changed else source.read("[Content_Types].xml"))
    content_type = MIME if role == "numbering" else "application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"
    try:
        entry = next((node for node in w._children(types.documentElement)
                      if node.localName == "Override" and unquote(node.getAttribute("PartName")) == "/" + path), None)
        if entry is None:
            _element(types.documentElement, "Override", {"PartName": "/" + quote(path, safe="/"),
                                                         "ContentType": content_type}, word=False)
        else:
            entry.setAttribute("ContentType", content_type)
        changed["[Content_Types].xml"] = _serialize(types)
    finally:
        types.unlink()
    return path, _new_doc(ns, role, "w")


def _indentation(level, strict):
    # Align wrapped text just after a short heading number, with a shallow indent per level.
    return {"start" if strict else "left": 240 + 120 * (level - 1), "hanging": 240}


def _new_definition(root, mode, identity, marker, letter):
    abstract = _element(root, "abstractNum", {"abstractNumId": identity})
    next_num = next((n for n in w._children(root) if n.localName in ("num", "numIdMacAtCleanup")), None)
    if next_num is not None:
        root.insertBefore(abstract, next_num)
    _element(abstract, "multiLevelType", {"val": "multilevel"})
    _element(abstract, "name", {"val": marker})
    for index in range(9):
        level = index + 1
        node = _element(abstract, "lvl", {"ilvl": index})
        _element(node, "start", {"val": 1})
        fmt = "decimal"
        label = ".".join(f"%{i}" for i in range(1, level + 1))
        legal = False
        if letter and level == letter["level"]:
            fmt, pattern = LETTER_FORMS[letter["format"]]
            label = pattern % f"%{level}"
        elif mode == "chinese" and level <= 4:
            fmt = "chineseCounting" if level <= 2 else "decimal"
            label = ("%1、", "（%2）", "%3.", "（%4）")[index]
        else:
            # Composite decimal descendants display ordinal ancestors, even when
            # one of those parent labels uses letters or Chinese numerals.
            legal = mode == "chinese" or bool(letter and level > letter["level"])
        _element(node, "numFmt", {"val": fmt})
        if legal:
            _element(node, "isLgl", {"val": 1})
        _element(node, "suff", {"val": "space"})
        _element(node, "lvlText", {"val": label})
        _element(node, "lvlJc", {"val": "left"})
        props = _element(node, "pPr")
        _element(props, "ind", _indentation(level, root.namespaceURI == w.STRICT_W))


def _select_instance(root, mode, other_ids, letter):
    abstracts = [n for n in w._children(root) if n.localName == "abstractNum"]
    numbers = [n for n in w._children(root) if n.localName == "num"]
    owned = {w._attr(n, "abstractNumId") for n in abstracts
             if w._attr(w._child(n, "name"), "val").startswith(MARKER)}
    prior_ids = {w._attr(n, "numId") for n in numbers
                 if w._attr(w._child(n, "abstractNumId"), "val") in owned}
    marker = MARKER + mode
    if letter:
        marker += f" {letter['level']}-{letter['format']}"
    candidate = next((n for n in abstracts if w._attr(w._child(n, "name"), "val") == marker), None)
    if candidate is None:
        abstract_id = _free_id({w._attr(n, "abstractNumId") for n in abstracts}, 0)
        _new_definition(root, mode, abstract_id, marker, letter)
    else:
        abstract_id = w._attr(candidate, "abstractNumId")
        for n in numbers:
            key = w._attr(n, "numId")
            if (w._attr(w._child(n, "abstractNumId"), "val") == abstract_id and key not in other_ids
                    and w._child(n, "lvlOverride") is None):
                return key, prior_ids, False
    num_id = _free_id({w._attr(n, "numId") for n in numbers} | other_ids)
    instance = _element(root, "num", {"numId": num_id})
    end = w._child(root, "numIdMacAtCleanup")
    if end is not None:
        root.insertBefore(instance, end)
    _element(instance, "abstractNumId", {"val": abstract_id})
    return num_id, prior_ids, True


def suppress_generated_numbering(source, main_name, doc, nodes):
    """Turn off our own heading numbers on review rows explicitly reclassified as body."""
    targets = [(node, w._child(w._child(node, "pPr"), "numPr")) for node in nodes]
    targets = [(node, num) for node, num in targets if num is not None]
    if not targets:
        return 0
    path = w._target(w._relationships(source, source.NameToInfo, main_name), "numbering")
    if path not in source.NameToInfo:
        return 0
    numbering = w._read_xml(source.read(path))
    try:
        root = numbering.documentElement
        owned = {w._attr(n, "abstractNumId") for n in w._children(root)
                 if n.localName == "abstractNum" and w._attr(w._child(n, "name"), "val").startswith(MARKER)}
        ids = {w._attr(n, "numId") for n in w._children(root) if n.localName == "num"
               and w._attr(w._child(n, "abstractNumId"), "val") in owned}
        count = 0
        for node, num in targets:
            if (w._attr(w._child(num, "numId"), "val") in ids and w._child(num, "numberingChange") is None
                    and w._child(num, "ins") is None):
                level = w._child(num, "ilvl")
                if level is not None:
                    num.removeChild(level).unlink()
                w._property(num, "numId", val=0)
                count += 1
        return count
    finally:
        numbering.unlink()


def apply_numbering(source, main_name, doc, headings, mode, letter=None):
    if mode not in ("decimal", "chinese"):
        if mode in ("preserve", "keep"):
            return {}
        raise ValueError("请选择有效的标题编号方式。")
    letter = validated_letter(letter)
    plans = []
    for node, level in headings:
        if type(level) is not int or not 1 <= level <= 9:
            raise ValueError("标题编号的层级须在一至九级之间。")
        edits = _prefix_edit(node)
        if edits is not None:
            plans.append((node, level, edits))
    if not plans:
        return {}
    ns = doc.documentElement.namespaceURI
    if not doc.documentElement.prefix and doc.documentElement.getAttribute("xmlns:w") != ns:
        doc.documentElement.setAttribute("xmlns:w", ns)
    changed = {}
    path, numbering = _get_part(source, main_name, ns, changed)
    try:
        root = numbering.documentElement
        if root.localName != "numbering" or root.namespaceURI != ns:
            raise ValueError("原文档的编号定义无效，请先用 Word 修复编号。")
        if not root.prefix and root.getAttribute("xmlns:w") != ns:
            root.setAttribute("xmlns:w", ns)
        selected = {node for node, _, _ in plans}
        other_ids = {w._attr(n, "val") for n in doc.getElementsByTagNameNS(ns, "numId")
                     if n.parentNode.parentNode.parentNode not in selected}
        num_id, prior_ids, updated = _select_instance(root, mode, other_ids, letter)
        if updated:
            changed[path] = _serialize(numbering)
        for node, level, edits in plans:
            ppr = w._ensure(node, "pPr")
            num = w._ensure(ppr, "numPr")
            if w._attr(w._child(num, "numId"), "val") not in prior_ids:
                _trim(edits)
            for tag in ("ilvl", "numId"):
                prev = w._child(num, tag)
                if prev is not None:
                    num.removeChild(prev).unlink()
            _element(num, "ilvl", {"val": level - 1})
            _element(num, "numId", {"val": num_id})
            ind = w._ensure(ppr, "ind")
            w._put(ind, {key: None for key in ("firstLine", "firstLineChars", "hangingChars", "leftChars",
                                               "startChars", "start", "left")})
            w._put(ind, _indentation(level, ns == w.STRICT_W))
        return changed
    finally:
        numbering.unlink()
