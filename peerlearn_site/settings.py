"""
Django settings for the PeerLearn project (project package: peerlearn_site).
Only the settings this project needs are included, each with a short note.
"""
import os
from pathlib import Path

# Folder that contains manage.py
BASE_DIR = Path(__file__).resolve().parent.parent

# --- Secret key / debug / hosts -------------------------------------------
# Read from environment variables when they exist; otherwise fall back to
# values that are fine for local development ONLY.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-before-deploying")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,.onrender.com").split(",")

# --- Applications ----------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",          # login / logout / users / passwords
    "django.contrib.contenttypes",
    "django.contrib.sessions",      # keeps a user logged in between requests
    "django.contrib.messages",      # one-time success / error messages
    "django.contrib.staticfiles",   # serves CSS / JS / images
    "peerlearn",                    # our app (Step 8 in the PDF)
]

TEST_RUNNER = "peerlearn.test_runner.SchemaTestRunner"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves static files on Render
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",   # checks {% csrf_token %}
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "peerlearn.middleware.ActivityMiddleware",     # records recent pages + visit cookies
]

ROOT_URLCONF = "peerlearn_site.urls"

# --- Templates -------------------------------------------------------------
# APP_DIRS=True makes Django look inside peerlearn/templates/ automatically,
# which is why our pages live in peerlearn/templates/peerlearn/.
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],   # holds the admin theme override
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",  # lets base.html know the current URL
                "django.contrib.auth.context_processors.auth",  # gives templates {{ user }}
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "peerlearn_site.wsgi.application"

# --- Database --------------------------------------------------------------
# The original static project had no database, so Django's default SQLite
# file (db.sqlite3) is used. No credentials are needed.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# --- Password rules (used by the sign-up form) -----------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Login / logout redirects (values are URL *names* from peerlearn/urls.py)
LOGIN_URL = "login"             # where @login_required sends anonymous users
LOGIN_REDIRECT_URL = "home"     # after a successful login
LOGOUT_REDIRECT_URL = "home"    # after logging out

# --- Internationalisation --------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# --- Static files (CSS, JavaScript, images) --------------------------------
# Files in peerlearn/static/peerlearn/ are found automatically and are
# loaded in templates with {% static 'peerlearn/css/style.css' %}.
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Uploaded files ---------------------------------------------------------
# Uploads are saved in the "media" folder next to manage.py. Files are NOT
# served by a public URL: they can only be downloaded through the
# file_download view, which checks that the user owns the file.
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
MAX_UPLOAD_SIZE = 5 * 1024 * 1024          # 5 MB per file

# --- Sessions and cookies ----------------------------------------------------
SESSION_COOKIE_AGE = 30 * 60               # log out after 30 minutes without activity
SESSION_SAVE_EVERY_REQUEST = True          # every request restarts the 30-minute timer
SESSION_EXPIRE_AT_BROWSER_CLOSE = True     # the session also ends when the browser is closed
SESSION_COOKIE_HTTPONLY = True             # JavaScript cannot read the session cookie
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG          # cookies travel over https only when DEBUG is off
CSRF_COOKIE_SECURE = not DEBUG

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
