"""Create the repository's entirely synthetic formatting fixture; needs python-docx and Pillow."""
from io import BytesIO
from pathlib import Path
from docx import Document
from docx.shared import Inches
from PIL import Image, ImageDraw

def make(target):
    doc=Document()
    cp=doc.core_properties
    cp.title="纸序排版演示";cp.author="MxTools";cp.last_modified_by="MxTools";cp.comments="Synthetic test fixture"
    doc.add_heading("排版演示",level=1)
    doc.add_paragraph("这里是合成的正文，只用于演示文字和段落样式。")
    doc.add_heading("示例章节",level=2)
    doc.add_heading("表格与插图",level=3)
    doc.add_paragraph("表 1 示例数据",style="Caption")
    table=doc.add_table(rows=3,cols=2)
    for row,values in zip(table.rows,[("项目","数值"),("甲","12"),("乙","18")]):
        for cell,value in zip(row.cells,values):cell.text=value
    im=Image.new("RGB",(160,80),"white");paint=ImageDraw.Draw(im)
    paint.rectangle((16,28,60,70),fill="#447088");paint.rectangle((84,10,128,70),fill="#66a48e")
    output=BytesIO();im.save(output,format="PNG");output.seek(0)
    doc.add_picture(output,width=Inches(2))
    doc.add_paragraph("图 1 合成图示",style="Caption")
    doc.add_heading("样式检查",level=1);doc.add_paragraph("这段示例用来检验范围编辑，不含业务资料。")
    doc.sections[0].footer.paragraphs[0].text="纸序 · 演示样章"
    doc.save(target)

if __name__=="__main__":
    make(Path(__file__).resolve().parents[1]/"assets"/"sample.docx")
