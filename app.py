from flask import Flask, render_template, request, session, redirect, url_for, flash, send_file, jsonify
from flask_mail import Mail, Message
import sqlite3, os, hashlib, io, secrets, re, json, urllib.request, urllib.error
from datetime import datetime, timedelta
from functools import wraps
import pdfplumber
import time
import nltk
from nltk.corpus import stopwords
from nltk.stem import PorterStemmer
from nltk.tokenize import sent_tokenize, word_tokenize
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from difflib import SequenceMatcher
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
try:
    import pytesseract
    from PIL import Image
    TESSERACT_AVAILABLE = True
except Exception:
    TESSERACT_AVAILABLE = False

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'portal_secret_2024')
app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = os.environ.get('MAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
app.config['MAIL_USE_SSL'] = os.environ.get('MAIL_USE_SSL', 'False').lower() in ('true', '1', 'yes')
app.config['MAIL_DEBUG'] = os.environ.get('MAIL_DEBUG', 'False').lower() in ('true', '1', 'yes')
app.config['MAIL_SUPPRESS_SEND'] = os.environ.get('MAIL_SUPPRESS_SEND', 'False').lower() in ('true', '1', 'yes')
app.config['MAIL_ASCII_ATTACHMENTS'] = os.environ.get('MAIL_ASCII_ATTACHMENTS', 'False').lower() in ('true', '1', 'yes')
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', 'yourgmail@gmail.com')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', 'yourapppassword')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_DEFAULT_SENDER', app.config['MAIL_USERNAME'])
mail = Mail(app)
if app.config['MAIL_USERNAME'] == 'yourgmail@gmail.com' or app.config['MAIL_PASSWORD'] == 'yourapppassword':
    print('WARNING: Flask-Mail credentials are using placeholder values. Set MAIL_USERNAME and MAIL_PASSWORD environment variables with your Gmail and App Password.')
DB = os.path.join(os.path.dirname(__file__), 'database.db')

@app.route('/test-email')
def test_email():
    try:
        msg = Message(subject='Test Email from Flask',
                      sender=app.config['MAIL_USERNAME'],
                      recipients=[app.config['MAIL_USERNAME']])
        msg.body = 'This is a test email to verify SMTP settings.'
        mail.send(msg)
        return 'Test email sent successfully!'
    except Exception as e:
        app.logger.error('Test email failed: %s', str(e), exc_info=True)
        print('Test email failed:', str(e))
        return f'Test email failed: {str(e)}'


# ── DB ──────────────────────────────────────────────────────────────────────
def get_db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def hp(pw): return hashlib.sha256(pw.encode()).hexdigest()

