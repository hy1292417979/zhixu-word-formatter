"""Local .docx inspection and formatting, using the Python standard library."""

from __future__ import annotations

import base64
import math
import posixpath
import re
import objectstyles
import textstyles
import headingmatch
import headingnumbering
import plainheadings
from contextlib import contextmanager
from io import BytesIO
from urllib.parse import unquote
from xml.dom import Node, minidom
from xml.parsers import expat
from zipfile import BadZipFile, ZipFile
from zlib import error as ZlibError


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STRICT_W = "http://purl.oclc.org/ooxml/wordprocessingml/main"
WORD_TYPES = {W, STRICT_W}
CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
FORMAT_SCOPE = ("body", "title", "headings", "tableCaption", "figureCaption", "tables", "images", "margins")
PRESETS = {
    "official": dict(bodyFont="仿宋", headingFont="黑体", fontSize=16,
                     margins=(2098, 1984, 1587, 1474)),
    "bid": dict(bodyFont="宋体", headingFont="黑体", fontSize=12,
                margins=(1440, 1440, 1701, 1417)),
    "report": dict(bodyFont="宋体", headingFont="黑体", fontSize=12,
                   margins=(1440, 1440, 1440, 1440)),
}


def _read_xml(data):
    # A fast bounded pass avoids constructing a DOM for pathological packages.
    if len(data) > 24 * 1024 * 1024:
        raise ValueError("该文档的 XML 部件过大，请拆分文档后重试。")
    parser = expat.ParserCreate()
    depth = count = 0

    def start(_name, _attributes):
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > 128 or count > 350_000:
            raise ValueError("文档结构过于复杂，请拆分后重试。")

    def end(_name):
        nonlocal depth
        depth -= 1

    def reject_dtd(*_args):
        raise ValueError("该文件的 XML 含有不支持的文档类型声明。")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = reject_dtd
    parser.Parse(data, True)
    return minidom.parseString(data)


def _part(source, target):
    path = unquote(target)
    if path.startswith("/"):
        return posixpath.normpath(path.lstrip("/"))
    return posixpath.normpath(posixpath.join(posixpath.dirname(source), path))


def _relationships(archive, names, source):
    name = posixpath.join(posixpath.dirname(source), "_rels", posixpath.basename(source) + ".rels")
    if name not in names:
        return []
    rels = _read_xml(archive.read(name))
    try:
        return [(rel.getAttribute("Type").rsplit("/", 1)[-1], rel.getAttribute("Id"),
                 _part(source, rel.getAttribute("Target")))
                for rel in rels.documentElement.childNodes if rel.nodeType == Node.ELEMENT_NODE
                and rel.localName == "Relationship" and rel.getAttribute("TargetMode") != "External"]
    finally:
        rels.unlink()


def _target(relations, role):
    return next((target for kind, _, target in relations if kind == role), "")


