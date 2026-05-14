# API Reference & Code Examples - Teacher Marks System

## 🔌 API Endpoints

### 1. Get Marks Page
**Endpoint:** `GET /teacher/marks`

**Parameters:**
```python
{
    "assignment_id": "1",      # Optional - specific assignment
    "course": "BCA",           # Optional - course filter
    "semester": "1"            # Optional - semester filter
}
```

**Response:**
```html
<!-- Renders teacher_marks.html with context data -->
{
    "u": user_object,
    "assignments": [...],
    "marks_data": [...],
    "avg_marks": 75.4,
    "avg_plagiarism": 12.5,
    "submitted_count": 28
}
```

**Example URL:**
```
/teacher/marks
/teacher/marks?assignment_id=1
/teacher/marks?assignment_id=1&course=BCA&semester=1
```

---

### 2. Save Marks
**Endpoint:** `POST /teacher/save-marks`

**Request Body:**
```python
{
    "submission_id": "15",      # Required
    "marks": "85"               # Required (0-100)
}
```

**Success Response:**
```json
{
    "status": 200,
    "message": "Marks saved successfully!",
    "redirect": "/teacher/marks"
}
```

**Error Response:**
```json
{
    "status": 400,
    "message": "Marks must be between 0 and 100.",
    "redirect": "/teacher/marks"
}
```

**Example cURL:**
```bash
curl -X POST http://localhost:5000/teacher/save-marks \
  -d "submission_id=15&marks=85" \
  -H "Content-Type: application/x-www-form-urlencoded"
```

---

### 3. View Submission Details
**Endpoint:** `GET /teacher/submission-details/<submission_id>`

**Parameters:**
- `submission_id` (int): ID of submission to view

**Response:**
```html
<!-- Renders submission_details.html -->
{
    "u": user_object,
    "submission": {
        "id": 15,
        "name": "John Doe",
        "email": "john@example.com",
        "reg_no": "123",
        "title": "Assignment 1",
        "marks": "85",
        "plagiarism_score": 12.5,
        "file_name": "assignment.pdf",
        "submitted_at": "2024-05-09 10:30:00"
    },
    "plagiarism_percentage": 12.5
}
```

**Example URL:**
```
/teacher/submission-details/15
```

---

### 4. Generate PDF Report
**Endpoint:** `POST /teacher/generate-pdf-report`

**Request Body:**
```python
{
    "assignment_id": "1",              # Required
    "college_name": "Sri Satya Sai",   # Optional
    "teacher_signature": "Dr. Smith"   # Optional
}
```

**Success Response:**
```
HTTP/1.1 200 OK
Content-Type: application/pdf
Content-Disposition: attachment; filename="marks_report_1_20240509_120000.pdf"
Content-Length: 45832

[Binary PDF data]
```

**Error Response:**
```json
{
    "message": "Error generating PDF: [error details]",
    "redirect": "/teacher/marks?assignment_id=1"
}
```

**Example cURL:**
```bash
curl -X POST http://localhost:5000/teacher/generate-pdf-report \
  -d "assignment_id=1&college_name=Sri%20Satya%20Sai&teacher_signature=Dr.%20Smith" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -o marks_report.pdf
```

---

## 💾 Database Queries

### Query 1: Get All Marks for an Assignment
```sql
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
WHERE s.assignment_id = ? AND a.teacher_id = ?
ORDER BY s.submitted_at ASC;
```

**Python Example:**
```python
db = get_db()
marks_data = db.execute('''
    SELECT s.id, s.plagiarism_score, s.marks, u.name
    FROM submissions s
    JOIN users u ON s.student_id = u.id
    WHERE s.assignment_id = ?
''', (assignment_id,)).fetchall()
db.close()
```

---

### Query 2: Get Student Mark by Submission ID
```sql
SELECT *
FROM teacher_marks
WHERE submission_id = ?;
```

**Python Example:**
```python
mark = db.execute(
    'SELECT * FROM teacher_marks WHERE submission_id = ?',
    (submission_id,)
).fetchone()
```

