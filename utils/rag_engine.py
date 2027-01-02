"""Text from uploaded PDFs, for the study lab.

A small PDF can take minutes and gigabytes to read, so each one is read in a
process of its own with limits, away from the web server.
"""
import logging
import os
import subprocess
import sys

import pypdf

logger = logging.getLogger(__name__)

MAX_PAGES = 300
MAX_CHARS = 500_000
MAX_SECONDS = 20
MAX_MEMORY = 512 * 1024 * 1024


def _read_pdf(path, max_pages, max_chars) -> str:
    text = ""
    for number, page in enumerate(pypdf.PdfReader(path).pages):
        if number >= max_pages or len(text) >= max_chars:
            break
        content = page.extract_text()
        if content:
            text += content + "\n"
    return text.strip()[:max_chars]


def extract_text_from_pdf(path):
    """Text of the PDF at ``path``, or None if it cannot be read in time."""
    try:
        done = subprocess.run(
            [sys.executable, os.path.abspath(__file__), str(path), str(MAX_PAGES), str(MAX_CHARS)],
            capture_output=True, timeout=MAX_SECONDS, check=True,
            env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"},
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("Could not read an uploaded PDF: %s", type(exc).__name__)
        return None
    return done.stdout.decode("utf-8", "replace")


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


if __name__ == "__main__":
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
    except (ImportError, ValueError, OSError):
        pass  # not on this system; the time limit still holds
    sys.stdout.write(_read_pdf(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])).encode("utf-8", "replace").decode())
