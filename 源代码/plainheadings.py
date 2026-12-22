"""Recover unnumbered section headings from prose, layout and nearby heading styles."""

from collections import Counter, defaultdict
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import re

from headingmatch import prefix


TOPIC = re.compile(
    r"(?:概况|概述|背景|范围|目的|目标|依据|原则|要求|准备|方案|分工|安排|组织|"
    r"管理|实施|措施|方法|计划|流程|程序|设计|控制|保障|进度|成果|结果|统计|"
    r"分析|评价|验收|总结|结论|建议|展望|讨论|风险|职责|预算|记录|附则|总则)$"
    r"|\b(?:introduction|background|overview|scope|methodology|results|discussion|conclusions?)$", re.I)
SENTENCE = re.compile(r"[。．，,；;：:！？!?\t\r\n]|[.]\s*$")
BODY_START = re.compile(r"^(?:请|应当|必须|首先|其次|此外|由于|本次|我们|需要|建议大家|注意|"
                        r"如有|说明如下|注[：:]|第[一二三四五六七八九十\d]+条|附件\s*\d)")
LABEL = re.compile(r"(?:[图表]|有限公司|委员会|办公室|项目组|编制组|负责人|签名|签章)$"
                   r"|^\s*(?:图|表|附图|附表|figure\b|table\b)\s*\d", re.I)


@dataclass(frozen=True)
class Face:
    size: int  # Word half-points.
    bold: bool
    font: str


def _face_reader(styles, style_map):
    import wordfmt as w
    by_id, default = {}, None
    if styles is not None:
        root = styles.documentElement
        defaults = w._child(w._child(w._child(root, "docDefaults"), "rPrDefault"), "rPr")
        for el in w._children(root):
            if w._attr(el, "type") == "paragraph":
                key = w._attr(el, "styleId")
                by_id[key] = w._child(el, "rPr")
                if w._attr(el, "default") in ("1", "true"):
                    default = key
    else:
        defaults = None
    base = Face(22, False, "")

    def overlay(face, prop):
        if prop is None:
            return face
        fonts = w._child(prop, "rFonts")
        size = w._number(w._attr(w._child(prop, "sz"), "val"), face.size)
        bold = w._child(prop, "b")
        return Face(size, face.bold if bold is None else w._attr(bold, "val", "1") not in ("0", "false", "off"),
                    w._attr(fonts, "eastAsia") or w._attr(fonts, "ascii") or face.font)

    baseline = overlay(base, defaults)
    cached = {}
    def read(p):
        sid = w._attr(w._child(p.ppr, "pStyle"), "val") or default
        if sid not in cached:
            chain, seen, curr = [], set(), sid
            while curr and curr in style_map and curr not in seen:
                seen.add(curr)
                chain.append(by_id.get(curr))
                curr = style_map[curr][1]
            face = baseline
            for pr in reversed(chain):
                face = overlay(face, pr)
            cached[sid] = face
        inherited = cached[sid]
        votes = Counter()
        for run in p.runs:
            text = w._child(run, "t")
            if text is not None:
                votes[overlay(inherited, w._child(run, "rPr"))] += len(w._string(text).strip())
        if not votes:
            return inherited
        face, weight = votes.most_common(1)[0]
        return face if weight >= sum(votes.values()) * .75 else inherited
    return read


def find(blocks, style_map, styles=None):
    import wordfmt as w
    read_face = _face_reader(styles, style_map)
    rows, peers, body_faces, candidates = [], defaultdict(list), Counter(), []
    stack = []
    first = True
    for index, node in enumerate(blocks):
        if node.localName != "p":
            rows.append("table")
            continue
        inside = bool(stack)
        p = w.Paragraph(node, style_map, stack)
        text = p.text
        role, level = p.role(first, False, ignore_alignment=True)
        if text:
            first = False
        if not text:
            rows.append("illustration" if p.has_graphic else "empty")
            continue
        if (inside or stack or p.toc or p.link_field or p.has_graphic or w._protected_front_matter(node)
                or role not in ("heading", "body")):
            rows.append("other")
            continue
        if role == "heading":
            peers[read_face(p)].append((index, level))
            rows.append("heading")
            continue
        if p.listed or w.META_RE.match(text) or LABEL.search(text):
            rows.append("other")
            continue
        if SENTENCE.search(text) or len(text) > (64 if text.isascii() else 32):
            rows.append("prose")
            body_faces[read_face(p)] += min(len(text), 160)
            continue
        if (prefix(text) or BODY_START.match(text) or len(text) < 2 or p.align in ("right", "end")
                or not re.search(r"[a-zA-Z\u3400-\u9fff]", text)):
            rows.append("other")
            continue
        rows.append("short")
        candidates.append((index, p, read_face(p), bool(TOPIC.search(text))))

    typical_face = body_faces.most_common(1)[0][0] if body_faces else None
    findings = {}
    for index, p, face, topic in candidates:
        next_role = next((s for s in rows[index+1:index+5] if s != "empty"), "")
        body_follows = next_role in ("prose", "table", "illustration")
        large = typical_face is not None and face.size >= typical_face.size + 2
        emphasis = (face.bold and (typical_face is None or not typical_face.bold)) or large
        group = peers.get(face, ())
        lo = bisect_left(group, (index - 50, 0))
        hi = bisect_right(group, (index + 50, 9))
        local = group[lo:hi]
        trusted_style = (local and len({level for _, level in local}) == 1
                         and body_follows and emphasis)
        marked_body = p.effective("outlineLvl") == "9"
        if trusted_style and not marked_body:
            level = local[0][1]
            findings[p.node] = dict(level=level, confidence="high", start=0,
                                    reason=f"无编号；字形与附近的{level}级标题一致，后接正文或图表")
        elif topic or (emphasis and body_follows):
            reason = ("原段落标为正文，外观或措辞像小节标题"
                      if marked_body else "无编号；段落措辞像小节标题" if topic
                      else "无编号；短段有突出排版，后接正文或图表")
            findings[p.node] = dict(level=0, confidence="review", start=0, reason=reason+"，请确认层级")
    return findings