---

### Query 3: Calculate Statistics
```sql
SELECT 
    COUNT(*) as total_students,
    SUM(CASE WHEN marks IS NOT NULL THEN 1 ELSE 0 END) as marks_submitted,
    AVG(CAST(marks AS FLOAT)) as avg_marks,
    AVG(plagiarism_score) as avg_plagiarism
FROM submissions
WHERE assignment_id = ?;
```

**Python Example:**
```python
stats = db.execute('''
    SELECT 
        COUNT(*) as total,
        AVG(CAST(marks AS FLOAT)) as avg_marks,
        AVG(plagiarism_score) as avg_plagiarism
    FROM submissions WHERE assignment_id = ?
''', (assignment_id,)).fetchone()
```

---

### Query 4: Update Teacher Marks Table
```sql
UPDATE teacher_marks
SET marks = ?, updated_at = ?
WHERE submission_id = ?;
```

**Python Example:**
```python
db.execute('''
    UPDATE teacher_marks
    SET marks = ?, updated_at = ?
    WHERE submission_id = ?
''', (marks, datetime.now().isoformat(), submission_id))
db.commit()
```

---

## 📝 Code Examples

### Example 1: Save Marks Programmatically
```python
def save_student_marks(submission_id, marks, teacher_id):
    """Save marks for a submission (can be called externally)"""
    db = get_db()
    
    # Validate marks
    try:
        marks_float = float(marks)
        if not (0 <= marks_float <= 100):
            raise ValueError("Marks out of range")
    except ValueError:
        return {"error": "Invalid marks"}
    
    # Check authorization
    submission = db.execute('''
        SELECT a.teacher_id FROM submissions s
        JOIN assignments a ON s.assignment_id = a.id
        WHERE s.id = ?
    ''', (submission_id,)).fetchone()
    
    if not submission or submission['teacher_id'] != teacher_id:
        return {"error": "Unauthorized"}
    
    # Save marks
    db.execute(
        'UPDATE submissions SET marks = ? WHERE id = ?',
        (marks, submission_id)
    )
    db.commit()
    db.close()
    
    return {"success": True, "message": "Marks saved"}
```

---

### Example 2: Generate Custom PDF
```python
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, Spacer

def create_custom_marks_pdf(assignment_id, teacher_id, filename):
    """Generate custom PDF with specific formatting"""
    
    # Get data
    db = get_db()
    submissions = db.execute('''
        SELECT u.name, u.reg_no, s.marks, s.plagiarism_score
        FROM submissions s
        JOIN users u ON s.student_id = u.id
        WHERE s.assignment_id = ?
    ''', (assignment_id,)).fetchall()
    
    # Create PDF
    doc = SimpleDocTemplate(filename, pagesize=A4)
    story = []
    
    # Add title
    styles = getSampleStyleSheet()
    title = Paragraph("Marks Report", styles['Title'])
    story.append(title)
    
    # Add table
    data = [['Name', 'USN', 'Marks', 'Plagiarism']]
    for sub in submissions:
        data.append([
            sub['name'],
            sub['reg_no'],
            str(sub['marks']) if sub['marks'] else '-',
            f"{sub['plagiarism_score']:.1f}%" if sub['plagiarism_score'] else '-'
        ])
    
    table = Table(data)
    story.append(table)
    
    doc.build(story)
    db.close()
    
    return filename
```

---

### Example 3: Get Marks Statistics
```python
def get_marks_statistics(assignment_id):
    """Calculate comprehensive statistics for marks"""
    db = get_db()
    
    submissions = db.execute('''
        SELECT marks, plagiarism_score FROM submissions
        WHERE assignment_id = ?
    ''', (assignment_id,)).fetchall()
    
    marks_list = [float(s['marks']) for s in submissions if s['marks']]
    plagiarism_list = [float(s['plagiarism_score']) or 0 for s in submissions]
    
    stats = {
        'total_students': len(submissions),
        'submitted_count': len(marks_list),
        'pending_count': len(submissions) - len(marks_list),
        'average_marks': sum(marks_list) / len(marks_list) if marks_list else 0,
        'highest_marks': max(marks_list) if marks_list else 0,
        'lowest_marks': min(marks_list) if marks_list else 0,
        'average_plagiarism': sum(plagiarism_list) / len(plagiarism_list) if plagiarism_list else 0,
        'highest_plagiarism': max(plagiarism_list) if plagiarism_list else 0,
    }
    
    db.close()
    return stats
```