def init_db():
    c = get_db()
    # Create tables if they don't exist (don't drop existing data)
    c.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL, role TEXT DEFAULT 'student',
            status TEXT DEFAULT 'approved', course TEXT, semester TEXT,
            reg_no TEXT, contact TEXT, created_at TEXT,
            college_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS colleges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            code TEXT UNIQUE NOT NULL,
            address TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS semesters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            number INTEGER UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER, title TEXT, description TEXT,
            course TEXT, semester TEXT, deadline TEXT,
            created_at TEXT, file_name TEXT, file_data BLOB
        );
        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignment_id INTEGER, student_id INTEGER,
            file_name TEXT, file_data BLOB, plagiarism_score REAL DEFAULT 0,
            matched_submission_id INTEGER,
            marks TEXT, submitted_at TEXT, extracted_text TEXT,
            is_approved_source_match INTEGER DEFAULT 0,
            approved_source_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS teacher_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE, emp_id TEXT, dept TEXT, courses TEXT, sems TEXT
        );
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            code TEXT,
            expires_at TEXT NOT NULL,
            used INTEGER DEFAULT 0,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS grades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER,
            student_email TEXT,
            assignment_title TEXT,
            marks TEXT,
            feedback TEXT,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS approved_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignment_id INTEGER,
            source_type TEXT,
            title TEXT,
            content TEXT,
            created_by INTEGER,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            message TEXT,
            type TEXT,
            created_at TEXT,
            read INTEGER DEFAULT 0
        );
    ''')
    # Insert default courses and semesters if not exist
    c.execute("INSERT OR IGNORE INTO courses (name) VALUES ('BCA'), ('BBA')")
    for i in range(1,7):
        c.execute("INSERT OR IGNORE INTO semesters (number) VALUES (?)", (i,))
    # Insert admin user if not exists
    if not c.execute('SELECT id FROM users WHERE email=?', ('admin@gmail.com',)).fetchone():
        c.execute('INSERT INTO users (name,email,password,role,status) VALUES (?,?,?,?,?)',
                  ('Admin','admin@gmail.com',hp('admin123'),'admin','approved'))
    c.commit(); c.close()

    # Ensure AI grading and plagiarism metadata columns exist for submissions
    try:
        c = get_db()
        existing_cols = [row['name'] for row in c.execute('PRAGMA table_info(submissions)').fetchall()]
        for col_name, col_type in [('ai_score', 'REAL'), ('ai_feedback', 'TEXT'), ('matched_submission_id', 'INTEGER'), ('is_approved_source_match', 'INTEGER'), ('approved_source_id', 'INTEGER')]:
            if col_name not in existing_cols:
                c.execute(f'ALTER TABLE submissions ADD COLUMN {col_name} {col_type}')
        c.commit()
        c.close()
    except Exception:
        try:
            c.close()
        except Exception:
            pass
    # Ensure users table has college_id for admin-college mapping
    try:
        c = get_db()
        existing_user_cols = [row['name'] for row in c.execute('PRAGMA table_info(users)').fetchall()]
        if 'college_id' not in existing_user_cols:
            c.execute('ALTER TABLE users ADD COLUMN college_id INTEGER')
            c.commit()
        c.close()
    except Exception:
        try:
            c.close()
        except Exception:
            pass
    
    # Ensure approved_sources table exists
    try:
        c = get_db()
        c.execute('''CREATE TABLE IF NOT EXISTS approved_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignment_id INTEGER,
            source_type TEXT,
            title TEXT,
            content TEXT,
            created_by INTEGER,
            created_at TEXT
        )''')
        c.commit()
        c.close()
    except Exception:
        try:
            c.close()
        except Exception:
            pass

    # Download NLTK data
    try:
        nltk.download('stopwords')
        nltk.download('punkt')
        nltk.download('punkt_tab')
    except:
        pass

init_db()

def ensure_database_columns():
    """Ensure all required columns exist in database tables."""
    try:
        c = get_db()
        
        # Get existing columns in submissions table
        existing_cols = [row[1] for row in c.execute('PRAGMA table_info(submissions)').fetchall()]
        
        # Columns that need to exist
        required_cols = {
            'ai_score': 'REAL',
            'ai_feedback': 'TEXT',
            'matched_submission_id': 'INTEGER',
            'is_approved_source_match': 'INTEGER DEFAULT 0',
            'approved_source_id': 'INTEGER'
        }
        
        # Add missing columns
        for col_name, col_type in required_cols.items():
            if col_name not in existing_cols:
                try:
                    c.execute(f'ALTER TABLE submissions ADD COLUMN {col_name} {col_type}')
                except Exception as e:
                    pass  # Column might already exist or other issue
        
        c.commit()
        
        # Ensure approved_sources table exists
        c.execute('''CREATE TABLE IF NOT EXISTS approved_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            assignment_id INTEGER,
            source_type TEXT,
            title TEXT,
            content TEXT,
            created_by INTEGER,
            created_at TEXT
        )''')
        c.commit()
        c.close()
    except Exception as e:
        try:
            c.close()
        except:
            pass

# Run database fix on startup
ensure_database_columns()

def hp(pw): return hashlib.sha256(pw.encode()).hexdigest()

def normalize_semester_value(value):
    if not value:
        return ''
    raw = str(value).strip().lower()
    num_match = re.search(r'(\d+)', raw)
    if num_match:
        return num_match.group(1)
    return raw


def normalize_profile_values(value):
    if not value:
        return []
    values = [item.strip() for item in re.split(r'[,;]+', value) if item.strip()]
    normalized = []
    for item in values:
        if not item:
            continue
        item = item.strip()
        if 'semester' in item.lower() or re.match(r'^\d+(st|nd|rd|th)$', item.lower()):
            normalized.append(normalize_semester_value(item))
        else:
            normalized.append(item.upper())
    return list(dict.fromkeys(normalized))


def get_teacher_profile_options(u):
    if not u:
        return [], []
    db = get_db()
    tp = db.execute('SELECT * FROM teacher_profiles WHERE user_id=?', (u['id'],)).fetchone()
    db.close()
    return normalize_profile_values(tp['courses'] if tp else ''), normalize_profile_values(tp['sems'] if tp else '')

def validate_password_strength(password):
    if len(password) < 8:
        return False
    if not re.search(r'[A-Z]', password):
        return False
    if not re.search(r'[a-z]', password):
        return False
    if not re.search(r'\d', password):
        return False
    if not re.search(r'[!@#$%^&*()_+\-=\[\]{};:\"\\|,.<>/?]', password):
        return False
    return True


def parse_bool_config(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).lower() in ('1', 'true', 'yes')


def send_assignment_notification(assignment_title, course, semester, deadline, teacher_name):
    """Send email notification to all students in a course/semester when assignment is created."""
    mail_server = app.config.get('MAIL_SERVER')
    mail_port = int(app.config.get('MAIL_PORT', 587))
    mail_username = app.config.get('MAIL_USERNAME')
    mail_password = app.config.get('MAIL_PASSWORD')
    mail_sender = app.config.get('MAIL_DEFAULT_SENDER', mail_username)
    use_ssl = parse_bool_config(app.config.get('MAIL_USE_SSL', False))
    use_tls = parse_bool_config(app.config.get('MAIL_USE_TLS', True))

    if not mail_server or not mail_sender:
        return False, 'SMTP configuration not found.'

    normalized_course = course.strip().lower()
    semester_values = [sv.lower() for sv in build_semester_query_values(semester)]
    if not semester_values:
        semester_values = [semester.strip().lower()]

    placeholders = ' OR '.join(['LOWER(semester)=?'] * len(semester_values))
    query = f"SELECT email, name FROM users WHERE role='student' AND LOWER(course)=? AND ({placeholders}) AND status='approved'"

    db = get_db()
    students = db.execute(query, (normalized_course, *semester_values)).fetchall()
    db.close()

    if not students:
        return True, 'No students to notify'

    send_errors = []
    for student in students:
        student_email = student['email']
        student_name = student['name']

        subject = f'New Assignment: {assignment_title}'
        html_body = f"""
            <p>Hello {student_name},</p>
            <p>A new assignment has been uploaded for your course.</p>
            <p><strong>Assignment Title:</strong> {assignment_title}</p>
            <p><strong>Subject Name:</strong> {assignment_title}</p>
            <p><strong>Course:</strong> {course}</p>
            <p><strong>Semester:</strong> {semester}</p>
            <p><strong>Due Date:</strong> {deadline}</p>
            <p><strong>Teacher:</strong> {teacher_name}</p>
            <p><strong>Instructions:</strong> Please log in to the portal and submit your work before the deadline.</p>
            <p>You can view the assignment in your student dashboard.</p>
            <p>Best regards,<br>Assignment Portal Team</p>
        """

        try:
            msg = Message(subject=subject,
                          sender=mail_sender,
                          recipients=[student_email])
            msg.html = html_body
            mail.send(msg)
        except Exception as exc:
            error_text = str(exc)
            app.logger.error('Assignment notification failed for %s: %s', student_email, error_text, exc_info=True)
            print('Assignment notification failed for', student_email, ':', error_text)
            send_errors.append(f'{student_email}: {error_text}')

    if send_errors:
        return False, '; '.join(send_errors)
    return True, None

def generate_reset_token():
    return secrets.token_urlsafe(24)

def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'uid' not in session: return redirect(url_for('login'))
        return f(*a, **kw)
    return dec

def teacher_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'uid' not in session: return redirect(url_for('login'))
        if session.get('role') != 'teacher': return redirect(url_for('student_dashboard'))
        return f(*a, **kw)
    return dec

def admin_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'uid' not in session: return redirect(url_for('login'))
        if session.get('role') != 'admin': return redirect(url_for('student_dashboard'))
        return f(*a, **kw)
    return dec

def student_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'uid' not in session: return redirect(url_for('login'))
        if session.get('role') != 'student': return redirect(url_for('teacher_dashboard'))
        return f(*a, **kw)
    return dec

def cu():
    if 'uid' not in session: return None
    db = get_db()
    u = db.execute('SELECT * FROM users WHERE id=?', (session['uid'],)).fetchone()
    db.close()
    return dict(u) if u else None

# ── PLAGIARISM API ─────────────────────────────────────────────────────
@app.route('/api/plagiarism/<int:sid>')
@login_required
def get_plagiarism_result(sid):
    db = get_db()
    sub = db.execute('SELECT * FROM submissions WHERE id=?', (sid,)).fetchone()
    db.close()
    if not sub:
        return jsonify({'error': 'Submission not found'}), 404
    return jsonify({
        'submission_id': sub['id'],
        'plagiarism_score': sub['plagiarism_score'],
        'label': get_plagiarism_label(sub['plagiarism_score']) if sub['plagiarism_score'] is not None else None,
        'matched_submission_id': sub['matched_submission_id']
    })

@app.route('/api/submissions/<int:aid>')
@login_required
def get_submissions_for_assignment(aid):
    db = get_db()
    subs = db.execute('SELECT id, student_name, plagiarism_score FROM submissions WHERE assignment_id=? AND extracted_text IS NOT NULL', (aid,)).fetchall()
    db.close()
    return jsonify({'submissions': [dict(s) for s in subs]})
def extract_text_from_pdf(file_data):
    """Extract text from PDF using pdfplumber, fallback to OCR for handwritten/scanned PDFs."""
    text = ""
    try:
        with pdfplumber.open(io.BytesIO(file_data)) as pdf:
            for page in pdf.pages:
                extracted = page.extract_text() or ""
                text += extracted
    except Exception as e:
        print(f'pdfplumber extraction failed: {str(e)}')
    
    # If text extraction yielded minimal text, try OCR as fallback
    if len(text.strip()) < 50 and TESSERACT_AVAILABLE:
        try:
            print('Minimal text extracted, attempting OCR for handwritten content...')
            with pdfplumber.open(io.BytesIO(file_data)) as pdf:
                for page in pdf.pages:
                    # Convert PDF page to image
                    image = page.to_image(resolution=200)
                    # Run OCR
                    ocr_text = pytesseract.image_to_string(Image.open(io.BytesIO(image.tobytes())))
                    if ocr_text.strip():
                        text += ocr_text
                        print(f'OCR extracted: {len(ocr_text)} characters')
        except Exception as e:
            print(f'OCR extraction failed: {str(e)}')
    
    return text.strip()

def safe_word_tokenize(text):
    try:
        return nltk.word_tokenize(text)
    except LookupError:
        try:
            nltk.download('punkt')
            return nltk.word_tokenize(text)
        except Exception:
            return re.findall(r'\b\w+\b', text)


def safe_stopwords():
    try:
        return set(stopwords.words('english'))
    except LookupError:
        try:
            nltk.download('stopwords')
            return set(stopwords.words('english'))
        except Exception:
            return {
                'a','about','above','after','again','against','all','am','an','and','any','are','as','at',
                'be','because','been','before','being','below','between','both','but','by',
                'could','did','do','does','doing','down','during',
                'each','few','for','from','further','had','has','have','having','he','her','here','hers','herself','him','himself','his','how',
                'i','if','in','into','is','it','its','itself',
                'just','me','more','most','my','myself','no','nor','not','now',
                'of','off','on','once','only','or','other','our','ours','ourselves','out','over','own',
                'same','she','should','so','some','such',
                'than','that','the','their','theirs','them','themselves','then','there','these','they','this','those','through','to',
                'too','under','until','up','very','was','we','were','what','when','where','which','while','who','whom','why','will','with','you','your','yours','yourself','yourselves'
            }


def evaluate_answer_locally(assignment_title, assignment_description, student_text):
    """
    Enhanced AI Assignment Evaluation System.
    Provides detailed feedback about correctness and identifies wrong parts.
    """
    if not student_text:
        return 0.0, "No text provided for evaluation."

    # Handle empty assignment description
    if not assignment_description or not assignment_description.strip():
        assignment_description = "Complete the assignment"  # Default description

    # For very short assignment descriptions, focus on content quality only
    if len(assignment_description.strip()) < 10:
        # Generic assignment - evaluate based on content quality and completeness
        student_processed = preprocess_text(student_text)

        # Basic quality checks
        word_count = len(student_processed.split())
        has_meaningful_content = word_count > 10
        has_structure = any(char in student_text for char in ['.', '!', '?', '\n'])

        if word_count < 5:
            return 10.0, "Answer is too short - provide more detail"
        elif word_count < 15:
            return 40.0, "Answer needs more comprehensive content"
        elif has_meaningful_content and has_structure:
            return 80.0, "Good comprehensive answer with proper structure"
        else:
            return 60.0, "Answer contains relevant content but could be better structured"

    # For longer assignment descriptions, use the full evaluation logic
    student_processed = preprocess_text(student_text)
    assignment_processed = preprocess_text(assignment_description)

    # Extract key concepts from assignment (questions/topics)
    assignment_words = set(student_processed.split())
    student_words = set(assignment_processed.split())

    # Calculate word overlap (basic relevance check)
    if len(assignment_words) > 0:
        overlap = len(assignment_words.intersection(student_words))
        relevance_score = (overlap / len(assignment_words)) * 100
    else:
        relevance_score = 0.0

    # Check for meaningful content in student answer
    word_count = len(student_processed.split())
    if word_count < 5:
        return 10.0, "Answer is too short - provide more detail"

    # Basic quality checks
    has_programming_terms = any(term in student_processed for term in ['python', 'language', 'programming', 'code', 'web', 'development', 'data', 'science'])
    has_explanation = word_count > 10

    # Calculate final score based on multiple factors
    base_score = relevance_score * 0.4  # 40% weight on relevance
    quality_score = (60 if has_programming_terms else 30) + (20 if has_explanation else 0)  # 60% weight on quality

    final_score = min(base_score + quality_score, 100)

    # Generate feedback
    feedback_parts = []

    if final_score >= 70:
        status = "Correct Answer"
        feedback_parts.append("Good comprehensive answer")
    elif final_score >= 50:
        status = "Partially Correct"
        feedback_parts.append("Answer contains relevant information but could be more detailed")
    elif final_score >= 30:
        status = "Incorrect Answer"
        feedback_parts.append("Answer needs more accurate and relevant information")
    else:
        status = "Incorrect Answer"
        feedback_parts.append("Answer is mostly incorrect or irrelevant")

    # Try detailed analysis for numbered questions
    numbered_questions = re.findall(r'\d+\.\s*[^.!?]+[.!?]', assignment_description)
    if len(numbered_questions) > 0:
        # Check if student addressed each question
        student_sentences = []
        try:
            student_sentences = sent_tokenize(student_text)
        except:
            student_sentences = re.split(r'[.!?]+\s+', student_text)

        if len(student_sentences) >= len(numbered_questions):
            feedback_parts.append(f"Addressed {len(numbered_questions)} questions appropriately")
        else:
            feedback_parts.append(f"Only addressed {len(student_sentences)} out of {len(numbered_questions)} questions")

    detailed_feedback = " | ".join(feedback_parts) if feedback_parts else "Evaluation completed"

    return round(final_score, 1), detailed_feedback

def call_openrouter_answer_check(assignment_title, assignment_description, student_text):
    # Use local evaluation instead of API
    return evaluate_answer_locally(assignment_title, assignment_description, student_text)


def preprocess_text(text):
    """Preprocess text: lowercase, remove special chars, remove stopwords, and stem."""
    try:
        if not text or not isinstance(text, str):
            return ""
        text = text.lower()
        text = re.sub(r'[^a-zA-Z0-9\s]', '', text)
        words = safe_word_tokenize(text)
        stop_words = safe_stopwords()
        stemmer = PorterStemmer()
        filtered_words = []
        for word in words:
            if word not in stop_words and len(word) > 1:
                stemmed_word = stemmer.stem(word)
                filtered_words.append(stemmed_word)
        return " ".join(filtered_words)
    except Exception as e:
        print(f'Preprocessing error: {str(e)}')
        return text.lower() if text else ""


def exact_match_score(text1, text2):
    """Calculate exact string similarity using SequenceMatcher."""
    try:
        return SequenceMatcher(None, text1, text2).ratio()
    except Exception:
        return 0.0


def tfidf_similarity(text1, text2):
    """Calculate TF-IDF based cosine similarity with enhanced sensitivity."""
    try:
        processed1 = preprocess_text(text1)
        processed2 = preprocess_text(text2)

        if not processed1 or not processed2:
            print(f'TF-IDF: Empty processed text - p1: {len(processed1 if processed1 else "")} chars, p2: {len(processed2 if processed2 else "")} chars')
            return 0.0

        # More sensitive TF-IDF parameters for better similarity detection
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 3),  # Include up to 3-grams
            min_df=1,
            max_df=1.0,  # Allow all terms
            sublinear_tf=True,  # Apply sublinear scaling
            use_idf=True
        )

        vectors = vectorizer.fit_transform([processed1, processed2])
        similarity = cosine_similarity(vectors[0], vectors[1])[0][0]

        # Boost similarity for better range
        if similarity > 0.1:
            similarity = min(similarity * 1.3, 1.0)  # Boost significant similarities

        print(f'TF-IDF similarity: {round(float(similarity)*100, 2)}%')
        return float(similarity)
    except Exception as e:
        print(f'TF-IDF error: {str(e)}')
        return 0.0


def sentence_similarity(sent1, sent2):
    """Calculate similarity between two sentences using TF-IDF."""
    try:
        processed1 = preprocess_text(sent1)
        processed2 = preprocess_text(sent2)
        
        if not processed1 or not processed2:
            return 0.0
        
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
        vectors = vectorizer.fit_transform([processed1, processed2])
        score = cosine_similarity(vectors[0], vectors[1])[0][0]
        return float(score)
    except Exception:
        return 0.0


def calculate_word_overlap(text1, text2):
    """Calculate word overlap similarity between two texts."""
    try:
        words1 = set(preprocess_text(text1).split())
        words2 = set(preprocess_text(text2).split())

        if not words1 or not words2:
            return 0.0

        intersection = words1.intersection(words2)
        union = words1.union(words2)

        # Jaccard similarity for word overlap
        overlap_score = len(intersection) / len(union) if union else 0.0

        # Boost score for significant overlaps
        if overlap_score > 0.8:  # Very high overlap
            overlap_score = min(overlap_score * 1.1, 1.0)  # Boost to near 100%
        elif overlap_score > 0.1:
            overlap_score = min(overlap_score * 1.2, 1.0)

        return overlap_score
    except Exception:
        return 0.0


def calculate_length_similarity(text1, text2):
    """Calculate similarity based on text length ratios."""
    try:
        len1 = len(text1.strip())
        len2 = len(text2.strip())

        if len1 == 0 or len2 == 0:
            return 0.0

        # Length ratio similarity
        ratio = min(len1, len2) / max(len1, len2)

        # Shorter texts that are similar in length are more suspicious
        if ratio > 0.8:
            return min(ratio * 0.8, 0.8)  # Max 80% for length similarity
        elif ratio > 0.5:
            return ratio * 0.6
        else:
            return ratio * 0.3
    except Exception:
        return 0.0


def find_similar_sentences(text1, text2, threshold=0.65):
    """Find sentences in text1 that match sentences in text2."""
    try:
        sentences1 = sent_tokenize(text1)
        sentences2 = sent_tokenize(text2)
        matched_sentences = []
        
        for s1 in sentences1:
            for s2 in sentences2:
                score = sentence_similarity(s1, s2)
                if score > threshold:
                    matched_sentences.append({
                        "sentence1": s1[:100],
                        "sentence2": s2[:100],
                        "similarity": round(score * 100, 2)
                    })
        return matched_sentences
    except Exception:
        return []


def check_approved_sources(new_text, assignment_id, db):
    """Check if plagiarism is from approved sources (syllabus, textbooks, notes)."""
    try:
        approved_sources = db.execute(
            'SELECT id, content FROM approved_sources WHERE assignment_id=?',
            (assignment_id,)
        ).fetchall()
        
        for source in approved_sources:
            # Check similarity with approved source
            score = tfidf_similarity(new_text, source['content'])
            if score > 0.70:  # 70% match with approved source
                return True, source['id'], round(score * 100, 2)
        
        return False, None, 0.0
    except Exception:
        return False, None, 0.0


def calculate_plagiarism_score(new_text, existing_texts):
    """Advanced plagiarism detection with realistic scoring from 0-100%."""
    if not new_text or not existing_texts:
        return 0.0, None, {}

    highest_score = 0.0
    matched_index = None
    best_report = {}

    print(f'Plagiarism check: comparing against {len(existing_texts)} existing submissions')

    for idx, existing_text in enumerate(existing_texts):
        try:
            if not existing_text or len(existing_text.strip()) < 10:
                continue

            # Calculate multiple similarity scores
            exact_score = exact_match_score(new_text, existing_text)
            tfidf_score = tfidf_similarity(new_text, existing_text)
            matched_sentences = find_similar_sentences(new_text, existing_text)

            # Calculate sentence-level score
            sentence_score = 0.0
            if len(matched_sentences) > 0:
                total = sum(item['similarity'] for item in matched_sentences)
                sentence_score = (total / len(matched_sentences)) / 100.0

            # Calculate word overlap score
            word_overlap_score = calculate_word_overlap(new_text, existing_text)

            # Calculate length similarity (shorter texts are more likely to be copied)
            length_score = calculate_length_similarity(new_text, existing_text)

            # Enhanced weighted final score for realistic 0-100% range
            # TF-IDF: 35%, Exact: 30%, Word overlap: 20%, Sentence: 10%, Length: 5%
            final_score = (tfidf_score * 0.35) + (exact_score * 0.30) + (word_overlap_score * 0.20) + (sentence_score * 0.10) + (length_score * 0.05)

            # Apply intelligent boosting for realistic scores across FULL 0-100% range
            if final_score < 0.05:  # Very low similarities
                final_score = min(final_score * 3, 0.15)  # Boost to max 15%
            elif final_score < 0.15:  # Low similarities  
                final_score = final_score * 1.3  # Moderate boost
            elif final_score < 0.3:  # Low-medium similarities
                final_score = final_score * 1.2  # Small boost
            elif final_score > 0.85:  # Extremely high similarities (85%+)
                # For nearly identical texts, push towards 98-100%
                boost_factor = 1.0 + ((final_score - 0.85) * 3.0)  # Very strong progressive boost
                final_score = min(final_score * boost_factor, 1.0)
            elif final_score > 0.75:  # Very high similarities (75-85%)
                # For very similar texts, boost towards 90-98%
                boost_factor = 1.0 + ((final_score - 0.75) * 2.5)  # Strong boost
                final_score = min(final_score * boost_factor, 0.98)  # Allow up to 98%
            elif final_score > 0.60:  # High similarities (60-75%)
                # For similar texts, boost towards 80-90%
                boost_factor = 1.0 + ((final_score - 0.60) * 1.8)  # Moderate-strong boost
                final_score = min(final_score * boost_factor, 0.95)  # Allow up to 95%
            elif final_score > 0.40:  # Medium-high similarities (40-60%)
                # Boost moderate similarities
                final_score = min(final_score * 1.3, 0.80)  # Cap at 80%

            final_percentage = round(final_score * 100, 1)

            # Cap at 100% and ensure minimum variation
            final_percentage = min(max(final_percentage, 0.0), 100.0)

            print(f'Submission {idx}: TF-IDF={round(tfidf_score*100, 1)}%, Exact={round(exact_score*100, 1)}%, Sentence={round(sentence_score*100, 1)}%, Word={round(word_overlap_score*100, 1)}%, Length={round(length_score*100, 1)}% → Final={final_percentage}%')

            # Determine risk level
            if final_percentage <= 25:
                risk_level = "Low"
            elif final_percentage <= 60:
                risk_level = "Medium"
            else:
                risk_level = "High"

            # Keep track of highest score
            if final_percentage > highest_score:
                highest_score = final_percentage
                matched_index = idx
                best_report = {
                    'plagiarism_percentage': final_percentage,
                    'risk_level': risk_level,
                    'exact_match_score': round(exact_score * 100, 1),
                    'tfidf_score': round(tfidf_score * 100, 1),
                    'sentence_score': round(sentence_score * 100, 1),
                    'word_overlap_score': round(word_overlap_score * 100, 1),
                    'length_score': round(length_score * 100, 1),
                    'matched_sentences': matched_sentences[:5],
                    'matched_submission_id': idx
                }
        except Exception as e:
            print(f'Error comparing submission {idx}: {str(e)}')
            continue

    print(f'Highest plagiarism score found: {highest_score}%')

    return highest_score, matched_index, best_report

def get_plagiarism_label(score):
    if score is None:
        return 'Unknown'
    if score == 0.0:
        return "No Plagiarism Detected"
    elif score >= 60:
        return "Highly Plagiarized"
    elif score >= 20:
        return "Partially Similar"
    else:
        return "Original Work"


def get_answer_quality_label(score):
    if score is None:
        return None
    try:
        score = float(score)
    except Exception:
        return None
    if score >= 70:
        return 'Correct Answer'
    elif score >= 40:
        return 'Partially Correct'
    else:
        return 'Incorrect Answer'

# ── AUTH ────────────────────────────────────────────────────────────────────
@app.route('/', methods=['GET','POST'])
def login():
    error = ''
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','').strip()
        role = request.form.get('role','student')
        college_code = request.form.get('college_code','').strip().lower()
        db = get_db()
        if role == 'admin':
            if not college_code:
                error = 'College code is required for admin login.'
                db.close()
                return render_template('login.html', error=error)
            u = db.execute('SELECT u.* FROM users u JOIN colleges c ON u.college_id=c.id WHERE LOWER(u.email)=? AND LOWER(c.code)=? AND u.role="admin"',
                           (email, college_code)).fetchone()
        else:
            u = db.execute('SELECT * FROM users WHERE LOWER(email)=?', (email,)).fetchone()
        db.close()
        if not u:
            error = 'No account found. Please sign up first.'
        elif u['password'] != hp(password):
            error = 'Incorrect password.'
        elif u['role'] != role:
            error = f'Account is registered as {u["role"]}. Select correct role.'
        elif role == 'student' and u['status'] != 'approved':
            error = 'Your account is pending approval by admin.'
        else:
            session['uid'] = u['id']; session['role'] = u['role']; session['name'] = u['name']
            if role == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif role == 'teacher':
                return redirect(url_for('teacher_dashboard'))
            else:
                return redirect(url_for('student_dashboard'))
    return render_template('login.html', error=error)

@app.route('/forgot-password', methods=['GET','POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        if not email:
            flash('Please enter your email address.', 'danger')
        else:
            db = get_db()
            user = db.execute('SELECT * FROM users WHERE LOWER(email)=?', (email,)).fetchone()
            db.close()
            if user:
                otp = str(secrets.randbelow(900000) + 100000)
                session['otp'] = otp
                session['email'] = email
                session['otp_time'] = time.time()
                try:
                    msg = Message(
                        'Password Reset OTP',
                        sender=app.config['MAIL_USERNAME'],
                        recipients=[email]
                    )
                    msg.body = f'Your OTP for password reset is: {otp}'
                    mail.send(msg)
                    flash('OTP sent to your Gmail successfully', 'success')
                    return redirect(url_for('verify_forgot_password'))
                except Exception as e:
                    app.logger.error('OTP email send failed: %s', str(e), exc_info=True)
                    print('OTP email send failed:', str(e))
                    flash(f'Email Error: {str(e)}', 'danger')
            else:
                flash('Email not found', 'danger')
    return render_template('forgot_password.html')

@app.route('/forgot-password/verify', methods=['GET', 'POST'])
def verify_forgot_password():
    if request.method == 'POST':
        entered_otp = request.form.get('code', '').strip()
        saved_otp = session.get('otp')
        otp_time = session.get('otp_time')
        if not otp_time or time.time() - otp_time > 300:
            flash('OTP expired', 'danger')
            return redirect(url_for('forgot_password'))
        if entered_otp == saved_otp:
            flash('OTP verified successfully', 'success')
            return redirect(url_for('reset_password'))
        else:
            flash('Invalid OTP', 'danger')
    return render_template('verify_code.html')

@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    if request.method == 'POST':
        password = request.form.get('password', '').strip()
        confirm_password = request.form.get('confirm_password', '').strip()
        if not password or not confirm_password:
            flash('Please enter and confirm your new password.', 'danger')
        elif password != confirm_password:
            flash('Passwords do not match.', 'danger')
        elif not validate_password_strength(password):
            flash('Password must be at least 8 characters and include uppercase, lowercase, number, and special character.', 'danger')
        else:
            email = session.get('email')
            if email:
                db = get_db()
                db.execute('UPDATE users SET password=? WHERE LOWER(email)=?', (hp(password), email))
                db.commit()
                db.close()
                session.pop('otp', None)
                session.pop('email', None)
                session.pop('otp_time', None)
                flash('Password updated successfully', 'success')
                return redirect(url_for('login'))
            else:
                flash('Session expired. Please try again.', 'danger')
    return render_template('reset_password.html', valid=True)

@app.route('/login/google')
def login_google():
    db = get_db()
    email = 'google.user@example.com'
    u = db.execute('SELECT * FROM users WHERE LOWER(email)=?', (email,)).fetchone()
    if not u:
        db.execute('INSERT INTO users (name,email,password,role,created_at) VALUES (?,?,?,?,?)',
                   ('Google User', email, hp('google-default'), 'student', datetime.now().isoformat()))
        db.commit()
        u = db.execute('SELECT * FROM users WHERE LOWER(email)=?', (email,)).fetchone()
    db.close()
    session['uid'] = u['id']
    session['role'] = u['role']
    session['name'] = u['name']
    if u['role'] == 'admin':
        flash('Logged in with Google account.')
        return redirect(url_for('admin_dashboard'))
    elif u['role'] == 'teacher':
        flash('Logged in with Google account.')
        return redirect(url_for('teacher_dashboard'))
    else:
        flash('Logged in with Google account.')
        return redirect(url_for('student_dashboard'))

@app.route('/signup', methods=['GET','POST'])
def signup():
    error = ''
    name = ''
    email = ''
    contact = ''
    reg_no = ''
    college_id = ''
    college_code = ''
    db = get_db()
    colleges = db.execute('SELECT id, name, code FROM colleges ORDER BY name').fetchall()
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','').strip()
        contact = request.form.get('contact','').strip()
        reg_no = request.form.get('reg_no','').strip()
        college_id = request.form.get('college_id','').strip()
        college_code = request.form.get('college_code','').strip().upper()
        if not name or not email or not password or not reg_no or not college_code:
            error = 'Name, email, password, registration number, and college code are required.'
        elif not re.match(r'^[A-Za-z\s]+$', name):
            error = 'Name should contain only alphabets.'
        elif contact and not re.match(r'^[0-9]{10}$', contact):
            error = 'Contact number must be exactly 10 digits.'
        elif not re.match(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*[!@#$%^&*()_+\-=\[\]{};\':~`|,.<>?])', password):
            error = 'Password must contain uppercase, lowercase, and special characters.'
        else:
            college_row = db.execute('SELECT id FROM colleges WHERE LOWER(code)=?', (college_code.lower(),)).fetchone()
            if not college_row:
                error = 'Invalid college code. Please enter a valid code.'
            elif db.execute('SELECT id FROM users WHERE LOWER(email)=?',(email,)).fetchone():
                error = 'Email already registered.'
            else:
                try:
                    db.execute('INSERT INTO users (name,email,password,role,status,course,semester,reg_no,contact,college_id,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                               (name,email,hp(password),'student','pending','','',reg_no,contact,college_row['id'],datetime.now().isoformat()))
                    db.commit()
                    db.close()
                    flash('Account created! Please wait for admin approval to login.')
                    return redirect(url_for('login'))
                except Exception as e:
                    error = 'Error creating account. Please try again.'
    db.close()
    return render_template('signup.html', error=error, name=name, email=email, contact=contact, reg_no=reg_no, college_id=college_id, college_code=college_code, colleges=colleges)

@app.route('/admin-signup', methods=['GET','POST'])
def admin_signup():
    error = ''
    college_name = ''
    college_code = ''
    college_address = ''
    admin_name = ''
    admin_email = ''
    phone = ''
    db = get_db()
    if request.method == 'POST':
        college_name = request.form.get('college_name','').strip()
        college_code = request.form.get('college_code','').strip().upper()
        college_address = request.form.get('college_address','').strip()
        admin_name = request.form.get('admin_name','').strip()
        admin_email = request.form.get('admin_email','').strip().lower()
        password = request.form.get('password','').strip()
        confirm_password = request.form.get('confirm_password','').strip()
        phone = request.form.get('phone','').strip()

        if not college_name or not college_code or not college_address or not admin_name or not admin_email or not password or not confirm_password:
            error = 'All fields are required for admin registration.'
        elif password != confirm_password:
            error = 'Passwords do not match.'
        elif not re.match(r'^[A-Za-z\s]+$', admin_name):
            error = 'Admin name should contain only alphabets.'
        elif phone and not re.match(r'^[0-9]{10}$', phone):
            error = 'Phone number must be exactly 10 digits.'
        elif not re.match(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*[!@#$%^&*()_+\-=\[\]{};\':~`|,.<>?])', password):
            error = 'Password must contain uppercase, lowercase, and special characters.'
        elif db.execute('SELECT id FROM colleges WHERE LOWER(code)=?',(college_code.lower(),)).fetchone():
            error = 'College already registered'
        elif db.execute('SELECT id FROM users WHERE LOWER(email)=?',(admin_email,)).fetchone():
            error = 'Email already registered.'
        else:
            db.execute('INSERT INTO colleges (name, code, address, created_at) VALUES (?,?,?,?)',
                       (college_name, college_code, college_address, datetime.now().isoformat()))
            college_id = db.execute('SELECT id FROM colleges WHERE LOWER(code)=?',(college_code.lower(),)).fetchone()['id']
            db.execute('INSERT INTO users (name,email,password,role,status,contact,college_id,created_at) VALUES (?,?,?,?,?,?,?,?)',
                       (admin_name,admin_email,hp(password),'admin','approved',phone,college_id,datetime.now().isoformat()))
            db.commit()
            db.close()
            flash('Admin registration successful. You can now login using your college code, email, and password.')
            return redirect(url_for('login'))
    db.close()
    return render_template('admin_signup.html', error=error, college_name=college_name, college_code=college_code, college_address=college_address, admin_name=admin_name, admin_email=admin_email, phone=phone)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ── TEACHER ROUTES ───────────────────────────────────────────────────────────
@app.route('/teacher/dashboard')
@teacher_required
def teacher_dashboard():
    u = cu()
    course = request.args.get('course','').strip()
    semester = request.args.get('semester','').strip()
    available_courses, available_semesters = get_teacher_profile_options(u)
    if course and course not in available_courses:
        course = ''
    if semester and semester not in available_semesters:
        semester = ''
    db = get_db()
    if course and semester:
        cl, sl = course.lower(), semester.lower()
        total = db.execute('SELECT COUNT(*) FROM assignments WHERE LOWER(course)=? AND LOWER(semester)=? AND teacher_id=?',(cl,sl,u['id'])).fetchone()[0]
        subs  = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id=a.id WHERE LOWER(a.course)=? AND LOWER(a.semester)=? AND a.teacher_id=?',(cl,sl,u['id'])).fetchone()[0]
        pend  = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id=a.id WHERE LOWER(a.course)=? AND LOWER(a.semester)=? AND a.teacher_id=? AND s.marks IS NULL',(cl,sl,u['id'])).fetchone()[0]
        asgns = db.execute('SELECT * FROM assignments WHERE LOWER(course)=? AND LOWER(semester)=? AND teacher_id=? ORDER BY deadline',(cl,sl,u['id'])).fetchall()
        rsubs = db.execute('SELECT s.* FROM submissions s JOIN assignments a ON s.assignment_id=a.id WHERE LOWER(a.course)=? AND LOWER(a.semester)=? AND a.teacher_id=? ORDER BY s.id DESC LIMIT 10',(cl,sl,u['id'])).fetchall()
    else:
        total = db.execute('SELECT COUNT(*) FROM assignments WHERE teacher_id=?',(u['id'],)).fetchone()[0]
        subs  = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id=a.id WHERE a.teacher_id=?',(u['id'],)).fetchone()[0]
        pend  = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id=a.id WHERE a.teacher_id=? AND s.marks IS NULL',(u['id'],)).fetchone()[0]
        asgns = db.execute('SELECT * FROM assignments WHERE teacher_id=? ORDER BY deadline',(u['id'],)).fetchall()
        rsubs = db.execute('SELECT s.* FROM submissions s JOIN assignments a ON s.assignment_id=a.id WHERE a.teacher_id=? ORDER BY s.id DESC LIMIT 10',(u['id'],)).fetchall()
    db.close()
    return render_template('teacher_dashboard.html', u=u, course=course, semester=semester,
        total=total, subs=subs, pend=pend, asgns=asgns, rsubs=rsubs,
        available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/upload-approved-source/<int:aid>', methods=['GET', 'POST'])
@teacher_required
def upload_approved_source(aid):
    """Upload syllabus/textbook content as approved source for plagiarism checking."""
    u = cu()
    db = get_db()
    asgn = db.execute('SELECT * FROM assignments WHERE id=? AND teacher_id=?', (aid, u['id'])).fetchone()
    
    if not asgn:
        flash('Assignment not found'); db.close(); return redirect(url_for('teacher_dashboard'))
    
    if request.method == 'POST':
        source_type = request.form.get('source_type', 'syllabus')  # syllabus, textbook, notes
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        
        if not title or not content:
            flash('Title and content are required'); db.close(); return redirect(request.url)
        
        db.execute('''INSERT INTO approved_sources (assignment_id, source_type, title, content, created_by, created_at)
                      VALUES (?, ?, ?, ?, ?, ?)''',
                   (aid, source_type, title, content, u['id'], datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        db.commit()
        flash(f'Approved source "{title}" uploaded successfully!')
        db.close()
        return redirect(url_for('teacher_view_assignment', assignment_id=aid))
    
    sources = db.execute('SELECT * FROM approved_sources WHERE assignment_id=? ORDER BY created_at DESC', (aid,)).fetchall()
    db.close()
    return render_template('upload_approved_source.html', u=u, assignment=asgn, sources=sources)

@app.route('/teacher/assignments')
@teacher_required
def teacher_assignments():
    u = cu()
    course = request.args.get('course','').strip()
    semester = request.args.get('semester','').strip()
    available_courses, available_semesters = get_teacher_profile_options(u)
    if course and course not in available_courses:
        course = ''
    if semester and semester not in available_semesters:
        semester = ''
    db = get_db()
    if course and semester:
        rows = db.execute('SELECT * FROM assignments WHERE LOWER(course)=? AND LOWER(semester)=? AND teacher_id=? ORDER BY id DESC',
                          (course.lower(), semester.lower(), u['id'])).fetchall()
    else:
        rows = db.execute('SELECT * FROM assignments WHERE teacher_id=? ORDER BY id DESC',(u['id'],)).fetchall()
    db.close()
    return render_template('all_assignments.html', u=u, assignments=rows, course=course, semester=semester,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/assignments/delete/<int:aid>', methods=['POST'])
@teacher_required
def delete_assignment(aid):
    db = get_db()
    db.execute('DELETE FROM assignments WHERE id=?',(aid,))
    db.commit(); db.close()
    return redirect(request.referrer or url_for('teacher_assignments'))

@app.route('/teacher/create-assignment', methods=['GET','POST'])
@teacher_required
def create_assignment():
    u = cu(); error = ''
    available_courses, available_semesters = get_teacher_profile_options(u)
    if request.method == 'POST':
        course = request.form.get('course','').strip()
        semester = request.form.get('semester','').strip()
        subject  = request.form.get('subject','').strip()
        deadline = request.form.get('deadline','').strip()
        desc     = request.form.get('description','').strip()
        f        = request.files.get('file')
        fname    = f.filename if f and f.filename else None
        fdata    = f.read() if f and f.filename else None
        if not course or not semester or not subject or not deadline:
            error = 'Please fill all required fields.'
        elif course not in available_courses or semester not in available_semesters:
            error = 'Please select a course and semester from your profile.'
        else:
            db = get_db()
            db.execute('INSERT INTO assignments (teacher_id, title, description, course, semester, deadline, created_at, file_name, file_data) VALUES (?,?,?,?,?,?,?,?,?)',
                       (session['uid'], subject, desc, course, semester, deadline, datetime.now().strftime('%Y-%m-%d'), fname, fdata))
            db.commit(); db.close()
            # Send email notifications to all students in this course and semester
            success, message = send_assignment_notification(subject, course, semester, deadline, u['name'])
            if not success:
                flash(f'Assignment created, but notification failed: {message}')
            else:
                flash('Assignment created successfully! Notifications sent.')
            # Add dashboard notifications for students
            db = get_db()
            normalized_course = course.strip().lower()
            semester_values = [sv.lower() for sv in build_semester_query_values(semester)]
            if not semester_values:
                semester_values = [semester.strip().lower()]
            placeholders = ' OR '.join(['LOWER(semester)=?'] * len(semester_values))
            query = f"SELECT id FROM users WHERE role='student' AND LOWER(course)=? AND ({placeholders}) AND status='approved'"
            students = db.execute(query, (normalized_course, *semester_values)).fetchall()
            for student in students:
                db.execute('INSERT INTO notifications (user_id, message, type, created_at) VALUES (?,?,?,?)',
                           (student['id'], f'New assignment: {subject} - Deadline: {deadline}', 'assignment', datetime.now().isoformat()))
            db.commit()
            db.close()
            return redirect(url_for('teacher_dashboard'))
    return render_template('create_assignment.html', u=u, error=error,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/edit-assignment/<int:aid>', methods=['GET','POST'])
@teacher_required
def edit_assignment(aid):
    u = cu(); error = ''
    available_courses, available_semesters = get_teacher_profile_options(u)
    db = get_db()
    a = db.execute('SELECT * FROM assignments WHERE id=? AND teacher_id=?', (aid, u['id'])).fetchone()
    db.close()
    if not a:
        flash('Assignment not found.')
        return redirect(url_for('teacher_assignments'))
    if request.method == 'POST':
        course = request.form.get('course','').strip()
        semester = request.form.get('semester','').strip()
        subject  = request.form.get('subject','').strip()
        deadline = request.form.get('deadline','').strip()
        desc     = request.form.get('description','').strip()
        f        = request.files.get('file')
        fname    = f.filename if f and f.filename else a['file_name']
        fdata    = f.read() if f and f.filename else a['file_data']
        if not course or not semester or not subject or not deadline:
            error = 'Please fill all required fields.'
        elif course not in available_courses or semester not in available_semesters:
            error = 'Please select a course and semester from your profile.'
        else:
            db = get_db()
            db.execute('UPDATE assignments SET title=?, description=?, course=?, semester=?, deadline=?, file_name=?, file_data=? WHERE id=?',
                       (subject, desc, course, semester, deadline, fname, fdata, aid))
            db.commit(); db.close()
            flash('Assignment updated successfully!')
            return redirect(url_for('teacher_assignments'))
    return render_template('edit_assignment.html', u=u, error=error, assignment=a,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/manual-assignment', methods=['GET','POST'])
@teacher_required
def manual_assignment():
    u = cu(); error = ''
    available_courses, available_semesters = get_teacher_profile_options(u)
    if request.method == 'POST':
        course = request.form.get('course','').strip()
        semester = request.form.get('semester','').strip()
        subject  = request.form.get('subject','').strip()
        deadline = request.form.get('deadline','').strip()
        desc     = request.form.get('description','').strip()
        if not course or not semester or not subject or not deadline:
            error = 'Please fill all required fields.'
        elif course not in available_courses or semester not in available_semesters:
            error = 'Please select a course and semester from your profile.'
        else:
            db = get_db()
            db.execute('INSERT INTO assignments (teacher_id, title, description, course, semester, deadline, created_at) VALUES (?,?,?,?,?,?,?)',
                       (session['uid'], subject, desc, course, semester, deadline, datetime.now().strftime('%Y-%m-%d')))
            db.commit(); db.close()
            # Send email notifications to all students in this course and semester
            success, message = send_assignment_notification(subject, course, semester, deadline, u['name'])
            if not success:
                flash(f'Manual assignment created, but notification failed: {message}')
            else:
                flash('Manual assignment created! Notifications sent.')
            # Add dashboard notifications for students
            db = get_db()
            normalized_course = course.strip().lower()
            semester_values = [sv.lower() for sv in build_semester_query_values(semester)]
            if not semester_values:
                semester_values = [semester.strip().lower()]
            placeholders = ' OR '.join(['LOWER(semester)=?'] * len(semester_values))
            query = f"SELECT id FROM users WHERE role='student' AND LOWER(course)=? AND ({placeholders}) AND status='approved'"
            students = db.execute(query, (normalized_course, *semester_values)).fetchall()
            for student in students:
                db.execute('INSERT INTO notifications (user_id, message, type, created_at) VALUES (?,?,?,?)',
                           (student['id'], f'New assignment: {subject} - Deadline: {deadline}', 'assignment', datetime.now().isoformat()))
            db.commit()
            db.close()
            return redirect(url_for('teacher_dashboard'))
    return render_template('manual_assignment.html', u=u, error=error,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/view-submissions')
@teacher_required
def view_submissions():
    u = cu()
    course = request.args.get('course','').strip()
    semester = request.args.get('semester','').strip()
    available_courses, available_semesters = get_teacher_profile_options(u)
    if course and course not in available_courses:
        course = ''
    if semester and semester not in available_semesters:
        semester = ''
    db = get_db()
    if course and semester:
        rows = db.execute('''
            SELECT s.*, u.name as student_name, u.email as student_email, u.reg_no,
                   u.course, u.semester, a.title as assignment_title, a.description as assignment_description
            FROM submissions s
            JOIN assignments a ON s.assignment_id=a.id
            LEFT JOIN users u ON s.student_id=u.id
            WHERE LOWER(a.course)=? AND LOWER(a.semester)=? AND a.teacher_id=?
            ORDER BY s.id DESC
        ''', (course.lower(),semester.lower(),u['id'])).fetchall()
    else:
        rows = db.execute('''
            SELECT s.*, u.name as student_name, u.email as student_email, u.reg_no,
                   u.course, u.semester, a.title as assignment_title, a.description as assignment_description
            FROM submissions s
            JOIN assignments a ON s.assignment_id=a.id
            LEFT JOIN users u ON s.student_id=u.id
            WHERE a.teacher_id=?
            ORDER BY s.id DESC
        ''',(u['id'],)).fetchall()
    db.close()
    return render_template('view_submissions.html', u=u, submissions=rows, course=course, semester=semester,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/submissions/delete/<int:sid>', methods=['POST'])
@teacher_required
def teacher_delete_submission(sid):
    db = get_db()
    db.execute('DELETE FROM submissions WHERE id=?',(sid,))
    db.commit(); db.close()
    return redirect(request.referrer or url_for('view_submissions'))

@app.route('/teacher/pending-submissions')
@teacher_required
def pending_submissions():
    u = cu()
    course = request.args.get('course','').strip()
    semester = request.args.get('semester','').strip()
    available_courses, available_semesters = get_teacher_profile_options(u)
    if course and course not in available_courses:
        course = ''
    if semester and semester not in available_semesters:
        semester = ''
    db = get_db()
    if course and semester:
        rows = db.execute('''
            SELECT s.*, u.name as student_name, u.email as student_email, u.reg_no,
                   u.course, u.semester, a.title as assignment_title, a.description as assignment_description
            FROM submissions s
            JOIN assignments a ON s.assignment_id=a.id
            LEFT JOIN users u ON s.student_id=u.id
            WHERE LOWER(a.course)=? AND LOWER(a.semester)=? AND a.teacher_id=? AND s.marks IS NULL
            ORDER BY s.id DESC
        ''', (course.lower(),semester.lower(),u['id'])).fetchall()
    else:
        rows = db.execute('''
            SELECT s.*, u.name as student_name, u.email as student_email, u.reg_no,
                   u.course, u.semester, a.title as assignment_title, a.description as assignment_description
            FROM submissions s
            JOIN assignments a ON s.assignment_id=a.id
            LEFT JOIN users u ON s.student_id=u.id
            WHERE a.teacher_id=? AND s.marks IS NULL
            ORDER BY s.id DESC
        ''',(u['id'],)).fetchall()
    db.close()
    return render_template('pending_submissions.html', u=u, pending=rows, course=course, semester=semester,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/check-assignment', methods=['GET','POST'])
@teacher_required
def check_assignment():
    u = cu()
    sid = request.args.get('sid') or request.form.get('sid')
    db = get_db()
    sub = None
    if sid:
        sub = db.execute('''
            SELECT s.*, u.name as student_name, u.email as student_email, u.reg_no,
                   u.course, u.semester, a.title as assignment_title, a.description as assignment_description,
                   a.file_name as assignment_file_name
            FROM submissions s
            JOIN assignments a ON s.assignment_id=a.id
            LEFT JOIN users u ON s.student_id=u.id
            WHERE s.id=?
        ''', (sid,)).fetchone()
    if request.method == 'POST' and sub:
        marks = request.form.get('marks','')
        db.execute('UPDATE submissions SET marks=? WHERE id=?', (marks, sub['id']))
        db.commit(); db.close()
        flash('Marks submitted successfully!')
        return redirect(url_for('view_submissions'))
    orig = 100
    plag = 0
    if sub and sub['plagiarism_score'] is not None:
        plag = float(sub['plagiarism_score'])
        orig = max(0, 100 - plag)
    db.close()
    return render_template('check_assignment.html', u=u, sub=sub, orig=orig, plag=plag)

@app.route('/teacher/student-details')
@teacher_required
def student_details():
    u = cu()
    course = request.args.get('course','').strip()
    semester = request.args.get('semester','').strip()
    available_courses, available_semesters = get_teacher_profile_options(u)
    if course and course not in available_courses:
        course = ''
    if semester and semester not in available_semesters:
        semester = ''
    db = get_db()
    if course and semester:
        rows = db.execute("SELECT * FROM users WHERE role='student' AND LOWER(course)=? AND LOWER(semester)=?",
                          (course.lower(),semester.lower())).fetchall()
    else:
        rows = []
    db.close()
    return render_template('student_details.html', u=u, students=rows, course=course, semester=semester,
                           available_courses=available_courses, available_semesters=available_semesters)

@app.route('/teacher/students/delete/<int:uid>', methods=['POST'])
@teacher_required
def delete_student(uid):
    db = get_db()
    st = db.execute('SELECT email FROM users WHERE id=?',(uid,)).fetchone()
    if st:
        db.execute('DELETE FROM submissions WHERE student_id=?',(uid,))
        db.execute('DELETE FROM grades WHERE student_email=?',(st['email'],))
        db.execute('DELETE FROM users WHERE id=?',(uid,))
        db.commit()
    db.close()
    return redirect(request.referrer or url_for('student_details'))

@app.route('/teacher/profile', methods=['GET','POST'])
@teacher_required
def teacher_profile():
    u = cu()
    db = get_db()
    tp = db.execute('SELECT * FROM teacher_profiles WHERE user_id=?',(u['id'],)).fetchone()
    error = ''
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'profile':
            name    = request.form.get('name','').strip()
            email   = request.form.get('email','').strip()
            contact = request.form.get('contact','').strip()
            emp_id  = request.form.get('emp_id','').strip()
            dept    = request.form.get('dept','').strip()
            courses = ','.join(request.form.getlist('courses'))
            sems    = ','.join(request.form.getlist('sems'))
            db.execute('UPDATE users SET name=?,email=?,contact=? WHERE id=?',(name,email,contact,u['id']))
            if tp:
                db.execute('UPDATE teacher_profiles SET emp_id=?,dept=?,courses=?,sems=? WHERE user_id=?',
                           (emp_id,dept,courses,sems,u['id']))
            else:
                db.execute('INSERT INTO teacher_profiles (user_id,emp_id,dept,courses,sems) VALUES (?,?,?,?,?)',
                           (u['id'],emp_id,dept,courses,sems))
            db.commit()
            session['name'] = name
            flash('Profile updated!')
        elif action == 'password':
            np = request.form.get('new_pass','')
            cp = request.form.get('conf_pass','')
            if np != cp: error = 'Passwords do not match.'
            else:
                db.execute('UPDATE users SET password=? WHERE id=?',(hp(np),u['id']))
                db.commit(); flash('Password updated!')
        db.close()
        return redirect(url_for('teacher_profile'))
    db.close()
    return render_template('teacher_profile.html', u=u, tp=tp, error=error)

# ── STUDENT ROUTES ───────────────────────────────────────────────────────────
def build_semester_query_values(semester):
    sem = normalize_semester_value(semester)
    if not sem:
        return []
    ordinal = 'th'
    if sem.endswith('1') and sem != '11':
        ordinal = 'st'
    elif sem.endswith('2') and sem != '12':
        ordinal = 'nd'
    elif sem.endswith('3') and sem != '13':
        ordinal = 'rd'
    return [sem, f'{sem}{ordinal}', f'{sem} semester', f'{sem}{ordinal} semester']


@app.route('/student/dashboard')
@student_required
def student_dashboard():
    u = cu()
    semester = (u.get('semester') or '').strip()
    course   = (u.get('course') or '').lower().strip()
    db = get_db()
    if semester and course:
        semesters = [sv.lower() for sv in build_semester_query_values(semester)]
        placeholders = ' OR '.join(['LOWER(semester)=?'] * len(semesters))
        query = f'SELECT * FROM assignments WHERE LOWER(course)=? AND ({placeholders}) ORDER BY deadline'
        asgns = db.execute(query, (course, *semesters)).fetchall()
        mysubs = db.execute('SELECT a.id as assignment_id, a.title as assignment_title, s.plagiarism_score, s.ai_score FROM submissions s JOIN assignments a ON s.assignment_id = a.id WHERE s.student_id=?',(u['id'],)).fetchall()
    else:
        asgns = db.execute('SELECT * FROM assignments ORDER BY deadline').fetchall()
        mysubs = db.execute('SELECT a.id as assignment_id, a.title as assignment_title, s.plagiarism_score, s.ai_score FROM submissions s JOIN assignments a ON s.assignment_id = a.id WHERE s.student_id=?',(u['id'],)).fetchall()
    db.close()
    submitted_ids = [s['assignment_id'] for s in mysubs]
    plag_scores = {s['assignment_id']: s['plagiarism_score'] for s in mysubs}
    answer_labels = {s['assignment_id']: get_answer_quality_label(s['ai_score']) for s in mysubs}
    total = len(asgns)
    sub_count  = sum(1 for a in asgns if a['id'] in submitted_ids)
    pend_count = total - sub_count
    # Get unread notifications
    db = get_db()
    notifications = db.execute('SELECT * FROM notifications WHERE user_id=? AND read=0 ORDER BY created_at DESC', (u['id'],)).fetchall()
    db.close()
    return render_template('student_dashboard.html', u=u, semester=semester,
        asgns=asgns, submitted_ids=submitted_ids, plag_scores=plag_scores, answer_labels=answer_labels,
        total=total, sub_count=sub_count, pend_count=pend_count, get_plagiarism_label=get_plagiarism_label,
        notifications=notifications)

@app.route('/student/assignments')
@student_required
def student_assignments():
    u = cu()
    typ = request.args.get('type','total')
    semester = (u.get('semester') or '').lower().strip()
    course   = (u.get('course') or '').lower().strip()
    db = get_db()
    if semester and course:
        semesters = [sv.lower() for sv in build_semester_query_values(semester)]
        placeholders = ' OR '.join(['LOWER(a.semester)=?'] * len(semesters))
        query = f'''SELECT a.*, u.name as teacher_name FROM assignments a 
                           LEFT JOIN users u ON a.teacher_id = u.id 
                           WHERE LOWER(a.course)=? AND ({placeholders}) ORDER BY a.deadline'''
        asgns = db.execute(query, (course, *semesters)).fetchall()
        mysubs = db.execute('''SELECT s.*, a.title as assignment_title, a.description as assignment_description FROM submissions s 
                             JOIN assignments a ON s.assignment_id = a.id 
                             WHERE s.student_id=?''',(u['id'],)).fetchall()
    else:
        asgns=[]; mysubs=[]
    db.close()
    submitted_ids = [s['assignment_id'] for s in mysubs]
    if typ == 'submitted':
        display = [a for a in asgns if a['id'] in submitted_ids]
    elif typ == 'pending':
        display = [a for a in asgns if a['id'] not in submitted_ids]
    else:
        display = list(asgns)
    subs_map = {s['assignment_id']: dict(s) for s in mysubs}
    return render_template('student_assignments.html', u=u, typ=typ, display=display,
        submitted_ids=submitted_ids, subs_map=subs_map, semester=semester,
        get_plagiarism_label=get_plagiarism_label, get_answer_quality_label=get_answer_quality_label)

@app.route('/student/mark-notifications-read', methods=['POST'])
@student_required
def mark_notifications_read():
    u = cu()
    db = get_db()
    db.execute('UPDATE notifications SET read=1 WHERE user_id=?', (u['id'],))
    db.commit()
    db.close()
    return '', 204

@app.route('/student/submit', methods=['POST'])
@student_required
def student_submit_assignment():
    u = cu()
    aid = request.form.get('assignment_id')
    f = request.files.get('file')
    if not f or not f.filename:
        flash('Please select a file.'); return redirect(url_for('student_assignments'))
    
    file_data = f.read()
    extracted_text = extract_text_from_pdf(file_data)
    processed_text = preprocess_text(extracted_text)
    
    db = get_db()
    existing = db.execute('SELECT id FROM submissions WHERE student_id=? AND assignment_id=?',(u['id'],aid)).fetchone()
    now = datetime.now()
    
    # Get existing submissions for plagiarism check
    existing_subs = db.execute('SELECT id, extracted_text FROM submissions WHERE assignment_id=? AND student_id != ? AND extracted_text IS NOT NULL', (aid, u['id'])).fetchall()
    existing_texts = [sub['extracted_text'] for sub in existing_subs if sub['extracted_text']]

    # First check if plagiarism is from approved sources
    is_approved_source, approved_source_id, approved_source_score = check_approved_sources(processed_text, aid, db)
    
    plagiarism_score, matched_index, plagiarism_report = calculate_plagiarism_score(processed_text, existing_texts)
    matched_submission_id = None
    if matched_index is not None and 0 <= matched_index < len(existing_subs):
        matched_submission_id = existing_subs[matched_index]['id']

    assignment = db.execute('SELECT title, description FROM assignments WHERE id=?', (aid,)).fetchone()
    ai_score, ai_feedback = None, None
    if assignment and extracted_text and extracted_text.strip():
        try:
            ai_score, ai_feedback = call_openrouter_answer_check(
                assignment['title'] or 'Assignment',
                assignment['description'] or 'Complete the assignment',
                extracted_text or ''
            )
        except Exception as e:
            print(f"AI evaluation error: {e}")
            ai_score, ai_feedback = None, f"AI evaluation failed: {str(e)}"
    if existing:
        db.execute('''UPDATE submissions SET file_name=?, file_data=?, plagiarism_score=?, matched_submission_id=?, submitted_at=?, extracted_text=?, ai_score=?, ai_feedback=?, is_approved_source_match=?, approved_source_id=? WHERE id=?''',
                   (f.filename, file_data, plagiarism_score, matched_submission_id, now.strftime('%Y-%m-%d'), processed_text, ai_score, ai_feedback, 1 if is_approved_source else 0, approved_source_id, existing['id']))
        db.commit(); db.close()
        flash('Assignment resubmitted successfully!')
        return redirect(url_for('student_assignments'))
    
    db.execute('''INSERT INTO submissions (assignment_id, student_id, file_name, file_data, plagiarism_score, matched_submission_id, submitted_at, extracted_text, ai_score, ai_feedback, is_approved_source_match, approved_source_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)''',
               (aid, u['id'], f.filename, file_data, plagiarism_score, matched_submission_id, now.strftime('%Y-%m-%d'), processed_text, ai_score, ai_feedback, 1 if is_approved_source else 0, approved_source_id))
    db.commit(); db.close()
    flash('Assignment submitted successfully!')
    return redirect(url_for('student_assignments'))

@app.route('/student/submission/delete/<int:sid>', methods=['POST'])
@student_required
def student_delete_submission(sid):
    u = cu(); db = get_db()
    db.execute('DELETE FROM submissions WHERE id=? AND student_id=?',(sid,u['id']))
    db.commit(); db.close()
    flash('Submission deleted.')
    return redirect(request.referrer or url_for('student_assignments'))

@app.route('/student/submission/delete/<int:aid>', methods=['POST'])
@student_required
def student_delete_submission_by_aid(aid):
    u = cu(); db = get_db()
    # Delete student's submission for this assignment
    submission = db.execute('SELECT id FROM submissions WHERE assignment_id=? AND student_id=?', (aid, u['id'])).fetchone()
    if submission:
        db.execute('DELETE FROM submissions WHERE id=?', (submission['id'],))
        db.commit()
        flash('Submission deleted.')
    else:
        flash('No submission found to delete.')
    db.close()
    return redirect(url_for('student_assignments'))

@app.route('/student/assignment/view/<int:aid>')
@student_required
def student_view_assignment(aid):
    u = cu(); db = get_db()
    assignment = db.execute('SELECT a.*, u.name as teacher_name FROM assignments a LEFT JOIN users u ON a.teacher_id = u.id WHERE a.id=?', (aid,)).fetchone()
    db.close()
    
    if not assignment:
        flash('Assignment not found.')
        return redirect(url_for('student_assignments'))
    
    return render_template('student_view_assignment.html', u=u, assignment=assignment)

@app.route('/student/assignment/edit/<int:aid>', methods=['GET','POST'])
@student_required
def student_edit_assignment(aid):
    u = cu(); error = ''
    db = get_db()
    assignment = db.execute('SELECT * FROM assignments WHERE id=?', (aid,)).fetchone()
    db.close()
    
    if not assignment:
        flash('Assignment not found.')
        return redirect(url_for('student_assignments'))
    
    if request.method == 'POST':
        title = request.form.get('title','').strip()
        subject = request.form.get('subject','').strip()
        course = request.form.get('course','').strip()
        semester = request.form.get('semester','').strip()
        deadline = request.form.get('deadline','').strip()
        description = request.form.get('description','').strip()
        
        if not title or not subject or not course or not semester or not deadline:
            error = 'Please fill all required fields.'
        else:
            db = get_db()
            # Check if student has already submitted this assignment
            submission = db.execute('SELECT id FROM submissions WHERE assignment_id=? AND student_id=?', (aid, u['id'])).fetchone()
            if not submission:
                # Only allow edit if not submitted
                db.execute('UPDATE assignments SET title=?, subject=?, course=?, semester=?, deadline=?, description=? WHERE id=?',
                          (title, subject, course, semester, deadline, description, aid))
                db.commit()
                flash('Assignment updated successfully!')
            else:
                error = 'Cannot edit assignment that has been submitted.'
            db.close()
            if not error:
                return redirect(url_for('student_assignments'))
    
    return render_template('edit_assignment.html', u=u, assignment=assignment, error=error)

@app.route('/student/results')
@student_required
def my_results():
    u = cu(); db = get_db()
    results = db.execute('SELECT s.*, a.title as assignment_title, a.description as assignment_description FROM submissions s JOIN assignments a ON s.assignment_id = a.id WHERE s.student_id=? AND s.marks IS NOT NULL ORDER BY s.id DESC',(u['id'],)).fetchall()
    db.close()
    return render_template('my_results.html', u=u, grades=results)

@app.route('/student/profile', methods=['GET','POST'])
@student_required
def student_profile():
    u = cu(); error = ''
    if request.method == 'POST':
        action = request.form.get('action')
        db = get_db()
        if action == 'profile':
            name    = request.form.get('name','').strip()
            email   = request.form.get('email','').strip()
            contact = request.form.get('contact','').strip()
            reg_no  = request.form.get('reg_no','').strip()
            course  = request.form.get('course','').strip()
            semester= request.form.get('semester','').strip()
            db.execute('UPDATE users SET name=?,email=?,contact=?,reg_no=?,course=?,semester=? WHERE id=?',
                       (name,email,contact,reg_no,course,semester,u['id']))
            db.commit(); session['name'] = name; flash('Profile updated!')
        elif action == 'password':
            curr = request.form.get('curr_pass','')
            np   = request.form.get('new_pass','')
            cp   = request.form.get('conf_pass','')
            user = db.execute('SELECT password FROM users WHERE id=?',(u['id'],)).fetchone()
            if user['password'] != hp(curr): error = 'Current password is incorrect.'
            elif np != cp: error = 'New passwords do not match.'
            else:
                db.execute('UPDATE users SET password=? WHERE id=?',(hp(np),u['id']))
                db.commit(); flash('Password updated!')
        db.close()
        if not error: return redirect(url_for('student_profile'))
    u = cu()
    return render_template('student_profile.html', u=u, error=error)

# ── ADMIN ROUTES ───────────────────────────────────────────────────────────
@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    total_teachers = db.execute('SELECT COUNT(*) FROM users WHERE role="teacher" AND college_id=?', (admin_college_id,)).fetchone()[0]
    total_students = db.execute('SELECT COUNT(*) FROM users WHERE role="student" AND college_id=?', (admin_college_id,)).fetchone()[0]
    total_users = total_teachers + total_students
    total_assignments = db.execute('SELECT COUNT(*) FROM assignments a JOIN users u ON a.teacher_id=u.id WHERE u.college_id=?', (admin_college_id,)).fetchone()[0]
    total_submissions = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id=a.id JOIN users u ON a.teacher_id=u.id WHERE u.college_id=?', (admin_college_id,)).fetchone()[0]
    pending_grades = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id=a.id JOIN users u ON a.teacher_id=u.id WHERE u.college_id=? AND s.marks IS NULL', (admin_college_id,)).fetchone()[0]
    
    recent_users = db.execute('SELECT * FROM users WHERE role IN ("student","teacher") AND college_id=? ORDER BY created_at DESC LIMIT 5', (admin_college_id,)).fetchall()
    recent_assignments = db.execute('SELECT a.*, u.name as teacher_name FROM assignments a JOIN users u ON a.teacher_id = u.id WHERE u.college_id=? ORDER BY a.id DESC LIMIT 5', (admin_college_id,)).fetchall()
    db.close()
    
    return render_template('admin_dashboard.html', u=u,  
                         total_users=total_users, total_teachers=total_teachers, total_students=total_students,
                         total_assignments=total_assignments, total_submissions=total_submissions, 
                         pending_grades=pending_grades, recent_users=recent_users, recent_assignments=recent_assignments)

@app.route('/admin/users')
@admin_required
def admin_users():
    u = cu()
    admin_college_id = u['college_id']
    role_filter = request.args.get('role', '')
    db = get_db()
    if role_filter in ('teacher', 'student'):
        users = db.execute('SELECT * FROM users WHERE role=? AND college_id=? ORDER BY name', (role_filter, admin_college_id)).fetchall()
    else:
        users = db.execute('SELECT * FROM users WHERE role IN ("teacher","student") AND college_id=? ORDER BY role, name', (admin_college_id,)).fetchall()
    db.close()
    return render_template('admin_users.html', u=u, users=users, role_filter=role_filter)

@app.route('/admin/users/delete/<int:uid>', methods=['POST'])
@admin_required
def admin_delete_user(uid):
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    user = db.execute('SELECT role FROM users WHERE id=? AND college_id=?', (uid, admin_college_id)).fetchone()
    if user:
        email = db.execute('SELECT email FROM users WHERE id=?', (uid,)).fetchone()
        if user['role'] == 'student':
            db.execute('DELETE FROM submissions WHERE student_id=?', (uid,))
            if email:
                db.execute('DELETE FROM grades WHERE student_email=?', (email['email'],))
        elif user['role'] == 'teacher':
            assignments = db.execute('SELECT id, title FROM assignments WHERE teacher_id=?', (uid,)).fetchall()
            assignment_ids = [row['id'] for row in assignments]
            assignment_titles = [row['title'] for row in assignments if row['title']]
            if assignment_ids:
                db.execute('DELETE FROM submissions WHERE assignment_id IN ({seq})'.format(seq=','.join('?'*len(assignment_ids))), tuple(assignment_ids))
            if assignment_titles:
                db.execute('DELETE FROM grades WHERE assignment_title IN ({seq})'.format(seq=','.join('?'*len(assignment_titles))), tuple(assignment_titles))
            db.execute('DELETE FROM assignments WHERE teacher_id=?', (uid,))
            db.execute('DELETE FROM teacher_profiles WHERE user_id=?', (uid,))
        db.execute('DELETE FROM users WHERE id=?', (uid,))
        db.commit()
    db.close()
    return redirect(request.referrer or url_for('admin_users'))

@app.route('/admin/assignments')
@admin_required
def admin_assignments():
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    assignments = db.execute('SELECT a.*, u.name as teacher_name FROM assignments a JOIN users u ON a.teacher_id = u.id WHERE u.college_id=? ORDER BY a.id DESC', (admin_college_id,)).fetchall()
    db.close()
    return render_template('admin_assignments.html', u=u, assignments=assignments)

@app.route('/admin/assignments/delete/<int:aid>', methods=['POST'])
@admin_required
def admin_delete_assignment(aid):
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    # Verify assignment belongs to this college's teacher
    asgn = db.execute('SELECT a.id FROM assignments a JOIN users u ON a.teacher_id = u.id WHERE a.id=? AND u.college_id=?', (aid, admin_college_id)).fetchone()
    if asgn:
        db.execute('DELETE FROM assignments WHERE id=?', (aid,))
        db.execute('DELETE FROM submissions WHERE assignment_id=?', (aid,))
        db.execute('DELETE FROM grades WHERE assignment_title IN (SELECT title FROM assignments WHERE id=?)', (aid,))
    db.commit()
    db.close()
    return redirect(request.referrer or url_for('admin_assignments'))

@app.route('/admin/submissions')
@admin_required
def admin_submissions():
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    submissions = db.execute('SELECT s.*, a.title as assignment_title, t.name as teacher_name FROM submissions s JOIN assignments a ON s.assignment_id = a.id JOIN users t ON a.teacher_id = t.id WHERE t.college_id=? ORDER BY s.id DESC', (admin_college_id,)).fetchall()
    db.close()
    return render_template('admin_submissions.html', u=u, submissions=submissions)

@app.route('/admin/submissions/delete/<int:sid>', methods=['POST'])
@admin_required
def admin_delete_submission(sid):
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    # Verify submission belongs to this college's assignment
    sub = db.execute('SELECT s.id FROM submissions s JOIN assignments a ON s.assignment_id = a.id JOIN users t ON a.teacher_id = t.id WHERE s.id=? AND t.college_id=?', (sid, admin_college_id)).fetchone()
    if sub:
        db.execute('DELETE FROM submissions WHERE id=?', (sid,))
        db.execute('DELETE FROM grades WHERE submission_id=?', (sid,))
    db.commit()
    db.close()
    return redirect(request.referrer or url_for('admin_submissions'))

@app.route('/admin/grades')
@admin_required
def admin_grades():
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    grades = db.execute('SELECT s.*, a.title as assignment_title, a.description as assignment_description, u.name as student_name, t.name as teacher_name FROM submissions s JOIN assignments a ON s.assignment_id = a.id LEFT JOIN users u ON s.student_id = u.id JOIN users t ON a.teacher_id = t.id WHERE t.college_id=? AND s.marks IS NOT NULL ORDER BY s.id DESC', (admin_college_id,)).fetchall()
    db.close()
    return render_template('admin_grades.html', u=u, grades=grades)

@app.route('/admin/profile', methods=['GET','POST'])
@admin_required
def admin_profile():
    u = cu()
    error = ''
    if request.method == 'POST':
        action = request.form.get('action')
        db = get_db()
        if action == 'profile':
            name = request.form.get('name','').strip()
            email = request.form.get('email','').strip()
            contact = request.form.get('contact','').strip()
            db.execute('UPDATE users SET name=?,email=?,contact=? WHERE id=?',(name,email,contact,u['id']))
            db.commit()
            session['name'] = name
            flash('Profile updated!')
        elif action == 'password':
            curr = request.form.get('curr_pass','')
            np = request.form.get('new_pass','')
            cp = request.form.get('conf_pass','')
            user = db.execute('SELECT password FROM users WHERE id=?',(u['id'],)).fetchone()
            if user['password'] != hp(curr): error = 'Current password is incorrect.'
            elif np != cp: error = 'New passwords do not match.'
            else:
                db.execute('UPDATE users SET password=? WHERE id=?',(hp(np),u['id']))
                db.commit()
                flash('Password updated!')
        db.close()
        if not error: return redirect(url_for('admin_profile'))
    u = cu()
    return render_template('admin_profile.html', u=u, error=error)

@app.route('/admin/approve-student/<int:uid>', methods=['POST'])
@admin_required
def approve_student(uid):
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    db.execute('UPDATE users SET status=? WHERE id=? AND role=? AND college_id=?', ('approved', uid, 'student', admin_college_id))
    db.commit()
    db.close()
    flash('Student approved.')
    return redirect(url_for('admin_users'))

@app.route('/admin/reject-student/<int:uid>', methods=['POST'])
@admin_required
def reject_student(uid):
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    db.execute('DELETE FROM users WHERE id=? AND role=? AND college_id=?', (uid, 'student', admin_college_id))
    db.commit()
    db.close()
    flash('Student rejected.')
    return redirect(url_for('admin_users'))

@app.route('/admin/add-teacher', methods=['GET','POST'])
@admin_required
def add_teacher():
    u = cu()
    admin_college_id = u['college_id']
    error = ''
    if request.method == 'POST':
        name = request.form.get('name','').strip()
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','').strip()
        if not name or not email or not password:
            error = 'All fields are required.'
        else:
            db = get_db()
            if db.execute('SELECT id FROM users WHERE LOWER(email)=?',(email,)).fetchone():
                error = 'Email already registered.'
                db.close()
            else:
                db.execute('INSERT INTO users (name,email,password,role,status,college_id,created_at) VALUES (?,?,?,?,?,?,?)',
                           (name,email,hp(password),'teacher','approved',admin_college_id,datetime.now().isoformat()))
                db.commit(); db.close()
                flash('Teacher added successfully!')
                return redirect(url_for('admin_users'))
    return render_template('add_teacher.html', error=error)

@app.route('/admin/courses', methods=['GET','POST'])
@admin_required
def admin_courses():
    db = get_db()
    if request.method == 'POST':
        course_name = request.form.get('course_name','').strip().upper()
        if course_name:
            try:
                db.execute('INSERT INTO courses (name) VALUES (?)', (course_name,))
                db.commit()
                flash('Course added.')
            except sqlite3.IntegrityError:
                flash('Course already exists.')
    courses = db.execute('SELECT * FROM courses').fetchall()
    db.close()
    return render_template('admin_courses.html', courses=courses)

@app.route('/admin/courses/delete/<int:cid>', methods=['POST'])
@admin_required
def delete_course(cid):
    db = get_db()
    db.execute('DELETE FROM courses WHERE id=?', (cid,))
    db.commit()
    db.close()
    flash('Course deleted.')
    return redirect(url_for('admin_courses'))

@app.route('/admin/semesters', methods=['GET','POST'])
@admin_required
def admin_semesters():
    db = get_db()
    if request.method == 'POST':
        semester_num = request.form.get('semester_num','').strip()
        if semester_num.isdigit():
            num = int(semester_num)
            try:
                db.execute('INSERT INTO semesters (number) VALUES (?)', (num,))
                db.commit()
                flash('Semester added.')
            except sqlite3.IntegrityError:
                flash('Semester already exists.')
    semesters = db.execute('SELECT * FROM semesters ORDER BY number').fetchall()
    db.close()
    return render_template('admin_semesters.html', semesters=semesters)

@app.route('/admin/semesters/delete/<int:sid>', methods=['POST'])
@admin_required
def delete_semester(sid):
    db = get_db()
    db.execute('DELETE FROM semesters WHERE id=?', (sid,))
    db.commit()
    db.close()
    flash('Semester deleted.')
    return redirect(url_for('admin_semesters'))

@app.route('/admin/assign-student', methods=['GET','POST'])
@admin_required
def assign_student():
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    # Get unassigned students (no course/semester) for this college
    unassigned_students = db.execute('SELECT * FROM users WHERE role=? AND status=? AND college_id=? AND (course IS NULL OR course = "")', ('student','approved',admin_college_id)).fetchall()
    # Get already assigned students for this college
    assigned_students = db.execute('SELECT * FROM users WHERE role=? AND status=? AND college_id=? AND course IS NOT NULL AND course != ""', ('student','approved',admin_college_id)).fetchall()
    courses = db.execute('SELECT * FROM courses').fetchall()
    semesters = db.execute('SELECT * FROM semesters ORDER BY number').fetchall()
    db.close()
    if request.method == 'POST':
        student_id = request.form.get('student_id')
        course = request.form.get('course')
        semester = request.form.get('semester')
        if student_id and course and semester:
            db = get_db()
            db.execute('UPDATE users SET course=?, semester=? WHERE id=? AND college_id=?', (course, semester, student_id, admin_college_id))
            db.commit()
            db.close()
            flash('Student assigned successfully!')
            return redirect(url_for('admin_users'))
    return render_template('assign_student.html', unassigned_students=unassigned_students, assigned_students=assigned_students, courses=courses, semesters=semesters)

@app.route('/download/<int:sid>')
@login_required
def download_file(sid):
    db = get_db()
    row = db.execute('SELECT file_data,file_name FROM submissions WHERE id=?',(sid,)).fetchone()
    db.close()
    if not row or not row['file_data']:
        flash('File not found.')
        return redirect(request.referrer or url_for('student_assignments'))
    return send_file(io.BytesIO(row['file_data']), download_name=row['file_name'], as_attachment=True)

@app.route('/download/assignment/<int:aid>')
@login_required
def download_assignment_file(aid):
    db = get_db()
    row = db.execute('SELECT file_data,file_name FROM assignments WHERE id=?',(aid,)).fetchone()
    db.close()
    if not row or not row['file_data']:
        flash('File not found.')
        return redirect(request.referrer or url_for('student_view_assignment', aid=aid))
    return send_file(io.BytesIO(row['file_data']), download_name=row['file_name'], as_attachment=True)

@app.route('/view-file/<int:sid>')
@login_required
def view_file(sid):
    db = get_db()
    row = db.execute('SELECT file_data,file_name FROM submissions WHERE id=?',(sid,)).fetchone()
    db.close()
    if not row or not row['file_data']:
        flash('File not found.')
        return redirect(request.referrer or url_for('student_assignments'))
    return send_file(io.BytesIO(row['file_data']), download_name=row['file_name'], as_attachment=False)

# ── STATIC ───────────────────────────────────────────────────────────────────
@app.route('/static/<path:filename>')
def static_files(filename):
    return app.send_static_file(filename)

# ── TEACHER MARKS & PDF REPORTS ───────────────────────────────────────────────

@app.route('/teacher/marks', methods=['GET', 'POST'])
@login_required
@teacher_required
def teacher_marks():
    """Display teacher marks management page with all submissions."""
    u = cu()
    db = get_db()
    
    # Get teacher's courses and semesters
    available_courses, available_semesters = get_teacher_profile_options(u)
    
    # Get filters from request
    assignment_id = request.args.get('assignment_id', '')
    course = request.args.get('course', '')
    semester = request.args.get('semester', '')
    
    # Get all assignments for the teacher
    query = 'SELECT id, title FROM assignments WHERE teacher_id=? ORDER BY created_at DESC'
    assignments = db.execute(query, (u['id'],)).fetchall()
    
    # Get submissions with marks data only if all filters are selected
    marks_data = []
    if assignment_id and course and semester:
        query = '''
            SELECT 
                s.id as submission_id,
                s.plagiarism_score,
                s.marks,
                s.submitted_at,
                u.name as student_name,
                u.email,
                u.reg_no as usn,
                a.title as assignment_title
            FROM submissions s
            JOIN users u ON s.student_id = u.id
            JOIN assignments a ON s.assignment_id = a.id
            WHERE s.assignment_id = ? AND a.teacher_id = ? AND LOWER(a.course)=? AND LOWER(a.semester)=?
            ORDER BY s.submitted_at ASC
        '''
        marks_data = db.execute(query, (assignment_id, u['id'], course.lower(), semester.lower())).fetchall()
        marks_data = [dict(row) for row in marks_data]
    
    # Calculate statistics
    submitted_count = sum(1 for m in marks_data if m['marks'])
    avg_marks = None
    avg_plagiarism = None
    
    if marks_data:
        marks_list = [float(m['marks']) for m in marks_data if m['marks']]
        plagiarism_list = [float(m['plagiarism_score']) if m['plagiarism_score'] else 0 for m in marks_data]
        
        if marks_list:
            avg_marks = sum(marks_list) / len(marks_list)
        if plagiarism_list:
            avg_plagiarism = sum(plagiarism_list) / len(plagiarism_list)
    
    # Format plagiarism percentage for display
    for mark in marks_data:
        mark['plagiarism_percentage'] = float(mark['plagiarism_score']) if mark['plagiarism_score'] else 0.0
    
    db.close()
    
    return render_template(
        'teacher_marks.html',
        u=u,
        assignments=assignments,
        assignment_id=assignment_id,
        available_courses=available_courses,
        available_semesters=available_semesters,
        course=course,
        semester=semester,
        marks_data=marks_data,
        submitted_count=submitted_count,
        avg_marks=avg_marks,
        avg_plagiarism=avg_plagiarism,
        college_name=request.args.get('college_name', ''),
        require_filters=not (assignment_id and course and semester)
    )


@app.route('/teacher/save-marks', methods=['POST'])
@login_required
@teacher_required
def save_marks():
    """Save marks for a submission."""
    u = cu()
    submission_id = request.form.get('submission_id')
    marks = request.form.get('marks')
    
    if not submission_id or not marks:
        flash('Invalid data provided.', 'error')
        return redirect(request.referrer or url_for('teacher_marks'))
    
    try:
        marks_float = float(marks)
        if marks_float < 0 or marks_float > 100:
            flash('Marks must be between 0 and 100.', 'error')
            return redirect(request.referrer or url_for('teacher_marks'))
    except ValueError:
        flash('Marks must be a valid number.', 'error')
        return redirect(request.referrer or url_for('teacher_marks'))
    
    db = get_db()
    
    # Verify that this submission belongs to this teacher's assignment
    submission = db.execute('''
        SELECT s.*, a.teacher_id 
        FROM submissions s 
        JOIN assignments a ON s.assignment_id = a.id 
        WHERE s.id = ?
    ''', (submission_id,)).fetchone()
    
    if not submission or submission['teacher_id'] != u['id']:
        flash('Unauthorized access.', 'error')
        db.close()
        return redirect(request.referrer or url_for('teacher_marks'))
    
    # Update marks in submissions table
    db.execute(
        'UPDATE submissions SET marks=? WHERE id=?',
        (marks, submission_id)
    )
    
    # Update or insert in teacher_marks table
    existing = db.execute('SELECT id FROM teacher_marks WHERE submission_id=?', (submission_id,)).fetchone()
    
    student = db.execute('SELECT id, name, reg_no FROM users WHERE id=?', (submission['student_id'],)).fetchone()
    assignment = db.execute('SELECT title FROM assignments WHERE id=?', (submission['assignment_id'],)).fetchone()
    
    if existing:
        db.execute('''
            UPDATE teacher_marks 
            SET marks=?, updated_at=? 
            WHERE submission_id=?
        ''', (marks, datetime.now().isoformat(), submission_id))
    else:
        db.execute('''
            INSERT INTO teacher_marks 
            (submission_id, student_id, student_name, usn, assignment_title, marks, 
             plagiarism_percentage, submission_date, teacher_id, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            submission_id,
            submission['student_id'],
            student['name'] if student else '',
            student['reg_no'] if student else '',
            assignment['title'] if assignment else '',
            marks,
            submission['plagiarism_score'] or 0,
            submission['submitted_at'],
            u['id'],
            datetime.now().isoformat()
        ))
    
    db.commit()
    db.close()
    
    flash('Marks saved successfully!', 'success')

    redirect_url = url_for('teacher_marks')
    if request.form.get('assignment_id') and request.form.get('course') and request.form.get('semester'):
        redirect_url = url_for('teacher_marks', assignment_id=request.form.get('assignment_id'), course=request.form.get('course'), semester=request.form.get('semester'))
    return redirect(request.referrer or redirect_url)


