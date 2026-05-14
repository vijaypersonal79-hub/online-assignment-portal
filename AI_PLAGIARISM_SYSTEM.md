# 🤖 AI & PLAGIARISM SYSTEM - COMPLETE OVERVIEW

## 1️⃣ LIBRARIES & TOOLS USED

### NLP & Machine Learning Libraries:
```python
from nltk.corpus import stopwords           # Remove common words
from nltk.stem import PorterStemmer         # Word stemming
from sklearn.feature_extraction.text import TfidfVectorizer  # Text vectorization
from sklearn.metrics.pairwise import cosine_similarity        # Similarity calculation
import pdfplumber                            # Extract text from PDF
```

### Other Tools:
- **pdfplumber**: Extract text content from student PDF submissions
- **re** (regex): Text cleanup and pattern matching
- **nltk**: Natural Language Toolkit for text processing

---

## 2️⃣ DATABASE SCHEMA - SUBMISSION TABLE

```sql
CREATE TABLE submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_id INTEGER,
    student_id INTEGER,
    file_name TEXT,
    file_data BLOB,
    
    -- PLAGIARISM FIELDS
    plagiarism_score REAL DEFAULT 0,          -- Plagiarism % (0-100)
    matched_submission_id INTEGER,            -- Which submission was matched
    
    -- AI EVALUATION FIELDS
    ai_score REAL,                            -- Answer accuracy % (0-100)
    ai_feedback TEXT,                         -- Feedback on answer
    
    -- OTHER FIELDS
    extracted_text TEXT,                      -- Extracted & processed text
    marks TEXT,
    submitted_at TEXT
);
```

---

## 3️⃣ TEXT PROCESSING PIPELINE

### Step 1: PDF Text Extraction
```python
def extract_text_from_pdf(file_data):
    # Extracts all text from PDF pages
    # Returns empty string if extraction fails
```

### Step 2: Text Preprocessing
```python
def preprocess_text(text):
    1. Convert to lowercase
    2. Remove special characters (keep only words & spaces)
    3. Tokenize into words using NLTK
    4. Remove stopwords (the, and, is, etc.)
    5. Stem words (running→run, quickly→quick)
    6. Return cleaned text
```

---

## 4️⃣ PLAGIARISM DETECTION

### How It Works:
```python
def calculate_plagiarism_score(new_text, existing_texts):
    1. Get new student's processed text
    2. Get all previous submissions' processed texts
    3. Create TF-IDF vector matrix from all texts
    4. Calculate cosine similarity between new text and each existing text
    5. Return highest similarity percentage + which submission matched
```

### Plagiarism Score Labels:
- **≥ 60%**: "Highly Plagiarized" 🔴
- **20-59%**: "Partially Similar" 🟡
- **< 20%**: "Original Work" 🟢

### Algorithm Details:
- **TF-IDF (Term Frequency-Inverse Document Frequency)**: Weights words by importance
- **Cosine Similarity**: Measures angle between text vectors (0 = different, 1 = identical)
- **Matching**: Identifies which previous submission the current one is most similar to

---

## 5️⃣ AI ANSWER EVALUATION

### How It Works:
```python
def evaluate_answer_locally(assignment_title, assignment_description, student_text):
    1. Preprocess assignment description (expected answer)
    2. Preprocess student's answer
    3. Create TF-IDF vectors for both
    4. Calculate cosine similarity
    5. Map similarity to accuracy percentage
    6. Generate feedback
```

### Accuracy Rules:
| Similarity | Accuracy Range | Status |
|------------|---|---|
| ≥ 0.8 | 90-100% | ✅ Correct |
| 0.4 - 0.79 | 40-89% | ⚠️ Partially Correct |
| < 0.4 | 0-39% | ❌ Wrong |

### Accuracy Formula:
- **High match**: `accuracy = 90 + (similarity - 0.8) × 250`
- **Medium match**: `accuracy = 40 + (similarity - 0.4) × 122.5`
- **Low match**: `accuracy = similarity × 97.5`

---

## 6️⃣ SUBMISSION PROCESSING FLOW

When a student submits an assignment:

```
1. Extract text from PDF
   ↓
2. Preprocess the text (clean, tokenize, stem)
   ↓
3. Get all previous submissions for this assignment
   ↓
4. Calculate Plagiarism Score
   → Compare with previous submissions using TF-IDF + cosine similarity
   → Find best match
   ↓
5. Evaluate Answer Quality (AI Scoring)
   → Compare with assignment description
   → Generate accuracy % and feedback
   ↓
6. Store in Database
   → plagiarism_score
   → matched_submission_id
   → ai_score
   → ai_feedback
   → extracted_text (for future plagiarism checks)
```

---

## 7️⃣ API ENDPOINTS

### Get Plagiarism Result:
```
GET /api/plagiarism/<submission_id>
Returns: {
  "submission_id": int,
  "plagiarism_score": float (0-100),
  "label": "Original Work" | "Partially Similar" | "Highly Plagiarized",
  "matched_submission_id": int | null
}
```

### Get All Submissions for Assignment:
```
GET /api/submissions/<assignment_id>
Returns: {
  "submissions": [
    {"id": int, "student_name": str, "plagiarism_score": float},
    ...
  ]
}
```

---

## 8️⃣ FUNCTIONS SUMMARY

| Function | Purpose |
|----------|---------|
| `extract_text_from_pdf()` | Extract text from PDF files |
| `safe_word_tokenize()` | Split text into words safely |
| `safe_stopwords()` | Get English stopwords safely |
| `preprocess_text()` | Clean and prepare text for analysis |
| `calculate_plagiarism_score()` | Check plagiarism against previous submissions |
| `get_plagiarism_label()` | Convert score to label |
| `evaluate_answer_locally()` | Score student's answer accuracy |
| `get_answer_quality_label()` | Convert AI score to label |

---

## 9️⃣ SAFETY FEATURES

✅ **Error Handling**:
- If NLTK data not available → download automatically
- If PDF extraction fails → return empty text, allow submission
- If similarity calculation fails → return 0% plagiarism

✅ **Data Protection**:
- Store original PDF file (file_data)
- Store extracted text (extracted_text)
- Store processed text (for plagiarism checks)
- Store plagiarism scores (for history)

---

## 🔟 KEY TECHNOLOGIES

| Technology | Used For |
|------------|----------|
| **TF-IDF** | Convert text to numerical vectors |
| **Cosine Similarity** | Measure text similarity (0-1) |
| **NLTK** | Natural language processing |
| **Scikit-learn** | Machine learning algorithms |
| **pdfplumber** | PDF text extraction |
| **SQLite** | Store evaluation results |

---

## Example Execution:

### Student submits PDF with answer:
```
Student Answer: "Machine learning is a branch of AI that learns from data"
Expected Answer: "Machine Learning is subset of AI that enables learning from data"

Processing:
1. Both texts preprocessed → "machin learn branch ai learn data"
2. TF-IDF vectors created
3. Cosine similarity = 0.85 (High similarity)
4. Accuracy = 90 + (0.85 - 0.8) × 250 = 91.25% ✅
5. Status = "Correct"
6. Feedback = "Answer evaluated as Correct with 91.2% accuracy..."
```

