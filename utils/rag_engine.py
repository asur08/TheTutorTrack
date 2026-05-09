import PyPDF2
import io

def extract_text_from_pdf(file_stream):
    """
    Extracts text from a PDF file stream.
    """
    try:
        reader = PyPDF2.PdfReader(file_stream)
        text = ""
        for page in reader.pages:
            content = page.extract_text()
            if content:
                text += content + "\n"
        return text.strip()
    except Exception as e:
        print(f"Error extracting PDF text: {e}")
        return None

def build_rag_context(resources):
    """
    Combines text from multiple StudyResource objects into a single context string.
    """
    context = ""
    for res in resources:
        if res.content_text:
            context += f"--- SOURCE: {res.title} ---\n"
            context += res.content_text + "\n\n"
    return context
