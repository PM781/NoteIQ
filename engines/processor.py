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
    """Strips markdown fences and parses JSON safely with fallback recovery."""
    import re as _re
    text = raw.strip()

    # Strip markdown fences
    if text.startswith("```"):
        parts = text.split("```")
        text = parts[1] if len(parts) > 1 else text
        if text.startswith("json"):
            text = text[4:]
    text = text.strip()

    # Attempt 1: direct parse
    try:
        result = json.loads(text)
        print(f"[Groq] {label}: parsed {len(result)} items")
        return result
    except json.JSONDecodeError:
        pass

    # Attempt 2: extract each {...} object individually and parse one by one
    # This handles cases where one bad object breaks the whole array
    recovered = []
    # Find all {...} blocks
    depth = 0
    start = None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                chunk = text[start:i+1]
                try:
                    obj = json.loads(chunk)
                    recovered.append(obj)
                except json.JSONDecodeError:
                    # Try sanitizing inner quotes in string values
                    try:
                        # Replace any unescaped quotes inside value strings
                        sanitized = _re.sub(
                            r'(?<=[:{,\[]\s*")(.+?)(?="[\s]*[,}\]])',
                            lambda m: m.group(0).replace('"', '\"'),
                            chunk,
                            flags=_re.DOTALL
                        )
                        obj = json.loads(sanitized)
                        recovered.append(obj)
                    except Exception:
                        pass  # skip truly broken objects
                start = None

    if recovered:
        print(f"[Groq] {label}: recovered {len(recovered)} items via fallback parser")
        return recovered

    print(f"[Groq] {label} JSON parse failed entirely\nRaw: {raw[:300]}")
    return []


# ── Text Extraction ────────────────────────────────────────────────────────

def extract_raw_text(filepath):
    """Parses text from PDF"""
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
    prompt = f"""You are analyzing VTU university exam notes for an engineering student.

Extract 8 key knowledge chunks from the text below.
Each chunk should cover one important concept and be suitable as a detailed answer to an 8-mark VTU exam question.

Rules:
- "question" must name the specific concept (e.g. "What is deadlock?", "Explain paging in OS")
- "marks" : look for patterns like [8M], (10), 8 Marks, etc. If not found use '?'
- "answer" must be detailed, exam-ready, 200-300 words
- Cover all major topics present in the text
- Respond ONLY in valid JSON array, no markdown, no extra text

Important: Do NOT extract page headers, instructions, or table headings.

Format:
[{{"question": "Write x /Differentiate x/ Explain x/What is x?", "answer": "detailed explanation..."}}]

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
- Marks allocated (typically 8 or 10)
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

# ── MCQ Generation ─────────────────────────────────────────────────────────

def ai_generate_mcq_options(question, correct_answer, subject_name=""):
    """
    Given a question and its correct answer, generates 3 plausible but wrong
    distractors. Returns a dict with 'options' (shuffled list of 4) and
    'correct_answer' (the exact correct option string).
    """
    import random as _random

    subject_hint = f" The subject is {subject_name}." if subject_name else ""

    prompt = f"""You are creating a multiple choice question for a university exam.{subject_hint}

Question: {question}

Correct answer: {correct_answer[:300]}

Generate exactly 3 WRONG but plausible distractor options for this question.
Each distractor should be a short, clear answer (1-2 sentences max) that sounds plausible but is factually incorrect 
Do NOT repeat the correct answer or rephrase it.

Respond ONLY in valid JSON, no markdown:
{{"distractors": ["wrong option 1", "wrong option 2", "wrong option 3"]}}"""

    raw = _ask(prompt, max_tokens=400)
    print(f"[Groq] mcq_options raw preview: {raw[:200]}")

    try:
        text = raw.strip()
        if text.startswith("```"):
            parts = text.split("```")
            text = parts[1] if len(parts) > 1 else text
            if text.startswith("json"):
                text = text[4:]
        text = text.strip()
        parsed = json.loads(text)
        distractors = parsed.get("distractors", [])
        if len(distractors) < 3:
            return None

        # Trim correct answer to a clean readable length
        correct_short = correct_answer[:250].strip()

        options = [correct_short] + [d[:250].strip() for d in distractors[:3]]
        _random.shuffle(options)

        return {
            "options": options,
            "correct_answer": correct_short
        }
    except (json.JSONDecodeError, KeyError) as e:
        print(f"[Groq] mcq_options parse error: {e}\nRaw: {raw[:300]}")
        return None