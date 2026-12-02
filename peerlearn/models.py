"""
Database tables for PeerLearn.
Application tables use managed=False and are created by schema.sql.
"""
import os
import uuid
from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.templatetags.static import static

LEVEL_CHOICES = [
    ("beginner", "Beginner"),
    ("intermediate", "Intermediate"),
    ("advanced", "Advanced"),
    ("all", "All levels"),
]

DURATION_CHOICES = [
    (30, "30 minutes"),
    (45, "45 minutes"),
    (60, "1 hour"),
    (90, "1.5 hours"),
]

CATEGORY_CHOICES = [
    ("programming", "Programming"),
    ("languages", "Languages"),
    ("music", "Music"),
    ("design", "Design"),
    ("mathematics", "Mathematics"),
    ("communication", "Communication"),
]

# Which existing image to show for which category (others use the hero image).
CATEGORY_IMAGES = {
    "programming": "coding.svg",
    "music": "music.svg",
    "design": "design.svg",
}


class Category(models.Model):
    name = models.TextField(unique=True)

    class Meta:
        managed = False
        db_table = "peerlearn_category"
        ordering = ["name"]

    def clean(self):
        super().clean()
        if not str(self.name or "").strip():
            raise ValidationError({"name": "Category name is required."})

    def __str__(self):
        return self.name


class Skill(models.Model):
    name = models.TextField(unique=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.RESTRICT,
        related_name="skills",
        db_column="category_id",
    )

    class Meta:
        managed = False
        db_table = "peerlearn_skill"
        ordering = ["name"]

    def clean(self):
        super().clean()
        if not str(self.name or "").strip():
            raise ValidationError({"name": "Skill name is required."})

    def __str__(self):
        return self.name


class SkillOffer(models.Model):
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="skill_offers",
        db_column="teacher_id",
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.RESTRICT,
        related_name="offers",
        db_column="skill_id",
    )
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default="beginner")
    duration_minutes = models.PositiveSmallIntegerField(
        choices=DURATION_CHOICES, default=60
    )
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "peerlearn_skilloffer"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["teacher", "skill"], name="uniq_teacher_skill"
            ),
            models.CheckConstraint(
                condition=models.Q(level__in=["beginner", "intermediate", "advanced", "all"]),
                name="chk_skilloffer_level",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_minutes__in=[30, 45, 60, 90]),
                name="chk_skilloffer_duration",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.description:
            self.description = ""

    def __str__(self):
        return f"{self.skill.name} ({self.teacher.username})"

    @property
    def student_name(self):
        return self.teacher.get_full_name() or self.teacher.username

    @property
    def skill_name(self):
        return self.skill.name

    @property
    def category(self):
        return self.skill.category.name

    def get_category_display(self):
        labels = dict(CATEGORY_CHOICES)
        return labels.get(self.category, self.category)

    @property
    def time_credits(self):
        credits = self.duration_minutes / 60
        label = f"{credits:g}"
        return f"{label} credit" if credits <= 1 else f"{label} credits"

    @property
    def image_url(self):
        key = self.category
        return static("peerlearn/images/" + CATEGORY_IMAGES.get(key, "peer-learning.svg"))


class SessionRequest(models.Model):
    MODE_CHOICES = [("online", "Online"), ("in_person", "In person")]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("declined", "Declined"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    ]

    learner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="session_requests",
        db_column="learner_id",
    )
    offer = models.ForeignKey(
        SkillOffer,
        on_delete=models.RESTRICT,
        related_name="requests",
        db_column="offer_id",
    )
    session_date = models.DateField()
    session_time = models.TimeField()
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default="online")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "peerlearn_sessionrequest"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(mode__in=["online", "in_person"]),
                name="chk_sessionrequest_mode",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["pending", "accepted", "declined", "completed", "cancelled"]),
                name="chk_sessionrequest_status",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.message:
            self.message = ""
        if self.learner_id and self.offer_id:
            if self.learner_id == self.offer.teacher_id:
                raise ValidationError({"offer": "A teacher cannot book their own offer."})
        if self.pk is None and self.session_date and self.session_date < date.today():
            raise ValidationError({"session_date": "The session date cannot be in the past."})

    def __str__(self):
        return f"{self.offer.skill.name} for {self.learner.username}"

    @property
    def skill(self):
        return self.offer.skill.name

    @property
    def category(self):
        return self.offer.skill.category.name

    @property
    def duration_minutes(self):
        return self.offer.duration_minutes

    def get_category_display(self):
        labels = dict(CATEGORY_CHOICES)
        return labels.get(self.category, self.category)


class SessionMessage(models.Model):
    session_request = models.ForeignKey(
        SessionRequest,
        on_delete=models.CASCADE,
        related_name="messages",
        db_column="session_request_id",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_session_messages",
        db_column="sender_id",
    )
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "peerlearn_sessionmessage"
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(
                fields=["session_request", "created_at"],
                name="idx_smsg_req_time",
            ),
            models.Index(
                fields=["sender"],
                name="idx_smsg_sender",
            ),
        ]

    def __str__(self):
        return f"Message from {self.sender.username} on request {self.session_request_id}"


class Review(models.Model):
    session_request = models.OneToOneField(
        SessionRequest,
        on_delete=models.CASCADE,
        related_name="review",
        db_column="session_request_id",
    )
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "peerlearn_review"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="chk_review_rating",
            ),
        ]

    def clean(self):
        super().clean()
        if self.session_request_id and self.session_request.status != "completed":
            raise ValidationError(
                {"session_request": "A review is allowed only for a completed session."}
            )
        if not self.comment:
            self.comment = ""

    def __str__(self):
        return f"Review {self.rating}/5"


def upload_path(instance, filename):
    extension = os.path.splitext(filename)[1].lower()
    return f"uploads/user_{instance.owner_id}/{uuid.uuid4().hex}{extension}"


class UserFile(models.Model):
    FILE_TYPE_CHOICES = [
        ("PDF", "PDF"), ("DOCX", "DOCX"), ("XLSX", "XLSX"),
        ("CSV", "CSV"), ("JPG", "JPG"), ("JPEG", "JPEG"), ("PNG", "PNG"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="uploaded_files",
        db_column="owner_id",
    )
    session_request = models.ForeignKey(
        SessionRequest,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="files",
        db_column="session_request_id",
    )
    file = models.FileField(upload_to=upload_path, max_length=255)
    original_name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, choices=FILE_TYPE_CHOICES)
    file_size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "peerlearn_userfile"
        ordering = ["-uploaded_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(file_size__gt=0, file_size__lte=5242880),
                name="chk_userfile_size",
            ),
            models.CheckConstraint(
                condition=models.Q(file_type__in=["PDF", "DOCX", "XLSX", "CSV", "JPG", "JPEG", "PNG"]),
                name="chk_userfile_type",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.original_name:
            raise ValidationError({"original_name": "Original file name is required."})
        if not 0 < self.file_size <= 5242880:
            raise ValidationError({"file_size": "File size must be between 1 byte and 5 MB."})

    def __str__(self):
        return f"{self.original_name} ({self.owner})"

    @property
    def size_display(self):
        size = self.file_size
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / (1024 * 1024):.2f} MB"