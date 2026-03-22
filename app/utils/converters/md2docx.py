import argparse
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image

logger = logging.getLogger(__name__)

TABLE_STYLES = {
    "academic_three_line": {
        "name": "academic_three_line",
        "header": {
            "background": "FFFFFF",
            "align": "center",
            "bold": True,
            "font_size": 12,
        },
        "rows": {
            "odd": {"background": "FFFFFF"},
            "even": {"background": "FFFFFF"},
        },
        "borders": {
            "top": {"style": "single", "size": "12", "color": "000000"},
            "header_bottom": {"style": "single", "size": "8", "color": "000000"},
            "bottom": {"style": "single", "size": "12", "color": "000000"},
            "left": {"style": "none", "size": "0", "color": "000000"},
            "right": {"style": "none", "size": "0", "color": "000000"},
        },
    },
    "academic_striped": {
        "name": "academic_striped",
        "header": {
            "background": "4472C4",
            "align": "center",
            "bold": True,
            "font_size": 12,
        },
        "rows": {
            "odd": {"background": "FFFFFF"},
            "even": {"background": "D9E1F2"},
        },
        "borders": {
            "top": {"style": "single", "size": "4", "color": "2F5496"},
            "inner_horizontal": {"style": "single", "size": "2", "color": "D9E1F2"},
            "bottom": {"style": "single", "size": "4", "color": "2F5496"},
            "left": {"style": "single", "size": "4", "color": "2F5496"},
            "right": {"style": "single", "size": "4", "color": "2F5496"},
        },
    },
    "simple_grid": {
        "name": "simple_grid",
        "header": {
            "background": "F2F2F2",
            "align": "left",
            "bold": True,
            "font_size": 12,
        },
        "rows": {
            "odd": {"background": "FFFFFF"},
            "even": {"background": "FFFFFF"},
        },
        "borders": {
            "top": {"style": "single", "size": "4", "color": "000000"},
            "inner_horizontal": {"style": "single", "size": "4", "color": "000000"},
            "bottom": {"style": "single", "size": "4", "color": "000000"},
            "left": {"style": "single", "size": "4", "color": "000000"},
            "right": {"style": "single", "size": "4", "color": "000000"},
        },
    },
    "minimal": {
        "name": "minimal",
        "header": {
            "background": "FFFFFF",
            "align": "left",
            "bold": True,
            "font_size": 12,
        },
        "rows": {
            "odd": {"background": "FFFFFF"},
            "even": {"background": "FFFFFF"},
        },
        "borders": {
            "top": {"style": "single", "size": "6", "color": "000000"},
            "inner_horizontal": {"style": "none", "size": "0", "color": "000000"},
            "bottom": {"style": "single", "size": "6", "color": "000000"},
            "left": {"style": "none", "size": "0", "color": "000000"},
            "right": {"style": "none", "size": "0", "color": "000000"},
        },
    },
}


def get_table_style(style_name: str) -> dict:
    return TABLE_STYLES.get(style_name, TABLE_STYLES["academic_three_line"])


