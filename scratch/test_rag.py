from reportlab.pdfgen import canvas
from utils.rag_engine import extract_text_from_pdf
import io
import os

def test_pdf_extraction():
    # 1. Create a dummy PDF
    packet = io.BytesIO()
    can = canvas.Canvas(packet)
    can.drawString(100, 750, "TutorTrack Study Lab Test Document")
    can.drawString(100, 730, "This is a sample text for the AI RAG system.")
    can.drawString(100, 710, "Fact: The capital of France is Paris.")
    can.drawString(100, 690, "Fact: Photosynthesis is the process used by plants to convert light energy into chemical energy.")
    can.save()
    packet.seek(0)
    
    # 2. Extract text
    print("Extracting text from generated PDF...")
    text = extract_text_from_pdf(packet)
    
    print("--- EXTRACTED TEXT ---")
    print(text)
    print("----------------------")
    
    # 3. Verify
    if "Photosynthesis" in text and "Paris" in text:
        print("SUCCESS: Text extraction works correctly.")
    else:
        print("FAILURE: Text extraction failed or is incomplete.")

if __name__ == "__main__":
    test_pdf_extraction()