def _picture_reader(archive, relations):
    images = {rel_id: name for kind, rel_id, name in relations if kind == "image"}
    remaining = 3 * 1024 * 1024

    def picture(rel_id):
        nonlocal remaining
        name = images.get(rel_id)
        if not name or name not in archive.NameToInfo:
            return None
        size = archive.getinfo(name).file_size
        # Budget the returned base64 text itself, including repeated occurrences.
        cost = 4 * ((size + 2) // 3) + 32
        if not size or size > 1024 * 1024 or cost > remaining:
            return None
        data = archive.read(name)
        if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR":
            mime = "png"
        elif data.startswith(b"\xff\xd8\xff"):
            mime = "jpeg"
        elif data.startswith((b"GIF87a", b"GIF89a")):
            mime = "gif"
        else:
            return None
        remaining -= cost
        return "data:image/" + mime + ";base64," + base64.b64encode(data).decode("ascii")

    return picture


@contextmanager
def _package(data):
    if not isinstance(data, (bytes, bytearray)) or len(data) > 100 * 1024 * 1024:
        raise ValueError("请选择不超过 100 MB 的 .docx 文件。")
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if (len(entries) > 8192 or len(names) != len(entries)
                    or sum(entry.file_size for entry in entries) > 320 * 1024 * 1024
                    or any(entry.file_size > 120 * 1024 * 1024 for entry in entries)):
                raise ValueError("文档内部大小或文件数量超过处理限额。")
            if any(entry.flag_bits & 1 for entry in entries):
                raise ValueError("请先在 Word 中打开文件并另存为无密码的 .docx 副本。")
            if "[Content_Types].xml" not in names:
                raise ValueError("无法识别 Word 文档，请用 Word 另存为 .docx 后重试。")
            main_name = _target(_relationships(archive, names, ""), "officeDocument")
            types_doc = _read_xml(archive.read("[Content_Types].xml"))
            supported = any(
                node.nodeType == Node.ELEMENT_NODE and node.localName == "Override"
                and unquote(node.getAttribute("PartName")) == "/" + main_name
                and node.getAttribute("ContentType") == CONTENT_TYPE
                for node in types_doc.documentElement.childNodes
            )
            types_doc.unlink()
            if not supported or main_name not in names:
                raise ValueError("请选择标准 .docx 文档。旧版 .doc 和含宏文档可先另存为 .docx。")
            doc = _read_xml(archive.read(main_name))
            try:
                root = doc.documentElement
                if root.namespaceURI not in WORD_TYPES or root.localName != "document":
                    raise ValueError("Word 文档的正文结构无效。")
                relations = _relationships(archive, names, main_name)
                styles_name = _target(relations, "styles")
                num_name = _target(relations, "numbering")
                numbering_data = archive.read(num_name) if num_name in names else None
                styles = _read_xml(archive.read(styles_name)) if styles_name in names else None
                try:
                    yield archive, main_name, doc, styles, _picture_reader(archive, relations), numbering_data
                finally:
                    if styles:
                        styles.unlink()
            finally:
                doc.unlink()
    except (BadZipFile, EOFError, KeyError, expat.ExpatError, ZlibError, NotImplementedError) as exc:
        raise ValueError("文档未能完整读取，请用 Word 打开并另存为 .docx 后重试。") from exc


def _children(node):
    return (child for child in node.childNodes if child.nodeType == Node.ELEMENT_NODE)


def _child(node, name):
    if node is not None:
        return next((c for c in _children(node) if c.namespaceURI == node.namespaceURI
                     and c.localName == name), None)
    return None


def _attr(node, name, default=""):
    if node is not None:
        return node.getAttributeNS(node.namespaceURI, name) or default
    return default


def _number(value, fallback):
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


# Direct formatting children occur in a defined sequence in WordprocessingML.
P_ORDER = "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange".split()
R_ORDER = "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange".split()
SECT_ORDER = "headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings sectPrChange".split()
ORDERS = {"p": ["pPr"], "r": ["rPr"], "pPr": P_ORDER, "rPr": R_ORDER,
          "sectPr": SECT_ORDER}


def _ensure(parent, name):
    existing = _child(parent, name)
    if existing is not None:
        return existing
    doc = parent.ownerDocument
    prefix = doc.documentElement.prefix or "w"
    node = doc.createElementNS(parent.namespaceURI, prefix + ":" + name)
    order = ORDERS.get(parent.localName, [])
    rank = order.index(name) if name in order else len(order)
    for other in _children(parent):
        if other.namespaceURI != parent.namespaceURI:
            continue
        other_rank = order.index(other.localName) if other.localName in order else len(order)
        if other_rank > rank:
            parent.insertBefore(node, other)
            return node
    parent.appendChild(node)
    return node


def _put(node, attrs):
    ns = node.namespaceURI
    prefix = node.ownerDocument.documentElement.prefix or "w"
    for name, value in attrs.items():
        if value is None:
            if node.hasAttributeNS(ns, name):
                node.removeAttributeNS(ns, name)
        else:
            node.setAttributeNS(ns, prefix + ":" + name, str(value))


def _property(parent, name, **attrs):
    _put(_ensure(parent, name), attrs)


def _settings(opts):
    if not isinstance(opts, dict):
        raise ValueError("排版参数无效。")
    preset = opts.get("preset", "official")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError("请选择公文、投标或报告模板。")
    result = dict(PRESETS[preset], lineSpacing=1.5, lineSpacingPt=None, firstLineIndent=2,
                  adjustTables=True, adjustImages=True, adjustMargins=True, normalizeColor=True, preset=preset)
    for key in ("bodyFont", "headingFont"):
        value = opts.get(key, result[key])
        if not isinstance(value, str) or not re.fullmatch(r"[^\x00-\x1f\ud800-\udfff\ufffe\uffff]{1,80}", value.strip()):
            raise ValueError("请填写有效的字体名称。")
        result[key] = value.strip()
    for key, low, high in (("fontSize", 6, 72), ("lineSpacing", 0.75, 5), ("firstLineIndent", 0, 8)):
        try:
            value = float(opts.get(key, result[key]))
        except (TypeError, ValueError):
            raise ValueError("字号、行距和缩进须为有效数字。") from None
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError("字号、行距或缩进超出可用范围。")
        result[key] = value
    fixed = opts.get("lineSpacingPt")
    if fixed is not None:
        try:
            fixed = float(fixed)
        except (TypeError, ValueError):
            raise ValueError("固定行距须为 10 到 72 磅之间的数字。") from None
        if not math.isfinite(fixed) or not 10 <= fixed <= 72:
            raise ValueError("固定行距须为 10 到 72 磅之间的数字。")
        result["lineSpacingPt"] = fixed
    for key in ("adjustTables", "adjustImages", "adjustMargins", "normalizeColor"):
        value = opts.get(key, result[key])
        if not isinstance(value, bool):
            raise ValueError("排版开关的值无效。")
        result[key] = value
    result.update(textstyles.options(opts, result))
    result.update(objectstyles.object_settings(opts, result))
    mode = opts.get("headingNumbering", "preserve")
    if mode not in ("preserve", "decimal", "chinese"):
        raise ValueError("请选择有效的标题编号方式。")
    letter = opts.get("headingLetter")
    if letter is not None:
        formats = ("lowerDot", "lowerParen", "lowerWrapped", "lowerPlain",
                   "upperDot", "upperParen", "upperWrapped", "upperPlain")
        if (not isinstance(letter, dict) or type(letter.get("level")) is not int
                or not 1 <= letter["level"] <= 9 or letter.get("format") not in formats):
            raise ValueError("请选择有效的字母编号层级和格式。")
        letter = {"level": letter["level"], "format": letter["format"]}
    overrides = opts.get("headingOverrides", {})
    if not isinstance(overrides, dict) or len(overrides) > 10000 or any(
        not isinstance(key, str) or not re.fullmatch(r"[0-9]{1,7}", key)
        or type(level) is not int or not 0 <= level <= 9
        for key, level in overrides.items()
    ):
        raise ValueError("标题层级设置无效，请重新打开文档。")
    result.update(headingNumbering=mode, headingOverrides=overrides, headingLetter=letter)
    scope = opts.get("scope", list(FORMAT_SCOPE))
    if not isinstance(scope, list) or not scope or any(key not in FORMAT_SCOPE for key in scope):
        raise ValueError("请至少选择一项有效的处理范围。")
    result["scope"] = [key for key in FORMAT_SCOPE if key in scope]
    for group, flag in (("tables", "adjustTables"), ("images", "adjustImages"), ("margins", "adjustMargins")):
        result[flag] = result[flag] and group in scope
    if "headings" not in scope:
        result.update(headingNumbering="preserve", headingOverrides={}, headingLetter=None)
    return result


def editor_presets():
    """Expose the actual export rules to the editor."""
    return {
        preset: _settings({"preset": preset, "tableStyle": {
            "mode": "threeLine" if preset == "report" else "grid",
            "header": True, "repeatHeader": True,
        }})
        for preset in PRESETS
    }


def _style_map(styles):
    result = {}
    if styles is None:
        return result
    for item in _children(styles.documentElement):
        if item.localName == "style" and _attr(item, "type") == "paragraph":
            result[_attr(item, "styleId")] = (
                _attr(_child(item, "name"), "val"),
                _attr(_child(item, "basedOn"), "val"),
                _child(item, "pPr")
            )
    return result


def _shaded(shading):
    fill = _attr(shading, "fill")
    if re.fullmatch("[a-fA-F0-9]{6}", fill):
        red, green, blue = (int(fill[i:i + 2], 16) for i in (0, 2, 4))
        return (0.2126 * red + 0.7152 * green + 0.0722 * blue) < 150
    return bool(_attr(shading, "themeFill")) or _attr(shading, "val") == "solid"


def _shaded_table_styles(styles):
    if styles is None:
        return set()
    shaded = set()
    bases = {}
    for style in _children(styles.documentElement):
        if _attr(style, "type") != "table":
            continue
        identity = _attr(style, "styleId")
        bases[identity] = _attr(_child(style, "basedOn"), "val")
        if any(_shaded(s) for s in style.getElementsByTagNameNS(style.namespaceURI, "shd")):
            shaded.add(identity)
    # Include custom styles derived from a shaded table design.
    for identity, base in bases.items():
        visited = set()
        while base and base not in visited:
            if base in shaded:
                shaded.add(identity)
                break
            visited.add(base)
            base = bases.get(base)
    return shaded


def _walk_words(parent):
    """Walk editable inline content; drawings, deleted runs, and nested stories stay opaque."""
    for node in _children(parent):
        if (node.localName == "AlternateContent"
                and node.namespaceURI == "http://schemas.openxmlformats.org/markup-compatibility/2006"):
            yield node
            continue
        if node.namespaceURI not in WORD_TYPES:
            continue
        yield node
        if node.localName in {"r", "hyperlink", "ins", "moveTo", "smartTag", "sdt",
                              "sdtContent", "customXml", "fldSimple", "dir", "bdo"}:
            yield from _walk_words(node)


def _string(node):
    return "".join(n.data for n in node.childNodes if n.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE))


