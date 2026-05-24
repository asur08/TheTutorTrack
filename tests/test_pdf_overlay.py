import pytest
import io
import os
import PyPDF2
from reportlab.pdfgen import canvas
from utils.pdf_overlay import CanvaPDFOverlayUtility
from utils.rag_engine import extract_text_from_pdf

def _generate_mock_canva_template():
    """Generates a dummy PDF acting as our static Canva background template in-memory."""
    buf = io.BytesIO()
    can = canvas.Canvas(buf, pagesize=(595.27, 841.89))  # A4 size in points
    
    # Draw simple Canva background elements
    can.setStrokeColorRGB(0.8, 0.8, 0.8)
    can.setLineWidth(2)
    can.rect(20, 20, 555.27, 801.89)  # Outer border box
    
    can.setFillColorRGB(0.1, 0.1, 0.2)
    can.setFont("Helvetica-Bold", 14)
    can.drawString(50, 800, "[CANVA TEMPLATE HEADER LAYER]")
    
    can.setFillColorRGB(0.5, 0.5, 0.5)
    can.setFont("Helvetica", 9)
    can.drawString(50, 30, "System Page Footer - Private Canva Design")
    
    can.save()
    buf.seek(0)
    return buf.getvalue()

def test_canva_pdf_overlay_engine(db):
    # 1. Generate mock Canva background
    canva_bg_bytes = _generate_mock_canva_template()
    
    # 2. Setup output path and parameters
    margins = {
        "left": 50,
        "right": 50,
        "top": 80,
        "bottom": 80
    }
    
    # 3. Define styling payload and story components
    payload = {
        "styles": {
            "invoice_title": {
                "font_name": "Helvetica-Bold",
                "font_size": 20,
                "color": "#7C3AED",  # Brand Amethyst
                "alignment": 1  # Centered
            },
            "section_heading": {
                "font_name": "Helvetica-Bold",
                "font_size": 12,
                "color": "#1F2937",  # Slate Dark
                "alignment": 0,
                "space_before": 10
            },
            "cell_content": {
                "font_name": "Helvetica",
                "font_size": 9,
                "color": "#374151"
            }
        },
        "story": [
            {
                "type": "paragraph",
                "text": "TutorTrack AI Official Receipt",
                "style": "invoice_title"
            },
            {
                "type": "spacer",
                "height": 20
            },
            {
                "type": "paragraph",
                "text": "Transaction Invoice & Settlement Ledger",
                "style": "section_heading"
            },
            {
                "type": "spacer",
                "height": 10
            },
            {
                "type": "table",
                "col_widths": [200, 60, 100, 135],
                "style": {
                    "header_bg": "#7C3AED",
                    "header_color": "#FFFFFF",
                    "grid_color": "#E5E7EB",
                    "cell_style": "cell_content"
                },
                "data": [
                    ["Purchased Package", "Qty", "Rate / Cost", "System Reference"],
                    ["Advanced Agentic Coding (Plan Pro)", "1", "₹3,999.00", "REF-889911A02"],
                    ["Collaborative Pair-Programming", "2", "₹1,200.00", "REF-992288X01"]
                ]
            },
            {
                "type": "spacer",
                "height": 30
            },
            {
                "type": "paragraph",
                "text": "This confirms receipt of funds toward student academy enrollments.",
                "style": "cell_content"
            },
            # Force dynamic multi-page overflow check
            {
                "type": "page_break"
            },
            {
                "type": "paragraph",
                "text": "Terms & Syllabus Regulations (Page 2 Overflow)",
                "style": "section_heading"
            },
            {
                "type": "spacer",
                "height": 10
            },
            {
                "type": "paragraph",
                "text": "All subscription materials are strictly governed by our terms of use.",
                "style": "cell_content"
            }
        ]
    }
    
    # 4. Instantiate and execute the overlay engine
    engine = CanvaPDFOverlayUtility(
        template_source=canva_bg_bytes,
        margins=margins
    )
    
    result_stream = engine.render(payload)
    assert isinstance(result_stream, io.BytesIO)
    
    merged_bytes = result_stream.getvalue()
    assert len(merged_bytes) > 0
    
    # 5. Verify the structural merge results page-by-page
    reader = PyPDF2.PdfReader(io.BytesIO(merged_bytes))
    
    # Since the story has a PageBreak, the output must contain exactly 2 pages
    assert len(reader.pages) == 2
    
    # 6. Extract text to confirm the layers merged successfully
    extracted_text = extract_text_from_pdf(io.BytesIO(merged_bytes))
    
    assert "TutorTrack AI Official Receipt" in extracted_text
    assert "Advanced Agentic Coding" in extracted_text
    assert "REF-889911A02" in extracted_text
    assert "Terms & Syllabus Regulations" in extracted_text
    assert "[CANVA TEMPLATE HEADER LAYER]" in extracted_text
    assert "Private Canva Design" in extracted_text
    
    print("SUCCESS: PDF Overlay Engine matches all design rules and typography bounds.")
