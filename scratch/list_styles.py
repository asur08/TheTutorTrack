from docx import Document

doc = Document('TutorTrack_AI_Architecture.docx')
for style in doc.styles:
    if style.type == 1: # Paragraph styles
        print(style.name)
