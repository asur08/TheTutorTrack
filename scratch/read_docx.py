from docx import Document
import sys

try:
    doc = Document('TutorTrack_AI_Architecture.docx')
    for p in doc.paragraphs:
        if p.style and p.style.name and p.style.name.startswith('Heading'):
            print(f"{p.style.name}: {p.text}")
except Exception as e:
    print(f"Error: {e}")
