"""
Forms. Django forms do two jobs: they validate data on the SERVER
(the browser-side checks in script.js can be bypassed) and they save it.
"""
import os

from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils import timezone

from .models import (
    CATEGORY_CHOICES,
    Category,
    DURATION_CHOICES,
    Review,
    Skill,
    SessionRequest,
    SessionMessage,
    SkillOffer,
    UserFile,
)

# Replaces Django's default "---------" first option in category dropdowns.
CATEGORY_WITH_PLACEHOLDER = [("", "-- Select a category --")] + CATEGORY_CHOICES


class SignUpForm(UserCreationForm):
    """Django's built-in sign-up form plus a required email field."""

    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")


class RoleAuthenticationForm(AuthenticationForm):
    """Login form with a Student / Admin switch (the 'login_as' radio buttons)."""

    login_as = forms.ChoiceField(
        choices=[("user", "Student"), ("admin", "Admin")],
        required=False,          # if missing, it is treated as a normal student login
        initial="user",
        widget=forms.RadioSelect,
    )

    def confirm_login_allowed(self, user):
        # Django's own checks first (for example: the account must be active)
        super().confirm_login_allowed(user)
        # Admin option: only staff accounts are allowed through
        if self.cleaned_data.get("login_as") == "admin" and not user.is_staff:
            raise forms.ValidationError(
                "This account does not have admin access. Please use the Student option.",
                code="not_admin",
            )


class CategoryForm(forms.ModelForm):
    """Create and edit category names with server-side duplicate validation."""

    class Meta:
        model = Category
        fields = ["name"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Programming"}),
        }

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Category name is required.")
        duplicates = Category.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("A category with this name already exists.")
        return name


class SkillForm(forms.ModelForm):
    """Create and edit skills linked to an existing category."""

    class Meta:
        model = Skill
        fields = ["name", "category"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Python Programming"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Skill name is required.")
        duplicates = Skill.objects.filter(name__iexact=name)
        if self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError("A skill with this name already exists.")
        return name


