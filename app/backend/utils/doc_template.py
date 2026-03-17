import os
from pathlib import Path
from typing import Dict, Optional

from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.backend.core.logger import Logger

logger = Logger(__name__)


class DocTemplateLoader:
    def __init__(self, template_dir: str = "./templates"):
        self.template_dir = Path(template_dir)
        self.template_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Document template loader initialized with directory: {self.template_dir}")

    def load_template(self, template_name: str) -> Document:
        template_path = self.template_dir / f"{template_name}.docx"

        if not template_path.exists():
            raise FileNotFoundError(f"Template file not found: {template_path}")

        document = Document(template_path)
        logger.info(f"Template loaded: {template_name}")
        return document

    def save_document(self, document: Document, output_path: str) -> str:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        document.save(output_file)
        logger.info(f"Document saved: {output_file}")
        return str(output_file)

    def set_font(self, paragraph, font_name: str = "宋体", font_size: int = 8):
        for run in paragraph.runs:
            run.font.name = font_name
            run.font.size = Pt(font_size)

    def set_alignment(self, paragraph, alignment: str = "left"):
        alignment_map = {
            "left": WD_ALIGN_PARAGRAPH.LEFT,
            "center": WD_ALIGN_PARAGRAPH.CENTER,
            "right": WD_ALIGN_PARAGRAPH.RIGHT,
            "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
        }

        paragraph.alignment = alignment_map.get(alignment, WD_ALIGN_PARAGRAPH.LEFT)

    def fill_table_cell(self, table, row: int, col: int, content: str,
                        font_name: str = "宋体", font_size: int = 8):
        cell = table.cell(row, col)
        cell.text = content
        for paragraph in cell.paragraphs:
            self.set_font(paragraph, font_name, font_size)

    def add_paragraph(self, document, text: str,
                      font_name: str = "宋体", font_size: int = 8,
                      alignment: str = "left", bold: bool = False) -> None:
        paragraph = document.add_paragraph()
        run = paragraph.add_run(text)
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run.bold = bold

        alignment_map = {
            "left": WD_ALIGN_PARAGRAPH.LEFT,
            "center": WD_ALIGN_PARAGRAPH.CENTER,
            "right": WD_ALIGN_PARAGRAPH.RIGHT,
            "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
        }
        paragraph.alignment = alignment_map.get(alignment, WD_ALIGN_PARAGRAPH.LEFT)

    def add_heading(self, document, text: str, level: int = 1,
                    font_name: str = "宋体", font_size: int = 8) -> None:
        paragraph = document.add_heading(level=level)
        run = paragraph.add_run(text)
        run.font.name = font_name
        run.font.size = Pt(font_size)
