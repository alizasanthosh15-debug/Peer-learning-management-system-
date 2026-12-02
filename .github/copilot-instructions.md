# PeerLearn – Complete Existing Project (Phases 3–7)

I am continuing my existing university project, **PeerLearn**, built using Django, Python, HTML, CSS, JavaScript and SQLite.

I have already completed **Phase 1 (Audit) and Phase 2 (Database Design, Schema, Models and Synchronisation).**

Your task is to continue from Phase 3 through Phase 7. Do not restart the project, recreate the database design or unnecessarily modify anything already completed.

## 1. Important Development Rules

Follow these rules throughout the implementation:

- Inspect the existing project before modifying anything.
- Read the existing models, views, forms, URLs, templates, CSS, JavaScript, tests and database schema.
- Reuse existing code wherever possible.
- Do not replace working implementations unnecessarily.
- Do not upgrade Python or Django.
- Do not install additional packages without asking me.
- Use basic Django functionality and beginner-friendly Python.
- Use HTML for templates, CSS for styling and JavaScript for frontend interactions.
- Do not use Bootstrap, Tailwind, React or other frameworks.
- Keep the existing navy and gold design.
- Maintain the existing base.html, navigation and CSS classes.
- Use clear variable names, simple functions and readable code.
- Avoid unnecessary classes, complicated decorators, advanced abstractions and overly complicated logic.
- Add comments explaining important operations.
- Do not introduce features that are difficult to explain in a university viva.

**Viva requirement:** Every feature must be simple enough for a BCA/MSc student to explain. I should be able to explain what the code does, why it is needed and how data moves between the frontend, Django and SQLite.

## 2. Database Rules

Continue using the database design completed in Phase 2.

- MODE A: All application models must remain unmanaged (`managed = False`).
- Maintain explicit `db_table` names.
- Use the existing schema.sql.
- Do not switch to Django-managed migrations.
- Do not recreate or overwrite existing tables.
- Preserve existing records.
- Always back up the database before schema-related changes.
- Never DROP tables or delete existing data without showing me the exact SQL and obtaining my approval.
- Maintain consistency between SQL tables, Django models and application forms.

The six core application tables are:

1. Category
2. Skill
3. SkillOffer
4. SessionRequest
5. Review
6. UserFile

Do not add the optional CreditTransaction table unless I explicitly approve it.

## 3. University Database Technologies Evaluation Requirements

The application must demonstrate the following during evaluation.

### A. Database Design
- Proper database and table creation.
- Appropriate attributes and data types.
- Primary keys and foreign keys.
- Relationships between tables.
- Suitable database constraints.

### B. Application to Database
Demonstrate through the application:

- Insert new records.
- Update existing records.
- Delete records.
- Validate inputs.
- Handle duplicate entries.
- Handle invalid data.

### C. Database to Application
Demonstrate:

- Retrieving records from SQLite.
- Displaying database records on web pages.
- Searching records using specific conditions.
- Filtering records.
- Showing updated database information on the frontend.

### D. Evaluation Preparation
Keep ready:

- A fully working application.
- SQLite database with sufficient sample records.
- Source code showing database connectivity and CRUD operations.
- DB Browser for SQLite for inspecting tables and verifying changes.

For every CRUD feature, make sure I can demonstrate the operation in the website and then verify the result in DB Browser.

---

# PHASE 3 – CRUD FOR ALL SIX TABLES

Implement complete CRUD functionality for all six application tables.

For every table, provide:

- List page.
- Add page.
- Edit page.
- Delete page with confirmation.
- Appropriate form validation.
- Success and error messages.
- Search where useful.
- Pagination where necessary.

Use basic Django ModelForms, views, URL patterns and templates.

Use meaningful URL names:

- category_list, category_add, category_edit, category_delete
- skill_list, skill_add, skill_edit, skill_delete
- skilloffer_list, skilloffer_add, skilloffer_edit, skilloffer_delete
- sessionrequest_list, sessionrequest_add, sessionrequest_edit, sessionrequest_delete
- review_list, review_add, review_edit, review_delete
- userfile_list, userfile_add, userfile_edit, userfile_delete