def _picture_ids(holder):
    # The same picture may appear in both branches of mc:AlternateContent.
    modern = [el for el in holder.getElementsByTagNameNS("*", "blip")
              if (el.namespaceURI or "").endswith("drawingml/2006/main")
              or (el.namespaceURI or "").endswith("drawingml/main")]
    legacy = holder.getElementsByTagNameNS("urn:schemas-microsoft-com:vml", "imagedata")
    return [next((attr.value for attr in image.attributes.values()
                  if attr.localName in ("embed", "id")
                  and (attr.namespaceURI or "").endswith("/relationships")), "")
            for image in modern or legacy]


NUM = "一二三四五六七八九十百千万零〇两0-9"
HEADING_PATTERNS = (
    (re.compile(rf"^(?:第[{NUM}]+(?:章|篇|部分)|附录\s*[A-Z0-9一二三四五六七八九十]+(?:\s|[　、：:]|$))"), 1),
    (re.compile(rf"^[一二三四五六七八九十百]+[、．.]"), 1),
    (re.compile(r"^[（(][一二三四五六七八九十百]+[)）]"), 2),
    (re.compile(r"^\d+(?:[.．]\d+){1,8}(?:[、.．\s]|(?=[\u3400-\u9fff]))"), 2),
    (re.compile(r"^\d{1,2}[、.．]\s*(?=[^\d\s])"), 3),
    (re.compile(rf"^第[{NUM}]+节"), 2),
    (re.compile(r"^[（(]\d{1,2}[)）]"), 4),
    (re.compile(r"^\d{1,2}\s+(?=[\u3400-\u9fffA-Za-z])"), 1),
)
CAPTION_RE = re.compile(r"^(?:附?[图表]|Figure|Table)\s*[A-Z]?\s*[\d一二三四五六七八九十]+(?:\s*[-－.．]\s*\d+)*(?:\s|[、：:]|$)", re.I)
META_RE = re.compile(r"^(?:(?:编制|审核|批准|投标|招标|采购|建设|项目|编写|编制日期|日期|单位|法定代表人|联系人)(?:单位|人|名称|编号)?\s*[：:]|[〇零一二三四五六七八九十\d]{4}\s*年\s*[\d一二三四五六七八九十]+\s*月)")


def _named_level(name):
    match = re.fullmatch(r"(?:heading|标题)([1-9])", name)
    if match:
        return int(match.group(1))
    numerals = "一二三四五六七八九"
    match = re.fullmatch(rf"(?:([{numerals}])级标题|标题([{numerals}]))", name)
    if match:
        return numerals.index(match.group(1) or match.group(2)) + 1
    return 0


def _heading_style_ids(styles):
    """Choose actual heading style IDs for unstyled, manually numbered headings."""
    found = {}
    for identity, (name, _, _) in styles.items():
        level = _named_level(name.casefold().replace(" ", ""))
        if not level or level in found:
            continue
        chain = set()
        base = identity
        while base in styles and base not in chain:
            chain.add(base)
            _, base, props = styles[base]
            if _child(props, "numPr") is not None:
                break
        else:
            found[level] = identity
    return found


def _decimal_chapters(blocks):
    """Use observed 2.1-style subheads to distinguish '2.' chapters from Chinese third-level heads."""
    chapters = set()
    for block in blocks:
        if block.localName != "p":
            continue
        parts = block.getElementsByTagNameNS(block.namespaceURI, "t")
        prefix = "".join(_string(part) for part in parts[:4]).lstrip().translate(headingmatch.WIDTH_MAP)
        if len(prefix) > 60 or re.search(r"[。；;！？!?]", prefix):
            continue
        match = re.match(r"^(\d{1,2})[.．]\d+(?:[.．\s]|(?=[\u3400-\u9fff]))", prefix)
        if match:
            chapters.add(match.group(1))
    return chapters


