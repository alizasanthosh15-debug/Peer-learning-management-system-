# PeerLearn — Django project (Labs 1–3 combined)

A peer-learning platform where students teach skills and learn from each other
using time credits (teach 1 hour = earn 1 credit; learn 1 hour = spend 1 credit).
Credit balances are not built yet; the pages say this is a prototype.

## What is in it
- Student sign-up, login, logout (Django's built-in authentication)
- **One login page with a Student / Admin switch**
  - Student -> goes to the home page
  - Admin   -> goes to the admin dashboard (staff accounts only)
- Database-driven pages: Home, Explore Skills, Book / Offer Session, My Dashboard
- CRUD on skill offers (create, read, update, delete; owner only)
- Session requests saved to the database
- Django admin themed in the same navy + gold design
- **File upload and download** (My Files page): PDF, DOCX, XLSX, CSV, JPG, PNG, up to 5 MB
  - checked in the browser and again on the server (type, size and real file content)
  - saved in the `media/` folder under random names; details saved in the database
  - downloaded only through a view that checks the owner (there is no public /media/ URL)
- **Sessions:** 30-minute inactivity logout, recent pages and page count kept in the session
  (shown on My Dashboard), everything cleared on logout
- **Cookies:** last page + last visit (30 days, HttpOnly, SameSite) give a "Welcome back" message;
  no passwords or personal data are ever stored in a cookie

## Folder structure
```
peerlearn_django/
├── manage.py
├── requirements.txt
├── templates/admin/base_site.html     admin theme override
├── peerlearn_site/                    settings, main urls
└── peerlearn/                         the app
    ├── models.py  forms.py  views.py  urls.py  admin.py  tests.py
    ├── middleware.py                  session + cookie tracking
    ├── management/commands/seed_sample_data.py
    ├── templates/peerlearn/           base.html + one template per page
    └── static/peerlearn/              css/ js/ images/
```

## After updating from an older version (new database table)
```
cd peerlearn_django
source venv/bin/activate
python3 manage.py makemigrations peerlearn
python3 manage.py migrate
python3 manage.py runserver
```
`makemigrations` writes `0002_userfile.py` for the new file table. Nothing is deleted.
Uploaded files are stored in `media/` (created automatically on the first upload).

## First-time setup (Mac)
```
cd peerlearn_django
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
python3 manage.py makemigrations peerlearn
python3 manage.py migrate
python3 manage.py seed_sample_data        (optional: sample skills)
python3 manage.py createsuperuser         (your admin account)
python3 manage.py runserver
```
Open http://127.0.0.1:8000/

## Every other time
```
cd peerlearn_django
source venv/bin/activate
python3 manage.py runserver
```

## Checks
```
python3 manage.py check
python3 manage.py test
```
