import os
import random
from flask import Flask, render_template, url_for, flash, redirect, request, jsonify
from flask_login import LoginManager, login_required, current_user
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from groq import Groq
from flask import send_from_directory

load_dotenv()

from config import Config
from models import db, User, Subject, Note, Test, KnowledgeBase, QuestionPaper
from engines.extractor import extract_text_from_pdf
from engines.preprocessor import clean_text
from engines.keywords import extract_keywords
from engines.complexity import analyze_complexity
from engines.concept_graph import generate_concept_map
from engines.processor import extract_raw_text, ai_mine_knowledge

app = Flask(__name__)
app.config.from_object(Config)
app.config['SECRET_KEY'] = os.getenv("SECRET_KEY")

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

def get_ai_summary(text):
    try:
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": 
                f"Summarize these academic notes professionally for a student. Focus on core concepts and definitions: {text[:8000]}"}],
            max_tokens=500
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"AI Error: {e}")
        return "Summary could not be generated at this time."

db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = 'auth.login'
login_manager.login_message_category = 'info'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

for folder in [app.config['UPLOAD_FOLDER'], 'static/graphs']:
    if not os.path.exists(folder):
        os.makedirs(folder)

with app.app_context():
    db.create_all()

# ── HOME ──────────────────────────────────────────────────────────────────────

@app.route("/")
@app.route("/home")
@login_required
def home():
    user_subjects = Subject.query.filter_by(user_id=current_user.id).all()
    user_notes    = Note.query.filter_by(user_id=current_user.id).all()
    all_tests = []
    for s in user_subjects:
        all_tests.extend(s.tests)

    avg_score = 0
    if all_tests:
        avg_score = round(sum((t.score / t.total_marks) * 100 for t in all_tests) / len(all_tests), 1)

    overall_progress = 0
    subject_avgs = [s.avg_score for s in user_subjects if s.tests]
    if subject_avgs:
        overall_progress = round(sum(subject_avgs) / len(subject_avgs), 1)

    ranked   = sorted([s for s in user_subjects if s.tests], key=lambda s: s.avg_score)
    weakest  = ranked[0].name  if ranked else "---"
    strongest = ranked[-1].name if ranked else "---"

    dashboard = {
        "total_subjects":   len(user_subjects),
        "total_notes":      len(user_notes),
        "tests_taken":      len(all_tests),
        "avg_score":        avg_score,
        "overall_progress": overall_progress,
        "strongest":        strongest,
        "weakest":          weakest,
    }
    return render_template('home.html', dashboard=dashboard)

# ── UPLOAD ────────────────────────────────────────────────────────────────────

@app.route("/upload", methods=['GET', 'POST'])
@login_required
def upload():
    user_subjects = Subject.query.filter_by(user_id=current_user.id).all()

    if request.method == 'POST':
        file       = request.files.get('file')
        subject_id = request.form.get('subject_id')

        if not subject_id:
            flash("Please select a subject for this upload.", "warning")
            return redirect(url_for('upload'))

        if file and file.filename.endswith('.pdf'):
            filename  = secure_filename(file.filename)
            existing = Note.query.filter_by(
                user_id=current_user.id,
                filename=filename
            ).first()
            if existing:
                flash(f"'{filename}' has already been uploaded. Check your History or Subjects to find it.", "warning")
                return redirect(url_for('upload'))
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)

            try:
                raw_text = extract_text_from_pdf(file_path)
                if not raw_text or len(raw_text.strip()) == 0:
                    flash("Unable to read PDF. It might be empty or scanned.", "danger")
                    return redirect(url_for('upload'))

                cleaned_text   = clean_text(raw_text)
                summary_result = get_ai_summary(raw_text)
                complexity_data = analyze_complexity(raw_text)

                new_note = Note(
                    filename=filename,
                    content_raw=raw_text,
                    summary=summary_result,
                    user_id=current_user.id,
                    subject_id=int(subject_id)
                )
                db.session.add(new_note)
                db.session.flush()

                try:
                    qa_pairs = ai_mine_knowledge(raw_text)
                except Exception as e:
                    print(f"AI mining error: {e}")
                    qa_pairs = []

                for pair in qa_pairs:
                    entry = KnowledgeBase(
                        question=pair['question'],
                        answer=pair['answer'],
                        subject_id=int(subject_id),
                        note_id=new_note.id
                    )
                    db.session.add(entry)

                db.session.commit()
                flash(f"'{filename}' processed! {len(qa_pairs)} Q&A pairs mined.", "success")
                return redirect(url_for('subject_detail', subject_id=subject_id))

            except Exception as e:
                print(f"Pipeline Error: {e}")
                flash("Analysis failed. Please check your AI API key.", "danger")
                return redirect(url_for('upload'))

    return render_template('upload.html', subjects=user_subjects)