### Role-based permissions

Implement server-side permissions.

**Category and Skill**
- Admin can add, edit and delete.
- Logged-in students can view.

**SkillOffer**
- Students can manage only their own offers.
- Admin can manage all offers.
- All logged-in users can view offers.

**SessionRequest**
- Students can create requests.
- Students can edit or cancel their own pending requests.
- Teachers can update the status of requests made for their offers.
- Admin can manage all requests.

**Review**
- Learners can add, edit and delete their own reviews after session completion.
- Admin can delete any review.

**UserFile**
- Owners can upload, download, edit and delete their own files.
- Admin can manage all files.
- Deleting a database record must also remove the corresponding physical file.

Unauthorised users must not access other users' records.

Use simple permission checks inside Django views.

Use transaction.atomic() only where multiple related database operations need to succeed together.

Handle duplicate and invalid records with understandable error messages.

### Important

The frontend must always display the latest database records. Changes made through DB Browser should be reflected when the page is refreshed.

Create tests for CRUD operations and role-based permissions.

After completing Phase 3, show:
1. Changes made.
2. Files created and modified.
3. Commands executed.
4. Test results.
5. Features that I should manually verify.

STOP and wait for my approval.

---

# PHASE 4 – DJANGO ADMIN AND ADMIN DASHBOARD

### A. Django Admin

Register all six application models in Django admin.

Use simple ModelAdmin configurations with:

- list_display
- list_filter
- search_fields
- ordering
- Appropriate readonly fields.
- Useful foreign key selection.

Add inline records where appropriate.

Maintain the existing navy and gold theme.

### B. Roles

- Create a Students group.
- Normal student accounts must not access Django admin.
- Admin accounts must have staff permissions.
- The existing Student/Admin login switch must continue working.
- Non-staff accounts choosing Admin login must be refused.

### C. Admin Dashboard

Create a staff-only page at:

`/manage/`

Display:

- Total categories.
- Total skills.
- Total skill offers.
- Total session requests.
- Total reviews.
- Total uploaded files.
- Recently added records.
- Links to manage all six tables.

Use simple Django queries and basic HTML/CSS.

### D. Testing

Test:
- Admin access.
- Student restrictions.
- Dashboard visibility.
- Model management.
- Existing login functionality.

After completing Phase 4, provide a summary, files changed and test results.

STOP and wait for approval.

---

# PHASE 5 – AJAX / FETCH AND CLIENT-SIDE VALIDATION

Implement one important AJAX feature.

### Required: Explore Skills Search and Filter

On the existing Explore Skills page:

- Add a search input.
- Add a category filter.
- Use JavaScript fetch() to retrieve matching skills.
- Create a simple Django JSON endpoint.
- Search without refreshing the page.
- Add a small delay before searching to avoid unnecessary requests.
- Display a loading message.
- Display a message when no results are found.
- Display an error message if the request fails.

Use safe JavaScript DOM methods such as createElement() and textContent. Do not insert user-generated content using innerHTML.

Keep a normal form-based fallback for users without JavaScript.

### Additional validation

Use HTML5 validation and basic JavaScript validation.

Maintain server-side Django validation as the final authority.

Check:
- Required fields.
- Valid dates.
- Valid file types.
- File size.
- Duplicate records.
- Valid ratings.
- Valid session status.

Keep the implementation beginner-friendly.

Test the JSON endpoint, permissions and invalid inputs.

After completing Phase 5, show the code flow in simple language and explain how fetch() connects JavaScript to Django and SQLite.

STOP and wait for approval.

---

# PHASE 6 – SQL QUERIES AND DBMS DOCUMENTATION

Create the following files if they do not already exist.

### A. sql/queries.sql

Prepare 12 SQL queries using my actual table and column names.

Include:

1. SELECT all records.
2. WHERE condition.
3. ORDER BY and DISTINCT.
4. Aggregate functions: COUNT, AVG, MIN, MAX and SUM.
5. GROUP BY.
6. HAVING.
7. INNER JOIN.
8. JOIN involving at least three tables.
9. LEFT JOIN.
10. Subquery.
11. INSERT a sample record and verify it.
12. UPDATE and DELETE the sample record and verify the results.