class Paragraph:
    def __init__(self, node, styles, field_stack):
        self.node = node
        self.ppr = _child(node, "pPr")
        style = _attr(_child(self.ppr, "pStyle"), "val")
        self.names = []
        self.properties = [self.ppr]
        seen = set()
        while style and style not in seen:
            seen.add(style)
            name, base, prop = styles.get(style, ("", "", None))
            self.names.extend((style.casefold(), name.casefold()))
            self.properties.append(prop)
            style = base
        self.names = [n.replace(" ", "") for n in self.names if n]
        self.runs = []
        self.inlines = []
        self.picture_ids = []
        self.picture_layout = []
        self.has_graphic = self.page_break = False
        self.link_field = False
        self.toc = any(field_stack)
        chunks = []
        for item in _walk_words(node):
            name = item.localName
            if name == "r":
                self.runs.append(item)
            elif name == "t":
                chunks.append(_string(item))
            elif name == "tab":
                chunks.append("\t")
            elif name == "br":
                self.page_break |= _attr(item, "type") == "page"
                chunks.append("\n")
            elif name == "fldChar":
                kind = _attr(item, "fldCharType")
                if kind == "begin":
                    field_stack.append(False)
                elif kind == "end" and field_stack:
                    self.toc |= field_stack.pop()
            elif name in ("instrText", "fldSimple"):
                instr = _string(item) if name == "instrText" else _attr(item, "instr")
                if re.match(r"\s*HYPERLINK\b", instr, re.I):
                    self.link_field = True
                if re.match(r"\s*(?:TOC|INDEX)\b", instr, re.I):
                    self.toc = True
                    if field_stack and name == "instrText":
                        field_stack[-1] = True
            elif name in ("drawing", "pict", "object", "AlternateContent"):
                self.has_graphic = True
                ids = _picture_ids(item)
                self.picture_ids.extend(ids)
                frames = [el for el in item.getElementsByTagNameNS("*", "*")
                          if el.localName in ("inline", "anchor")
                          and "wordprocessingDrawing" in (el.namespaceURI or "")]
                layouts = []
                for frame in frames:
                    extent = _child(frame, "extent")
                    cx = _number(extent.getAttribute("cx"), 0) if extent else 0
                    info = {"floating": frame.localName == "anchor"}
                    if cx > 0:
                        info["widthCm"] = round(cx / 360000, 3)
                    layouts.extend([info] * len(_picture_ids(frame)))
                self.picture_layout.extend((layouts + [{}] * len(ids))[:len(ids)])
                if name == "drawing":
                    self.inlines += [el for el in item.getElementsByTagNameNS("*", "inline")
                                     if "wordprocessingDrawing" in (el.namespaceURI or "")]
        self.images = len(self.picture_ids)
        self.text = "".join(chunks).strip()
        num_props = [n for prop in self.properties if (n := _child(prop, "numPr")) is not None]
        effective_num = next((_attr(ref, "val") for n in num_props
                              if (ref := _child(n, "numId")) is not None), "")
        self.listed = bool(num_props) and effective_num != "0"
        self.align = self.effective("jc")
        self.page_break |= self.effective("pageBreakBefore") in ("1", "true", "on")
        if self.ppr and _child(self.ppr, "sectPr") is not None:
            self.page_break = True

    def effective(self, name):
        for prop in self.properties:
            child = _child(prop, name)
            if child is not None:
                return _attr(child, "val", "1")
        return ""

    def role(self, first, cover, decimal_chapters=(), ignore_alignment=False):
        text = self.text
        if not text:
            return ("image" if self.has_graphic else "empty"), 0
        if (self.toc or _protected_front_matter(self.node) or any(re.match(r"^(?:toc|目录)", n) for n in self.names)
                or re.fullmatch(r"目\s*录", text) or re.search(r"(?:\t|[.…·]{3,})\s*\d+\s*$", text)):
            return "other", 0
        if any("caption" in s or "题注" in s or "图题" in s or "表题" in s for s in self.names) or CAPTION_RE.match(text):
            return "caption", 0
        if any(s in ("title", "文档标题", "主标题", "标题") for s in self.names):
            return "title", 0
        if any(s in ("subtitle", "副标题", "署名", "落款") or "封面" in s for s in self.names):
            return "other", 0
        level = _number(self.effective("outlineLvl"), -1)
        if 0 <= level <= 8:
            return "heading", level + 1
        for style in self.names:
            level = _named_level(style)
            if level:
                return "heading", level
        if META_RE.match(text) or cover:
            return "other", 0
        if first and len(text) <= 90 and (self.align == "center" or re.search(
                r"(?:报告|投标文件|技术标|商务标|施工组织设计|方案|通知|决定|纪要|意见|请示|工作总结|工作计划)$", text)):
            return "title", 0
        if len(text) <= 60 and not self.listed and not re.search(r"[。；;！？!?\t]|[，,].+[，,]", text):
            chapter = re.match(r"^(\d{1,2})[.．](?!\d)", text)
            if chapter and chapter.group(1) in decimal_chapters:
                return "heading", 1
            for pattern, depth in HEADING_PATTERNS:
                if pattern.match(text):
                    if pattern is HEADING_PATTERNS[3][0]:
                        number = re.match(r"^[\d.．]+", text).group().rstrip(".．")
                        depth = min(9, len(re.split(r"[.．]", number)))
                    return "heading", depth
        if not ignore_alignment and self.align in ("center", "right", "end") and len(text) <= 60:
            return "other", 0
        return "body", 0