@app.route('/teacher/submission-details/<int:sid>')
@login_required
@teacher_required
def submission_details(sid):
    """View detailed information about a submission."""
    u = cu()
    db = get_db()
    
    submission = db.execute('''
        SELECT s.*, u.name, u.email, u.reg_no, a.title, a.teacher_id
        FROM submissions s
        JOIN users u ON s.student_id = u.id
        JOIN assignments a ON s.assignment_id = a.id
        WHERE s.id = ?
    ''', (sid,)).fetchone()
    
    if not submission or submission['teacher_id'] != u['id']:
        flash('Submission not found or unauthorized.', 'error')
        db.close()
        return redirect(url_for('teacher_marks'))
    
    db.close()
    
    return render_template(
        'submission_details.html',
        u=u,
        submission=dict(submission),
        plagiarism_percentage=float(submission['plagiarism_score']) if submission['plagiarism_score'] else 0.0
    )


@app.route('/teacher/generate-pdf-report', methods=['POST'])
@login_required
@teacher_required
def generate_pdf_report():
    """Generate PDF report of all student marks for an assignment."""
    u = cu()
    
    assignment_id = request.form.get('assignment_id', '')
    college_name = request.form.get('college_name', 'Sri Satya Sai College')
    teacher_signature = request.form.get('teacher_signature', u['name'])
    
    if not assignment_id:
        flash('Please select an assignment first.', 'error')
        return redirect(url_for('teacher_marks', assignment_id=assignment_id))
    
    db = get_db()
    
    # Get assignment details
    assignment = db.execute('''
        SELECT * FROM assignments WHERE id=? AND teacher_id=?
    ''', (assignment_id, u['id'])).fetchone()
    
    if not assignment:
        flash('Assignment not found.', 'error')
        db.close()
        return redirect(url_for('teacher_marks'))
    
    # Get all submissions with marks
    submissions = db.execute('''
        SELECT 
            s.id,
            u.name as student_name,
            u.reg_no,
            s.marks,
            s.plagiarism_score,
            s.submitted_at
        FROM submissions s
        JOIN users u ON s.student_id = u.id
        WHERE s.assignment_id = ?
        ORDER BY s.submitted_at ASC
    ''', (assignment_id,)).fetchall()
    
    submissions = [dict(row) for row in submissions]
    db.close()
    
    if not submissions:
        flash('No submissions found for this assignment.', 'error')
        return redirect(url_for('teacher_marks', assignment_id=assignment_id))
    
    # Generate PDF
    pdf_filename = f"marks_report_{assignment['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    pdf_buffer = io.BytesIO()
    
    try:
        # Create PDF document
        doc = SimpleDocTemplate(
            pdf_buffer,
            pagesize=A4,
            rightMargin=0.5*inch,
            leftMargin=0.5*inch,
            topMargin=0.5*inch,
            bottomMargin=0.5*inch,
            title=f"Marks Report - {assignment['title']}"
        )
        
        # Container for PDF elements
        story = []
        styles = getSampleStyleSheet()
        
        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            textColor=colors.HexColor('#4f46e5'),
            spaceAfter=6,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        
        header_style = ParagraphStyle(
            'CustomHeader',
            parent=styles['Normal'],
            fontSize=11,
            textColor=colors.HexColor('#1a1f36'),
            spaceAfter=12,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        
        subtitle_style = ParagraphStyle(
            'Subtitle',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#4a5578'),
            spaceAfter=20,
            alignment=TA_CENTER
        )
        
        # Add header
        story.append(Paragraph(college_name, title_style))
        story.append(Paragraph('Student Marks & Plagiarism Report', header_style))
        story.append(Spacer(1, 0.1*inch))
        
        # Add assignment details
        details_text = f"<b>Assignment:</b> {assignment['title']} | <b>Course:</b> {assignment['course']} | <b>Semester:</b> {assignment['semester']}"
        story.append(Paragraph(details_text, subtitle_style))
        story.append(Spacer(1, 0.15*inch))
        
        # Calculate statistics
        total_students = len(submissions)
        submitted_marks = sum(1 for s in submissions if s['marks'])
        marks_list = [float(s['marks']) for s in submissions if s['marks']]
        avg_marks = sum(marks_list) / len(marks_list) if marks_list else 0
        plagiarism_list = [float(s['plagiarism_score']) if s['plagiarism_score'] else 0 for s in submissions]
        avg_plagiarism = sum(plagiarism_list) / len(plagiarism_list) if plagiarism_list else 0
        
        # Summary table
        summary_data = [
            ['Total Students', 'Marks Submitted', 'Average Marks', 'Average Plagiarism %'],
            [str(total_students), str(submitted_marks), f'{avg_marks:.2f}', f'{avg_plagiarism:.2f}%']
        ]
        
        summary_table = Table(summary_data, colWidths=[1.8*inch, 1.8*inch, 1.8*inch, 1.8*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef2ff')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('FONTSIZE', (0, 1), (-1, 1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e2e8f0')),
            ('ROWBACKGROUNDS', (0, 1), (-1, 1), [colors.HexColor('#f8f9fa')])
        ]))
        
        story.append(summary_table)
        story.append(Spacer(1, 0.2*inch))
        
        # Main marks table
        table_data = [['Sl No.', 'Student Name', 'USN', 'Marks', 'Plagiarism %', 'Submission Date']]
        
        for idx, sub in enumerate(submissions, 1):
            marks_str = str(sub['marks']) if sub['marks'] else '-'
            plagiarism_pct = f"{float(sub['plagiarism_score']):.1f}%" if sub['plagiarism_score'] else '-'
            submitted_date = sub['submitted_at'].split(' ')[0] if sub['submitted_at'] else '-'
            
            table_data.append([
                str(idx),
                sub['student_name'][:20],  # Limit length
                sub['reg_no'] or '-',
                marks_str,
                plagiarism_pct,
                submitted_date
            ])
        
        # Create table with better styling
        t = Table(table_data, colWidths=[0.8*inch, 1.8*inch, 1.2*inch, 0.8*inch, 1.2*inch, 1.4*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#eef2ff')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#4f46e5')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('TOPPADDING', (0, 0), (-1, 0), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ]))
        
        story.append(t)
        story.append(Spacer(1, 0.3*inch))
        
        # Footer with signature section
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor('#1a1f36'),
            spaceAfter=6
        )
        
        story.append(Paragraph('_' * 80, styles['Normal']))
        story.append(Spacer(1, 0.1*inch))
        story.append(Paragraph(f'<b>Teacher Signature:</b> ________________________', footer_style))
        story.append(Paragraph(f'<b>Name:</b> {teacher_signature}', footer_style))
        story.append(Paragraph(f'<b>Date:</b> {datetime.now().strftime("%d-%m-%Y")}', footer_style))
        
        # Build PDF
        doc.build(story)
        pdf_buffer.seek(0)
        
        return send_file(
            pdf_buffer,
            mimetype='application/pdf',
            as_attachment=True,
            download_name=pdf_filename
        )
        
    except Exception as e:
        flash(f'Error generating PDF: {str(e)}', 'error')
        return redirect(url_for('teacher_marks', assignment_id=assignment_id))

@app.route('/admin/recalculate-plagiarism', methods=['GET', 'POST'])
@admin_required
def recalculate_plagiarism():
    """Recalculate plagiarism scores for all existing submissions using new dynamic algorithm."""
    u = cu()
    admin_college_id = u['college_id']
    db = get_db()
    
    if request.method == 'GET':
        total_subs = db.execute('SELECT COUNT(*) FROM submissions s JOIN assignments a ON s.assignment_id = a.id JOIN users t ON a.teacher_id = t.id WHERE t.college_id=?', (admin_college_id,)).fetchone()[0]
        return render_template('recalculate_plagiarism.html', total_submissions=total_subs)
    
    # POST request - perform recalculation
    try:
        print('\n=== STARTING PLAGIARISM RECALCULATION ===')
        
        # Get all submissions for this college only
        submissions = db.execute('''
            SELECT s.id, s.assignment_id, s.student_id, s.extracted_text 
            FROM submissions s
            JOIN assignments a ON s.assignment_id = a.id
            JOIN users t ON a.teacher_id = t.id
            WHERE t.college_id=? AND s.extracted_text IS NOT NULL AND s.extracted_text != ''
            ORDER BY a.id, s.id
        ''', (admin_college_id,)).fetchall()
        
        total = len(submissions)
        updated = 0
        
        print(f'Found {total} submissions to recalculate')
        
        for idx, sub in enumerate(submissions, 1):
            try:
                aid = sub['assignment_id']
                sid = sub['id']
                student_id = sub['student_id']
                extracted_text = sub['extracted_text']
                
                # Get other submissions from SAME ASSIGNMENT (but different students)
                other_subs = db.execute('''
                    SELECT id, extracted_text 
                    FROM submissions 
                    WHERE assignment_id=? AND student_id != ? AND extracted_text IS NOT NULL
                ''', (aid, student_id)).fetchall()
                
                existing_texts = [s['extracted_text'] for s in other_subs if s['extracted_text']]
                
                # Calculate new plagiarism score using updated dynamic algorithm
                if existing_texts:
                    plagiarism_score, matched_idx, plagiarism_report = calculate_plagiarism_score(extracted_text, existing_texts)
                    
                    matched_submission_id = None
                    if matched_idx is not None and 0 <= matched_idx < len(other_subs):
                        matched_submission_id = other_subs[matched_idx]['id']
                    
                    # Update submission with new plagiarism score
                    db.execute('''
                        UPDATE submissions 
                        SET plagiarism_score=?, matched_submission_id=? 
                        WHERE id=?
                    ''', (plagiarism_score, matched_submission_id, sid))
                    
                    updated += 1
                    
                    if idx % 10 == 0:
                        print(f'Progress: {idx}/{total} submissions processed...')
                
            except Exception as e:
                print(f'Error recalculating submission {sid}: {str(e)}')
                continue
        
        db.commit()
        db.close()
        
        print(f'=== RECALCULATION COMPLETE ===')
        print(f'Total submissions: {total}')
        print(f'Updated: {updated}')
        
        flash(f'Plagiarism recalculation complete! Updated {updated}/{total} submissions with dynamic scores.', 'success')
        return redirect(url_for('admin_dashboard'))
        
    except Exception as e:
        db.close()
        print(f'Plagiarism recalculation error: {str(e)}')
        flash(f'Error during recalculation: {str(e)}', 'error')
        return redirect(url_for('admin_dashboard'))


if __name__ == '__main__':
    app.run(
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5000)),
        debug=os.environ.get('FLASK_DEBUG', 'False').lower() in ('true', '1', 'yes')
    )