@app.route("/subjects/<int:subject_id>/upload_qp", methods=['POST'])
@login_required
def upload_qp(subject_id):
    from engines.processor import ai_extract_qp_questions, ai_cross_match

    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        flash("Unauthorized.", "danger")
        return redirect(url_for('subjects'))

    file = request.files.get('file')
    if not file or not file.filename.endswith('.pdf'):
        flash("Please upload a valid PDF.", "warning")
        return redirect(url_for('subject_detail', subject_id=subject_id))

    filename  = secure_filename(file.filename)
    path      = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(path)

    raw_text = extract_raw_text(path)

    # Save QP as a note flagged as question paper
    qp_note = Note(
        filename=filename,
        content_raw=raw_text,
        is_question_paper=True,
        user_id=current_user.id,
        subject_id=subject_id
    )
    db.session.add(qp_note)
    db.session.flush()

    # Extract questions from QP
    try:
        qp_questions = ai_extract_qp_questions(raw_text)
    except Exception as e:
        print(f"QP extraction error: {e}")
        qp_questions = []

    # Get all mined knowledge for this subject
    knowledge_items = KnowledgeBase.query.filter_by(subject_id=subject_id).all()

    matched = 0
    for q in qp_questions:
        try:
            matched_id = ai_cross_match(q['question'], knowledge_items)
        except Exception as e:
            print(f"Cross-match error: {e}")
            matched_id = None

        entry = QuestionPaper(
            question=q['question'],
            marks=q.get('marks', 8),
            module=q.get('module', 0),
            matched_knowledge_id=matched_id,
            note_id=qp_note.id,
            subject_id=subject_id
        )
        db.session.add(entry)
        if matched_id:
            matched += 1

    db.session.commit()
    flash(f"Question paper processed! {len(qp_questions)} questions extracted, {matched} matched to your notes.", "success")
    return redirect(url_for('subject_detail', subject_id=subject_id))

# ── AUTH BLUEPRINT ────────────────────────────────────────────────────────────

from auth import auth as auth_blueprint
app.register_blueprint(auth_blueprint)

# ── SUBJECTS ──────────────────────────────────────────────────────────────────

@app.route("/subjects")
@login_required
def subjects():
    user_subjects = Subject.query.filter_by(user_id=current_user.id).order_by(Subject.created_at.desc()).all()
    return render_template('subjects.html', subjects=user_subjects)

@app.route("/subjects/create", methods=['POST'])
@login_required
def create_subject():
    name = request.form.get('subj_name')
    if not name or name.strip() == "":
        flash("Subject name is required.", "danger")
        return redirect(url_for('subjects'))
    new_subject = Subject(name=name.strip(), user_id=current_user.id)
    db.session.add(new_subject)
    db.session.commit()
    flash(f"Subject '{name}' created!", "success")
    return redirect(url_for('subjects'))

@app.route("/subjects/<int:subject_id>")
@login_required
def subject_detail(subject_id):
    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects'))
    notes     = subject.notes
    knowledge = KnowledgeBase.query.filter_by(subject_id=subject_id).all()
    qp_questions = subject.qp_questions
    return render_template('subject_detail.html', subject=subject, notes=notes, knowledge=knowledge, qp_questions=qp_questions)

@app.route("/subjects/<int:subject_id>/upload", methods=['POST'])
@login_required
def upload_note(subject_id):
    file = request.files.get('file')
    if not file or file.filename == '':
        return redirect(url_for('subject_detail', subject_id=subject_id))

    filename = secure_filename(file.filename)
    existing = Note.query.filter_by(
        user_id=current_user.id,
        filename=filename
        ).first()
    if existing:
        flash(f"'{filename}' was already uploaded previously. Find it in the Study Hub.", "warning")
        return redirect(url_for('subject_detail', subject_id=subject_id))
    path     = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(path)
    raw_content = extract_raw_text(path)

    try:
        qa_pairs = ai_mine_knowledge(raw_content)
    except Exception as e:
        print(f"AI Error: {e}")
        qa_pairs = []

    new_note = Note(filename=filename, content_raw=raw_content, user_id=current_user.id, subject_id=subject_id)
    db.session.add(new_note)
    db.session.flush()

    for pair in qa_pairs:
        entry = KnowledgeBase(question=pair['question'], answer=pair['answer'],
                              subject_id=subject_id, note_id=new_note.id)
        db.session.add(entry)

    db.session.commit()
    flash(f"'{filename}' processed. {len(qa_pairs)} Q&A pairs added!", "success")
    return redirect(url_for('subject_detail', subject_id=subject_id))

