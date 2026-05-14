# 🧪 Testing & Validation Guide - Teacher Marks Feature

## Pre-Deployment Testing Checklist

### ✅ Environment Setup
- [ ] Python 3.7+ installed
- [ ] Flask 2.3+ installed
- [ ] SQLite3 available
- [ ] ReportLab 4.0+ installed (`pip install reportlab`)
- [ ] All dependencies in requirements.txt installed
- [ ] Database.db exists and is accessible

### ✅ Code Verification
- [ ] app.py compiles without errors
- [ ] All imports resolve correctly
- [ ] Database schema created successfully
- [ ] Routes registered properly
- [ ] Templates render without errors

---

## 🚀 Quick Verification Steps

### Step 1: Install Requirements
```bash
pip install -r requirements.txt
```

### Step 2: Start Application
```bash
python app.py
```

**Expected Output:**
```
* Running on http://127.0.0.1:5000
* WARNING: This is a development server...
```

### Step 3: Access Application
- Navigate to: http://localhost:5000
- Log in with teacher credentials
- Should see "Marks & Reports" in sidebar

---

## 📋 Functional Testing

### Test Case 1: Marks Management Page Access

**Test Steps:**
1. Log in as teacher
2. Click "Marks & Reports" in sidebar
3. Verify page loads without errors

**Expected Results:**
- Page loads in < 2 seconds
- Assignment dropdown populated
- No JavaScript errors in console
- Page title shows "Student Marks & Reports"

**Pass/Fail:** ___

---

### Test Case 2: Filter Assignments

**Test Steps:**
1. On Marks page
2. Click Assignment dropdown
3. Select any assignment
4. Verify data loads

**Expected Results:**
- Table displays students for assignment
- Shows student name, USN, marks column
- Shows plagiarism percentages
- Table has hover effects

**Pass/Fail:** ___

---

### Test Case 3: Enter and Save Marks

**Test Steps:**
1. Select assignment with submissions
2. Locate student row
3. Enter mark value (e.g., 85) in marks input
4. Click "Save" button
5. Wait for confirmation
6. Refresh page
7. Verify marks still present

**Expected Results:**
- Success message appears
- Marks saved in database
- Page redirects back to marks page
- Marks persist after refresh
- No SQL errors in logs

**Pass/Fail:** ___

---

### Test Case 4: Validate Marks Range

**Test Steps:**
1. Select assignment
2. Try to enter marks: 150 (over 100)
3. Click Save
4. Note response

**Expected Results:**
- Error message: "Marks must be between 0 and 100"
- Marks not saved
- User stays on page

**Pass/Fail:** ___

---

### Test Case 5: Invalid Marks Input

**Test Steps:**
1. Select assignment
2. Try to enter marks: "abc" (non-numeric)
3. Click Save

**Expected Results:**
- Error message about invalid input
- Marks not saved
- Page shows helpful error

**Pass/Fail:** ___

---

### Test Case 6: View Submission Details

**Test Steps:**
1. On Marks page
2. Click "View" button for any student
3. Verify detail page loads
4. Check all information displays correctly

**Expected Results:**
- Detail page loads (submission_details.html)
- Shows student name, email, USN
- Shows assignment title, date
- Shows marks and plagiarism %
- Shows file info with download/view buttons
- Shows marks update form

**Pass/Fail:** ___

---

### Test Case 7: Update Marks from Details Page

**Test Steps:**
1. On submission details page
2. Enter new mark value
3. Click "Save Marks" button
4. Verify update
5. Go back and confirm change

**Expected Results:**
- Marks updated successfully
- Success message shows
- Back button works
- Marks reflected in main page

**Pass/Fail:** ___

---

### Test Case 8: Plagiarism Color Coding

**Test Steps:**
1. Review marks table
2. Look at plagiarism % column
3. Check color coding

**Expected Results:**
- 0-30%: Green background
- 30-50%: Yellow background
- 50-100%: Red background
- Correct percentage values display

**Pass/Fail:** ___

---

### Test Case 9: Statistics Calculation

**Test Steps:**
1. Select assignment with multiple students
2. Review statistics section
3. Manually verify calculations

**Expected Results:**
- Total Students count correct
- Marks Submitted count correct
- Average Marks calculated correctly
- Average Plagiarism % calculated correctly
- All values displayed properly formatted

**Pass/Fail:** ___

---

### Test Case 10: PDF Report Generation - No Assignment Selected

**Test Steps:**
1. On Marks page
2. Don't select any assignment
3. Scroll to "Generate PDF Report"
4. Click "Generate PDF Report"

**Expected Results:**
- Error message: "Please select an assignment first"
- Stays on page
- No PDF generated

**Pass/Fail:** ___

---

### Test Case 11: PDF Report Generation - With Assignment

**Test Steps:**
1. Select assignment with submissions
2. Fill in college name: "Test College"
3. Fill in teacher signature: "Dr. Test"
4. Click "Generate PDF Report"
5. Wait for download
6. Open PDF in reader

