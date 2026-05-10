import os
import json
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq
from PyPDF2 import PdfReader
from docx import Document
from pptx import Presentation

load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# ── Helper ─────────────────────────────────────────────────────────────────

def _ask(prompt, max_tokens=2048):
    """Single Groq call — returns raw text response."""
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=0.3
    )
    return response.choices[0].message.content.strip()


def _parse_json(raw, label="response"):
    """Strips markdown fences and parses JSON safely."""
    text = raw.strip()
    if text.startswith("```"):
        parts = text.split("```")
        text = parts[1] if len(parts) > 1 else text
        if text.startswith("json"):
            text = text[4:]
    text = text.strip()
    try:
        result = json.loads(text)
        print(f"[Groq] {label}: parsed {len(result)} items")
        return result
    except json.JSONDecodeError as e:
        print(f"[Groq] {label} JSON parse failed: {e}\nRaw: {raw[:300]}")
        return []


# ── Text Extraction ────────────────────────────────────────────────────────

def extract_raw_text(filepath):
    """Parses text from PDF, DOCX, or PPTX files."""
    ext = os.path.splitext(filepath)[1].lower()
    text = ""
    if ext == ".pdf":
        reader = PdfReader(filepath)
        text = " ".join([
            p.extract_text() for p in reader.pages if p.extract_text()
        ])
    elif ext == ".docx":
        text = "\n".join([p.text for p in Document(filepath).paragraphs])
    elif ext == ".pptx":
        prs = Presentation(filepath)
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    text += shape.text + "\n"
    return text


# ── Knowledge Mining ───────────────────────────────────────────────────────

def ai_mine_knowledge(text):
    """
    Extracts topic-based knowledge chunks from student notes.
    Each chunk is a self-contained answer to a potential VTU exam question.
    """
    prompt = f"""You are analyzing VTU university exam notes for an Indian engineering student.

Extract 8-12 key knowledge chunks from the text below.
Each chunk should cover one important concept and be suitable as a detailed answer to an 8-mark VTU exam question.

Rules:
- "question" must name the specific concept (e.g. "What is deadlock?", "Explain paging in OS")
- "answer" must be detailed, exam-ready, 150-200 words
- Cover all major topics present in the text
- Respond ONLY in valid JSON array, no markdown, no extra text

Format:
[{{"question": "What is X?", "answer": "detailed explanation..."}}]

Notes text:
{text[:12000]}"""

    raw = _ask(prompt, max_tokens=3000)
    print(f"[Groq] mine_knowledge raw preview: {raw[:200]}")
    return _parse_json(raw, "mine_knowledge")


# ── Question Paper Extraction ──────────────────────────────────────────────

def ai_extract_qp_questions(text):
    """Extracts all questions from a VTU question paper PDF."""
    prompt = f"""You are analyzing a VTU university question paper.

Extract ALL exam questions from the text below.
For each question identify:
- The full question text
- Marks allocated (typically 8 or 16)
- Module number if visible (else use 0)

Respond ONLY in valid JSON array, no markdown, no extra text:
[{{"question": "...", "marks": 8, "module": 1}}]

Question paper text:
{text[:12000]}"""

    raw = _ask(prompt, max_tokens=2000)
    print(f"[Groq] extract_qp raw preview: {raw[:200]}")
    return _parse_json(raw, "extract_qp")


# ── Cross Matching ─────────────────────────────────────────────────────────

def ai_cross_match(qp_question, knowledge_items):
    """
    Matches a VTU exam question to the most relevant
    knowledge chunk mined from the student's notes.
    Returns the ID of the best matching KnowledgeBase entry.
    """
    if not knowledge_items:
        return None

    knowledge_text = "\n".join([
        f"ID:{k.id} | TOPIC: {k.question} | PREVIEW: {k.answer[:200]}"
        for k in knowledge_items
    ])

    prompt = f"""You are matching a VTU exam question to the most relevant study note chunk.

VTU Exam Question:
"{qp_question}"

Available knowledge chunks from the student's notes:
{knowledge_text[:6000]}

Which chunk ID best answers this exam question?
Consider topic similarity and content relevance.
Respond ONLY with the numeric ID — nothing else, no explanation."""

    raw = _ask(prompt, max_tokens=10)
    print(f"[Groq] cross_match result: {raw}")
    try:
        return int(raw.strip())
    except ValueError:
        # Try extracting first number if model adds extra text
        import re
        nums = re.findall(r'\d+', raw)
        return int(nums[0]) if nums else None