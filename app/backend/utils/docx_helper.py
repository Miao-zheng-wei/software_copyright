from pathlib import Path
from typing import Dict, List, Optional

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

from app.backend.core.logger import Logger
from app.backend.utils.doc_template import DocTemplateLoader

logger = Logger(__name__)


class DocxHelper:
    def __init__(self, template_dir: str = "./templates"):
        self.loader = DocTemplateLoader(template_dir)
        logger.info("DocxHelper initialized")

    def create_application_form(self, data: Dict, output_path: str) -> str:
        doc = Document()

        style = doc.styles['Normal']
        style.font.name = '宋体'
        style.font.size = Pt(8)

        title = doc.add_heading('计算机软件著作权登记申请表', level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.add_heading('一、软件基本信息', level=1)
        table = doc.add_table(rows=6, cols=4)
        table.style = 'Table Grid'

        headers = [
            ['软件名称', data.get('software_name', ''), '版本号', data.get('version', 'V1.0')],
            ['软件类型', data.get('software_type', 'Web应用'), '分类号', data.get('category_code', '')],
            ['开发完成日期', data.get('completion_date', ''), '首次发表日期', data.get('first_publish_date', '')],
            ['著作权人', data.get('copyright_holder', ''), '国籍', data.get('country', '中国')],
            ['权利取得方式', data.get('rights_acquisition', '原始取得'), '权利范围', data.get('rights_scope', '全部权利')],
            ['软件简称', data.get('software_short_name', ''), '著作权人类型', data.get('holder_type', '个人')],
        ]

        for i, row_data in enumerate(headers):
            for j, cell_text in enumerate(row_data):
                table.cell(i, j).text = cell_text

        doc.add_heading('二、软件功能和技术特点', level=1)
        paragraph = doc.add_paragraph(data.get('function_description', ''))
        paragraph.format = WD_ALIGN_PARAGRAPH.JUSTIFY

        doc.add_heading('三、源代码文档', level=1)
        doc.add_paragraph('源代码鉴别材料：')
        doc.add_paragraph(f'代码行数：{data.get('code_lines', '3000')}行')
        doc.add_paragraph(f'前后端比例：{data.get('frontend_backend_ratio', '50:50')}')

        doc.add_heading('四、使用手册文档', level=1)
        doc.add_paragraph('使用手册鉴别材料：')
        doc.add_paragraph(f'字数：{data.get('manual_words', '4000')}字')
        doc.add_paragraph(f'页数：{data.get('manual_pages', '10')}页')

        return self.loader.save_document(doc, output_path)

    def create_code_manual(self, code_data: Dict, output_path: str) -> str:
        doc = Document()

        style = doc.styles['Normal']
        style.font.name = '宋体'
        style.font.size = Pt(8)

        title = doc.add_heading('代码手册', level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        doc.add_heading('一、前端代码', level=1)
        frontend_code = code_data.get('frontend_code', '')
        doc.add_paragraph(frontend_code[:500] + '...')

        doc.add_heading('二、后端代码', level=1)
        backend_code = code_data.get('backend_code', '')
        doc.add_paragraph(backend_code[:500] + '...')

        doc.add_heading('三、项目说明', level=1)
        readme = code_data.get('readme_content', '')
        doc.add_paragraph(readme)

        return self.loader.save_document(doc, output_path)

    def create_use_manual(self, manual_data: Dict, output_path: str) -> str:
        doc = Document()

        style = doc.styles['Normal']
        style.font.name = '宋体'
        style.font.size = Pt(8)

        title = doc.add_heading('使用说明书', level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        content = manual_data.get('manual_content', '')
        for line in content.split('\n'):
            if line.startswith('# '):
                doc.add_heading(line[2:], level=1)
            elif line.startswith('## '):
                doc.add_heading(line[3:], level=2)
            elif line.startswith('### '):
                doc.add_heading(line[4:], level=3)
            elif line.startswith('- '):
                doc.add_paragraph(line[2:], style='List Bullet')
            elif line.strip():
                doc.add_paragraph(line)

        return self.loader.save_document(doc, output_path)

    def add_image_to_doc(self, doc: Document, image_path: str,
                         width: float = 6.0, height: float = None) -> None:
        from docx.shared import Inches

        image_path = Path(image_path)
        if not image_path.exists():
            logger.warning(f"Image not found: {image_path}")
            return

        try:
            if height:
                doc.add_picture(str(image_path), width=Inches(width), height=Inches(height))
            else:
                doc.add_picture(str(image_path), width=Inches(width))
        except Exception as e:
            logger.error(f"Failed to add image: {e}")

    def set_cell_text(self, cell, text: str, font_name: str = '宋体',
                      font_size: int = 8, bold: bool = False,
                      alignment: str = 'left') -> None:
        cell.text = text
        for paragraph in cell.paragraphs:
            for run in paragraph.runs:
                run.font.name = font_name
                run.font.size = Pt(font_size)
                run.bold = bold

            alignment_map = {
                'left': WD_ALIGN_PARAGRAPH.LEFT,
                'center': WD_ALIGN_PARAGRAPH.CENTER,
                'right': WD_ALIGN_PARAGRAPH.RIGHT,
                'justify': WD_ALIGN_PARAGRAPH.JUSTIFY,
            }
            paragraph.alignment = alignment_map.get(alignment, WD_ALIGN_PARAGRAPH.LEFT)

    def add_table(self, doc: Document, rows: int, cols: int,
                  style: str = 'Table Grid') -> None:
        return doc.add_table(rows=rows, cols=cols, style=style)

    def add_page_break(self, doc: Document) -> None:
        doc.add_page_break()