---

### Example 4: Bulk Import Marks from CSV
```python
import csv

def bulk_import_marks(csv_file, assignment_id, teacher_id):
    """Import marks from CSV file (add to routes as needed)"""
    errors = []
    success = 0
    
    db = get_db()
    
    with open(csv_file, 'r') as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, 1):
            try:
                usn = row['usn']
                marks = float(row['marks'])
                
                # Validate marks
                if not (0 <= marks <= 100):
                    errors.append(f"Row {idx}: Marks out of range")
                    continue
                
                # Find submission
                submission = db.execute('''
                    SELECT s.id FROM submissions s
                    JOIN users u ON s.student_id = u.id
                    WHERE u.reg_no = ? AND s.assignment_id = ?
                ''', (usn, assignment_id)).fetchone()
                
                if not submission:
                    errors.append(f"Row {idx}: Student {usn} not found")
                    continue
                
                # Save marks
                db.execute(
                    'UPDATE submissions SET marks = ? WHERE id = ?',
                    (marks, submission['id'])
                )
                success += 1
                
            except Exception as e:
                errors.append(f"Row {idx}: {str(e)}")
    
    db.commit()
    db.close()
    
    return {
        'success': success,
        'errors': errors,
        'total_processed': idx
    }
```

---

### Example 5: Send Marks Email to Students
```python
def email_marks_to_students(assignment_id):
    """Email marks to all students (can be called as route)"""
    db = get_db()
    
    # Get all submissions with marks
    submissions = db.execute('''
        SELECT u.email, u.name, s.marks, a.title
        FROM submissions s
        JOIN users u ON s.student_id = u.id
        JOIN assignments a ON s.assignment_id = a.id
        WHERE s.assignment_id = ? AND s.marks IS NOT NULL
    ''', (assignment_id,)).fetchall()
    
    for sub in submissions:
        email_body = f"""
        Dear {sub['name']},
        
        Your marks for {sub['title']} have been released.
        
        Marks: {sub['marks']}/100
        
        Please log in to your portal to view detailed feedback.
        
        Best regards,
        Your Teacher
        """
        
        # Send email (requires SMTP configuration)
        send_email(sub['email'], f"Marks Released - {sub['title']}", email_body)
    
    db.close()
```

---

## 🎨 HTML Form Examples

### Example 1: Bulk Marks Upload Form
```html
<form method="POST" action="/teacher/bulk-import-marks" enctype="multipart/form-data">
    <label for="csv_file">Upload CSV File:</label>
    <input type="file" id="csv_file" name="csv_file" accept=".csv" required>
    
    <select name="assignment_id" required>
        <option value="">Select Assignment</option>
        {% for a in assignments %}
        <option value="{{ a.id }}">{{ a.title }}</option>
        {% endfor %}
    </select>
    
    <button type="submit">Import Marks</button>
</form>
```

---

### Example 2: Marks Filter Form
```html
<form method="GET" action="/teacher/marks">
    <input type="text" name="student_name" placeholder="Filter by name">
    <input type="text" name="min_marks" placeholder="Min marks">
    <input type="text" name="max_marks" placeholder="Max marks">
    <button type="submit">Filter</button>
</form>
```

---

## 🔐 Security Considerations

### Input Validation
```python
# Always validate marks input
def validate_marks(marks_input):
    try:
        marks = float(marks_input)
        return 0 <= marks <= 100
    except (ValueError, TypeError):
        return False
```

