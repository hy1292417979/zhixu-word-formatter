"""Recognise Chinese document outlines without promoting ordinary numbered lists."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Prefix:
    end: int
    level: int
    family: str
    number: str


HAN = "一二三四五六七八九十百千万零〇两壹贰叁肆伍陆柒捌玖拾佰"
SPACE = r"[^\S\r\n]*"
NUM = rf"[{HAN}0-9]+"
WIDTH_MAP = str.maketrans("０１２３４５６７８９．（）　", "0123456789.() ")
WIDTH_MAP.update({code: code - 0xFEE0 for lo, hi in (("Ａ", "Ｚ"), ("ａ", "ｚ"))
                  for code in range(ord(lo), ord(hi) + 1)})
PATTERNS = [
    ("chapter", 1, rf"第{SPACE}({NUM}){SPACE}(?:部分|篇|卷|章){SPACE}[、:：]?{SPACE}"),
    ("chapter", 2, rf"第{SPACE}({NUM}){SPACE}节{SPACE}[、:：]?{SPACE}"),
    ("appendix", 1, rf"附录{SPACE}([A-Za-z]|{NUM})(?:[^\S\r\n]+|[、:：]{SPACE})"),
    ("chinese", 1, rf"([{HAN}]+){SPACE}[、.]{SPACE}"),
    ("chinese", 2, rf"\({SPACE}([{HAN}]+){SPACE}\){SPACE}"),
    ("decimal", 0, rf"([0-9]{{1,3}}(?:\.[0-9]{{1,3}}){{1,8}})(?![0-9]|\.[0-9])(?:[.、](?![0-9]))?{SPACE}"),
    ("single", 3, rf"([0-9]{{1,3}}){SPACE}[.、](?![0-9]){SPACE}"),
    ("single-space", 1, r"([0-9]{1,3})[^\S\r\n]+"),
    ("parenthesized", 4, rf"\({SPACE}([0-9]{{1,3}}){SPACE}\){SPACE}"),
    ("parenthesized", 4, rf"([0-9]{{1,3}})\){SPACE}"),
    ("alphabetic", 0, rf"([IVXLCDM]{{1,6}}|[A-Za-z])(?:\.|\)|、){SPACE}"),
    ("alphabetic", 0, rf"\({SPACE}([A-Za-z]){SPACE}\){SPACE}"),
    ("alphabetic-space", 0, r"([a-zA-Z])[^\S\r\n]+(?=[\u3400-\u9fff])"),
    ("circled", 0, rf"([①-⑳]){SPACE}"),
]
PATTERNS = [(kind, level, re.compile(SPACE + rx)) for kind, level, rx in PATTERNS]
QUANTITY = re.compile(
    r"^(?:[%％‰℃°×*/+]|(?:平方米|立方米|千米|毫米|厘米|公里|千克|毫升|万元|亿元|公斤|毫秒)|"
    r"(?:米|吨|元|秒|小时|天|个|岁|倍|年|月|日|版)(?:$|[的以至及0-9\s，。、：:/－-])|"
    r"(?:mm|cm|km|kg|kN|kPa|MPa|kW|m[²³23]?|L)(?:$|[\s/²³，。]))", re.I)
SENTENCE = re.compile(r"[。；;！？!?]|\n|[，,].+[，,]")
INSTRUCTION = re.compile(r"^(?:请(?:将|在|于|按|先|填写|提供|提交)|应当|必须|须在|需要在|不得|每[位名项]|"
                         r"完成后|如有|取出|点击|勾选|输入|打开|核对后|将.+(?:放入|提交|发至))")
TOPIC = re.compile(r"(?:概况|概述|综述|总则|范围|要求|依据|目的|目标|背景|原则|组织|职责|"
                   r"安排|方法|方案|计划|措施|流程|程序|管理|制度|控制|保障|标准|设计|"
                   r"内容|分工|分析|结果|结论|建议|情况|统计|说明|实施|验收|配置|规则|附则|"
                   r"准备|维护|部署|调试|设计|布置|计划|监测|评估|概览|指标|条件|资源|工艺|培训)$")


def prefix(text):
    """Return the end offset into the original string, including separator whitespace."""
    normalized = text[:180].translate(WIDTH_MAP)
    for family, level, pattern in PATTERNS:
        capture = pattern.match(normalized)
        if capture is None:
            continue
        end = capture.end()
        rest = normalized[end:]
        if not rest or rest[0] in ".、,，:/－-)]）":
            return None
        if family in ("decimal", "single", "single-space") and (
                QUANTITY.match(rest) or re.match(r"^[0-9]|[A-Za-z0-9]+://", rest)):
            return None
        if family == "alphabetic-space" and re.match(r"^(?:型|级|类|区|座|组|标段)(?:\s|[\u3400-\u9fff])", rest):
            return None
        # Avoid matching the start of a dotted abbreviation such as U.S. or a file name.
        if family == "alphabetic" and normalized[:end].rstrip().endswith(".") and (
                re.match(r"^[A-Za-z]\.", rest)
                or (not normalized[end-1].isspace() and re.match("[a-zA-Z]", rest))):
            return None
        number = capture.group(1)
        return Prefix(end, number.count(".") + 1 if family == "decimal" else level, family, number)
    return None


@dataclass(frozen=True)
class NumberLevel:
    fmt: str
    pattern: str
    style: str
    start: int
    restart: int
    legal: bool


def _number_level(w, element, depth, base=None):
    default = base or NumberLevel("decimal", "%" + str(depth + 1), "", 1, depth, False)
    def value(name, fallback):
        return w._attr(w._child(element, name), "val", fallback)
    legal = w._child(element, "isLgl")
    return NumberLevel(value("numFmt", default.fmt), value("lvlText", default.pattern),
                       value("pStyle", default.style), w._number(value("start", default.start), default.start),
                       w._number(value("lvlRestart", default.restart), default.restart),
                       (value("isLgl", "1") not in ("0", "false", "off")) if legal else default.legal)


def _display_count(value, fmt):
    if fmt in ("decimal", "decimalZero"):
        return str(value).zfill(2 if fmt == "decimalZero" else 1)
    if fmt == "decimalFullWidth":
        return str(value).translate(str.maketrans("0123456789", "０１２３４５６７８９"))
    if fmt in ("chineseCounting", "chineseCountingThousand") and 0 < value <= 99:
        digits = "零一二三四五六七八九"
        tens, units = divmod(value, 10)
        return ((digits[tens] if tens > 1 else "") + ("十" if tens else "") +
                (digits[units] if units else ""))
    if fmt in ("upperLetter", "lowerLetter") and 0 < value < 2**31:
        letters = []
        offset = 65 if fmt == "upperLetter" else 97
        while value:
            value, remainder = divmod(value-1, 26)
            letters.append(chr(offset + remainder))
        return "".join(reversed(letters))
    return None


class NumberingIndex:
    def __init__(self, data=None):
        self.instances = {}
        self.counts = {}
        self.owned = set()
        self.last_owned = False
        if not data:
            return
        import wordfmt as w
        tree = w._read_xml(data)
        try:
            root = tree.documentElement
            abstract = {}
            marked = set()
            for child in w._children(root):
                if child.localName == "abstractNum":
                    levels = {}
                    for elem in w._children(child):
                        depth = w._number(w._attr(elem, "ilvl"), -1)
                        if elem.localName == "lvl" and 0 <= depth < 9:
                            levels[depth] = _number_level(w, elem, depth)
                    abstract[w._attr(child, "abstractNumId")] = levels
                    if w._attr(w._child(child, "name"), "val").startswith("Zhixu Heading Outline v1 "):
                        marked.add(w._attr(child, "abstractNumId"))
            for num in w._children(root):
                if num.localName != "num":
                    continue
                abstract_id = w._attr(w._child(num, "abstractNumId"), "val")
                levels = dict(abstract.get(abstract_id, {}))
                if abstract_id in marked:
                    self.owned.add(w._attr(num, "numId"))
                starts = {}
                for override in w._children(num):
                    depth = w._number(w._attr(override, "ilvl"), -1)
                    if override.localName != "lvlOverride" or not 0 <= depth < 9:
                        continue
                    level = w._child(override, "lvl")
                    if level:
                        levels[depth] = _number_level(w, level, depth, levels.get(depth))
                    start = w._attr(w._child(override, "startOverride"), "val")
                    if start:
                        starts[depth] = w._number(start, 1)
                self.instances[w._attr(num, "numId")] = (levels, starts)
        finally:
            tree.unlink()

    def observe(self, p):
        self.last_owned = False
        if not p.listed:
            return None, None, None
        import wordfmt as w
        numid = depth = ""
        for prop in p.properties:
            num_pr = w._child(prop, "numPr")
            if num_pr is not None:
                numid = numid or w._attr(w._child(num_pr, "numId"), "val")
                depth = depth or w._attr(w._child(num_pr, "ilvl"), "val")
        if not numid or numid == "0":
            return None, None, None
        self.last_owned = numid in self.owned
        levels, starts = self.instances.get(numid, ({}, {}))
        if not depth:
            linked = next((n for n, v in levels.items()
                           if v.style and v.style.casefold().replace(" ", "") in p.names), 0)
            depth = str(linked)
        index = w._number(depth, 0)
        spec = levels.get(index)
        if not spec or spec.fmt in ("bullet", "none"):
            return spec, index, None
        counts = self.counts.setdefault(numid, {})
        for k in list(counts):
            if k > index and levels[k].restart and index < levels[k].restart:
                del counts[k]
        for ancestor in range(index):
            if ancestor in levels:
                counts.setdefault(ancestor, starts.get(ancestor, levels[ancestor].start))
        counts[index] = counts.get(index, starts.get(index, spec.start) - 1) + 1
        def label_token(m):
            ref = int(m[1]) - 1
            part = levels.get(ref)
            if part is None:
                return "?"
            label = _display_count(counts.get(ref, starts.get(ref, part.start)), "decimal" if spec.legal else part.fmt)
            return "?" if label is None else label
        label = re.sub(r"%([1-9])", label_token, spec.pattern)
        return spec, index, None if "?" in label or len(label) > 50 else label


LIST_ACTION = re.compile(r"^(?:填写|提交|领取|勾选|点击|输入|粘贴|上传|下载|打开|携带|携|购买|收集|"
                         r"打印|扫描|拷贝|复制|用手|将|请|须|应当|先|取出|检查.+是否|"
                         r"check\b|click\b|enter\b|bring\b|upload\b|submit\b)", re.I)
ENGLISH_TOPIC = re.compile(r"\b(?:overview|design|results|methodology|background|implementation|"
                           r"analysis|evaluation|objectives|scope|requirements|conclusions?)\s*$", re.I)


def alphabet_context(blocks, style_map, numbering_data=None):
    """Collect corroborated sibling runs; a lone ambiguous letter stays in the review list."""
    import wordfmt as w
    assigned, field_stack, run = {}, [], []
    if not isinstance(blocks, (list, tuple)):
        blocks = list(blocks)
    numbering = NumberingIndex(numbering_data)
    decimal = w._decimal_chapters(blocks)
    parent_level = 0
    def finish():
        if len(run) < 2:
            run.clear()
            return
        # Lists of names or errands are also sequential. Look for chapter vocabulary,
        # subordinate prose under separate siblings, or an existing styled sibling.
        defined = {r["explicit"] for r in run if r["explicit"]}
        semantic = sum(r["topic"] for r in run)
        explained = sum(r["prose"] for r in run)
        if (len(defined) <= 1 and not any(r["task"] for r in run)
                and (defined or semantic * 2 >= len(run) or explained >= 2)):
            level = next(iter(defined)) if defined else min(parent_level + 1, 9)
            for r in run:
                assigned[r["node"]] = (r["native"] or level, "连续字母编号及相邻标题结构")
        run.clear()

    for i, node in enumerate(blocks):
        if node.localName != "p":
            continue
        p = w.Paragraph(node, style_map, field_stack)
        spec, depth, native_label = numbering.observe(p)
        if not p.text or p.has_graphic or p.toc or w._protected_front_matter(node):
            continue
        role, old_level = p.role(False, False, decimal)
        if role in ("other", "title", "caption") or p.effective("outlineLvl") == "9":
            if role == "title":
                finish()
                parent_level = 0
            continue
        pref = prefix(p.text)
        manual = pref and pref.family in ("alphabetic", "alphabetic-space") and len(pref.number) == 1
        native = spec and spec.fmt in ("upperLetter", "lowerLetter")
        letter = pref.number if manual else ""
        if native and not letter and native_label:
            m = re.fullmatch(r"\W*([A-Za-z])\W*", native_label)
            if m:
                letter = m[1]
        if not letter:
            if role == "heading" and old_level:
                finish()
                parent_level = old_level
            elif run and (len(p.text) >= 12 or SENTENCE.search(p.text)) and not p.listed:
                run[-1]["prose"] = True
            continue
        title = p.text[pref.end:].strip() if manual else p.text.strip()
        if not title:
            continue
        ordinal = ord(letter.lower()) - ord("a")
        outline = w._number(p.effective("outlineLvl"), -1)
        explicit = outline + 1 if 0 <= outline < 9 else next(
            (n for s in p.names if (n := w._named_level(s))), 0)
        if run and (ordinal != run[-1]["ordinal"] + 1 or i - run[-1]["index"] > 24):
            finish()
        run.append(dict(node=node, index=i, ordinal=ordinal, prose=False, explicit=explicit,
                        native=depth+1 if native and depth else 0,
                        task=bool(len(title) > 48 or SENTENCE.search(title) or LIST_ACTION.match(title)
                                  or INSTRUCTION.match(title) or re.search(r"[，,：:]", title)),
                        topic=bool(TOPIC.search(title) or ENGLISH_TOPIC.search(title))))
    finish()
    return assigned


def match(p, role, level, decimal_chapters, numbering, alphabetic=None):
    import wordfmt as w
    spec, depth, native_label = numbering.observe(p)
    if role not in ("body", "heading") or not p.text or p.has_graphic or p.toc:
        return None
    label = prefix(p.text)
    start = label.end if label else 0
    def result(lvl, reason, confident=True):
        out = dict(level=lvl, reason=reason, confidence="high" if confident else "review", start=start)
        if native_label:
            out["autoLabel"] = native_label
        elif p.listed and depth is not None:
            out["nativeNumbering"] = True
        if numbering.last_owned:
            out["generatedNumbering"] = True
        return out
    outline = w._number(p.effective("outlineLvl"), -1)
    explicit = outline + 1 if 0 <= outline <= 8 else next(
        (w._named_level(name) for name in p.names if w._named_level(name)), 0)
    if outline == 9:
        return result(0, "已标记为正文", False) if label or explicit else None
    suggested = label.level if label else 0
    if label and label.family == "single" and label.number in decimal_chapters:
        suggested = 1
    if explicit:
        if suggested and explicit != suggested:
            return result(explicit, f"Word 标记为 {explicit} 级，手写编号通常对应 {suggested} 级", False)
        return result(explicit, "Word 大纲级别" if 0 <= outline <= 8 else "Word 标题样式")
    if spec and spec.style:
        linked_level = w._named_level(spec.style.casefold().replace(" ", ""))
        if linked_level:
            return result(linked_level, "Word 编号级别关联标题样式")
    if alphabetic and p.node in alphabetic:
        inferred, explanation = alphabetic[p.node]
        return result(inferred, explanation)
    if len(p.text) > 72 or SENTENCE.search(p.text):
        return None
    if p.listed and depth is not None:
        if spec and spec.fmt in ("bullet", "none"):
            return None
        return result(0, "Word 列表项目，可手动指定为标题", False)
    if not label:
        return None
    title = p.text[start:].strip()
    if len(title) > 40 or INSTRUCTION.match(title) or re.search(r"[，,：:]", title):
        return result(0, "编号后是叙述或操作步骤，请核对用途", False)
    if label.family == "chinese":
        return result(suggested, "中文层级编号")
    if label.family == "appendix":
        return result(1, "附录编号，可核对是否加入主文编号", False)
    if label.family == "chapter":
        return result(suggested, "章、篇或节的标题")
    if label.family == "decimal":
        return result(suggested, "多级数字编号")
    if label.family in ("single", "single-space") and label.number in decimal_chapters:
        return result(1, "文中有对应的下级数字编号")
    if label.family in ("single", "parenthesized", "single-space") and TOPIC.search(title):
        return result(suggested, "单级编号与章节用语", False)
    return result(0, "可能是正文列项，请核对层级", False)
