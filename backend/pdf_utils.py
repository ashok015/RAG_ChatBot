import os
import fitz
import zipfile
import csv
import xml.etree.ElementTree as ET
from langchain_text_splitters import RecursiveCharacterTextSplitter


def extract_text_from_pdf(file_path: str) -> str:
    """Extracts all text from a PDF using PyMuPDF."""
    document = fitz.open(file_path)
    pages = []
    for page in document:
        pages.append(page.get_text())
    return "\n".join(pages)


def extract_text_from_docx(file_path: str) -> str:
    """Extracts all text from a DOCX file using standard zipfile and xml parsing."""
    try:
        with zipfile.ZipFile(file_path) as docx:
            xml_content = docx.read('word/document.xml')
        root = ET.fromstring(xml_content)
        # Namespace map
        namespaces = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        
        # Extract text elements
        paragraphs = []
        for p in root.findall('.//w:p', namespaces):
            texts = [t.text for t in p.findall('.//w:t', namespaces) if t.text]
            if texts:
                paragraphs.append("".join(texts))
        return "\n".join(paragraphs)
    except Exception as e:
        print(f"Error reading docx {file_path}: {e}")
        return ""


def extract_text_from_txt(file_path: str) -> str:
    """Extracts all text from a plain text file."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as e:
        print(f"Error reading txt {file_path}: {e}")
        return ""


def extract_text_from_csv(file_path: str) -> str:
    """Extracts text from a CSV file, representing rows as space-separated tokens."""
    rows = []
    try:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            reader = csv.reader(f)
            for row in reader:
                rows.append(" ".join(row))
        return "\n".join(rows)
    except Exception as e:
        print(f"Error reading csv {file_path}: {e}")
        return ""


def extract_text(file_path: str, filename: str) -> str:
    """Routes to the correct text extractor based on the file extension."""
    ext = os.path.splitext(filename.lower())[1]
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    elif ext == ".docx":
        return extract_text_from_docx(file_path)
    elif ext in [".txt", ".md", ".py", ".json", ".xml", ".html"]:
        return extract_text_from_txt(file_path)
    elif ext == ".csv":
        return extract_text_from_csv(file_path)
    else:
        raise ValueError(f"Unsupported file format: {ext}")


def chunk_text(text: str, chunk_size: int = 1000, chunk_overlap: int = 200) -> list[str]:
    """Splits long text into chunks for embedding and retrieval."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
    )
    return splitter.split_text(text)