class PandocMdDocxConverter:
    def __init__(
        self,
        template_path: Optional[str] = None,
        use_default_template: bool = False,
        mermaid_images_dir: str = "output/temp_mermaid_images",
        mermaid_dpi: int = 600,
        max_image_width_cm: float = 16.0,
        max_image_height_cm: float = 25.0,
        add_image_border: bool = False,
        enhance_tables: bool = True,
        table_style: str = "academic_three_line",
    ):
        self.template_path = template_path
        self.use_default_template = use_default_template
        self.mermaid_images_dir = Path(mermaid_images_dir)
        self.mermaid_dpi = max(96, min(600, mermaid_dpi))

        self.max_image_width_cm = max_image_width_cm
        self.max_image_height_cm = max_image_height_cm
        self.add_image_border = add_image_border

        self.enhance_tables = enhance_tables
        self.table_style = table_style

        if "output" in str(self.mermaid_images_dir):
            output_dir = Path("output")
            if not output_dir.exists():
                output_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"Created directory: {output_dir}")

        if use_default_template and not template_path:
            self.template_path = str(Path(__file__).parent / "templates" / "docx_template.docx")

    def convert_file_to_docx(
        self,
        input_file: str,
        output_file: str,
        process_mermaid: bool = True,
        cleanup_temp: bool = False,
    ) -> str:
        input_path = Path(input_file)
        output_path = Path(output_file)

        if not input_path.exists():
            raise FileNotFoundError(f"Input file not found: {input_file}")

        output_path.parent.mkdir(parents=True, exist_ok=True)

        logger.info(f"Converting {input_file} to {output_file}")

        try:
            with open(input_path, "r", encoding="utf-8") as f:
                md_content = f.read()

            temp_dir = None
            if process_mermaid and self._has_mermaid_diagrams(md_content):
                logger.info("Processing Mermaid diagrams...")
                md_content, temp_dir = self._process_mermaid_diagrams(md_content, input_path.parent)

            with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False, encoding="utf-8") as temp_md:
                temp_md.write(md_content)
                temp_md_path = temp_md.name

            try:
                self._convert_with_pandoc(temp_md_path, str(output_path))
                logger.info(f"Successfully converted to {output_file}")

            finally:
                os.unlink(temp_md_path)

            if cleanup_temp and temp_dir and temp_dir.exists():
                shutil.rmtree(temp_dir)
                logger.info(f"Cleaned up temporary directory: {temp_dir}")

            return str(output_file)

        except Exception as e:
            logger.error(f"Conversion failed: {e}")
            raise

    def _has_mermaid_diagrams(self, md_content: str) -> bool:
        return bool(re.search(r"```mermaid", md_content))

    def _process_mermaid_diagrams(self, md_content: str, base_dir: Path) -> Tuple[str, Optional[Path]]:
        temp_dir = self.mermaid_images_dir.resolve()
        temp_dir.mkdir(parents=True, exist_ok=True)

        mermaid_pattern = re.compile(r"```mermaid\n(.*?)\n```", re.DOTALL)
        mermaid_blocks = list(mermaid_pattern.finditer(md_content))

        if not mermaid_blocks:
            return md_content, None

        try:
            updated_content = self._render_mermaid_with_playwright(md_content, mermaid_blocks, temp_dir, base_dir)
            return updated_content, temp_dir
        except ImportError:
            logger.warning("Playwright not available. Mermaid diagrams will remain as code blocks.")
            logger.warning("Install playwright: pip install playwright && playwright install chromium")
            return md_content, temp_dir
        except Exception as e:
            logger.warning(f"Failed to render Mermaid diagrams: {e}")
            logger.warning("Mermaid diagrams will remain as code blocks.")
            return md_content, temp_dir

    def _fix_mermaid_syntax(self, content: str) -> str:
        content = content.replace(""", '"').replace(""", '"').replace("'", "'").replace("'", "'")
        return content

    def _render_mermaid_with_playwright(
        self,
        md_content: str,
        mermaid_blocks: list,
        temp_dir: Path,
        base_dir: Path,
    ) -> str:
        from playwright.sync_api import sync_playwright

        updated_content = md_content
        image_counter = 0

        with sync_playwright() as p:
            browser = p.chromium.launch()

            scale_factor = self.mermaid_dpi / 96.0

            base_width = 1600
            base_height = 1200

            page = browser.new_page(
                viewport={"width": base_width, "height": base_height},
                device_scale_factor=scale_factor,
            )

            for match in reversed(mermaid_blocks):
                mermaid_code = match.group(1)
                mermaid_code = self._fix_mermaid_syntax(mermaid_code)
                image_filename = f"mermaid_{image_counter}.png"
                image_path = temp_dir / image_filename

                html_content = f"""
                <!DOCTYPE html>
                <html>
                <head>
                    <meta charset="UTF-8">
                    <style>
                        body {{
                            margin: 0;
                            padding: 20px;
                            display: flex;
                            justify-content: center;
                            align-items: center;
                            background: white;
                            min-height: 100vh;
                        }}
                        .mermaid {{
                            background: white;
                            padding: 15px;
                            font-size: 16px;
                        }}
                        svg {{
                            max-width: none !important;
                            height: auto !important;
                            display: block !important;
                        }}
                    </style>
                </head>
                <body>
                    <pre class="mermaid">
{mermaid_code}
                    </pre>
                    <script type="module">
                        import mermaid from 'https://unpkg.com/mermaid@11/dist/mermaid.esm.min.mjs';

                        mermaid.initialize({{
                            startOnLoad: true,
                            theme: 'default',
                            securityLevel: 'loose',
                            fontSize: 16,
                            fontFamily: 'Arial, "Microsoft YaHei", sans-serif',
                            flowchart: {{
                                useMaxWidth: false,
                                htmlLabels: true,
                                curve: 'basis',
                                padding: 10
                            }},
                            sequence: {{
                                useMaxWidth: false,
                                diagramMarginX: 10,
                                diagramMarginY: 10,
                                boxMargin: 8,
                                messageMargin: 25
                            }}
                        }});
                    </script>
                </body>
                </html>
                """

                try:
                    with tempfile.NamedTemporaryFile(mode="w", suffix=".html", delete=False, encoding="utf-8") as temp_html:
                        temp_html.write(html_content)
                        temp_html_path = temp_html.name

                    try:
                        page.goto(f"file://{temp_html_path}", wait_until="domcontentloaded")

                        try:
                            page.wait_for_selector(".mermaid svg", timeout=10000)
                        except:
                            pass

                        page.wait_for_timeout(2000)

                        mermaid_element = page.query_selector(".mermaid")
                        if mermaid_element:
                            mermaid_element.screenshot(
                                path=str(image_path),
                                type="png",
                                scale="device",
                            )

                            try:
                                with Image.open(image_path) as img:
                                    width, height = img.size

                                    width_cm = width * 2.54 / self.mermaid_dpi
                                    height_cm = height * 2.54 / self.mermaid_dpi

                                    logger.info(f"原始图片尺寸: {width}x{height}px ({width_cm:.2f}×{height_cm:.2f}cm)")

                                    max_width_cm = self.max_image_width_cm
                                    max_height_cm = self.max_image_height_cm

                                    needs_resize = False
                                    new_width, new_height = width, height

                                    if width_cm > max_width_cm or height_cm > max_height_cm:
                                        needs_resize = True

                                        width_ratio = max_width_cm / width_cm if width_cm > max_width_cm else 1.0
                                        height_ratio = max_height_cm / height_cm if height_cm > max_height_cm else 1.0

                                        scale_factor = min(width_ratio, height_ratio)

                                        new_width = int(width * scale_factor)
                                        new_height = int(height * scale_factor)

                                        resized_img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
                                        resized_img.save(image_path)

                                        new_width_cm = new_width * 2.54 / self.mermaid_dpi
                                        new_height_cm = new_height * 2.54 / self.mermaid_dpi

                                        logger.info(f"图片已缩放: {width}x{height}px ({width_cm:.1f}×{height_cm:.1f}cm) -> {new_width}x{new_height}px ({new_width_cm:.1f}×{new_height_cm:.1f}cm)")
                                    else:
                                        logger.info(f"图片尺寸合适: {width}x{height}px ({width_cm:.1f}×{height_cm:.1f}cm)，无需缩放")

                                    if self.add_image_border:
                                        try:
                                            border_width = 3
                                            border_color = (200, 200, 200)
                                            bordered_img = Image.new('RGB',
                                                (new_width + border_width*2, new_height + border_width*2),
                                                border_color
                                            )
                                            bordered_img.paste(Image.open(image_path), (border_width, border_width))
                                            bordered_img.save(image_path)
                                            logger.info(f"已添加图片边框: {border_width}px")
                                        except Exception as border_err:
                                            logger.warning(f"添加边框失败: {border_err}")

                                    try:
                                        img_with_dpi = Image.open(image_path)
                                        img_with_dpi.save(image_path, dpi=(self.mermaid_dpi, self.mermaid_dpi))
                                    except:
                                        pass

                            except Exception as e:
                                logger.warning(f"图片尺寸检查或缩放失败: {e}")

                            image_abs_path = image_path.resolve()
                            image_path_str = str(image_abs_path).replace("\\", "/")

                            image_ref = f'\n\n![]({image_path_str})\n\n'
                            updated_content = (
                                updated_content[: match.start()] + image_ref + updated_content[match.end() :]
                            )
                            image_counter += 1
                            logger.info(f"Converted Mermaid diagram to {image_filename}")

                    finally:
                        os.unlink(temp_html_path)

                except Exception as e:
                    logger.warning(f"Failed to convert Mermaid diagram: {e}")
                    continue

            logger.info("All Mermaid diagrams processed, proceeding to conversion...")

        return updated_content

    def _convert_with_pandoc(self, input_path: str, output_path: str):
        try:
            import pypandoc
        except ImportError:
            raise ImportError(
                "pypandoc-binary is not installed. "
                "Please install it using: pip install pypandoc-binary"
            )

        extra_args = [
            "--syntax-highlighting=pygments",
        ]

        if self.template_path:
            extra_args.append(f"--reference-doc={self.template_path}")

        logger.info(f"Converting to DOCX, extra args: {extra_args}")

        pypandoc.convert_file(
            source_file=input_path,
            format="markdown",
            to="docx",
            outputfile=output_path,
            extra_args=extra_args,
        )

        if self.enhance_tables:
            logger.info("Applying academic table styling to DOCX...")
            self._apply_table_styling_to_docx(output_path)

    def _apply_table_styling_to_docx(self, docx_path: str):
        try:
            from docx import Document
            from docx.oxml.ns import qn
            from docx.oxml import OxmlElement
            from docx.enum.text import WD_ALIGN_PARAGRAPH
        except ImportError:
            logger.warning("python-docx not installed. Skipping table styling.")
            logger.warning("Install with: pip install python-docx")
            return

        try:
            style_config = get_table_style(self.table_style)

            logger.info(f"Applying table style: {style_config['name']}")

            doc = Document(docx_path)
            table_count = 0

            for table in doc.tables:
                table_count += 1
                logger.info(f"Processing table with {len(table.rows)} rows")

                first_row_idx = 0
                last_row_idx = len(table.rows) - 1

                for i, row in enumerate(table.rows):
                    for cell in row.cells:
                        is_header = (i == first_row_idx)
                        is_last_row = (i == last_row_idx)
                        is_odd_row = (i % 2 == 1)

                        if is_header:
                            bg_color = style_config["header"]["background"]
                            self._set_cell_shading(cell, bg_color)

                            for paragraph in cell.paragraphs:
                                align_str = style_config["header"]["align"]
                                if align_str == "center":
                                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                elif align_str == "left":
                                    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                                elif align_str == "right":
                                    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT

                                for run in paragraph.runs:
                                    if style_config["header"]["bold"]:
                                        run.font.bold = True
                                    if "font_size" in style_config["header"]:
                                        from docx.shared import Pt
                                        run.font.size = Pt(style_config["header"]["font_size"])

                        else:
                            if is_odd_row:
                                bg_color = style_config["rows"]["odd"]["background"]
                            else:
                                bg_color = style_config["rows"]["even"]["background"]
                            self._set_cell_shading(cell, bg_color)

                        self._apply_style_borders(cell, is_header, is_last_row, style_config)

            doc.save(docx_path)
            logger.info(f"Applied '{style_config['name']}' styling to {table_count} table(s)")

        except Exception as e:
            logger.warning(f"Failed to apply table styling: {e}")
            import traceback
            logger.warning(traceback.format_exc())

    def _set_cell_shading(self, cell, fill_color):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        tc_pr = cell._element.get_or_add_tcPr()

        existing_shd = tc_pr.find(qn('w:shd'))
        if existing_shd is not None:
            tc_pr.remove(existing_shd)

        shd = OxmlElement('w:shd')
        shd.set(qn('w:fill'), fill_color)
        tc_pr.append(shd)

    def _apply_style_borders(self, cell, is_header, is_last_row, style_config):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        tc_pr = cell._element.get_or_add_tcPr()

        existing_borders = tc_pr.find(qn('w:tcBorders'))
        if existing_borders is not None:
            tc_pr.remove(existing_borders)

        tc_borders = OxmlElement('w:tcBorders')
        borders = style_config["borders"]

        if is_header:
            border_config = borders["top"]
        else:
            border_config = borders.get("inner_horizontal", borders["top"])
        self._add_border(tc_borders, 'top', border_config)

        if is_header:
            border_config = borders["header_bottom"]
        elif is_last_row:
            border_config = borders["bottom"]
        else:
            border_config = borders.get("inner_horizontal", {"size": "0", "color": "000000", "style": "none"})
        self._add_border(tc_borders, 'bottom', border_config)

        self._add_border(tc_borders, 'left', borders["left"])
        self._add_border(tc_borders, 'right', borders["right"])

        tc_pr.append(tc_borders)

    def _add_border(self, tc_borders, border_name, border_config):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        border = OxmlElement(f'w:{border_name}')
        border.set(qn('w:val'), border_config.get("style", "single"))
        border.set(qn('w:sz'), str(border_config.get("size", "4")))
        border.set(qn('w:space'), '0')
        border.set(qn('w:color'), border_config.get("color", "000000"))
        tc_borders.append(border)