@app.route("/subjects/delete/<int:subject_id>", methods=['POST'])
@login_required
def delete_subject(subject_id):
    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        return "Unauthorized", 403
    db.session.delete(subject)
    db.session.commit()
    flash("Subject deleted.", "info")
    return redirect(url_for('subjects'))

# ── TEST ──────────────────────────────────────────────────────────────────────
# BUG FIX: route now carries subject_id so generate_test() can receive it

@app.route("/subjects/<int:subject_id>/test")
@login_required
def generate_test(subject_id):
    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        flash("Unauthorized access.", "danger")
        return redirect(url_for('subjects'))

    all_knowledge = KnowledgeBase.query.filter_by(subject_id=subject_id).all()
    if len(all_knowledge) < 1:
        flash("Not enough knowledge mined yet. Upload more notes first!", "warning")
        return redirect(url_for('subject_detail', subject_id=subject_id))

    sample_size    = min(len(all_knowledge), 5)
    test_questions = random.sample(all_knowledge, sample_size)
    return render_template('test.html', subject=subject, questions=test_questions)

@app.route("/subjects/<int:subject_id>/test/submit", methods=['POST'])
@login_required
def submit_test(subject_id):
    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        return "Unauthorized", 403

    score = int(request.form.get('score', 0))
    total = int(request.form.get('total', 1))

    new_test = Test(score=score, total_marks=total, subject_id=subject_id)
    db.session.add(new_test)
    db.session.commit()
    flash(f"Test recorded! You scored {score}/{total}.", "success")
    return redirect(url_for('progress'))

@app.route("/subjects/<int:subject_id>/mcq")
@login_required
def generate_mcq(subject_id):
    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        flash("Unauthorized access.", "danger")
        return redirect(url_for('tests'))

    all_knowledge = KnowledgeBase.query.filter_by(subject_id=subject_id).all()
    if len(all_knowledge) < 1:
        flash("Not enough notes mined yet. Upload more PDFs first!", "warning")
        return redirect(url_for('tests'))

    sample_size = min(len(all_knowledge), 6)
    sampled = random.sample(all_knowledge, sample_size)
    # Pass only IDs — options are generated on demand via AJAX to stay within token limits
    queue = [[k.id, k.question] for k in sampled]
    return render_template('mcq_test.html', subject=subject, queue=queue, total=len(queue))


@app.route("/subjects/<int:subject_id>/mcq/question/<int:kb_id>")
@login_required
def mcq_single_question(subject_id, kb_id):
    """AJAX: generates options for one MCQ question on demand."""
    from engines.processor import ai_generate_mcq_options
    item = db.session.get(KnowledgeBase, kb_id)
    if not item or item.subject_id != subject_id:
        return jsonify({"error": "Not found"}), 404
    subject = db.session.get(Subject, subject_id)
    try:
        mcq = ai_generate_mcq_options(item.question, item.answer, subject.name)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    if not mcq:
        return jsonify({"error": "Generation failed"}), 500
    return jsonify({
        "id": item.id,
        "question": item.question,
        "options": mcq["options"],
        "correct_answer": mcq["correct_answer"]
    })


@app.route("/api/quote")
@login_required
def api_quote():
    """AJAX: generates a fresh motivational quote via Groq."""
    try:
        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content":
                "Give me ONE short original motivational quote (max 12 words) for a university student. "
                "Do NOT use a famous quote or a known author. Respond with ONLY the quote — no author, no quotation marks, no extra text."}],
            max_tokens=35,
            temperature=1.1
        )
        quote = response.choices[0].message.content.strip().strip('"').strip("'")
        return jsonify({"quote": quote})
    except Exception as e:
        print(f"[Quote API] Error: {e}")
        return jsonify({"quote": "One focused hour beats ten distracted ones."})