def _blocks(node):
    for element in _children(node):
        if element.namespaceURI != node.namespaceURI:
            continue
        if element.localName in ("p", "tbl"):
            yield element
        elif element.localName in ("sdt", "sdtContent", "customXml", "ins", "moveTo"):
            yield from _blocks(element)


def _protected_front_matter(node):
    parent = node.parentNode
    while parent and parent.nodeType == Node.ELEMENT_NODE:
        if parent.localName == "sdt" and parent.namespaceURI in WORD_TYPES:
            properties = _child(parent, "sdtPr")
            if properties:
                for gallery in properties.getElementsByTagNameNS(parent.namespaceURI, "docPartGallery"):
                    value = _attr(gallery, "val").casefold()
                    if any(term in value for term in ("table of contents", "cover page", "目录", "封面")):
                        return True
        parent = parent.parentNode
    return False


def _new_font(props, font, size, bold=None, black=False):
    _property(props, "rFonts", ascii=font, hAnsi=font, eastAsia=font, cs=font,
              asciiTheme=None, hAnsiTheme=None, eastAsiaTheme=None, cstheme=None, csTheme=None)
    half_points = round(size * 2)
    _property(props, "sz", val=half_points)
    _property(props, "szCs", val=half_points)
    if black:
        _property(props, "color", val="000000", themeColor=None, themeTint=None, themeShade=None)
    if bold is not None:
        _property(props, "b", val=int(bold))
        _property(props, "bCs", val=int(bold))


def _indent(props, chars):
    _property(props, "ind", firstLineChars=round(chars * 100), firstLine=0,
              hanging=None, hangingChars=None, left=0, right=0,
              start=None, end=None, leftChars=None, rightChars=None, startChars=None, endChars=None)


def _spacing(props, line, before, after):
    _property(props, "spacing", lineRule="auto", line=round(line * 240),
              before=before, after=after, beforeLines=None, afterLines=None,
              beforeAutospacing="0", afterAutospacing="0")
    _property(props, "snapToGrid", val="0")


def _is_hyperlink(run):
    parent = run.parentNode
    while parent is not None and parent.localName != "p":
        if parent.localName == "hyperlink":
            return True
        parent = parent.parentNode
    style = _attr(_child(_child(run, "rPr"), "rStyle"), "val").casefold()
    return "hyperlink" in style or "超链接" in style


def _format_text(p, role, level, options, header=False, shaded_cell=False):
    ppr = _ensure(p.node, "pPr")
    font = options["bodyFont"]
    size = options["fontSize"]
    spacing = options["lineSpacing"]
    bold = None
    if role == "cell":
        size = options.get("cellSize", min(size, 12))
        bold = True if header else None
        _spacing(ppr, 1.15, 0, 0)
        if not p.listed:
            _indent(ppr, 0)
    else:
        _spacing(ppr, spacing, 0, 120 if options["preset"] == "report" else 0)
        fixed = options["lineSpacingPt"]
        if fixed and not p.has_graphic and not p.node.getElementsByTagNameNS("*", "oMath"):
            _property(ppr, "spacing", lineRule="exact", line=round(fixed * 20))
        if not p.listed:
            _indent(ppr, options["firstLineIndent"])
            _property(ppr, "jc", val="both")
    black = (options["normalizeColor"] and not shaded_cell and not p.link_field
             and not any(_shaded(_child(prop, "shd")) for prop in p.properties))
    _new_font(_ensure(ppr, "rPr"), font, size, bold, black)
    for run in p.runs:
        if _child(run, "t") is None:
            continue
        props = _child(run, "rPr")
        # Superscripts, formula symbols, and legacy symbol fonts need their own metrics.
        if _child(props, "vertAlign") is not None:
            continue
        original = _child(props, "rFonts")
        if any(re.search(r"symbol|wingdings|webdings|cambria math", _attr(original, field), re.I)
               for field in ("ascii", "hAnsi", "eastAsia")):
            continue
        change_color = black and not _is_hyperlink(run) and not _shaded(_child(props, "shd"))
        _new_font(_ensure(run, "rPr"), font, size, bold, change_color)


def _section_width(section, options):
    width = _number(_attr(_child(section, "pgSz"), "w"), 11906)
    margins = _child(section, "pgMar")
    left = _number(_attr(margins, "left"), 1440)
    right = _number(_attr(margins, "right"), 1440)
    gutter = _number(_attr(margins, "gutter"), 0)
    if section is not None and options and options["adjustMargins"]:
        top, bottom, preset_left, preset_right = options["margins"]
        height = _number(_attr(_child(section, "pgSz"), "h"), 16838)
        if width > preset_left + preset_right + gutter + 720 and height > top + bottom + 720:
            left, right = preset_left, preset_right
            if margins is None:
                margins = _ensure(section, "pgMar")
                _put(margins, dict(header=720, footer=720, gutter=0))
            _put(margins, dict(top=top, bottom=bottom, left=left, right=right))
    available = max(1, width - left - right - gutter)
    cols = _child(section, "cols")
    if cols is not None:
        explicit = [_number(_attr(c, "w"), available) for c in _children(cols) if c.localName == "col"]
        count = max(1, _number(_attr(cols, "num"), 1))
        gap = _number(_attr(cols, "space"), 720)
        available = min(explicit) if explicit else (available - (count - 1) * gap) // count
    return max(1, available)