def convert_md_file_to_docx(
    input_file: str,
    output_file: str,
    template: Optional[str] = None,
    mermaid_dpi: int = 600,
    no_mermaid: bool = False,
    max_image_width_cm: float = 16.0,
    max_image_height_cm: float = 25.0,
    add_image_border: bool = False,
    enhance_tables: bool = True,
    table_style: str = "academic_three_line",
) -> str:
    converter = PandocMdDocxConverter(
        template_path=template,
        mermaid_dpi=mermaid_dpi,
        max_image_width_cm=max_image_width_cm,
        max_image_height_cm=max_image_height_cm,
        add_image_border=add_image_border,
        enhance_tables=enhance_tables,
        table_style=table_style,
    )

    return converter.convert_file_to_docx(
        input_file=input_file,
        output_file=output_file,
        process_mermaid=not no_mermaid,
    )


def convert_md_to_docx(
    md_text: str,
    output_file: str,
    template: Optional[str] = None,
    mermaid_dpi: int = 600,
    no_mermaid: bool = False,
    max_image_width_cm: float = 16.0,
    max_image_height_cm: float = 25.0,
    add_image_border: bool = False,
    enhance_tables: bool = True,
    table_style: str = "academic_three_line",
) -> str:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False, encoding="utf-8") as temp_md:
        temp_md.write(md_text)
        temp_md_path = temp_md.name

    try:
        return convert_md_file_to_docx(
            input_file=temp_md_path,
            output_file=output_file,
            template=template,
            mermaid_dpi=mermaid_dpi,
            no_mermaid=no_mermaid,
            max_image_width_cm=max_image_width_cm,
            max_image_height_cm=max_image_height_cm,
            add_image_border=add_image_border,
            enhance_tables=enhance_tables,
            table_style=table_style,
        )
    finally:
        os.unlink(temp_md_path)