Write a short comment above each query explaining its purpose.

Use the actual seeded data and database schema.

### B. SQL Practical Demonstration

Also prepare simple examples of:

- CREATE TABLE.
- ALTER TABLE.
- CREATE INDEX.
- CREATE VIEW.
- Transaction with ROLLBACK.

Clearly identify which statements are safe to execute on the actual project database and which should only be executed on a separate practice database.

Never overwrite the actual project database.

### C. Query Results

Execute the 12 queries against the actual database using the SQLite command line.

Create:

`docs/sql_query_results.md`

Include:
- SQL query.
- Actual output.
- One-line explanation of the result.

Do not fabricate results.

### D. Normalization

Create:

`docs/NORMALIZATION.md`

Explain:

- 1NF.
- 2NF.
- 3NF.

Use my actual PeerLearn tables.

Explain the earlier design problems, such as repeated student names, email information and category text.

Show how the current database structure improves normalization.

Include functional dependencies and examples from the project.

### E. Project Report

Create:

`docs/PROJECT_REPORT.md`

Include:

- Problem statement.
- Objectives.
- Functional requirements.
- Non-functional requirements.
- Modules.
- User roles.
- Permission matrix.
- Technology stack.
- Database design overview.
- Testing.
- Screenshots required.

### F. Evidence Checklist

Create:

`docs/EVIDENCE_CHECKLIST.md`

Include the exact screenshots I should capture for:

- Login and registration.
- Student and admin roles.
- Add, edit and delete operations.
- All six database tables.
- Database records before and after CRUD operations.
- Search and filtering.
- AJAX functionality.
- Form validation.
- SQL query outputs.
- Django admin.
- Admin dashboard.

Make sure I can use these documents directly for my university evaluation.

After completing Phase 6, provide a summary and test results.

STOP and wait for approval.

---

# PHASE 7 – GITHUB, DEPLOYMENT AND FINAL VERIFICATION

### A. GitHub Preparation

Update README.md with:

- Project introduction.
- Features.
- Technology stack.
- Installation instructions.
- Database initialization.
- Sample data generation.
- Student and admin login details, if demo accounts are configured.
- How to run the project.
- How to run tests.
- How to execute SQL queries.

Update .gitignore to exclude:

- Virtual environments.
- __pycache__.
- db.sqlite3.
- Media uploads.
- .env.
- Database backups.

Do not remove important source files.

### B. Environment Variables

Move sensitive configuration such as SECRET_KEY and DEBUG into environment variables with safe local development defaults.

Add STATIC_ROOT where appropriate.

Do not introduce additional packages.

### C. Deployment Documentation

Create:

`docs/DEPLOYMENT.md`

Prepare simple deployment instructions for PythonAnywhere.

Do not actually deploy without my permission.

### D. GitHub Commit Preparation

Prepare at least 10 meaningful commit messages in the correct order.

Show me the Git commands to execute manually.

Do not run git commit or git push without asking me.

### E. Final Testing

Run and report the actual results of:

- python3 manage.py check
- python3 manage.py makemigrations --check --dry-run
- python3 manage.py test

Also verify:

- Login and logout.
- Student/Admin access.
- All six CRUD modules.
- Search and filtering.
- AJAX.
- File upload and download.
- Database synchronization.
- SQL queries.

Provide a final manual walkthrough checklist for my university demonstration.

---

# FINAL INSTRUCTIONS

Follow the phases in order.

Do not start the next phase until I approve the current phase.

At the end of every phase, provide:

1. What changed.
2. Files created and modified.
3. Commands actually executed.
4. Actual test results.
5. Anything that could not be verified.
6. Any decision needed from me.
7. Exact next steps.

**MOST IMPORTANT:**

Keep the implementation basic, clean and understandable.

Do not overengineer my university project.

I need a working application, a properly connected database and the ability to confidently explain every feature during my viva.

Start with Phase 3 only.