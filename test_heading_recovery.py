"""Check heading recovery through the same package API used by the workbench."""

from io import BytesIO
import unittest
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from test_formatting import SAMPLE, NS, VAL, document_root, paragraph_text
from wordfmt import analyze_document, format_document


def paragraph(text, style="Normal", extra=""):
    return (f'<w:p><w:pPr><w:pStyle w:val="{style}"/>{extra}</w:pPr>'
            f'<w:r><w:t>{escape(text)}</w:t></w:r></w:p>')


def docx_with(*blocks):
    """Reuse a real Word styles/relationships package, changing only its main story."""
    output = BytesIO()
    with ZipFile(SAMPLE) as source, ZipFile(output, "w") as target:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename == "word/document.xml":
                prefix, story = content.split(b"<w:body>", 1)
                _, section = story.rsplit(b"<w:sectPr", 1)
                content = prefix + b"<w:body>" + "".join(blocks).encode() + b"<w:sectPr" + section
            target.writestr(item, content)
    return output.getvalue()


def select_paragraph(data, text):
    return next(p for p in document_root(data).findall("w:body/w:p", NS) if paragraph_text(p) == text)


class HeadingRecoveryTests(unittest.TestCase):
    def test_visual_peer_in_body_style_can_be_recovered(self):
        def visual(text, style):
            run_properties = '<w:rPr><w:rFonts w:eastAsia="黑体"/><w:b/><w:sz w:val="32"/></w:rPr>'
            return paragraph(text, style, extra='<w:jc w:val="center"/>').replace("<w:r>", "<w:r>" + run_properties)

        target = "现场巡访记录"
        prose = "项目组安排专人走访三个点位，并把每次访谈的原始记录统一整理后归档。"
        src = docx_with(paragraph("调查报告", "Title"), visual("（一）现场调查", "Heading2"),
                        paragraph(prose), visual(target, "BodyText"), paragraph(prose))
        row = next(r for r in analyze_document(src)["headingMatches"] if r["text"] == target)
        self.assertEqual((row["level"], row["confidence"]), (2, "high"))
        self.assertTrue(row["reason"])
        self.assertEqual(row["start"], 0)

    def test_plain_topic_is_reviewed_but_body_sentences_stay_body(self):
        topic = "项目概况"
        normal = "项目组在周一核对了参与人数，并将调整意见逐项登记。"
        action = "请按时提交材料。"
        src = docx_with(paragraph("试运行报告", "Title"), paragraph(topic),
                        paragraph(normal), paragraph(action))
        matches = {row["text"]: row for row in analyze_document(src)["headingMatches"]}
        self.assertEqual((matches[topic]["confidence"], matches[topic]["level"]), ("review", 0))
        self.assertNotIn(normal, matches)
        self.assertNotIn(action, matches)
        out, _ = format_document(src, {"scope": ["headings"]})
        self.assertEqual(ET.tostring(select_paragraph(src, topic)), ET.tostring(select_paragraph(out, topic)))

    def test_previously_marked_body_is_never_automatically_promoted(self):
        title = "项目概况"
        src = docx_with(paragraph("调查报告", "Title"),
                        paragraph(title, extra='<w:outlineLvl w:val="9"/>'),
                        paragraph("项目组在三处点位测量标高，并复核了全部原始数据。"))
        info = analyze_document(src)
        choices = {r["text"]: r for r in info["headingParagraphs"] + info["headingMatches"]}
        self.assertIn(title, choices)
        self.assertEqual(choices[title].get("level", 0), 0)
        out, _ = format_document(src, {"scope": ["headings"]})
        self.assertEqual(ET.tostring(select_paragraph(src, title)), ET.tostring(select_paragraph(out, title)))

    def test_manual_promotion_applies_with_no_existing_candidates(self):
        target = "轮到小陈记录时，他把这句话留在最后。"
        other = "当天到场的志愿者逐人签到，傍晚收拾了桌椅。"
        for current_style in ("Normal", "BodyText"):
            with self.subTest(style=current_style):
                src = docx_with(paragraph(target, current_style), paragraph(other))
                info = analyze_document(src)
                self.assertEqual(info["headingMatches"], [])
                selected = next(row for row in info["headingParagraphs"] if row["text"] == target)
                options = {"scope": ["headings"], "headingOverrides": {selected["id"]: 3}}
                out, _ = format_document(src, options)
                p = select_paragraph(out, target)
                self.assertEqual(p.find("w:pPr/w:outlineLvl", NS).get(VAL), "2")
                self.assertEqual(p.find("w:pPr/w:pStyle", NS).get(VAL), "Heading3")
                self.assertEqual(ET.tostring(select_paragraph(src, other)), ET.tostring(select_paragraph(out, other)))
                ignored, _ = format_document(src, dict(options, scope=["tables"]))
                self.assertEqual(ET.tostring(select_paragraph(src, target)), ET.tostring(select_paragraph(ignored, target)))

    def test_original_paragraph_id_survives_inserting_a_table_caption(self):
        table = ("<w:tbl><w:tblPr/><w:tblGrid><w:gridCol w:w=\"1200\"/></w:tblGrid>"
                 "<w:tr><w:tc>" + paragraph("数量") + "</w:tc></w:tr></w:tbl>")
        target = "我把前一天的材料带到了会场。"
        old_heading = "（二）活动安排"
        src = docx_with(paragraph("项目报告", "Title"), paragraph(old_heading, "Heading2"),
                        table, paragraph(target))
        src, _ = format_document(src, {"scope": ["headings"], "headingNumbering": "decimal"})
        numbered = next(p for p in document_root(src).findall("w:body/w:p", NS)
                        if p.find("w:pPr/w:numPr", NS) is not None)
        selected = next(row for row in analyze_document(src)["headingParagraphs"] if row["text"] == target)
        out, _ = format_document(src, {"scope": ["headings", "tableCaption"],
                                       "headingOverrides": {selected["id"]: 4},
                                       "captionOptions": {"tablePosition": "above", "addTableCaptions": True}})
        self.assertEqual(analyze_document(out)["tableCaptions"], 1)
        self.assertEqual(select_paragraph(out, target).find("w:pPr/w:outlineLvl", NS).get(VAL), "3")
        after = select_paragraph(out, paragraph_text(numbered))
        self.assertEqual(ET.tostring(after.find("w:pPr/w:numPr", NS)), ET.tostring(numbered.find("w:pPr/w:numPr", NS)))

    def test_protected_material_cannot_be_promoted(self):
        blocks = [paragraph("项目报告", "Title"), paragraph("目录"),
                  paragraph("工序安排", "TOC1"), paragraph("图 1 基线", "Caption"),
                  paragraph("大家到门口登记了姓名。")]
        src = docx_with(*blocks)
        info = analyze_document(src)
        offered = {row["id"] for row in info["headingMatches"] + info["headingParagraphs"]}
        for i in range(4):
            with self.subTest(paragraph=i):
                self.assertNotIn(str(i), offered)
                with self.assertRaises(ValueError):
                    format_document(src, {"scope": ["headings"], "headingOverrides": {str(i): 1}})


if __name__ == "__main__":
    unittest.main()
