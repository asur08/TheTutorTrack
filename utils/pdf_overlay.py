"""
CanvaPDFOverlayUtility - Universal Pixel-Perfect PDF Overlay Engine.
A highly modular utility to dynamically overlay ReportLab flowable text layers
onto static Canva background PDF templates in-memory.
"""

import io
import os
import pypdf
from reportlab import rl_config
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfgen import canvas

# Text in a PDF can hold an <img> tag. Never let one fetch a web address or
# open a file on the server.
rl_config.trustedSchemes = ["data"]


class CanvaPDFOverlayUtility:
    """
    Universal PDF engine that overlays dynamic ReportLab flowable layers
    directly onto pre-designed Canva background PDF templates in-memory.
    """

    def __init__(self, template_source, output_destination=None, margins=None):
        """
        Initialize the overlay engine.

        :param template_source: File path (str) or file-like object (BytesIO) pointing to the Canva template.
        :param output_destination: File path (str) to write the final PDF. If None, render returns BytesIO.
        :param margins: Dictionary of margins in points: {"top": 36, "bottom": 36, "left": 36, "right": 36}.
                        Defaults to standard 0.5-inch margins (36 points) on all sides.
        """
        self.template_source = template_source
        self.output_destination = output_destination

        # Default 0.5 inch margins
        self.margins = {
            "top": 36,
            "bottom": 36,
            "left": 36,
            "right": 36
        }
        if margins:
            self.margins.update(margins)

        # Enforce leading ratio (20% to 25% larger than font size)
        self.leading_multiplier = 1.25

    def render(self, payload):
        """
        Generate the dynamic transparent text layer and merge it on top of the Canva template.

        :param payload: Dictionary containing:
                        - "styles": Dictionary of text styles (font_name, font_size, color, alignment).
                        - "story": List of flowable item dictionaries (type, text, style, height, etc.).
        :return: BytesIO containing the final merged PDF if output_destination is None, else writes to disk.
        """
        # 1. Read Canva template and retrieve its page dimensions
        template_bytes = self._read_source_bytes(self.template_source)
        template_reader = pypdf.PdfReader(io.BytesIO(template_bytes))

        if len(template_reader.pages) == 0:
            raise ValueError("Template PDF contains no pages.")

        # Determine canvas page size matching the template's first page bounds
        first_page = template_reader.pages[0]
        mediabox = first_page.mediabox
        page_width = float(mediabox.width)
        page_height = float(mediabox.height)
        page_size = (page_width, page_height)

        # 2. Build transparent ReportLab text layer flowables in-memory
        transparent_pdf_buffer = io.BytesIO()

        # Configure layout document template
        doc = SimpleDocTemplate(
            transparent_pdf_buffer,
            pagesize=page_size,
            leftMargin=self.margins["left"],
            rightMargin=self.margins["right"],
            topMargin=self.margins["top"],
            bottomMargin=self.margins["bottom"]
        )

        # Set up typography styles
        styles_map = self._create_styles(payload.get("styles"))

        # Convert payload story elements into ReportLab flowable items
        story = self._build_flowables(payload.get("story", []), styles_map, page_width - self.margins["left"] - self.margins["right"])

        # Render transparent PDF document
        doc.build(story)
        transparent_pdf_buffer.seek(0)

        # 3. Merge transparent text layer on top of Canva template page-by-page
        merged_pdf_bytes = self._merge_layers(template_bytes, transparent_pdf_buffer.read(), page_size)

        if self.output_destination:
            if isinstance(self.output_destination, str):
                with open(self.output_destination, "wb") as f:
                    f.write(merged_pdf_bytes)
                return self.output_destination
            elif hasattr(self.output_destination, "write"):
                self.output_destination.write(merged_pdf_bytes)
                return self.output_destination

        return io.BytesIO(merged_pdf_bytes)

    def _read_source_bytes(self, source):
        """Read source template into memory bytes with robust fallback if file path does not exist."""
        if isinstance(source, bytes):
            return source
        elif isinstance(source, io.BytesIO):
            return source.getvalue()
        elif isinstance(source, str):
            if not os.path.exists(source):
                # Programmatically generate a beautiful bordered fallback template
                buf = io.BytesIO()
                can = canvas.Canvas(buf, pagesize=(595.27, 841.89))  # A4 size in points
                # Draw a brand amethyst border and outer layout
                can.setStrokeColorRGB(124/255, 58/255, 237/255)  # Brand Amethyst #7C3AED
                can.setLineWidth(1.5)
                can.rect(25, 25, 545.27, 791.89)  # Outer boundary

                can.setStrokeColorRGB(229/255, 231/255, 235/255)  # Light gray inner spacer
                can.setLineWidth(0.5)
                can.rect(28, 28, 539.27, 785.89)

                can.save()
                buf.seek(0)
                return buf.getvalue()
            with open(source, "rb") as f:
                return f.read()
        elif hasattr(source, "read"):
            return source.read()
        else:
            raise TypeError("Unsupported template source type.")

    def _create_styles(self, custom_styles=None):
        """Build and return custom styles mapping, programmatically enforcing typography rules."""
        styles_map = getSampleStyleSheet()

        # Enforce typography line spacing on default styles first
        for key in list(styles_map.byName.keys()):
            style = styles_map[key]
            if hasattr(style, "fontSize") and hasattr(style, "leading"):
                style.leading = int(style.fontSize * self.leading_multiplier)

        if not custom_styles:
            return styles_map

        # Map custom styles into the styles dictionary
        for name, config in custom_styles.items():
            font_name = config.get("font_name", "Helvetica")
            font_size = config.get("font_size", 10)

            # Programmatically enforce vertical line-spacing (20% to 25% larger than size)
            leading = config.get("leading")
            if leading is None:
                leading = int(font_size * self.leading_multiplier)
            else:
                # Validate the custom leading to be at least 20% larger to prevent overlaps
                min_leading = int(font_size * 1.20)
                if leading < min_leading:
                    leading = min_leading

            # Parse Hexadecimal color codes cleanly
            color_hex = config.get("color", "#000000")
            color = colors.HexColor(color_hex)

            alignment = config.get("alignment", 0)  # 0=Left, 1=Center, 2=Right, 4=Justified

            p_style = ParagraphStyle(
                name=name,
                fontName=font_name,
                fontSize=font_size,
                leading=leading,
                textColor=color,
                alignment=alignment,
                spaceAfter=config.get("space_after", 6),
                spaceBefore=config.get("space_before", 0)
            )
            styles_map.add(p_style)

        return styles_map

    def _build_flowables(self, story_data, styles, printable_width):
        """Convert payload story instructions into dynamic ReportLab Flowable objects."""
        flowables = []

        for element in story_data:
            el_type = element.get("type")

            if el_type == "paragraph":
                text = element.get("text", "")
                style_name = element.get("style", "Normal")
                style = styles[style_name] if style_name in styles else styles["Normal"]
                flowables.append(Paragraph(text, style))

            elif el_type == "spacer":
                height = element.get("height", 10)
                flowables.append(Spacer(1, height))

            elif el_type == "page_break":
                flowables.append(PageBreak())

            elif el_type == "table":
                raw_data = element.get("data", [])
                col_widths = element.get("col_widths")

                # Check for explicit styling configs
                table_style_config = element.get("style", {})

                # ReportLab table cell text wrapping: Wrap all raw strings in Paragraph Flowables
                formatted_data = []
                cell_style_name = table_style_config.get("cell_style", "Normal")
                cell_style = styles[cell_style_name] if cell_style_name in styles else styles["Normal"]

                for r_idx, row in enumerate(raw_data):
                    formatted_row = []
                    for val in row:
                        if isinstance(val, (str, int, float)):
                            # Use bold style for table header cells if header background is active
                            if r_idx == 0 and "header_bg" in table_style_config:
                                header_style = ParagraphStyle(
                                    'TableHeaderTemp',
                                    parent=cell_style,
                                    fontName=table_style_config.get("header_font", "Helvetica-Bold"),
                                    textColor=colors.HexColor(table_style_config.get("header_color", "#FFFFFF"))
                                )
                                formatted_row.append(Paragraph(str(val), header_style))
                            else:
                                formatted_row.append(Paragraph(str(val), cell_style))
                        else:
                            formatted_row.append(val)
                    formatted_data.append(formatted_row)

                # Initialize Table with defined dimensions
                t = Table(formatted_data, colWidths=col_widths)

                # Build custom pixel-perfect alignments and backgrounds using ReportLab TableStyles
                t_styles = [
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 6),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
                ]

                # Exact color branding layout alignments
                if "header_bg" in table_style_config:
                    t_styles.append(('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(table_style_config["header_bg"])))

                grid_color_hex = table_style_config.get("grid_color")
                if grid_color_hex:
                    t_styles.append(('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor(grid_color_hex)))
                else:
                    # Default light border if none explicitly disabled
                    if table_style_config.get("show_border", True):
                        t_styles.append(('LINEBELOW', (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")))

                t.setStyle(TableStyle(t_styles))
                flowables.append(t)

            elif el_type == "keep_together":
                sub_story_data = element.get("content", [])
                sub_flowables = self._build_flowables(sub_story_data, styles, printable_width)
                flowables.append(KeepTogether(sub_flowables))

        return flowables

    def _merge_layers(self, template_bytes, transparent_pdf_bytes, page_size):
        """Merge dynamic ReportLab transparent PDF bytes page-by-page on top of Canva PDF bytes."""
        template_reader = pypdf.PdfReader(io.BytesIO(template_bytes))
        layer_reader = pypdf.PdfReader(io.BytesIO(transparent_pdf_bytes))
        writer = pypdf.PdfWriter()

        num_template_pages = len(template_reader.pages)
        num_layer_pages = len(layer_reader.pages)

        # Loop through ReportLab text layer pages
        for idx in range(num_layer_pages):
            text_page = layer_reader.pages[idx]

            # Dual-Layer rule merging logic
            if idx < num_template_pages:
                # Layer on top of corresponding static Canva page
                bg_page = template_reader.pages[idx]

                # Copy properties to retain Canva design bytes completely unchanged
                new_page = pypdf.PageObject.create_blank_page(
                    width=page_size[0],
                    height=page_size[1]
                )
                new_page.merge_page(bg_page)
                new_page.merge_page(text_page)
                writer.add_page(new_page)
            else:
                # Handle overflow: Append transparent layer on top of a blank subsequent page
                blank_page = pypdf.PageObject.create_blank_page(
                    width=page_size[0],
                    height=page_size[1]
                )
                blank_page.merge_page(text_page)
                writer.add_page(blank_page)

        # Build combined bytes output buffer
        out_buf = io.BytesIO()
        writer.write(out_buf)
        return out_buf.getvalue()
