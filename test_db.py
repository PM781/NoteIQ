from app import app, db
from models import User, Subject, Note, KnowledgeBase

with app.app_context():
    # 1. Clear existing data for a clean test
    db.drop_all()
    db.create_all()

    # 2. Add a Test User
    user = User(username="SharPM", email="test@noteiq.com", password="hashed_password")
    db.session.add(user)
    db.session.commit()

    # 3. Add a Subject
    sub = Subject(name="Data Structures", user_id=user.id)
    db.session.add(sub)
    db.session.commit()

    # 4. Add a Note
    note = Note(
        filename="Lecture_1.pdf", 
        content_raw="Binary Search Trees are hierarchical data structures...",
        user_id=user.id,
        subject_id=sub.id
    )
    db.session.add(note)
    db.session.commit()

    # 5. Add Manual Q&A to KnowledgeBase
    qa = KnowledgeBase(
        question="What is the time complexity of searching a BST?",
        answer="O(log n) in a balanced tree.",
        topic_tag="Binary Search Trees",
        subject_id=sub.id,
        note_id=note.id
    )
    db.session.add(qa)
    db.session.commit()

    print("✅ Database Stability Test Passed: All models and relationships are active.")