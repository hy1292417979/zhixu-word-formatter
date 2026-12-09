"""Regression checks for exporting independently configurable Word styles."""

import unittest
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from wordfmt import analyze_document, editor_presets, format_document


SAMPLE = Path(__file__).parent / "assets" / "sample.docx"
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
}
VAL = "{" + NS["w"] + "}val"


def document_root(data):
    with ZipFile(BytesIO(data)) as archive:
        return ET.fromstring(archive.read("word/document.xml"))


def paragraph_text(node):
    return "".join(t.text or "" for t in node.findall(".//w:t", NS))


class FormattingTests(unittest.TestCase):
    def setUp(self):
        self.original = SAMPLE.read_bytes()
        self.rules = editor_presets()["report"]

    def test_second_and_third_level_headings_keep_independent_sizes(self):
        self.rules["textStyles"]["h2"]["size"] = 17.5
        self.rules["textStyles"]["h3"]["size"] = 11
        output, stats = format_document(self.original, self.rules)
        sizes = {}
        for p in document_root(output).findall("w:body/w:p", NS):
            outline = p.find("w:pPr/w:outlineLvl", NS)
            if outline is not None:
                sizes[int(outline.get(VAL)) + 1] = p.find("w:r/w:rPr/w:sz", NS).get(VAL)
        self.assertEqual(stats["headingLevels"], {"1": 2, "2": 1, "3": 1})
        self.assertEqual((sizes[2], sizes[3]), ("35", "22"))

    def test_moving_existing_captions_is_idempotent_with_auto_caption_enabled(self):
        self.rules["captionOptions"].update(tablePosition="below", figurePosition="above",
                                            addTableCaptions=True, addFigureCaptions=True)
        output = self.original
        for _ in range(2):
            output, _ = format_document(output, self.rules)
            blocks = list(document_root(output).find("w:body", NS))
            table = next(i for i, b in enumerate(blocks) if b.tag == "{" + NS["w"] + "}tbl")
            figure = next(i for i, b in enumerate(blocks) if b.find(".//wp:inline", NS) is not None)
            self.assertTrue(paragraph_text(blocks[table + 1]).startswith("表 1"))
            self.assertTrue(paragraph_text(blocks[figure - 1]).startswith("图 1"))
            info = analyze_document(output)
            self.assertEqual((info["tableCaptions"], info["figureCaptions"]), (1, 1))

    def test_three_line_table_and_fixed_width_preserve_asset_bytes(self):
        self.rules["tableStyle"]["mode"] = "threeLine"
        self.rules["imageStyle"].update(widthMode="fixed", widthCm=8)
        output, _ = format_document(self.original, self.rules)
        root = document_root(output)
        self.assertEqual(root.find(".//w:tblBorders/w:insideV", NS).get(VAL), "nil")
        self.assertEqual(root.find(".//w:tr/w:tc/w:tcPr/w:tcBorders/w:bottom", NS).get(VAL), "single")
        self.assertEqual(root.find(".//wp:inline/wp:extent", NS).get("cx"), "2880000")
        with ZipFile(BytesIO(self.original)) as source, ZipFile(BytesIO(output)) as result:
            self.assertEqual(set(source.namelist()), set(result.namelist()))
            for name in source.namelist():
                if name.startswith(("word/media/", "word/footer")) or name.endswith(".rels"):
                    self.assertEqual(source.read(name), result.read(name), name)

    def test_scope_changes_only_requested_blocks(self):
        before = list(document_root(self.original).find("w:body", NS))
        info = analyze_document(self.original)
        body_ids = {int(b["id"]) for b in info["preview"] if b["type"] == "body"}
        table_ids = {i for i, node in enumerate(before) if node.tag == "{" + NS["w"] + "}tbl"}
        caption_ids = {int(b["id"]) for b in info["preview"] if b["type"] == "tableCaption"}
        self.rules.update(bodyFont="楷体", fontSize=18, headingNumbering="decimal")
        self.rules["imageStyle"].update(widthMode="fixed", widthCm=5, border="thin")
        self.rules["textStyles"]["tableCaption"].update(size=20)
        self.rules["captionOptions"].update(figurePosition="above", addFigureCaptions=True)
        for scope, expected in [(["body"], body_ids), (["tables"], table_ids),
                                (["tables", "tableCaption"], table_ids | caption_ids)]:
            with self.subTest(scope=scope):
                output, stats = format_document(self.original, dict(self.rules, scope=scope))
                after = list(document_root(output).find("w:body", NS))
                self.assertEqual(len(before), len(after))
                changed = {i for i, (a,b) in enumerate(zip(before,after)) if ET.tostring(a) != ET.tostring(b)}
                self.assertEqual(changed, expected)
                self.assertEqual(stats["renumberedHeadings"], 0)
                with ZipFile(BytesIO(self.original)) as a, ZipFile(BytesIO(output)) as b:
                    self.assertEqual(a.namelist(), b.namelist())
                    for name in a.namelist():
                        if name != "word/document.xml":
                            self.assertEqual(a.read(name), b.read(name))

    def test_heading_letters_are_editable_word_numbers(self):
        self.rules.update(scope=["headings"], headingNumbering="decimal",
                          headingLetter={"level": 1, "format": "lowerWrapped"})
        output, _ = format_document(self.original, self.rules)
        reimported = analyze_document(output)["headingMatches"]
        first_level = [row for row in reimported if row["level"] == 1]
        self.assertEqual([row["autoLabel"] for row in first_level], ["（a）", "（b）"])
        self.assertTrue(all(row["generatedNumbering"] for row in first_level))


if __name__ == "__main__":
    unittest.main()