@app.route("/subjects/<int:subject_id>/save_test_score", methods=["POST"])
@login_required
def save_test_score(subject_id):
    """AJAX: saves MCQ score from the on-demand quiz flow."""
    subject = db.session.get(Subject, subject_id)
    if not subject or subject.user_id != current_user.id:
        return jsonify({"error": "Unauthorized"}), 403
    data = request.get_json()
    score = data.get("score", 0)
    total = data.get("total", 1)
    if total > 0:
        test = Test(score=score, total_marks=total, subject_id=subject_id)
        db.session.add(test)
        db.session.commit()
    return jsonify({"ok": True})

# ── PROGRESS ──────────────────────────────────────────────────────────────────

@app.route("/progress")
@login_required
def progress():
    user_subjects = Subject.query.filter_by(user_id=current_user.id).all()

    subject_data = []
    all_tests    = []
    for s in user_subjects:
        all_tests.extend(s.tests)
        subject_data.append({
            "name":        s.name,
            "avg_score":   s.avg_score,
            "tests_count": s.tests_count,
            "notes_count": s.notes_count,
        })

    overall_avg = 0
    if all_tests:
        overall_avg = round(sum((t.score / t.total_marks) * 100 for t in all_tests) / len(all_tests), 1)

    ranked   = sorted(subject_data, key=lambda x: x['avg_score'])
    weakest  = ranked[0]  if ranked else None
    strongest = ranked[-1] if ranked else None

    return render_template('progress.html',
                           subject_data=subject_data,
                           tests_taken=len(all_tests),
                           overall_avg=overall_avg,
                           weakest=weakest,
                           strongest=strongest)

# ── HISTORY ───────────────────────────────────────────────────────────────────

@app.route("/history")
@login_required
def history():
    user_notes = Note.query.filter_by(user_id=current_user.id).order_by(Note.id.desc()).all()
    return render_template('history.html', notes=user_notes)

@app.route("/delete_note/<int:note_id>", methods=['POST'])
@login_required
def delete_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        flash("Unauthorized action.", "danger")
        return redirect(url_for('history'))
    db.session.delete(note)
    db.session.commit()
    flash("Note deleted.", "success")
    return redirect(url_for('history'))

@app.route("/notes/view/<int:note_id>")
@login_required
def view_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        flash("Unauthorized.", "danger")
        return redirect(url_for('history'))
    return send_from_directory(
        app.config['UPLOAD_FOLDER'],
        note.filename,
        as_attachment=False
    )


# ── ACCOUNT MANAGEMENT ────────────────────────────────────────────────────────

from werkzeug.security import generate_password_hash, check_password_hash
 
@app.route("/account")
@login_required
def account():
    return render_template('account.html')
 
@app.route("/account/update", methods=['POST'])
@login_required
def update_account():
    action = request.form.get('action')
 
    if action == 'username':
        new_username = request.form.get('new_username', '').strip()
        if not new_username:
            flash("Username cannot be empty.", "warning")
        elif new_username == current_user.username:
            flash("That is already your username.", "info")
        elif User.query.filter_by(username=new_username).first():
            flash("That username is already taken.", "warning")
        else:
            current_user.username = new_username
            db.session.commit()
            flash("Username updated successfully!", "success")
 
    elif action == 'email':
        new_email        = request.form.get('new_email', '').strip().lower()
        confirm_password = request.form.get('confirm_password', '')
        if not new_email:
            flash("Email cannot be empty.", "warning")
        elif new_email == current_user.email:
            flash("That is already your email.", "info")
        elif User.query.filter_by(email=new_email).first():
            flash("That email is already in use.", "warning")
        elif not check_password_hash(current_user.password, confirm_password):
            flash("Password confirmation is incorrect.", "danger")
        else:
            current_user.email = new_email
            db.session.commit()
            flash("Email updated successfully!", "success")
 
    elif action == 'password':
        current_password    = request.form.get('current_password', '')
        new_password        = request.form.get('new_password', '')
        confirm_new_password = request.form.get('confirm_new_password', '')
        if not check_password_hash(current_user.password, current_password):
            flash("Current password is incorrect.", "danger")
        elif len(new_password) < 6:
            flash("New password must be at least 6 characters.", "warning")
        elif new_password != confirm_new_password:
            flash("New passwords do not match.", "warning")
        else:
            current_user.password = generate_password_hash(new_password, method='pbkdf2:sha256')
            db.session.commit()
            flash("Password updated successfully!", "success")
 
    return redirect(url_for('account'))
@app.route("/tests")
@login_required
def tests():
    user_subjects = Subject.query.filter_by(user_id=current_user.id).all()
    return render_template('tests.html', subjects=user_subjects) 
 
if __name__ == '__main__':
    app.run(debug=True)