class SkillOfferForm(forms.ModelForm):
    """Used to create and edit a skill on the Explore Skills page."""

    class Meta:
        model = SkillOffer
        fields = ["skill", "level", "duration_minutes", "description"]
        labels = {
            "skill": "Skill",
            "level": "Skill level",
            "duration_minutes": "Session duration",
            "description": "Short description (optional)",
        }
        widgets = {
            "description": forms.TextInput(attrs={"placeholder": "What will you cover?"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["skill"].queryset = Skill.objects.select_related(
            "category"
        ).order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        skill = cleaned_data.get("skill")
        teacher = self.instance.teacher if self.instance.pk else self.user
        if skill and teacher:
            duplicates = SkillOffer.objects.filter(teacher=teacher, skill=skill)
            if self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                self.add_error("skill", "You already have an offer for this skill.")
        return cleaned_data


class ReviewForm(forms.ModelForm):
    """Create and edit reviews for eligible completed session requests."""

    rating = forms.IntegerField(
        label="Your rating",
        min_value=1,
        max_value=5,
        widget=forms.RadioSelect(
            choices=[
                (5, "5 stars"),
                (4, "4 stars"),
                (3, "3 stars"),
                (2, "2 stars"),
                (1, "1 star"),
            ]
        ),
    )

    class Meta:
        model = Review
        fields = ["session_request", "rating", "comment"]
        labels = {
            "session_request": "Completed session",
            "rating": "Your rating",
            "comment": "Written feedback (optional)",
        }
        widgets = {
            "comment": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Share what you learned or how the session went",
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

        eligible_sessions = SessionRequest.objects.filter(status="completed")
        if not user.is_staff:
            eligible_sessions = eligible_sessions.filter(learner=user)
        if self.instance.pk:
            eligible_sessions |= SessionRequest.objects.filter(
                pk=self.instance.session_request_id
            )
            self.fields["session_request"].disabled = True
            self.fields["session_request"].widget = forms.HiddenInput()
        else:
            eligible_sessions = eligible_sessions.filter(review__isnull=True)

        self.fields["session_request"].queryset = eligible_sessions.select_related(
            "learner", "offer__skill"
        )
        self.fields["session_request"].error_messages["invalid_choice"] = (
            "Select an eligible completed session."
        )

    def clean_session_request(self):
        session_request = self.cleaned_data["session_request"]
        if session_request.status != "completed":
            raise forms.ValidationError("Reviews can only be added for completed sessions.")
        if not self.user.is_staff and session_request.learner_id != self.user.pk:
            raise forms.ValidationError("You can only review your own completed sessions.")
        existing_reviews = Review.objects.filter(session_request=session_request)
        if self.instance.pk:
            existing_reviews = existing_reviews.exclude(pk=self.instance.pk)
        if existing_reviews.exists():
            raise forms.ValidationError("This session already has a review.")
        return session_request


class SessionRequestForm(forms.ModelForm):
    """The Book / Offer Session form. Widget ids match the ids used in script.js."""

    student_name = forms.CharField(required=False)
    email = forms.EmailField(required=False)
    skill = forms.CharField(required=False)
    category = forms.ChoiceField(required=False, choices=CATEGORY_CHOICES)
    session_type = forms.ChoiceField(
        required=False,
        choices=[("book", "I want to book"), ("offer", "I want to offer")],
        initial="book",
    )
    duration_minutes = forms.ChoiceField(
        required=False,
        choices=DURATION_CHOICES,
        initial=60,
    )
    mode_in_person = forms.BooleanField(required=False)
    mode_online = forms.BooleanField(required=False)

    class Meta:
        model = SessionRequest
        fields = ["session_date", "session_time", "mode", "message"]
        labels = {
            "session_date": "Preferred date",
            "session_time": "Preferred time",
            "message": "Message / description",
        }
        widgets = {
            "session_date": forms.DateInput(attrs={"id": "session-date", "type": "date"}, format="%Y-%m-%d"),
            "session_time": forms.TimeInput(attrs={"id": "session-time", "type": "time"}, format="%H:%M"),
            "message": forms.Textarea(attrs={
                "id": "message", "rows": 4,
                "placeholder": "Tell your session partner what you'd like to cover",
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = CATEGORY_WITH_PLACEHOLDER
        self.fields["mode"].required = False

    def clean_session_date(self):
        """Server-side version of the 'date can't be in the past' check from script.js."""
        chosen = self.cleaned_data["session_date"]
        if chosen < timezone.localdate():
            raise forms.ValidationError("The session date can't be in the past.")
        return chosen

    def save(self, commit=True):
        request = super().save(commit=False)
        skill_name = self.cleaned_data.get("skill", "").strip()
        category_name = self.cleaned_data.get("category", "")
        if skill_name:
            category, _ = Category.objects.get_or_create(
                name=category_name or "Programming"
            )
            skill, _ = Skill.objects.get_or_create(
                name=skill_name,
                defaults={"category": category},
            )
            offer = SkillOffer.objects.filter(skill=skill).first()
            if offer is None:
                teacher = User.objects.filter(is_staff=True).first()
                if teacher is None:
                    teacher = User.objects.exclude(pk=getattr(request, "learner_id", None)).first()
                if teacher is not None:
                    offer = SkillOffer.objects.create(
                        teacher=teacher,
                        skill=skill,
                        level="beginner",
                        duration_minutes=int(self.cleaned_data.get("duration_minutes") or 60),
                    )
            if offer is not None:
                request.offer = offer
        if self.cleaned_data.get("mode_in_person") and not self.cleaned_data.get("mode_online"):
            request.mode = "in_person"
        elif self.cleaned_data.get("mode_online"):
            request.mode = "online"
        if commit:
            request.save()
            self.save_m2m()
        return request


class OfferSessionRequestForm(forms.ModelForm):
    """Collect booking details for one offer selected by the learner."""

    class Meta:
        model = SessionRequest
        fields = ["session_date", "session_time", "mode", "message"]
        labels = {
            "session_date": "Session date",
            "session_time": "Session time",
            "mode": "Session mode",
            "message": "Optional message",
        }
        widgets = {
            "session_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "session_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "message": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Tell the teacher what you would like to cover",
            }),
        }

    def __init__(self, *args, user, offer, **kwargs):
        self.user = user
        self.offer = offer
        super().__init__(*args, **kwargs)
        self.fields["mode"].choices = [("online", "Online"), ("in_person", "Offline")]

    def clean_session_date(self):
        chosen = self.cleaned_data["session_date"]
        if chosen < timezone.localdate():
            raise forms.ValidationError("The session date can't be in the past.")
        return chosen

    def clean(self):
        cleaned_data = super().clean()
        if self.offer.teacher_id == self.user.pk:
            raise forms.ValidationError("You cannot request a session from your own offer.")
        return cleaned_data


class SessionMessageForm(forms.ModelForm):
    message = forms.CharField(
        label="Your message",
        widget=forms.Textarea(attrs={
            "rows": 4,
            "placeholder": "Write a message to the other session participant",
        }),
        error_messages={"required": "Enter a message before sending."},
    )

    class Meta:
        model = SessionMessage
        fields = ["message"]

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if not message:
            raise forms.ValidationError("Enter a message before sending.")
        return message


# ---------------------------------------------------------------------------
# File upload validation
# ---------------------------------------------------------------------------
# Allowed extensions, and the first bytes a genuine file of that type starts with.
# Checking the bytes stops someone renaming a program to "report.pdf".
# None means "plain text" (CSV has no fixed signature).
ZIP_SIGNATURE = b"PK\x03\x04"          # .docx and .xlsx files are zip archives
ALLOWED_UPLOADS = {
    ".pdf": [b"%PDF"],
    ".docx": [ZIP_SIGNATURE],
    ".xlsx": [ZIP_SIGNATURE],
    ".csv": None,
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
}


class UploadFileForm(forms.Form):
    """Checks the type, size and content of an uploaded file on the SERVER."""

    session_request = forms.ModelChoiceField(
        queryset=SessionRequest.objects.none(),
        required=False,
        label="Related session (optional)",
    )
    file = forms.FileField(
        label="Choose a file",
        max_length=200,
        widget=forms.FileInput(attrs={
            "id": "file-input",
            "accept": ",".join(ALLOWED_UPLOADS),      # lets the file picker hide other types
        }),
        error_messages={
            "required": "Please choose a file to upload.",
            "empty": "The file is empty.",
            "max_length": "The file name is too long (200 characters at most).",
        },
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["session_request"].queryset = SessionRequest.objects.filter(
                Q(learner=user) | Q(offer__teacher=user)
            ).select_related("offer__skill", "offer__teacher")
        self.fields["session_request"].error_messages["invalid_choice"] = (
            "Choose a session request you participate in."
        )

    def clean_file(self):
        upload = self.cleaned_data["file"]
        extension = os.path.splitext(os.path.basename(upload.name))[1].lower()

        # 1. File type
        if extension not in ALLOWED_UPLOADS:
            raise forms.ValidationError(
                "This file type is not allowed. Please upload a PDF, DOCX, XLSX, CSV, JPG or PNG file."
            )

        # 2. File size
        if upload.size > settings.MAX_UPLOAD_SIZE:
            limit_mb = settings.MAX_UPLOAD_SIZE // (1024 * 1024)
            raise forms.ValidationError(f"The file is too large. The maximum size is {limit_mb} MB.")

        # 3. Content: do the first bytes match the extension?
        first_bytes = upload.read(4096)
        upload.seek(0)                                   # go back to the start for saving
        signatures = ALLOWED_UPLOADS[extension]
        if signatures is None:
            if b"\x00" in first_bytes:                   # real CSV text never contains NUL bytes
                raise forms.ValidationError("This file does not look like a valid CSV file.")
        elif not any(first_bytes.startswith(sig) for sig in signatures):
            raise forms.ValidationError(
                f"The content of this file does not match its {extension} type. "
                "Please upload a genuine file."
            )
        return upload


class UserFileEditForm(forms.ModelForm):
    """Rename a file and optionally link it to a session involving its owner."""

    class Meta:
        model = UserFile
        fields = ["original_name", "session_request"]
        labels = {
            "original_name": "File name",
            "session_request": "Related session (optional)",
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        file_owner = self.instance.owner if self.instance.pk else user
        session_requests = SessionRequest.objects.filter(
            Q(learner=file_owner) | Q(offer__teacher=file_owner)
        )
        if self.instance.pk and self.instance.session_request_id:
            session_requests |= SessionRequest.objects.filter(
                pk=self.instance.session_request_id
            )
        self.fields["session_request"].queryset = session_requests.select_related(
            "offer__skill", "offer__teacher"
        )
        self.fields["session_request"].required = False
        self.fields["session_request"].error_messages["invalid_choice"] = (
            "Choose a session request involving this file's user."
        )

    def clean_original_name(self):
        name = self.cleaned_data["original_name"].strip()
        if not name:
            raise forms.ValidationError("File name is required.")
        if name != os.path.basename(name.replace("\\", "/")):
            raise forms.ValidationError("Enter a file name, not a file path.")
        extension = os.path.splitext(name)[1].lower()
        if extension not in ALLOWED_UPLOADS or extension[1:].upper() != self.instance.file_type:
            raise forms.ValidationError(
                "Keep the file's existing type when changing its name."
            )
        return name

    def clean_session_request(self):
        session_request = self.cleaned_data.get("session_request")
        if session_request and self.instance.owner_id not in (
            session_request.learner_id,
            session_request.offer.teacher_id,
        ):
            raise forms.ValidationError(
                "The related session must involve this file's user."
            )
        return session_request