def _fit_table(table, section_width, rows, stats):
    prop = _child(table, "tblPr")
    if _child(prop, "tblpPr") is not None or table.getElementsByTagNameNS(table.namespaceURI, "tbl"):
        return
    offset = _child(prop, "tblInd")
    offset_width = _number(_attr(offset, "w"), 0) if _attr(offset, "type") == "dxa" else 0
    available = max(1, section_width - max(0, offset_width))
    grid = _child(table, "tblGrid")
    columns = [] if grid is None else [c for c in _children(grid) if c.localName == "gridCol"]
    grid_width = sum(max(0, _number(_attr(c, "w"), 0)) for c in columns)
    preferred = _child(prop, "tblW")
    unit = _attr(preferred, "type")
    declared = _number(_attr(preferred, "w"), 0)
    fixed_width = declared if unit == "dxa" else round(available * declared / 5000) if unit == "pct" else 0
    widest = max(grid_width, fixed_width)
    if widest > available:
        scale = available / widest
        if unit == "dxa" and declared > 0:
            _put(preferred, {"w": min(available, max(1, round(declared * scale)))})
        elif unit == "pct" and declared > 5000:
            _put(preferred, {"w": 5000})
        # Round cumulative edges so the column widths still add up to the fitted total.
        old_edge = new_edge = 0
        for col in columns:
            old_edge += max(0, _number(_attr(col, "w"), 0))
            edge = round(old_edge * scale)
            _put(col, {"w": edge - new_edge})
            new_edge = edge
        for row in rows:
            widths = [_child(_child(c, "tcPr"), "tcW") for c in _table_children(row, "tc")]
            widths.extend(_child(_child(row, "trPr"), key) for key in ("wBefore", "wAfter"))
            for elem in widths:
                if _attr(elem, "type") == "dxa":
                    value = _number(_attr(elem, "w"), 0)
                    if value > 0:
                        _put(elem, {"w": max(1, round(value * scale))})
        stats["resizedTables"] += 1
    for row in rows:
        height = _child(_child(row, "trPr"), "trHeight")
        if _attr(height, "hRule") == "exact" and row.getElementsByTagNameNS(table.namespaceURI, "t"):
            _put(height, {"hRule": "atLeast"})


def _table(table, table_width, styles, shaded_styles, settings, stats, field_stack, nested=False):
    rows = list(_table_children(table, "tr"))
    if _protected_front_matter(table):
        settings = None
    if settings and settings["adjustTables"] and not nested:
        _fit_table(table, table_width, rows, stats)
    if settings and settings["adjustTables"]:
        objectstyles.style_table(table, rows, settings["tableStyle"])
    prop = _child(table, "tblPr")
    shaded_table = (_attr(_child(prop, "tblStyle"), "val") in shaded_styles
                    or _shaded(_child(prop, "shd")))
    preview = []
    for index, row in enumerate(rows):
        cells = list(_table_children(row, "tc"))
        explicit_header = _child(_child(row, "trPr"), "tblHeader")
        header = explicit_header is not None and _attr(explicit_header, "val", "1") not in ("0", "off", "false")
        cell_texts = []
        for cell in cells:
            cell_properties = _child(cell, "tcPr")
            shaded_cell = shaded_table or _shaded(_child(cell_properties, "shd"))
            width = _child(cell_properties, "tcW")
            measure = _number(_attr(width, "w"), 0)
            unit = _attr(width, "type")
            available = (measure if unit == "dxa" else round(table_width * measure / 5000)
                         if unit == "pct" else 0)
            snippets = []
            for block in _blocks(cell):
                if block.localName == "tbl":
                    stats["tables"] += 1
                    _table(block, available or table_width, styles, shaded_styles, settings, stats, field_stack, nested=True)
                    continue
                p = Paragraph(block, styles, field_stack)
                stats["images"] += p.images
                if p.text:
                    snippets.append(p.text[:70])
                if settings and settings["adjustTables"] and p.text and not p.toc:
                    objectstyles.style_cell_text(p, settings["tableStyle"], index, settings, shaded_cell, header)
                    stats["formattedTableParagraphs"] += 1
                if settings and settings["adjustImages"] and p.has_graphic:
                    cell_width = min(table_width, available) - 200 if available > 240 else None
                    stats["resizedImages"] += objectstyles.style_images(p, cell_width, settings["imageStyle"])
            cell_texts.append(" ".join(snippets)[:80])
        if index < 4:
            preview.append(cell_texts[:5])
    return preview


def _table_children(parent, name):
    for child in _children(parent):
        if child.namespaceURI != parent.namespaceURI:
            continue
        if child.localName == name:
            yield child
        elif child.localName in ("sdt", "sdtContent", "customXml", "ins", "moveTo"):
            yield from _table_children(child, name)


def _body_picker_eligible(p, role, inside_field, cover):
    """Offer only original, safely editable paragraphs in the main story."""
    if role == "other" and p.align in ("center", "right", "end"):
        role, _ = p.role(False, cover, ignore_alignment=True)
    if (role != "body" or cover or inside_field or not p.text or p.has_graphic
            or p.toc or p.listed or p.link_field or _protected_front_matter(p.node)):
        return False
    # A displayed field result is not ordinary editable paragraph text.
    if any(p.node.getElementsByTagNameNS(p.node.namespaceURI, name)
           for name in ("fldChar", "fldSimple", "instrText", "pPrChange", "ins", "del")):
        return False
    return headingnumbering.can_number(p.node)


