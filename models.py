from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

# --- 1. USER & SUBJECT (Primary Containers) ---
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(60), nullable=False)
    subjects = db.relationship('Subject', backref='owner', lazy=True, cascade="all, delete-orphan")

class Subject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    # Relationships
    notes = db.relationship('Note', backref='subject', lazy=True, cascade="all, delete-orphan")
    tests = db.relationship('Test', backref='subject', lazy=True, cascade="all, delete-orphan")
    knowledge_entries = db.relationship('KnowledgeBase', backref='subject', lazy=True, cascade="all, delete-orphan")
    qp_questions = db.relationship('QuestionPaper', backref='subject', lazy=True, cascade="all, delete-orphan")

    @property
    def notes_count(self): return len(self.notes)
    
    @property
    def tests_count(self): return len(self.tests)

    @property
    def avg_score(self):
        if not self.tests: return 0
        total_pct = sum((t.score / t.total_marks) * 100 for t in self.tests)
        return round(total_pct / len(self.tests), 1)

# --- 2. NOTES & TESTS (Activity Records) ---
class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(100), nullable=False)
    date_uploaded = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    content_raw = db.Column(db.Text, nullable=False)
    summary = db.Column(db.Text)
    is_question_paper = db.Column(db.Boolean, default=False)  # ADD THIS
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)
    
    extracted_knowledge = db.relationship('KnowledgeBase', backref='source_note', lazy=True, cascade="all, delete-orphan")
    qp_questions = db.relationship('QuestionPaper', backref='source_note', lazy=True, cascade="all, delete-orphan")

class Test(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    score = db.Column(db.Float, nullable=False)
    total_marks = db.Column(db.Float, nullable=False)
    date_created = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)

# --- 3. KNOWLEDGE BASE (The AI Mining Core) ---
class KnowledgeBase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text, nullable=False)
    topic_tag = db.Column(db.String(100)) # e.g., "Photosynthesis"
    difficulty = db.Column(db.String(20), default="Medium")
    
    # Tracking for Progress Section
    mastery_score = db.Column(db.Integer, default=0) # 0-100 based on test performance
    
    # Foreign Keys
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)
    note_id = db.Column(db.Integer, db.ForeignKey('note.id'), nullable=False)

# --- 4. QUESTION PAPER (VTU Exam Prep Core) ---
class QuestionPaper(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.Text, nullable=False)
    marks = db.Column(db.Integer, default=8)
    module = db.Column(db.Integer, default=0)
    date_added = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    # Cross-match result — points to the best KnowledgeBase answer
    matched_knowledge_id = db.Column(db.Integer, db.ForeignKey('knowledge_base.id'), nullable=True)
    matched_knowledge = db.relationship('KnowledgeBase', foreign_keys=[matched_knowledge_id])

    # Foreign Keys
    note_id = db.Column(db.Integer, db.ForeignKey('note.id'), nullable=False)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)    