### Authorization Check
```python
# Always verify teacher owns the assignment
def check_teacher_authorization(teacher_id, assignment_id):
    db = get_db()
    result = db.execute(
        'SELECT id FROM assignments WHERE id = ? AND teacher_id = ?',
        (assignment_id, teacher_id)
    ).fetchone()
    db.close()
    return result is not None
```

---

## 📊 Data Structures

### Marks Object
```python
{
    'submission_id': 15,
    'student_id': 3,
    'student_name': 'John Doe',
    'usn': '123',
    'assignment_title': 'Assignment 1',
    'marks': '85',
    'plagiarism_percentage': 12.5,
    'submission_date': '2024-05-09 10:30:00',
    'teacher_id': 2,
    'updated_at': '2024-05-09 11:00:00'
}
```

### Statistics Object
```python
{
    'total_students': 30,
    'submitted_count': 28,
    'pending_count': 2,
    'average_marks': 75.4,
    'highest_marks': 98,
    'lowest_marks': 45,
    'average_plagiarism': 12.5,
    'highest_plagiarism': 78.3
}
```

---

## 🧪 Testing Examples

### Test 1: Save Valid Marks
```python
def test_save_marks():
    # Test successful mark saving
    response = client.post('/teacher/save-marks', data={
        'submission_id': '1',
        'marks': '85'
    })
    assert response.status_code == 302  # Redirect on success
    assert 'Marks saved' in get_flashed_messages()
```

### Test 2: Invalid Marks
```python
def test_invalid_marks():
    # Test marks out of range
    response = client.post('/teacher/save-marks', data={
        'submission_id': '1',
        'marks': '150'  # Invalid
    })
    assert 'between 0 and 100' in get_flashed_messages()
```

### Test 3: PDF Generation
```python
def test_pdf_generation():
    # Test PDF report generation
    response = client.post('/teacher/generate-pdf-report', data={
        'assignment_id': '1',
        'college_name': 'Test College'
    })
    assert response.status_code == 200
    assert response.content_type == 'application/pdf'
```

---

## 📈 Performance Tips

### 1. Optimize Database Queries
```python
# Use indexes for frequently queried columns
db.execute('''
    CREATE INDEX idx_submission_teacher
    ON submissions(assignment_id, student_id)
''')
```

### 2. Cache Statistics
```python
# Cache statistics if calculated frequently
from functools import lru_cache

@lru_cache(maxsize=128)
def get_cached_statistics(assignment_id):
    return get_marks_statistics(assignment_id)
```

### 3. Paginate Large Datasets
```python
# Paginate marks table for 1000+ submissions
ITEMS_PER_PAGE = 50
offset = (page - 1) * ITEMS_PER_PAGE

marks_data = db.execute('''
    SELECT * FROM submissions
    WHERE assignment_id = ?
    LIMIT ? OFFSET ?
''', (assignment_id, ITEMS_PER_PAGE, offset)).fetchall()
```

---

## 🔗 Integration Points

### Connect to Email System
```python
# In routes, after saving marks
send_marks_notification_email(student_email, marks)
```

### Connect to Grade Report
```python
# In student results page
grades = db.execute('''
    SELECT marks FROM teacher_marks
    WHERE student_id = ?
''').fetchall()
```

### Connect to Analytics Dashboard
```python
# Get data for admin dashboard
stats = get_marks_statistics(assignment_id)
db.execute('''
    INSERT INTO analytics (assignment_id, stats)
    VALUES (?, ?)
''', (assignment_id, json.dumps(stats)))
```

---

## 📚 Additional Resources

- Full Documentation: [TEACHER_MARKS_FEATURE.md](TEACHER_MARKS_FEATURE.md)
- Quick Start Guide: [QUICK_START.md](QUICK_START.md)
- ReportLab Docs: https://www.reportlab.com/docs/
- Flask Documentation: https://flask.palletsprojects.com/

---

**API Version:** 1.0
**Last Updated:** May 9, 2024
**Status:** Production Ready ✅