def _run(doc, styles, settings, picture, numbering_data, number_targets=None, demoted=None, missing_styles=None):
    root = doc.documentElement
    body = _child(root, "body")
    if body is None:
        raise ValueError("无法找到文档正文。")
    if settings and not root.prefix and not root.hasAttribute("xmlns:w"):
        root.setAttribute("xmlns:w", root.namespaceURI)
    style_map = _style_map(styles)
    original_ids = {block: str(i) for i, block in enumerate(_blocks(body))}
    numbering = headingmatch.NumberingIndex(numbering_data)
    overrides = settings["headingOverrides"] if settings else {}
    matched_overrides = set()
    native_headings = _heading_style_ids(style_map) if settings else {}
    original_blocks = list(original_ids)
    alphabetic = headingmatch.alphabet_context(original_blocks, style_map, numbering_data)
    unnumbered = plainheadings.find(original_blocks, style_map, styles)
    caption_map, caption_stats = textstyles.prepare_captions(body, style_map, settings)
    shaded_styles = _shaded_table_styles(styles) if settings and settings["normalizeColor"] else set()
    blocks = list(_blocks(body))
    decimal_chapters = _decimal_chapters(blocks)
    final_section = _child(body, "sectPr")
    # A section's settings live at its END, including section breaks inside content controls.
    sections = [None] * len(blocks)
    current = final_section
    for index in reversed(range(len(blocks))):
        block = blocks[index]
        section = _child(_child(block, "pPr"), "sectPr") if block.localName == "p" else None
        if section is not None:
            current = section
        sections[index] = current
    if final_section is None and settings and settings["adjustMargins"]:
        final_section = _ensure(body, "sectPr")
        sections = [s if s is not None else final_section for s in sections]
    widths = {s: _section_width(s, settings) for s in set(sections + [final_section])}
    preview, field_stack = [], []
    stats = dict(paragraphs=0, headings=0, tables=0, images=0, formattedParagraphs=0,
                 formattedTableParagraphs=0, resizedImages=0, resizedTables=0)
    stats.update(caption_stats)
    stats.update(headingLevels={}, figureCaptions=0, tableCaptions=0,
                 headingMatches=[], headingScanLimited=False, headingParagraphs=[], headingParagraphsLimited=False,
                 renumberedHeadings=0, skippedNumbering=0)
    first_text = True
    cover_until = -1
    for index, (block, section) in enumerate(zip(blocks, sections)):
        width = widths[section]
        if block.localName == "tbl":
            stats["tables"] += 1
            rows = _table(block, width, style_map, shaded_styles, settings, stats, field_stack)
            if len(preview) < 16:
                grid = _child(block, "tblGrid")
                tbl_width = (sum(_number(_attr(col, "w"), 0) for col in _children(grid)
                                 if col.localName == "gridCol") if grid else 0)
                table_info = dict(type="table", text="表格", rows=rows,
                                  align=_attr(_child(_child(block, "tblPr"), "jc"), "val", "left"))
                if tbl_width > 0:
                    table_info["widthCm"] = round(tbl_width * 2.54 / 1440, 3)
                preview.append(table_info)
            continue
        inside_field = bool(field_stack)
        p = Paragraph(block, style_map, field_stack)
        stats["images"] += p.images
        role, level = p.role(first_text, index <= cover_until, decimal_chapters)
        if block in caption_map:
            role, level = caption_map[block], 0
        identity = original_ids.get(block)
        if block in alphabetic and role == "title" and not any(
            name in ("title", "文档标题", "主标题", "标题") for name in p.names
        ):
            role = "body"
        match = headingmatch.match(p, role, level, decimal_chapters, numbering, alphabetic)
        recovered = False
        if (match is None and block in unnumbered and
                _body_picker_eligible(p, role, inside_field or bool(field_stack), index <= cover_until)):
            match = unnumbered[block]
            recovered = True
        if (match is None and identity is not None and (not settings or identity in overrides)
                and _body_picker_eligible(p, role, inside_field or bool(field_stack), index <= cover_until)):
            if not settings:
                if len(stats["headingParagraphs"]) < 3000:
                    stats["headingParagraphs"].append({"id": identity, "text": p.text[:380]})
                else:
                    stats["headingParagraphsLimited"] = True
            elif identity in overrides:
                recovered = True
                match = {"level": 0, "confidence": "review", "reason": "从原文手动补选", "start": 0}
        if identity is not None and match is not None and role not in ("title", "caption", "figureCaption", "tableCaption") and not p.toc and not _protected_front_matter(block):
            editable = not inside_field and not field_stack and headingnumbering.can_number(block)
            if not settings:
                if len(stats["headingMatches"]) < 1500:
                    stats["headingMatches"].append(dict(match, id=identity, text=p.text[:380], editable=editable))
                else:
                    stats["headingScanLimited"] = True
            level = overrides.get(identity, match["level"])
            if identity in overrides:
                matched_overrides.add(identity)
            role = "heading" if level else "body"
            if settings and level and settings["headingNumbering"] != "preserve":
                if editable:
                    number_targets.append((block, level))
                    stats["renumberedHeadings"] += 1
                else:
                    stats["skippedNumbering"] += 1
            if identity in overrides and not level:
                # An explicit body override survives reimport into both the Word
                # navigation pane and the heading recognizer.
                props = _ensure(block, "pPr")
                style = _child(props, "pStyle")
                if style is not None and any(_named_level(name) for name in p.names):
                    if p.listed and _child(props, "numPr") is None:
                        inherited = next((_child(pr, "numPr") for pr in p.properties if _child(pr, "numPr")), None)
                        if inherited:
                            target = _ensure(props, "numPr")
                            props.replaceChild(doc.importNode(inherited, True), target).unlink()
                    props.removeChild(style).unlink()
                _property(props, "outlineLvl", val=9)
                _property(props, "keepNext", val=0)
                demoted.append(block)
        elif role == "heading":
            # The scanner may reject a date, quantity, or prose item which resembles
            # an old textual heading heuristic.
            role, level = "body", 0
        if first_text and role == "title":
            # Identify short front matter leading up to an explicit page/section break.
            for j in range(index, min(len(blocks), index + 24)):
                item = blocks[j]
                if item.localName == "tbl":
                    continue
                candidate = p if j == index else Paragraph(item, style_map, [])
                if len(candidate.text) > 90 or (j > index and candidate.role(False, False)[0] == "heading"):
                    break
                if candidate.page_break:
                    # pageBreakBefore belongs to the following page.
                    before = candidate.effective("pageBreakBefore") in ("1", "true", "on")
                    cover_until = j - int(before)
                    break
        if p.text:
            stats["paragraphs"] += 1
            first_text = False
        if role == "heading":
            stats["headings"] += 1
            levels = stats["headingLevels"]
            levels[str(level)] = levels.get(str(level), 0) + 1
        if role in ("figureCaption", "tableCaption"):
            stats[role + "s"] += 1
        if settings:
            if (role in ("title", "heading", "figureCaption", "tableCaption")
                    and ("headings" if role == "heading" else role) in settings["scope"]):
                key = f"h{level}" if role == "heading" else role
                # Preserve custom styles and automatic numbering. Plain text headings can
                # also use the document's native heading styles in Word's style gallery.
                source_style = _attr(_child(p.ppr, "pStyle"), "val")
                if (role == "heading" and not p.listed and
                        (not source_style or source_style.casefold() == "normal" or recovered
                         or identity in overrides or any(n in ("bodytext", "正文", "正文文本") for n in p.names))):
                    if level in native_headings:
                        _property(_ensure(p.node, "pPr"), "pStyle", val=native_headings[level])
                    elif missing_styles is not None:
                        missing_styles.append((block, level))
                textstyles.apply_style(p, key, settings)
                stats["formattedParagraphs"] += 1
            elif role == "body" and "body" in settings["scope"]:
                _format_text(p, role, level, settings)
                stats["formattedParagraphs"] += 1
            if settings["adjustImages"] and p.has_graphic and not _protected_front_matter(p.node):
                stats["resizedImages"] += objectstyles.style_images(p, width, settings["imageStyle"])
        if len(preview) < 16 and p.text:
            preview.append(dict(type=role, text=p.text[:300], level=level, id=identity))
        for image_index, rel_id in enumerate(p.picture_ids[:max(0, 16 - len(preview))]):
            entry = dict(type="image", text="图片", mixed=bool(p.text or p.images != 1), align=p.align or "left",
                         **p.picture_layout[image_index])
            src = picture(rel_id) if picture else None
            if src:
                entry["src"] = src
            preview.append(entry)
        if len(preview) < 16 and p.has_graphic and not p.images and not p.text:
            preview.append(dict(type="other", text="嵌入对象"))
    if matched_overrides != set(overrides):
        raise ValueError("标题核对结果与当前文档不符，请重新选择源文件。")
    return dict(stats, preview=preview)