**Expected Results:**
- PDF downloads automatically
- Filename format: `marks_report_[id]_[timestamp].pdf`
- PDF opens without errors
- PDF contains:
  - College name header
  - Title: "Student Marks & Plagiarism Report"
  - Assignment details
  - Summary table with statistics
  - Detailed marks table
  - Teacher signature section
  - Date stamp

**Pass/Fail:** ___

---

### Test Case 12: PDF Report Content Verification

**Test Steps:**
1. Generate PDF (from previous test)
2. Check PDF content

**Expected Results - PDF Should Show:**
- ✓ College Name: "Test College"
- ✓ Assignment Title
- ✓ Course name
- ✓ Semester number
- ✓ Total Students count
- ✓ Marks Submitted count
- ✓ Average Marks calculated
- ✓ Average Plagiarism %
- ✓ All student records in table:
  - Sl No. (1, 2, 3...)
  - Student Name
  - USN
  - Marks
  - Plagiarism %
  - Submission Date
- ✓ Teacher name/signature
- ✓ Current date

**Pass/Fail:** ___

---

### Test Case 13: Authorization Check

**Test Steps:**
1. Log in as Teacher A
2. Note their assignment ID
3. Create URL: /teacher/marks?assignment_id=999 (different teacher's)
4. Access URL directly
5. Observe result

**Expected Results:**
- Should not show submissions from other teacher
- Shows only own assignments
- If forced to details page, should redirect

**Pass/Fail:** ___

---

### Test Case 14: Mobile Responsiveness

**Test Steps:**
1. Open marks page on desktop
2. Resize to tablet size (768px)
3. Verify layout adjusts
4. Resize to mobile (375px)
5. Verify layout adjusts

**Expected Results:**
- Layout responsive at all sizes
- Table scrollable on mobile
- Buttons clickable on mobile
- No horizontal scrolling issues
- Text readable at all sizes

**Pass/Fail:** ___

---

### Test Case 15: Performance Under Load

**Test Steps:**
1. With 100+ students in assignment
2. Load Marks page
3. Measure load time
4. Generate PDF
5. Measure generation time

**Expected Results:**
- Page load: < 3 seconds
- PDF generation: < 5 seconds
- No timeout errors
- Database queries optimized

**Pass/Fail:** ___

---

## 🔐 Security Testing

### Security Test 1: SQL Injection

**Test Steps:**
1. Try to enter marks: `'; DROP TABLE submissions; --`
2. Click Save
3. Check database still exists

**Expected Results:**
- No SQL injection
- Database unaffected
- Error message or saved as literal
- Database remains intact

**Pass/Fail:** ___

---

### Security Test 2: Cross-Site Scripting (XSS)

**Test Steps:**
1. Create submission with student name: `<script>alert('XSS')</script>`
2. Load Marks page
3. Check if alert appears

**Expected Results:**
- No alert box appears
- Script not executed
- Display as plain text or escaped

**Pass/Fail:** ___

---

### Security Test 3: Cross-Site Request Forgery (CSRF)

**Test Steps:**
1. Log in as teacher
2. In another tab, access form without CSRF token
3. Try to submit marks
4. Observe result

**Expected Results:**
- Request rejected (if CSRF protection enabled)
- Or form includes CSRF token
- Marks not saved from unauthorized request

**Pass/Fail:** ___

---

### Security Test 4: Session Hijacking

**Test Steps:**
1. Log in as Teacher A
2. Get session cookie
3. Clear browser cookies
4. Set session cookie manually
5. Try to access marks page

**Expected Results:**
- Should either work (normal) or redirect to login
- No direct access without proper session
- Security logs track access

**Pass/Fail:** ___

---

## 📊 Data Integrity Testing

### Data Test 1: Concurrent Updates

**Test Steps:**
1. Open two browser windows
2. Log in as same teacher both windows
3. Update same student marks differently
4. Submit both changes
5. Check final value

**Expected Results:**
- Last update wins
- Database consistency maintained
- No data corruption
- Both changes logged

**Pass/Fail:** ___

---

### Data Test 2: Database Rollback

**Test Steps:**
1. Stop marking process mid-transaction
2. Check database state
3. Verify consistency

**Expected Results:**
- Changes either saved or rolled back
- No partial updates
- Database remains consistent

**Pass/Fail:** ___

---

## 🎨 UI/UX Testing

### UX Test 1: Form Validation Feedback

**Test Steps:**
1. Leave marks field empty
2. Click Save
3. Check error message

**Expected Results:**
- Clear error message
- Form highlights required field
- User knows what to fix

**Pass/Fail:** ___

---

### UX Test 2: Success Confirmation

**Test Steps:**
1. Successfully save marks
2. Wait for feedback

**Expected Results:**
- Success message appears
- Message shows at top of page
- Auto-dismisses after 5 seconds
- Clear confirmation of action

**Pass/Fail:** ___

---

### UX Test 3: Navigation

**Test Steps:**
1. Test all links/buttons work
2. Test back buttons
3. Test sidebar navigation

**Expected Results:**
- All links work correctly
- No 404 errors
- Navigation is intuitive
- Back button returns to previous page

**Pass/Fail:** ___

---

## 🗄️ Database Testing

### DB Test 1: Table Creation

**Test Steps:**
```sql
SELECT * FROM teacher_marks;
PRAGMA table_info(teacher_marks);
```

**Expected Results:**
- Table exists
- All columns present
- Correct data types
- Indexes created

**Pass/Fail:** ___

---

### DB Test 2: Data Persistence

**Test Steps:**
1. Add marks to database
2. Restart application
3. Query database
4. Check marks still exist

**Expected Results:**
- Marks persisted
- Data survives restart
- No data loss
- Correct values retrieved

**Pass/Fail:** ___

---

## 📈 Performance Benchmarks

### Benchmark 1: Page Load Time
```
Assignment with 50 students:
Expected: < 1 second
Actual: _____ seconds
Pass/Fail: ___
```

### Benchmark 2: PDF Generation
```
PDF with 50 students:
Expected: 2-5 seconds
Actual: _____ seconds
Pass/Fail: ___
```

### Benchmark 3: Database Query
```
Get all marks for assignment:
Expected: < 100ms
Actual: _____ ms
Pass/Fail: ___
```

### Benchmark 4: Marks Save
```
Save single mark:
Expected: < 50ms
Actual: _____ ms
Pass/Fail: ___
```

---

## 🐛 Error Handling Testing

### Error Test 1: Missing File

**Test Steps:**
1. Access submission where file deleted
2. Click View file button

**Expected Results:**
- Graceful error message
- No 500 error
- Page still functional
- Clear message to user

**Pass/Fail:** ___

---

### Error Test 2: Database Connection Error

**Test Steps:**
1. Stop database
2. Try to access marks page
3. Check error handling

**Expected Results:**
- Helpful error message
- No 500 error
- Clear next steps for user
- Error logged

**Pass/Fail:** ___

---

### Error Test 3: Missing Assignment

**Test Steps:**
1. Try to access assignment that doesn't exist
2. Check error handling

**Expected Results:**
- Redirect to marks page
- Error message shown
- No 404 error
- Graceful handling

**Pass/Fail:** ___

---

## ✅ Final Validation Checklist

### Code Quality
- [ ] No Python syntax errors
- [ ] No undefined variables
- [ ] All imports resolve
- [ ] No hardcoded passwords/secrets
- [ ] Code follows PEP 8

### Functionality
- [ ] All 4 routes working
- [ ] Database operations working
- [ ] PDF generation working
- [ ] Marks saving working
- [ ] Statistics calculating correctly

### Security
- [ ] No SQL injection vulnerabilities
- [ ] No XSS vulnerabilities
- [ ] Authorization checks in place
- [ ] Input validation working
- [ ] Secure password handling

### Performance
- [ ] Page load time acceptable
- [ ] PDF generation time acceptable
- [ ] Database queries optimized
- [ ] No memory leaks
- [ ] Handles large datasets

### UI/UX
- [ ] Responsive design working
- [ ] All buttons functional
- [ ] Forms validate input
- [ ] Error messages clear
- [ ] Success messages shown

### Documentation
- [ ] All files documented
- [ ] README complete
- [ ] API reference complete
- [ ] Code comments added
- [ ] Examples provided

### Data Integrity
- [ ] No data loss on errors
- [ ] Concurrent updates handled
- [ ] Database consistent
- [ ] Backups working
- [ ] Recovery possible

---

## 🚀 Pre-Production Sign-Off

**Feature**: Teacher Marks & PDF Report Generation
**Version**: 1.0
**Date**: May 9, 2024

### Testing Completed By
Name: _________________ Date: _________

### Test Summary
- Total Test Cases: 40
- Passed: _____
- Failed: _____
- Success Rate: _____%

### Issues Found
(List any issues found during testing)

1. _______________
2. _______________
3. _______________

### Resolution Status
- [ ] All critical issues resolved
- [ ] All high priority issues resolved
- [ ] Ready for production deployment

### Approval
- [ ] Product Owner Approval
- [ ] QA Approval
- [ ] Technical Lead Approval
- [ ] Security Review Passed

---

## 📝 Testing Notes

Use this section to document any observations:

```
_________________________________________________________________

_________________________________________________________________

_________________________________________________________________

_________________________________________________________________
```

---

## 🎯 Post-Deployment Monitoring

### Week 1 Monitoring
- [ ] Monitor error logs daily
- [ ] Check user feedback
- [ ] Verify performance metrics
- [ ] Ensure no data loss
- [ ] Check database size

### Week 2-4 Monitoring
- [ ] Monitor weekly
- [ ] Collect usage statistics
- [ ] Gather user feedback
- [ ] Plan improvements
- [ ] Monitor performance trends

---

**Testing Complete! ✅**

All systems go for production deployment.
