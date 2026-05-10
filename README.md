# NoteIQ — AI-Powered Smart Notes Analyser

> An intelligent study companion for engineering (VTU) students. Upload your notes, let AI mine the knowledge, and prepare for exams using your own material.

---

## What it does

NoteIQ transforms passive PDF notes into an active learning system. Upload your subject notes and the AI automatically extracts structured Q&A pairs, generates practice tests, and — most importantly — cross-matches real VTU exam questions against answers found in your own uploaded notes.

**Core features:**

- **Knowledge mining** — AI reads your PDFs and extracts 8-12 exam-ready Q&A pairs per document
- **Active recall tests** — reveal-and-grade yourself on mined questions
- **MCQ tests** — multiple choice questions generated from your notes with instant feedback
- **VTU Exam Prep** — upload a past question paper and AI maps every exam question to the best matching answer in your notes
- **Progress tracking** — scores recorded per subject, overall average computed, strongest/weakest subject identified
- **Subject organisation** — all notes, knowledge, and tests are organised by course subject
- **Dark mode** — full light/dark theme toggle with localStorage persistence

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Flask 3.0, Flask-Login, Flask-SQLAlchemy |
| Database | SQLite (via SQLAlchemy ORM) |
| AI / LLM | Groq API — LLaMA 3.1-8b-instant |
| PDF extraction | PyMuPDF, PyPDF2 |
| NLP pre-processing | spaCy, NLTK |
| Frontend | HTML, CSS (custom), JavaScript, Chart.js |
| Auth | Werkzeug PBKDF2-SHA256 password hashing |

---

## Project structure

```
NoteIQ/
├── app.py                  # Main Flask app, all route handlers
├── auth.py                 # Auth blueprint (login, register, logout)
├── models.py               # SQLAlchemy models
├── config.py               # App configuration
├── engines/
│   ├── processor.py        # Groq AI pipeline (mine, extract, cross-match)
│   ├── extractor.py        # PDF text extraction
│   ├── preprocessor.py     # spaCy text cleaning
│   ├── keywords.py         # TF-IDF keyword extraction
│   ├── complexity.py       # Readability scoring
│   └── concept_graph.py    # Concept relationship mapping
├── templates/              # Jinja2 HTML templates
├── static/
│   ├── css/style.css       # Full custom stylesheet with CSS variables
│   └── img/                # Logo and UI assets
├── uploads/                # User-uploaded PDFs (gitignored)
├── instance/site.db        # SQLite database (gitignored)
├── .env                    # API keys (gitignored — see setup)
└── requirements.txt
```

---

## Setup and installation

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/NoteIQ.git
cd NoteIQ
```

### 2. Create and activate a virtual environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Download NLP models

```bash
python -m spacy download en_core_web_sm
python -c "import nltk; nltk.download('punkt'); nltk.download('punkt_tab')"
```

### 5. Create your `.env` file

Create a file named `.env` in the project root with the following:

```
SECRET_KEY=your-secret-key-here
GROQ_API_KEY=your-groq-api-key-here
```

Get your free Groq API key at [console.groq.com](https://console.groq.com)

### 6. Run the app

```bash
python app.py
```

Visit `http://127.0.0.1:5000` in your browser.

---

## Environment variables

| Variable | Description |
|---|---|
| `SECRET_KEY` | Flask session signing key — set any long random string |
| `GROQ_API_KEY` | Groq API key for LLM access |

---

## Database

The SQLite database is created automatically on first run via `db.create_all()`. No manual migration needed for a fresh setup.

If you are updating an existing database with new model columns, run:

```bash
python -c "
from app import app
from models import db
with app.app_context():
    with db.engine.connect() as conn:
        conn.execute(db.text('ALTER TABLE note ADD COLUMN is_question_paper BOOLEAN DEFAULT 0'))
        conn.commit()
    print('Migration done.')
"
```

---

## Usage walkthrough

1. **Register** an account and log in
2. **Create a subject** (e.g. DBMS, OS, CN)
3. **Upload notes** — go to Upload Notes or open a subject and click Upload Notes. The AI mines Q&A pairs automatically
4. **Take a test** — go to Tests, pick a subject, choose Active Recall or MCQ
5. **Upload a question paper** — open a subject, click Upload QP. AI extracts all questions and matches them to your notes
6. **View Exam Prep** — open the subject's Exam Prep tab to see every past exam question paired with your own notes answer
7. **Track progress** — the Progress page shows scores, averages, and subject rankings

---

## Notes on free tier limits

NoteIQ uses the Groq free tier which allows **14,400 requests per day**. Each PDF upload uses approximately 1-3 API calls depending on whether cross-matching is also triggered. For normal student usage this limit is more than sufficient.

---

## Acknowledgements

Built as an academic project for VTU-affiliated engineering students.  
Powered by [Groq](https://groq.com) · [Flask](https://flask.palletsprojects.com) · [spaCy](https://spacy.io)