def analyze_document(data: bytes) -> dict:
    """Count main-story paragraphs, headings, table instances and pictures, and return short preview blocks."""
    with _package(data) as (_, __, doc, styles, picture, numbering_data):
        return _run(doc, styles, None, picture, numbering_data)


def _supply_heading_styles(source, main_name, doc, changed, targets, settings):
    """Write omitted Word heading definitions when a recovered paragraph needs one."""
    path, styles = headingnumbering._get_part(source, main_name, doc.documentElement.namespaceURI, changed, "styles")
    try:
        root = styles.documentElement
        if root.namespaceURI != doc.documentElement.namespaceURI or root.localName != "styles":
            raise ValueError("文档的样式部件无效，请用 Word 另存为新文件后重试。")
        if not root.prefix:
            root.setAttribute("xmlns:w", root.namespaceURI)
        existing = {s.getAttributeNS(root.namespaceURI, "styleId") for s in _children(root) if s.localName == "style"}
        default_style = next((_attr(s, "styleId") for s in _children(root) if s.localName == "style"
                              and _attr(s, "type") == "paragraph" and _attr(s, "default") in ("1", "true")), None)
        created = {}
        for node, level in targets:
            if level not in created:
                identity = "Heading" + str(level)
                name = "heading " + str(level)
                if identity in existing or any(_named_level(_attr(_child(s, "name"), "val").casefold().replace(" ", "")) == level
                                               for s in _children(root) if s.localName == "style"):
                    identity, name = f"ZhixuHeading{level}", f"纸序 {level} 级标题"
                    while identity in existing:
                        identity += "_"
                style = headingnumbering._element(root, "style", {"type": "paragraph", "styleId": identity})
                headingnumbering._element(style, "name", {"val": name})
                if default_style:
                    headingnumbering._element(style, "basedOn", {"val": default_style})
                    headingnumbering._element(style, "next", {"val": default_style})
                headingnumbering._element(style, "qFormat")
                ppr = headingnumbering._element(style, "pPr")
                _property(ppr, "keepNext", val=1)
                _property(ppr, "outlineLvl", val=level - 1)
                rule = settings["textStyles"][f"h{level}"]
                _new_font(headingnumbering._element(style, "rPr"), rule["font"], rule["size"], rule["bold"])
                created[level] = identity
                existing.add(identity)
            _property(_ensure(node, "pPr"), "pStyle", val=created[level])
        changed[path] = styles.toxml(encoding="UTF-8")
    finally:
        styles.unlink()


def format_document(data: bytes, options: dict) -> tuple[bytes, dict]:
    """Return a newly written DOCX and summary, preserving every unrelated package part."""
    settings = _settings(options)
    with _package(data) as (source, main_name, doc, styles, _, numbering_data):
        if any(name.startswith("_xmlsignatures/") for name in source.namelist()):
            raise ValueError("该文档带有数字签名。请从 Word 保存一份未签名副本后再排版。")
        number_targets, demoted, missing_styles = [], [], []
        summary = _run(doc, styles, settings, None, numbering_data, number_targets, demoted, missing_styles)
        if demoted:
            headingnumbering.suppress_generated_numbering(source, main_name, doc, demoted)
        parts = {}
        if number_targets:
            parts = headingnumbering.apply_numbering(source, main_name, doc, number_targets,
                                                     settings["headingNumbering"], settings["headingLetter"])
        if missing_styles:
            _supply_heading_styles(source, main_name, doc, parts, missing_styles, settings)
        parts[main_name] = doc.toxml(encoding="UTF-8")
        result = BytesIO()
        with ZipFile(result, "w") as target:
            target.comment = source.comment
            for item in source.infolist():
                payload = parts.pop(item.filename) if item.filename in parts else source.read(item)
                target.writestr(item, payload)
            for name, payload in parts.items():
                target.writestr(name, payload)
        return result.getvalue(), summary
