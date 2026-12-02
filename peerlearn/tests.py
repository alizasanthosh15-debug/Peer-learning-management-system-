"""
Automated tests. Run with:  python manage.py test
Django creates a temporary empty database for the tests, so your real
db.sqlite3 is never touched.
"""
import os
import shutil
import tempfile
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.contrib.sessions.models import Session
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.db import connection

from .middleware import COOKIE_MAX_AGE, LAST_PAGE_COOKIE, LAST_VISIT_COOKIE, VISIT_ACTIVE_COOKIE
from .models import (
    Category,
    Review,
    SessionMessage,
    SessionRequest,
    Skill,
    SkillOffer,
    UserFile,
)


class ModelDatabaseSyncTests(TestCase):
    def test_application_model_columns_match_database(self):
        expected = {
            Category: {"id", "name"},
            Skill: {"id", "name", "category_id"},
            SkillOffer: {"id", "teacher_id", "skill_id", "level", "duration_minutes", "description", "created_at"},
            SessionRequest: {"id", "learner_id", "offer_id", "session_date", "session_time", "mode", "status", "message", "created_at"},
            SessionMessage: {"id", "session_request_id", "sender_id", "message", "created_at"},
            Review: {"id", "session_request_id", "rating", "comment", "created_at"},
            UserFile: {"id", "owner_id", "session_request_id", "file", "original_name", "file_type", "file_size", "uploaded_at"},
        }
        for model, names in expected.items():
            with connection.cursor() as cursor:
                cursor.execute(f'PRAGMA table_info("{model._meta.db_table}")')
                columns = {row[1] for row in cursor.fetchall()}
            self.assertEqual(columns, names, model._meta.db_table)


def make_offer(**overrides):
    data = dict(skill_name="Python", category="programming",
                level="beginner", duration_minutes=60)
    data.update(overrides)
    owner = data.pop("owner", None)
    student_name = data.pop("student_name", None)
    if owner is None and student_name:
        owner, _ = User.objects.get_or_create(
            username=student_name.lower().replace(" ", "_")
        )
        if student_name == "Priya":
            owner.first_name = "Priya"
            owner.save()
    if owner is None:
        owner = User.objects.filter(is_staff=True).first()
    if owner is None:
        owner = User.objects.first()
    if owner is None:
        owner = User.objects.create_user("test-teacher", password="Xk9#mQ2$vL7pTz")
    category_name = data.pop("category")
    skill_name = data.pop("skill_name")
    category, _ = Category.objects.get_or_create(name=category_name)
    skill, _ = Skill.objects.get_or_create(name=skill_name, defaults={"category": category})
    offer, created = SkillOffer.objects.get_or_create(
        teacher=owner,
        skill=skill,
        defaults={
            "level": data["level"],
            "duration_minutes": data["duration_minutes"],
            "description": data.get("description", ""),
        },
    )
    if not created:
        offer.level = data["level"]
        offer.duration_minutes = data["duration_minutes"]
        offer.description = data.get("description", offer.description)
        offer.save()
    return offer


class PublicPageTests(TestCase):
    def test_public_pages_render(self):
        for name in ("home", "skills", "login", "signup"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 200, name)

    def test_skills_page_shows_database_rows(self):
        make_offer(skill_name="Acoustic Guitar")
        response = self.client.get(reverse("skills"))
        self.assertContains(response, "Acoustic Guitar")

    def test_time_credits_text(self):
        self.assertEqual(make_offer(duration_minutes=60).time_credits, "1 credit")
        self.assertEqual(make_offer(duration_minutes=90).time_credits, "1.5 credits")
        self.assertEqual(make_offer(duration_minutes=30).time_credits, "0.5 credit")


class AuthTests(TestCase):
    def test_signup_creates_user_and_logs_in(self):
        response = self.client.post(reverse("signup"), {
            "username": "newstudent", "email": "new@student.in",
            "password1": "Xk9#mQ2$vL7pTz", "password2": "Xk9#mQ2$vL7pTz",
        })
        self.assertRedirects(response, reverse("home"))
        self.assertTrue(User.objects.filter(username="newstudent").exists())
        self.assertTrue(
            User.objects.get(username="newstudent").groups.filter(name="Students").exists()
        )
        self.assertIn("_auth_user_id", self.client.session)

    def test_login_and_logout(self):
        User.objects.create_user("ana", password="Xk9#mQ2$vL7pTz")
        self.client.post(reverse("login"), {"username": "ana", "password": "Xk9#mQ2$vL7pTz"})
        self.assertIn("_auth_user_id", self.client.session)
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_session_page_requires_login(self):
        response = self.client.get(reverse("session"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])


class SkillCrudTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ana", password="Xk9#mQ2$vL7pTz")
        self.other = User.objects.create_user("raj", password="Xk9#mQ2$vL7pTz")
        category, _ = Category.objects.get_or_create(name="design")
        self.figma = Skill.objects.create(name="Figma", category=category)
        self.client.login(username="ana", password="Xk9#mQ2$vL7pTz")

    def test_create(self):
        response = self.client.post(reverse("skill_create"), {
            "skill": self.figma.pk, "level": "beginner",
            "duration_minutes": 60, "description": "",
        })
        self.assertRedirects(response, reverse("skills"))
        offer = SkillOffer.objects.get(skill=self.figma)
        self.assertEqual(offer.teacher, self.user)

    def test_update_own_skill(self):
        offer = make_offer(owner=self.user)
        updated_skill = Skill.objects.create(
            name="Python 2",
            category=offer.skill.category,
        )
        self.client.post(reverse("skill_update", args=[offer.pk]), {
            "skill": updated_skill.pk, "level": "advanced",
            "duration_minutes": 90, "description": "",
        })
        offer.refresh_from_db()
        self.assertEqual(offer.skill_name, "Python 2")

    def test_delete_own_skill(self):
        offer = make_offer(owner=self.user)
        self.client.post(reverse("skill_delete", args=[offer.pk]))
        self.assertFalse(SkillOffer.objects.filter(pk=offer.pk).exists())

    def test_cannot_edit_or_delete_someone_elses_skill(self):
        offer = make_offer(owner=self.other)
        self.assertEqual(self.client.get(reverse("skill_update", args=[offer.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("skill_delete", args=[offer.pk])).status_code, 404)
        self.assertTrue(SkillOffer.objects.filter(pk=offer.pk).exists())

    def test_student_can_view_offers_from_other_students(self):
        offer = make_offer(owner=self.other)
        response = self.client.get(reverse("skills"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, offer.skill_name)

    def test_staff_can_manage_any_offer_and_new_offer_uses_staff_as_teacher(self):
        offer = make_offer(owner=self.other)
        staff_user = User.objects.create_user(
            "staff", password="Xk9#mQ2$vL7pTz", is_staff=True
        )
        self.client.force_login(staff_user)

        response = self.client.post(reverse("skill_update", args=[offer.pk]), {
            "skill": offer.skill_id, "level": "advanced",
            "duration_minutes": 90, "description": "Updated by staff",
        })
        self.assertRedirects(response, reverse("skills"))
        offer.refresh_from_db()
        self.assertEqual(offer.teacher, self.other)
        self.assertEqual(offer.description, "Updated by staff")

        response = self.client.post(reverse("skill_create"), {
            "skill": self.figma.pk, "level": "beginner",
            "duration_minutes": 30, "description": "",
        })
        self.assertRedirects(response, reverse("skills"))
        self.assertEqual(SkillOffer.objects.get(skill=self.figma).teacher, staff_user)

        response = self.client.post(reverse("skill_delete", args=[offer.pk]), follow=True)
        self.assertContains(response, "Skill offer deleted.")
        self.assertFalse(SkillOffer.objects.filter(pk=offer.pk).exists())

    def test_duplicate_offer_and_invalid_fields_are_rejected(self):
        offer = make_offer(owner=self.user)

        response = self.client.post(reverse("skill_create"), {
            "skill": offer.skill_id, "level": "beginner",
            "duration_minutes": 60, "description": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "You already have an offer for this skill.")
        self.assertEqual(SkillOffer.objects.filter(teacher=self.user).count(), 1)

        response = self.client.post(reverse("skill_create"), {
            "skill": self.figma.pk, "level": "expert",
            "duration_minutes": 120, "description": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SkillOffer.objects.filter(teacher=self.user).count(), 1)

        response = self.client.post(reverse("skill_create"), {
            "skill": "", "level": "", "duration_minutes": "", "description": "",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SkillOffer.objects.filter(teacher=self.user).count(), 1)

    def test_offer_with_session_requests_cannot_be_deleted(self):
        offer = make_offer(owner=self.user)
        request = SessionRequest.objects.create(
            learner=self.other,
            offer=offer,
            session_date=timezone.localdate() + timedelta(days=1),
            session_time="10:00",
            mode="online",
        )
        response = self.client.post(
            reverse("skill_delete", args=[offer.pk]),
            follow=True,
        )
        self.assertContains(response, "existing session requests and cannot be deleted")
        self.assertTrue(SkillOffer.objects.filter(pk=offer.pk).exists())
        self.assertEqual(request.offer_id, offer.pk)


class SkillSearchApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            "owner", password="Xk9#mQ2$vL7pTz", first_name="Owner"
        )
        self.other = User.objects.create_user(
            "other", password="Xk9#mQ2$vL7pTz", first_name="Other"
        )
        self.staff = User.objects.create_user(
            "staff", password="Xk9#mQ2$vL7pTz", is_staff=True
        )
        programming = Category.objects.create(name="programming")
        music = Category.objects.create(name="music")
        python = Skill.objects.create(name="Python", category=programming)
        guitar = Skill.objects.create(name="Guitar", category=music)
        self.python_offer = SkillOffer.objects.create(
            teacher=self.owner,
            skill=python,
            level="beginner",
            duration_minutes=60,
            description="Learn Python basics",
        )
        self.guitar_offer = SkillOffer.objects.create(
            teacher=self.other,
            skill=guitar,
            level="advanced",
            duration_minutes=90,
            description="Acoustic guitar lessons",
        )

    def test_api_search_matches_skills_and_returns_offer_details(self):
        response = self.client.get(reverse("skills_api"), {"q": "python"})

        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["skill"], "Python")
        self.assertEqual(results[0]["category"], "programming")
        self.assertEqual(results[0]["teacher"], "Owner")
        self.assertEqual(results[0]["level"], "Beginner")
        self.assertEqual(results[0]["duration"], "1 hour")
        self.assertEqual(results[0]["time_credits"], "1 credit")

    def test_api_category_filter_only_returns_matching_category(self):
        response = self.client.get(
            reverse("skills_api"),
            {"category": self.guitar_offer.skill.category_id},
        )

        results = response.json()["results"]
        self.assertEqual([result["skill"] for result in results], ["Guitar"])

    def test_api_is_public_and_only_returns_management_urls_to_authorized_users(self):
        anonymous_response = self.client.get(reverse("skills_api"))
        self.assertEqual(anonymous_response.status_code, 200)
        anonymous_results = anonymous_response.json()["results"]
        self.assertTrue(all(result["edit_url"] is None for result in anonymous_results))
        self.assertTrue(all(result["request_url"] is None for result in anonymous_results))

        self.client.force_login(self.owner)
        student_results = self.client.get(reverse("skills_api")).json()["results"]
        owner_result = next(
            result for result in student_results if result["id"] == self.python_offer.pk
        )
        other_result = next(
            result for result in student_results if result["id"] == self.guitar_offer.pk
        )
        self.assertEqual(
            owner_result["edit_url"],
            reverse("skill_update", args=[self.python_offer.pk]),
        )
        self.assertIsNone(other_result["edit_url"])
        self.assertIsNone(owner_result["request_url"])
        self.assertEqual(
            other_result["request_url"],
            reverse("session_request_create", args=[self.guitar_offer.pk]),
        )

        self.client.force_login(self.staff)
        staff_results = self.client.get(reverse("skills_api")).json()["results"]
        self.assertTrue(all(result["edit_url"] for result in staff_results))
        self.assertTrue(all(result["request_url"] is None for result in staff_results))

    def test_api_rejects_non_get_requests(self):
        response = self.client.post(reverse("skills_api"), {"q": "python"})
        self.assertEqual(response.status_code, 405)


class SkillCatalogCrudTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.student = User.objects.create_user("catalog-student", password=self.PASSWORD)
        self.admin = User.objects.create_user(
            "catalog-admin", password=self.PASSWORD, is_staff=True
        )
        self.programming = Category.objects.create(name="Programming")
        self.music = Category.objects.create(name="Music")

    def test_logged_in_student_can_view_skills_and_anonymous_user_cannot(self):
        skill = Skill.objects.create(name="Python", category=self.programming)
        response = self.client.get(reverse("skill_catalog_list"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('skill_catalog_list')}",
            fetch_redirect_response=False,
        )

        self.client.force_login(self.student)
        response = self.client.get(reverse("skill_catalog_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, skill.name)
        self.assertContains(response, self.programming.name)
        self.assertNotContains(response, reverse("skill_catalog_add"))

    def test_admin_can_add_edit_and_delete_skill(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("skill_catalog_add"),
            {"name": "  Python  ", "category": self.programming.pk},
            follow=True,
        )
        self.assertRedirects(response, reverse("skill_catalog_list"))
        self.assertContains(response, "Skill added.")
        skill = Skill.objects.get(name="Python")
        self.assertEqual(skill.category, self.programming)

        response = self.client.post(
            reverse("skill_catalog_edit", args=[skill.pk]),
            {"name": "Guitar", "category": self.music.pk},
            follow=True,
        )
        self.assertRedirects(response, reverse("skill_catalog_list"))
        self.assertContains(response, "Skill updated.")
        skill.refresh_from_db()
        self.assertEqual(skill.name, "Guitar")
        self.assertEqual(skill.category, self.music)

        response = self.client.get(reverse("skill_catalog_delete", args=[skill.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Skill.objects.filter(pk=skill.pk).exists())

        response = self.client.post(
            reverse("skill_catalog_delete", args=[skill.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse("skill_catalog_list"))
        self.assertContains(response, "Skill deleted.")
        self.assertFalse(Skill.objects.filter(pk=skill.pk).exists())

    def test_duplicate_and_blank_skill_names_are_rejected(self):
        existing = Skill.objects.create(name="Python", category=self.programming)
        skill_to_edit = Skill.objects.create(name="Java", category=self.programming)
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("skill_catalog_add"),
            {"name": " python ", "category": self.programming.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A skill with this name already exists.")
        self.assertEqual(Skill.objects.count(), 2)

        response = self.client.post(
            reverse("skill_catalog_edit", args=[skill_to_edit.pk]),
            {"name": existing.name.upper(), "category": self.music.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A skill with this name already exists.")
        skill_to_edit.refresh_from_db()
        self.assertEqual(skill_to_edit.name, "Java")

        response = self.client.post(
            reverse("skill_catalog_add"),
            {"name": "  ", "category": self.programming.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Skill name is required.")
        self.assertEqual(Skill.objects.count(), 2)

    def test_category_must_be_selected_from_existing_categories(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("skill_catalog_add"))
        self.assertContains(response, f'value="{self.programming.pk}"')
        self.assertContains(response, f'value="{self.music.pk}"')

        response = self.client.post(
            reverse("skill_catalog_add"),
            {"name": "Invalid Category Skill", "category": "999999"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
        self.assertFalse(Skill.objects.filter(name="Invalid Category Skill").exists())

    def test_student_cannot_add_edit_or_delete_skills(self):
        skill = Skill.objects.create(name="Python", category=self.programming)
        self.client.force_login(self.student)

        self.assertEqual(
            self.client.post(
                reverse("skill_catalog_add"),
                {"name": "New", "category": self.programming.pk},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("skill_catalog_edit", args=[skill.pk]),
                {"name": "Changed", "category": self.music.pk},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("skill_catalog_delete", args=[skill.pk])
            ).status_code,
            403,
        )
        skill.refresh_from_db()
        self.assertEqual(skill.name, "Python")
        self.assertTrue(Skill.objects.filter(pk=skill.pk).exists())

    def test_skill_with_existing_offers_cannot_be_deleted(self):
        skill = Skill.objects.create(name="Python", category=self.programming)
        SkillOffer.objects.create(teacher=self.student, skill=skill)
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("skill_catalog_delete", args=[skill.pk]),
            follow=True,
        )
        self.assertContains(response, "existing offers and cannot be deleted")
        self.assertTrue(Skill.objects.filter(pk=skill.pk).exists())
        self.assertEqual(SkillOffer.objects.filter(skill=skill).count(), 1)


class CategoryCrudTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.student = User.objects.create_user("category-student", password=self.PASSWORD)
        self.admin = User.objects.create_user(
            "category-admin", password=self.PASSWORD, is_staff=True
        )

    def test_category_list_requires_login_and_is_visible_to_students(self):
        category = Category.objects.create(name="Programming")
        response = self.client.get(reverse("category_list"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('category_list')}",
            fetch_redirect_response=False,
        )

        self.client.force_login(self.student)
        response = self.client.get(reverse("category_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, category.name)
        self.assertNotContains(response, reverse("category_add"))

    def test_admin_can_add_edit_and_delete_category(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("category_add"),
            {"name": "  Music  "},
            follow=True,
        )
        self.assertRedirects(response, reverse("category_list"))
        self.assertContains(response, "Category added.")
        category = Category.objects.get(name="Music")

        response = self.client.post(
            reverse("category_edit", args=[category.pk]),
            {"name": "Design"},
            follow=True,
        )
        self.assertRedirects(response, reverse("category_list"))
        self.assertContains(response, "Category updated.")
        category.refresh_from_db()
        self.assertEqual(category.name, "Design")

        response = self.client.get(reverse("category_delete", args=[category.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Category.objects.filter(pk=category.pk).exists())

        response = self.client.post(
            reverse("category_delete", args=[category.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse("category_list"))
        self.assertContains(response, "Category deleted.")
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())

    def test_student_cannot_add_edit_or_delete_categories(self):
        category = Category.objects.create(name="Languages")
        self.client.force_login(self.student)
        self.assertEqual(
            self.client.post(reverse("category_add"), {"name": "New"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("category_edit", args=[category.pk]),
                {"name": "Changed"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("category_delete", args=[category.pk])).status_code,
            403,
        )
        category.refresh_from_db()
        self.assertEqual(category.name, "Languages")

    def test_duplicate_and_blank_category_names_show_validation_errors(self):
        existing = Category.objects.create(name="Programming")
        category_to_edit = Category.objects.create(name="Design")
        self.client.force_login(self.admin)

        response = self.client.post(reverse("category_add"), {"name": " programming "})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A category with this name already exists.")
        self.assertEqual(Category.objects.count(), 2)

        response = self.client.post(
            reverse("category_edit", args=[category_to_edit.pk]),
            {"name": existing.name.upper()},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "A category with this name already exists.")
        category_to_edit.refresh_from_db()
        self.assertEqual(category_to_edit.name, "Design")

        response = self.client.post(reverse("category_add"), {"name": "   "})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Category name is required.")
        self.assertEqual(Category.objects.count(), 2)

    def test_existing_category_name_is_allowed_when_editing_same_category(self):
        category = Category.objects.create(name="Programming")
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("category_edit", args=[category.pk]),
            {"name": "Programming"},
        )
        self.assertRedirects(response, reverse("category_list"))
        self.assertEqual(Category.objects.count(), 1)

    def test_category_used_by_a_skill_is_not_deleted(self):
        category = Category.objects.create(name="Music")
        Skill.objects.create(name="Guitar", category=category)
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("category_delete", args=[category.pk]),
            follow=True,
        )
        self.assertContains(response, "used by a skill and cannot be deleted")
        self.assertTrue(Category.objects.filter(pk=category.pk).exists())


class SessionFormTests(TestCase):
    def setUp(self):
        User.objects.create_user("ana", password="Xk9#mQ2$vL7pTz")
        self.client.login(username="ana", password="Xk9#mQ2$vL7pTz")

    def payload(self, date):
        return {
            "student_name": "Ana", "email": "ana@student.in", "skill": "Guitar",
            "category": "music", "session_type": "book", "session_date": date,
            "session_time": "10:30", "duration_minutes": 60, "message": "",
        }

    def test_valid_request_is_saved(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        response = self.client.post(reverse("session"), self.payload(tomorrow.isoformat()))
        self.assertRedirects(response, reverse("session"))
        self.assertEqual(SessionRequest.objects.count(), 1)

    def test_past_date_is_rejected(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        response = self.client.post(reverse("session"), self.payload(yesterday.isoformat()))
        self.assertEqual(response.status_code, 200)       # form shown again with errors
        self.assertEqual(SessionRequest.objects.count(), 0)

    def test_book_this_skill_prefills_form(self):
        offer = make_offer(skill_name="Acoustic Guitar", category="music")
        response = self.client.get(reverse("session") + f"?skill={offer.pk}")
        self.assertContains(response, "Acoustic Guitar")


class OfferSessionRequestTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.learner = User.objects.create_user("booking-learner", password=self.PASSWORD)
        self.teacher = User.objects.create_user("booking-teacher", password=self.PASSWORD)
        self.offer = make_offer(
            owner=self.teacher,
            skill_name="Acoustic Guitar",
            category="music",
            description="Beginner guitar lessons",
        )
        self.client.force_login(self.learner)

    def payload(self, **overrides):
        data = {
            "session_date": (timezone.localdate() + timedelta(days=1)).isoformat(),
            "session_time": "10:30",
            "mode": "online",
            "message": "I would like to learn basic chords.",
        }
        data.update(overrides)
        return data

    def test_request_session_page_shows_selected_offer_and_button(self):
        response = self.client.get(reverse("skills"))
        self.assertContains(response, "Request Session")
        self.assertContains(
            response,
            reverse("session_request_create", args=[self.offer.pk]),
        )

        response = self.client.get(
            reverse("session_request_create", args=[self.offer.pk])
        )
        self.assertContains(response, "Acoustic Guitar")
        self.assertContains(response, "Session date")
        self.assertContains(response, "Session time")
        self.assertContains(response, "Session mode")

    def test_valid_request_uses_logged_in_learner_offer_and_pending_status(self):
        response = self.client.post(
            reverse("session_request_create", args=[self.offer.pk]),
            self.payload(),
            follow=True,
        )

        self.assertEqual(response.redirect_chain, [(reverse("dashboard"), 302)])
        self.assertContains(response, "Your session request has been sent.")
        saved = SessionRequest.objects.get()
        self.assertEqual(saved.learner, self.learner)
        self.assertEqual(saved.offer, self.offer)
        self.assertEqual(saved.status, "pending")
        self.assertEqual(saved.mode, "online")
        self.assertEqual(saved.message, "I would like to learn basic chords.")

    def test_past_date_is_rejected(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        response = self.client.post(
            reverse("session_request_create", args=[self.offer.pk]),
            self.payload(session_date=yesterday.isoformat()),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "The session date can")
        self.assertEqual(SessionRequest.objects.count(), 0)

    def test_invalid_mode_is_rejected(self):
        response = self.client.post(
            reverse("session_request_create", args=[self.offer.pk]),
            self.payload(mode="invalid"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select a valid choice")
        self.assertEqual(SessionRequest.objects.count(), 0)

    def test_student_cannot_request_their_own_offer(self):
        own_offer = make_offer(
            owner=self.learner,
            skill_name="Python",
            category="programming",
        )
        response = self.client.post(
            reverse("session_request_create", args=[own_offer.pk]),
            self.payload(),
            follow=True,
        )

        self.assertContains(response, "You cannot request a session from your own offer.")
        self.assertEqual(SessionRequest.objects.count(), 0)


class IncomingSessionRequestTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.teacher = User.objects.create_user("incoming-teacher", password=self.PASSWORD)
        self.other_teacher = User.objects.create_user(
            "other-teacher", password=self.PASSWORD
        )
        self.learner = User.objects.create_user("incoming-learner", password=self.PASSWORD)
        self.own_offer = make_offer(
            owner=self.teacher,
            skill_name="Incoming Guitar",
            category="music",
        )
        self.other_offer = make_offer(
            owner=self.other_teacher,
            skill_name="Incoming Python",
            category="programming",
        )
        self.own_request = self.make_request(
            self.own_offer,
            self.learner,
            "Request for my guitar offer",
        )
        self.other_request = self.make_request(
            self.other_offer,
            self.learner,
            "Request for another teacher",
        )

    def make_request(self, offer, learner, message, status="pending"):
        return SessionRequest.objects.create(
            learner=learner,
            offer=offer,
            session_date=timezone.localdate() + timedelta(days=2),
            session_time="11:30",
            mode="online",
            status=status,
            message=message,
        )

    def update_url(self, session_request, action):
        return reverse(
            "session_request_update",
            args=[session_request.pk, action],
        )

    def test_incoming_page_requires_login(self):
        response = self.client.get(reverse("incoming_session_requests"))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('incoming_session_requests')}",
        )

    def test_teacher_sees_only_requests_for_their_offers(self):
        self.client.force_login(self.teacher)

        response = self.client.get(reverse("incoming_session_requests"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Incoming Session Requests")
        self.assertContains(response, "incoming-learner")
        self.assertContains(response, "Incoming Guitar")
        self.assertContains(response, "Request for my guitar offer")
        self.assertContains(response, "11:30")
        self.assertContains(response, "Online")
        self.assertContains(response, "Pending")
        self.assertContains(response, ">Accept</button>")
        self.assertContains(response, ">Decline</button>")
        self.assertNotContains(response, "Incoming Python")
        self.assertNotContains(response, "Request for another teacher")
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, reverse("my_session_requests"))

        dashboard_response = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard_response, "Incoming Session Requests")
        self.assertContains(dashboard_response, "My Session Requests")
        self.assertContains(
            dashboard_response,
            reverse("incoming_session_requests"),
        )
        self.assertContains(dashboard_response, reverse("my_session_requests"))

    def test_request_pages_link_to_the_conversation(self):
        self.client.force_login(self.teacher)
        teacher_page = self.client.get(reverse("incoming_session_requests"))
        self.assertContains(
            teacher_page,
            reverse("session_request_conversation", args=[self.own_request.pk]),
        )

        self.client.force_login(self.learner)
        learner_page = self.client.get(reverse("my_session_requests"))
        self.assertContains(
            learner_page,
            reverse("session_request_conversation", args=[self.own_request.pk]),
        )

    def test_teacher_can_filter_incoming_requests_by_status(self):
        requests_by_status = {
            status: self.make_request(
                self.own_offer,
                self.learner,
                f"Request in {status}",
                status=status,
            )
            for status in ("accepted", "declined", "completed")
        }
        self.client.force_login(self.teacher)

        for status, session_request in requests_by_status.items():
            with self.subTest(status=status):
                response = self.client.get(
                    reverse("incoming_session_requests"),
                    {"status": status},
                )
                self.assertContains(response, f"Request in {status}")
                self.assertContains(response, session_request.get_status_display())
                self.assertNotContains(response, "Request for my guitar offer")
                self.assertNotContains(response, "Request for another teacher")

    def test_teacher_can_accept_and_decline_pending_requests(self):
        self.client.force_login(self.teacher)

        accepted_response = self.client.post(
            self.update_url(self.own_request, "accept"),
            follow=True,
        )
        self.assertEqual(
            SessionRequest.objects.get(pk=self.own_request.pk).status,
            "accepted",
        )
        self.assertContains(accepted_response, "Session request accepted.")

        pending_request = self.make_request(
            self.own_offer,
            self.learner,
            "Another request",
        )
        declined_response = self.client.post(
            self.update_url(pending_request, "decline"),
            follow=True,
        )
        self.assertEqual(
            SessionRequest.objects.get(pk=pending_request.pk).status,
            "declined",
        )
        self.assertContains(declined_response, "Session request declined.")

    def test_teacher_can_complete_an_accepted_request_and_learner_can_review_it(self):
        accepted_request = self.make_request(
            self.own_offer,
            self.learner,
            "Accepted session",
            status="accepted",
        )
        declined_request = self.make_request(
            self.own_offer,
            self.learner,
            "Declined session",
            status="declined",
        )
        completed_request = self.make_request(
            self.own_offer,
            self.learner,
            "Already completed session",
            status="completed",
        )
        self.client.force_login(self.teacher)

        incoming_response = self.client.get(reverse("incoming_session_requests"))
        self.assertContains(
            incoming_response,
            reverse("session_request_update", args=[accepted_request.pk, "complete"]),
        )
        self.assertContains(incoming_response, "Mark as Completed")
        self.assertNotContains(
            incoming_response,
            reverse("session_request_update", args=[self.own_request.pk, "complete"]),
        )
        self.assertNotContains(
            incoming_response,
            reverse("session_request_update", args=[declined_request.pk, "complete"]),
        )
        self.assertNotContains(
            incoming_response,
            reverse("session_request_update", args=[completed_request.pk, "complete"]),
        )

        response = self.client.post(
            self.update_url(accepted_request, "complete"),
            follow=True,
        )
        accepted_request.refresh_from_db()
        self.assertEqual(accepted_request.status, "completed")
        self.assertContains(response, "Session marked as completed.")
        self.assertContains(response, "Completed")

        self.client.force_login(self.learner)
        learner_response = self.client.get(reverse("my_session_requests"))
        self.assertContains(learner_response, "Completed")
        self.assertContains(
            learner_response,
            f'{reverse("review_add")}?session_request={accepted_request.pk}',
        )
        self.assertContains(learner_response, "Leave Review")

    def test_only_the_owning_teacher_can_complete_an_accepted_request(self):
        accepted_request = self.make_request(
            self.own_offer,
            self.learner,
            "Accepted session",
            status="accepted",
        )
        self.client.force_login(self.other_teacher)

        response = self.client.post(
            self.update_url(accepted_request, "complete"),
            follow=True,
        )

        self.assertContains(
            response,
            "Only the teacher who owns this offer can respond.",
        )
        accepted_request.refresh_from_db()
        self.assertEqual(accepted_request.status, "accepted")

    def test_only_accepted_requests_can_be_completed(self):
        declined_request = self.make_request(
            self.own_offer,
            self.learner,
            "Declined session",
            status="declined",
        )
        completed_request = self.make_request(
            self.own_offer,
            self.learner,
            "Completed session",
            status="completed",
        )
        self.client.force_login(self.teacher)

        requests_and_expected_statuses = (
            (self.own_request, "pending"),
            (declined_request, "declined"),
            (completed_request, "completed"),
        )
        for session_request, expected_status in requests_and_expected_statuses:
            with self.subTest(status=expected_status):
                response = self.client.post(
                    self.update_url(session_request, "complete"),
                    follow=True,
                )
                self.assertContains(
                    response,
                    "Only accepted requests can be marked as completed.",
                )
                session_request.refresh_from_db()
                self.assertEqual(session_request.status, expected_status)

    def test_learner_page_shows_teacher_status_changes(self):
        second_request = self.make_request(
            self.own_offer,
            self.learner,
            "Request to decline",
        )
        self.client.force_login(self.teacher)
        self.client.post(self.update_url(self.own_request, "accept"))
        self.client.post(self.update_url(second_request, "decline"))

        self.client.force_login(self.learner)
        response = self.client.get(reverse("my_session_requests"))

        self.assertContains(response, "Incoming Guitar")
        self.assertContains(response, "Incoming Python")
        self.assertContains(response, "Accepted")
        self.assertContains(response, "Declined")
        self.assertContains(response, "Request for my guitar offer")
        self.assertContains(response, "Request to decline")
        self.assertContains(response, "Request for another teacher")

    def test_another_teacher_cannot_see_or_update_the_request(self):
        self.client.force_login(self.other_teacher)

        page_response = self.client.get(reverse("incoming_session_requests"))
        update_response = self.client.post(
            self.update_url(self.own_request, "accept"),
            follow=True,
        )

        self.assertNotContains(page_response, "Request for my guitar offer")
        self.assertContains(
            update_response,
            "Only the teacher who owns this offer can respond.",
        )
        self.assertEqual(
            SessionRequest.objects.get(pk=self.own_request.pk).status,
            "pending",
        )

    def test_learner_cannot_accept_or_decline_their_request(self):
        self.client.force_login(self.learner)

        for action in ("accept", "complete"):
            with self.subTest(action=action):
                response = self.client.post(
                    self.update_url(self.own_request, action),
                    follow=True,
                )
                self.assertEqual(
                    SessionRequest.objects.get(pk=self.own_request.pk).status,
                    "pending",
                )
                self.assertContains(
                    response,
                    "Learners cannot mark their own requests as completed."
                    if action == "complete"
                    else "Learners cannot accept or decline their own requests.",
                )

    def test_non_pending_requests_cannot_be_changed(self):
        accepted_request = self.make_request(
            self.own_offer,
            self.learner,
            "Already accepted",
            status="accepted",
        )
        self.client.force_login(self.teacher)

        response = self.client.post(
            self.update_url(accepted_request, "decline"),
            follow=True,
        )

        self.assertContains(response, "This session request is no longer pending.")
        self.assertEqual(
            SessionRequest.objects.get(pk=accepted_request.pk).status,
            "accepted",
        )

    def test_status_changes_require_post(self):
        self.client.force_login(self.teacher)

        for action in ("accept", "complete"):
            with self.subTest(action=action):
                response = self.client.get(self.update_url(self.own_request, action))
                self.assertEqual(response.status_code, 405)
                self.assertEqual(
                    SessionRequest.objects.get(pk=self.own_request.pk).status,
                    "pending",
                )

    def test_learner_page_requires_login_and_shows_only_own_requests(self):
        other_learner = User.objects.create_user(
            "not-this-learner", password=self.PASSWORD
        )
        SessionRequest.objects.create(
            learner=other_learner,
            offer=self.own_offer,
            session_date=timezone.localdate() + timedelta(days=3),
            session_time="14:00",
            mode="in_person",
            message="Not this learner's request",
            status="completed",
        )
        url = reverse("my_session_requests")
        anonymous_response = self.client.get(url)
        self.assertRedirects(
            anonymous_response,
            f"{reverse('login')}?next={url}",
        )

        self.client.force_login(self.learner)
        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "My Session Requests")
        self.assertContains(response, "Request for my guitar offer")
        self.assertContains(response, "Request for another teacher")
        self.assertNotContains(response, "Not this learner&#x27;s request")
        self.assertContains(response, "Pending")
        self.assertContains(response, "Online")


class SessionConversationTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.learner = User.objects.create_user("conversation-learner", password=self.PASSWORD)
        self.teacher = User.objects.create_user("conversation-teacher", password=self.PASSWORD)
        self.outsider = User.objects.create_user("conversation-outsider", password=self.PASSWORD)
        self.offer = make_offer(
            owner=self.teacher,
            skill_name="Conversation Guitar",
            category="music",
        )
        self.session_request = SessionRequest.objects.create(
            learner=self.learner,
            offer=self.offer,
            session_date=timezone.localdate() + timedelta(days=1),
            session_time="10:30",
            mode="online",
            message="I would like to learn basic chords.",
        )
        self.url = reverse(
            "session_request_conversation",
            args=[self.session_request.pk],
        )

    def test_learner_and_teacher_can_exchange_messages_without_overwriting(self):
        self.client.force_login(self.learner)
        initial_page = self.client.get(self.url)
        self.assertContains(initial_page, "I would like to learn basic chords.")
        self.assertContains(initial_page, 'name="csrfmiddlewaretoken"')

        learner_response = self.client.post(
            self.url,
            {
                "message": "Can we cover chord transitions?",
                "sender": self.teacher.pk,
            },
            follow=True,
        )
        learner_message = SessionMessage.objects.get()
        self.assertContains(learner_response, "Can we cover chord transitions?")
        self.assertEqual(learner_message.sender, self.learner)
        self.assertEqual(learner_message.session_request, self.session_request)

        self.client.force_login(self.teacher)
        teacher_response = self.client.post(
            self.url,
            {"message": "Yes, I will prepare that exercise."},
            follow=True,
        )

        self.assertContains(teacher_response, "Can we cover chord transitions?")
        self.assertContains(teacher_response, "Yes, I will prepare that exercise.")
        self.assertEqual(SessionMessage.objects.count(), 2)
        self.session_request.refresh_from_db()
        self.assertEqual(
            self.session_request.message,
            "I would like to learn basic chords.",
        )
        self.assertContains(self.client.get(self.url), "Back to incoming requests")

    def test_unrelated_user_cannot_view_or_send_messages(self):
        self.client.force_login(self.outsider)

        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(
            self.client.post(self.url, {"message": "Unauthorized"}).status_code,
            404,
        )
        self.assertFalse(SessionMessage.objects.exists())

    def test_blank_message_is_rejected(self):
        self.client.force_login(self.learner)

        response = self.client.post(self.url, {"message": "   "})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a message before sending.")
        self.assertFalse(SessionMessage.objects.exists())


class LearnerSessionRequestEditCancelTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.learner = User.objects.create_user(
            "edit-request-learner",
            password=self.PASSWORD,
        )
        self.other_learner = User.objects.create_user(
            "edit-request-other",
            password=self.PASSWORD,
        )
        self.teacher = User.objects.create_user(
            "edit-request-teacher",
            password=self.PASSWORD,
        )
        self.offer = make_offer(
            owner=self.teacher,
            skill_name="Request Editing Guitar",
            category="music",
        )
        self.pending_request = self.make_request()

    def make_request(self, status="pending", learner=None):
        return SessionRequest.objects.create(
            learner=learner or self.learner,
            offer=self.offer,
            session_date=timezone.localdate() + timedelta(days=2),
            session_time="11:30",
            mode="online",
            status=status,
            message="Original message",
        )

    def edit_url(self, session_request):
        return reverse("session_request_edit", args=[session_request.pk])

    def cancel_url(self, session_request):
        return reverse("session_request_cancel", args=[session_request.pk])

    def test_only_own_pending_requests_show_edit_and_cancel_actions(self):
        accepted_request = self.make_request(status="accepted")
        declined_request = self.make_request(status="declined")
        completed_request = self.make_request(status="completed")
        other_request = self.make_request(learner=self.other_learner)
        self.client.force_login(self.learner)

        response = self.client.get(reverse("my_session_requests"))

        self.assertContains(response, self.edit_url(self.pending_request))
        self.assertContains(response, self.cancel_url(self.pending_request))
        for unavailable_request in (
            accepted_request,
            declined_request,
            completed_request,
            other_request,
        ):
            with self.subTest(request_id=unavailable_request.pk):
                self.assertNotContains(response, self.edit_url(unavailable_request))
                self.assertNotContains(response, self.cancel_url(unavailable_request))

    def test_learner_can_edit_date_time_mode_and_message(self):
        self.client.force_login(self.learner)

        edit_page = self.client.get(self.edit_url(self.pending_request))
        self.assertEqual(edit_page.status_code, 200)
        self.assertContains(edit_page, "Edit Session Request")
        self.assertContains(edit_page, 'name="csrfmiddlewaretoken"')

        new_date = timezone.localdate() + timedelta(days=5)
        response = self.client.post(
            self.edit_url(self.pending_request),
            {
                "session_date": new_date.isoformat(),
                "session_time": "14:45",
                "mode": "in_person",
                "message": "Please cover chord changes.",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("my_session_requests"))
        self.assertContains(response, "Session request updated.")
        self.pending_request.refresh_from_db()
        self.assertEqual(self.pending_request.session_date, new_date)
        self.assertEqual(self.pending_request.session_time.strftime("%H:%M"), "14:45")
        self.assertEqual(self.pending_request.mode, "in_person")
        self.assertEqual(self.pending_request.message, "Please cover chord changes.")
        self.assertEqual(self.pending_request.status, "pending")
        self.assertEqual(self.pending_request.learner, self.learner)
        self.assertEqual(self.pending_request.offer, self.offer)

    def test_edit_reuses_past_date_validation(self):
        self.client.force_login(self.learner)

        response = self.client.post(
            self.edit_url(self.pending_request),
            {
                "session_date": (timezone.localdate() - timedelta(days=1)).isoformat(),
                "session_time": "14:45",
                "mode": "online",
                "message": "Updated message",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "session date can&#x27;t be in the past")
        self.pending_request.refresh_from_db()
        self.assertEqual(self.pending_request.message, "Original message")
        self.assertEqual(self.pending_request.status, "pending")

    def test_another_learner_cannot_edit_or_cancel_the_request(self):
        self.client.force_login(self.other_learner)

        self.assertEqual(self.client.get(self.edit_url(self.pending_request)).status_code, 404)
        self.assertEqual(self.client.post(self.edit_url(self.pending_request)).status_code, 404)
        self.assertEqual(self.client.get(self.cancel_url(self.pending_request)).status_code, 404)
        self.assertEqual(self.client.post(self.cancel_url(self.pending_request)).status_code, 404)
        self.pending_request.refresh_from_db()
        self.assertEqual(self.pending_request.status, "pending")
        self.assertEqual(self.pending_request.message, "Original message")

    def test_non_pending_requests_cannot_be_edited_or_cancelled(self):
        restricted_requests = [
            self.make_request(status=status)
            for status in ("accepted", "declined", "completed", "cancelled")
        ]
        self.client.force_login(self.learner)

        for session_request in restricted_requests:
            with self.subTest(status=session_request.status):
                self.assertEqual(self.client.get(self.edit_url(session_request)).status_code, 404)
                self.assertEqual(self.client.post(self.edit_url(session_request)).status_code, 404)
                self.assertEqual(self.client.get(self.cancel_url(session_request)).status_code, 404)
                self.assertEqual(self.client.post(self.cancel_url(session_request)).status_code, 404)
                session_request.refresh_from_db()
                self.assertIn(
                    session_request.status,
                    ("accepted", "declined", "completed", "cancelled"),
                )

    def test_cancellation_requires_confirmation_and_post(self):
        self.client.force_login(self.learner)

        confirmation = self.client.get(self.cancel_url(self.pending_request))
        self.assertEqual(confirmation.status_code, 200)
        self.assertContains(confirmation, "Cancel Session Request?")
        self.assertContains(confirmation, 'name="csrfmiddlewaretoken"')
        self.pending_request.refresh_from_db()
        self.assertEqual(self.pending_request.status, "pending")

        response = self.client.post(
            self.cancel_url(self.pending_request),
            follow=True,
        )

        self.assertRedirects(response, reverse("my_session_requests"))
        self.assertContains(response, "Session request cancelled.")
        self.assertContains(response, "Cancelled")
        self.assertNotContains(response, self.edit_url(self.pending_request))
        self.assertNotContains(response, self.cancel_url(self.pending_request))
        self.pending_request.refresh_from_db()
        self.assertEqual(self.pending_request.status, "cancelled")


class ReviewCrudTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.learner = User.objects.create_user("review-learner", password=self.PASSWORD)
        self.other_learner = User.objects.create_user(
            "review-other", password=self.PASSWORD
        )
        self.teacher = User.objects.create_user("review-teacher", password=self.PASSWORD)
        self.staff = User.objects.create_user(
            "review-admin", password=self.PASSWORD, is_staff=True
        )
        self.category = Category.objects.create(name="Review Category")
        self.skill = Skill.objects.create(name="Review Skill", category=self.category)
        self.offer = SkillOffer.objects.create(teacher=self.teacher, skill=self.skill)

    def make_session(self, learner=None, status="completed", offer=None):
        return SessionRequest.objects.create(
            learner=learner or self.learner,
            offer=offer or self.offer,
            session_date=timezone.localdate() + timedelta(days=1),
            session_time="10:00",
            mode="online",
            status=status,
        )

    def test_logged_in_learners_can_view_reviews(self):
        own_session = self.make_session()
        other_session = self.make_session(learner=self.other_learner)
        own_review = Review.objects.create(
            session_request=own_session,
            rating=5,
            comment="Great",
        )
        Review.objects.create(session_request=other_session, rating=4, comment="Helpful")

        response = self.client.get(reverse("review_list"))
        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('review_list')}",
            fetch_redirect_response=False,
        )

        self.client.force_login(self.learner)
        response = self.client.get(reverse("review_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Great")
        self.assertContains(response, "Helpful")
        self.assertContains(response, 'aria-label="5 out of 5 stars"')
        self.assertContains(response, "Written feedback")
        self.assertContains(response, "Reviewer")
        self.assertContains(response, own_session.learner.username)
        self.assertContains(response, own_review.created_at.strftime("%d %b %Y"))

    def test_review_form_uses_five_star_radio_inputs_and_feedback_textarea(self):
        self.make_session()
        self.client.force_login(self.learner)

        response = self.client.get(reverse("review_add"))

        self.assertContains(response, 'role="radiogroup"')
        self.assertContains(response, "Your rating")
        for rating in range(1, 6):
            self.assertContains(response, f'name="rating" value="{rating}"')
        self.assertContains(response, 'name="comment"')
        self.assertContains(response, 'rows="5"')
        self.assertContains(response, "Written feedback (optional)")
        self.assertContains(response, ">Submit Review</button>")

    def test_my_requests_offers_review_only_for_completed_unreviewed_sessions(self):
        completed_session = self.make_session()
        reviewed_session = self.make_session()
        Review.objects.create(session_request=reviewed_session, rating=5)
        pending_session = self.make_session(status="pending")
        self.client.force_login(self.learner)

        response = self.client.get(reverse("my_session_requests"))

        self.assertContains(
            response,
            f'{reverse("review_add")}?session_request={completed_session.pk}',
        )
        self.assertNotContains(
            response,
            f'{reverse("review_add")}?session_request={reviewed_session.pk}',
        )
        self.assertNotContains(
            response,
            f'{reverse("review_add")}?session_request={pending_session.pk}',
        )
        self.assertContains(response, "Leave Review")
        self.assertContains(response, "Review submitted")

        review_form_response = self.client.get(
            reverse("review_add"),
            {"session_request": completed_session.pk},
        )
        self.assertEqual(
            str(review_form_response.context["form"]["session_request"].value()),
            str(completed_session.pk),
        )

    def test_learner_can_add_edit_and_delete_their_own_review(self):
        session_request = self.make_session()
        self.client.force_login(self.learner)

        response = self.client.post(
            reverse("review_add"),
            {
                "session_request": session_request.pk,
                "rating": 5,
                "comment": "Excellent session",
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("review_list"))
        self.assertContains(response, "Review added.")
        review = Review.objects.get(session_request=session_request)
        edit_page = self.client.get(reverse("review_edit", args=[review.pk]))
        self.assertContains(edit_page, 'value="5" id="id_rating_0" required checked')

        response = self.client.post(
            reverse("review_edit", args=[review.pk]),
            {
                "session_request": session_request.pk,
                "rating": 4,
                "comment": "Updated feedback",
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("review_list"))
        self.assertContains(response, "Review updated.")
        review.refresh_from_db()
        self.assertEqual(review.rating, 4)
        self.assertEqual(review.comment, "Updated feedback")

        response = self.client.get(reverse("review_delete", args=[review.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Review.objects.filter(pk=review.pk).exists())
        response = self.client.post(
            reverse("review_delete", args=[review.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse("review_list"))
        self.assertContains(response, "Review deleted.")
        self.assertFalse(Review.objects.filter(pk=review.pk).exists())

    def test_learner_cannot_review_another_learners_session_or_a_pending_session(self):
        another_learners_session = self.make_session(learner=self.other_learner)
        own_pending_session = self.make_session(status="pending")
        self.client.force_login(self.learner)

        for session_request in (another_learners_session, own_pending_session):
            response = self.client.post(
                reverse("review_add"),
                {
                    "session_request": session_request.pk,
                    "rating": 5,
                    "comment": "Not eligible",
                },
            )
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Select an eligible completed session.")
        self.assertEqual(Review.objects.count(), 0)

    def test_teacher_cannot_review_a_session_they_taught(self):
        session_request = self.make_session(learner=self.other_learner)
        self.client.force_login(self.teacher)

        response = self.client.post(
            reverse("review_add"),
            {
                "session_request": session_request.pk,
                "rating": 5,
                "comment": "Teacher feedback",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select an eligible completed session.")
        self.assertFalse(Review.objects.exists())

    def test_learner_cannot_edit_or_delete_another_learners_review(self):
        other_session = self.make_session(learner=self.other_learner)
        review = Review.objects.create(session_request=other_session, rating=3)
        self.client.force_login(self.learner)

        self.assertEqual(
            self.client.get(reverse("review_edit", args=[review.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("review_delete", args=[review.pk])).status_code,
            404,
        )
        self.assertTrue(Review.objects.filter(pk=review.pk).exists())

    def test_staff_can_add_edit_and_delete_reviews_for_any_completed_session(self):
        other_session = self.make_session(learner=self.other_learner)
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse("review_add"),
            {
                "session_request": other_session.pk,
                "rating": 3,
                "comment": "Staff-created review",
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("review_list"))
        self.assertContains(response, "Review added.")
        review = Review.objects.get(session_request=other_session)

        response = self.client.post(
            reverse("review_edit", args=[review.pk]),
            {
                "session_request": other_session.pk,
                "rating": 5,
                "comment": "Staff-edited review",
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("review_list"))
        self.assertContains(response, "Review updated.")
        review.refresh_from_db()
        self.assertEqual(review.rating, 5)

        response = self.client.post(
            reverse("review_delete", args=[review.pk]),
            follow=True,
        )
        self.assertRedirects(response, reverse("review_list"))
        self.assertContains(response, "Review deleted.")
        self.assertFalse(Review.objects.filter(pk=review.pk).exists())

    def test_duplicate_reviews_and_ratings_outside_one_to_five_are_rejected(self):
        session_request = self.make_session()
        self.client.force_login(self.learner)

        for rating in (0, 6):
            response = self.client.post(
                reverse("review_add"),
                {
                    "session_request": session_request.pk,
                    "rating": rating,
                    "comment": "",
                },
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(Review.objects.count(), 0)

        self.client.post(
            reverse("review_add"),
            {
                "session_request": session_request.pk,
                "rating": 5,
                "comment": "",
            },
        )
        response = self.client.post(
            reverse("review_add"),
            {
                "session_request": session_request.pk,
                "rating": 4,
                "comment": "Second review",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Select an eligible completed session.")
        self.assertEqual(Review.objects.filter(session_request=session_request).count(), 1)


class RoleLoginTests(TestCase):
    PW = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.student = User.objects.create_user("stu", password=self.PW)
        self.boss = User.objects.create_user("boss", password=self.PW, is_staff=True, is_superuser=True)

    def login(self, username, login_as):
        return self.client.post(reverse("login"), {
            "username": username, "password": self.PW, "login_as": login_as,
        })

    def test_login_page_shows_the_switch(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, 'name="login_as"')

    def test_student_option_goes_to_home(self):
        response = self.login("stu", "user")
        self.assertRedirects(response, reverse("home"))

    def test_admin_option_with_staff_account_goes_to_admin(self):
        response = self.login("boss", "admin")
        self.assertRedirects(response, reverse("admin:index"), fetch_redirect_response=False)

    def test_admin_option_with_student_account_is_refused(self):
        response = self.login("stu", "admin")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(response, "does not have admin access")

    def test_staff_account_can_still_use_student_option(self):
        response = self.login("boss", "user")
        self.assertRedirects(response, reverse("home"))


# ---------------------------------------------------------------------------
# Dynamic content: database -> view -> template
# ---------------------------------------------------------------------------
class DynamicHomePageTests(TestCase):
    def test_empty_database_shows_empty_state(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No skills have been offered yet")
        self.assertEqual(response.context["offer_count"], 0)

    def test_new_offer_appears_without_editing_html(self):
        make_offer(skill_name="Quantum Cooking", student_name="Priya")
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Quantum Cooking")
        self.assertContains(response, "Priya")
        self.assertNotContains(response, "No skills have been offered yet")
        self.assertEqual(response.context["offer_count"], 1)

    def test_only_three_newest_are_shown_but_count_is_total(self):
        for number in range(5):
            make_offer(skill_name=f"Skill number {number}")
        response = self.client.get(reverse("home"))
        self.assertEqual(len(response.context["recent_offers"]), 3)
        self.assertEqual(response.context["offer_count"], 5)
        self.assertContains(response, "See all 5 skills")
        self.assertContains(response, "Skill number 4")       # newest is shown
        self.assertNotContains(response, "Skill number 0")    # oldest is not


class DynamicSkillsPageTests(TestCase):
    def test_empty_state(self):
        response = self.client.get(reverse("skills"))
        self.assertContains(response, "No skills have been listed yet")

    def test_description_is_shown(self):
        make_offer(skill_name="Acoustic Guitar", description="Open chords for beginners")
        response = self.client.get(reverse("skills"))
        self.assertContains(response, "Open chords for beginners")

    def test_user_text_is_escaped(self):
        make_offer(skill_name="<script>alert(1)</script>")
        response = self.client.get(reverse("skills"))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;alert(1)&lt;/script&gt;")


class DashboardTests(TestCase):
    PW = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.ana = User.objects.create_user("ana", password=self.PW)
        self.raj = User.objects.create_user("raj", password=self.PW)
        make_offer(owner=self.ana, skill_name="Own Skill Alpha")
        make_offer(owner=self.raj, skill_name="Secret Skill Beta")
        tomorrow = timezone.localdate() + timedelta(days=1)
        for user, skill in ((self.ana, "Own Request Delta"), (self.raj, "Hidden Request Gamma")):
            category, _ = Category.objects.get_or_create(name="music")
            skill_obj, _ = Skill.objects.get_or_create(
                name=skill, defaults={"category": category}
            )
            offer, _ = SkillOffer.objects.get_or_create(
                teacher=user,
                skill=skill_obj,
                defaults={"level": "beginner", "duration_minutes": 60},
            )
            SessionRequest.objects.create(
                learner=user,
                offer=offer,
                session_date=tomorrow,
                session_time="10:00",
                mode="online",
                status="pending",
            )

    def test_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_shows_only_my_own_records(self):
        self.client.login(username="ana", password=self.PW)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Own Skill Alpha")
        self.assertContains(response, "Own Request Delta")
        self.assertNotContains(response, "Secret Skill Beta")
        self.assertNotContains(response, "Hidden Request Gamma")

    def test_empty_states(self):
        User.objects.create_user("newbie", password=self.PW)
        self.client.login(username="newbie", password=self.PW)
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "haven't offered any skills yet")
        self.assertContains(response, "haven't submitted any session requests yet")

class BookingSuggestionTests(TestCase):
    PW = "Xk9#mQ2$vL7pTz"

    def test_booking_form_lists_skills_from_database(self):
        User.objects.create_user("ana", password=self.PW)
        self.client.login(username="ana", password=self.PW)
        make_offer(skill_name="Quantum Cooking")
        response = self.client.get(reverse("session"))
        self.assertContains(response, 'id="skill-options"')
        self.assertContains(response, "Quantum Cooking")


class AdminAccessTests(TestCase):
    PW = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.student = User.objects.create_user("stu", password=self.PW)
        self.boss = User.objects.create_user("boss", password=self.PW, is_staff=True, is_superuser=True)

    def test_admin_panel_link_only_for_staff(self):
        self.client.login(username="boss", password=self.PW)
        self.assertContains(self.client.get(reverse("home")), "Admin Panel")
        self.client.logout()
        self.client.login(username="stu", password=self.PW)
        self.assertNotContains(self.client.get(reverse("home")), "Admin Panel")

    def test_logged_in_user_can_still_open_login_page_to_switch(self):
        self.client.login(username="stu", password=self.PW)
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="login_as"')

    def test_switching_from_student_to_admin_changes_the_session_user(self):
        self.client.login(username="stu", password=self.PW)
        self.client.post(reverse("login"), {"username": "boss", "password": self.PW, "login_as": "admin"})
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.boss.pk)

    def test_admin_site_is_closed_to_students(self):
        self.client.login(username="stu", password=self.PW)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)   # sent away, not shown the dashboard

    def test_admin_site_opens_for_staff(self):
        self.client.login(username="boss", password=self.PW)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_manage_dashboard_is_staff_only(self):
        response = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)

        self.client.force_login(self.boss)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 200)


class AdminConfigurationTests(TestCase):
    def test_all_peerlearn_models_are_registered_and_timestamps_are_read_only(self):
        models = (Category, Skill, SkillOffer, SessionRequest, Review, UserFile)
        for model in models:
            self.assertIn(model, admin.site._registry)

        for model, field in (
            (SkillOffer, "created_at"),
            (SessionRequest, "created_at"),
            (Review, "created_at"),
            (UserFile, "uploaded_at"),
        ):
            self.assertIn(field, admin.site._registry[model].readonly_fields)


class AdminIndexDashboardTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.staff = User.objects.create_superuser(
            "admin-index-user", "admin@example.test", self.PASSWORD
        )
        self.learner = User.objects.create_user("admin-index-learner", password=self.PASSWORD)
        category = Category.objects.create(name="Admin Index Category")
        skill = Skill.objects.create(name="Admin Index Skill", category=category)
        offer = SkillOffer.objects.create(teacher=self.staff, skill=skill)
        session_request = SessionRequest.objects.create(
            learner=self.learner,
            offer=offer,
            session_date=timezone.localdate() + timedelta(days=1),
            session_time="10:00",
            mode="online",
        )
        Review.objects.create(session_request=session_request, rating=5)
        UserFile.objects.create(
            owner=self.learner,
            file="uploads/admin-index.pdf",
            original_name="admin-index.pdf",
            file_type="PDF",
            file_size=20,
        )

    def test_dashboard_shows_module_counts_and_working_admin_links(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Welcome to PeerLearn Admin")
        self.assertContains(
            response,
            'class="peerlearn-count-value">1</strong>',
            count=6,
        )
        for label in (
            "Categories",
            "Skills",
            "Skill Offers",
            "Session Requests",
            "Reviews",
            "User Files",
            "Users and Groups",
        ):
            self.assertContains(response, label)

        routes = (
            "admin:peerlearn_category_add",
            "admin:peerlearn_category_changelist",
            "admin:peerlearn_skill_add",
            "admin:peerlearn_skill_changelist",
            "admin:peerlearn_skilloffer_add",
            "admin:peerlearn_skilloffer_changelist",
            "admin:peerlearn_sessionrequest_add",
            "admin:peerlearn_sessionrequest_changelist",
            "admin:peerlearn_review_add",
            "admin:peerlearn_review_changelist",
            "admin:peerlearn_userfile_add",
            "admin:peerlearn_userfile_changelist",
            "admin:auth_user_add",
            "admin:auth_user_changelist",
            "admin:auth_group_add",
            "admin:auth_group_changelist",
        )
        for route_name in routes:
            with self.subTest(route=route_name):
                url = reverse(route_name)
                self.assertContains(response, f'href="{url}"')
                self.assertEqual(self.client.get(url).status_code, 200)

        self.assertContains(response, "Authentication and Authorization")
        self.assertContains(response, "Browse all registered admin models")
        self.assertContains(response, "Change password")
        self.assertContains(response, "Log out")

    def test_summary_graphs_and_recent_activity_use_database_records(self):
        second_category = Category.objects.create(name="Second Admin Category")
        second_skill = Skill.objects.create(name="Second Admin Skill", category=second_category)
        second_offer = SkillOffer.objects.create(teacher=self.staff, skill=second_skill)
        second_request = SessionRequest.objects.create(
            learner=self.learner,
            offer=second_offer,
            session_date=timezone.localdate() + timedelta(days=2),
            session_time="11:00",
            mode="online",
            status="accepted",
        )

        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:index"))
        dashboard = response.context["dashboard_data"]

        self.assertEqual(
            {item["label"]: item["count"] for item in dashboard["summary_cards"]},
            {
                "Total Users": 2,
                "Total Skills": 2,
                "Total Skill Offers": 2,
                "Total Session Requests": 2,
            },
        )
        self.assertEqual(
            {item["label"]: item["count"] for item in dashboard["status_chart"]},
            {"Pending": 1, "Accepted": 1, "Declined": 0, "Completed": 0},
        )
        self.assertEqual(
            {item["label"]: item["count"] for item in dashboard["category_chart"]},
            {"Admin Index Category": 1, "Second Admin Category": 1},
        )
        self.assertEqual(len(dashboard["recent_requests"]), 2)
        self.assertEqual(
            dashboard["recent_requests"][0]["url"],
            reverse("admin:peerlearn_sessionrequest_change", args=(second_request.pk,)),
        )
        self.assertEqual(len(dashboard["recent_offers"]), 2)
        self.assertContains(response, "Session Requests by Status")
        self.assertContains(response, "Skills by Category")
        self.assertContains(response, reverse(
            "admin:peerlearn_sessionrequest_change", args=(second_request.pk,)
        ))
        self.assertContains(response, reverse(
            "admin:peerlearn_skilloffer_change", args=(second_offer.pk,)
        ))

    def test_recent_activity_is_limited_to_five_records(self):
        category = Category.objects.get(name="Admin Index Category")
        latest_request = None
        latest_offer = None
        for index in range(6):
            skill = Skill.objects.create(
                name=f"Recent Admin Skill {index}", category=category
            )
            latest_offer = SkillOffer.objects.create(teacher=self.staff, skill=skill)
            latest_request = SessionRequest.objects.create(
                learner=self.learner,
                offer=latest_offer,
                session_date=timezone.localdate() + timedelta(days=index + 1),
                session_time="12:00",
                mode="online",
            )

        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:index"))
        dashboard = response.context["dashboard_data"]

        self.assertEqual(len(dashboard["recent_requests"]), 5)
        self.assertEqual(len(dashboard["recent_offers"]), 5)
        self.assertEqual(
            dashboard["recent_requests"][0]["url"],
            reverse("admin:peerlearn_sessionrequest_change", args=(latest_request.pk,)),
        )
        self.assertEqual(
            dashboard["recent_offers"][0]["url"],
            reverse("admin:peerlearn_skilloffer_change", args=(latest_offer.pk,)),
        )

    def test_dashboard_data_respects_model_view_permissions(self):
        limited_staff = User.objects.create_user(
            "limited-dashboard-staff", password=self.PASSWORD, is_staff=True
        )
        self.client.force_login(limited_staff)
        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.status_code, 200)
        dashboard = response.context["dashboard_data"]
        self.assertEqual(dashboard["summary_cards"], [])
        self.assertEqual(dashboard["status_chart"], [])
        self.assertEqual(dashboard["category_chart"], [])
        self.assertEqual(dashboard["recent_requests"], [])
        self.assertEqual(dashboard["recent_offers"], [])


class AdminDashboardTests(TestCase):
    PASSWORD = "Xk9#mQ2$vL7pTz"

    def setUp(self):
        self.staff = User.objects.create_user(
            "dashboard-admin", password=self.PASSWORD, is_staff=True
        )
        self.learner = User.objects.create_user("dashboard-learner", password=self.PASSWORD)
        category = Category.objects.create(name="Dashboard Category")
        skill = Skill.objects.create(name="Dashboard Skill", category=category)
        offer = SkillOffer.objects.create(teacher=self.staff, skill=skill)
        session_request = SessionRequest.objects.create(
            learner=self.learner,
            offer=offer,
            session_date=timezone.localdate() + timedelta(days=1),
            session_time="10:00",
            mode="online",
            status="completed",
        )
        Review.objects.create(session_request=session_request, rating=5)
        UserFile.objects.create(
            owner=self.learner,
            file="uploads/dashboard.pdf",
            original_name="dashboard.pdf",
            file_type="PDF",
            file_size=20,
        )

    def test_dashboard_shows_counts_for_all_six_tables_and_recent_records(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            {item["label"]: item["count"] for item in response.context["counts"]},
            {
                "Categories": 1,
                "Skills": 1,
                "Skill Offers": 1,
                "Session Requests": 1,
                "Reviews": 1,
                "Uploaded Files": 1,
            },
        )
        self.assertContains(response, "Dashboard Skill")
        self.assertContains(response, "Manage Categories")
        self.assertContains(response, "Manage Uploaded Files")


class StudentGroupTests(TestCase):
    def test_students_group_is_created_after_migrations(self):
        self.assertTrue(Group.objects.filter(name="Students").exists())


# ---------------------------------------------------------------------------
# File upload and download
# ---------------------------------------------------------------------------
PASSWORD = "Xk9#mQ2$vL7pTz"


class FileTestCase(TestCase):
    """Base class. Uses a temporary MEDIA_ROOT, so tests never touch your real media folder."""

    def setUp(self):
        self.media_dir = tempfile.mkdtemp()
        media_override = override_settings(MEDIA_ROOT=self.media_dir)
        media_override.enable()
        self.addCleanup(media_override.disable)
        self.addCleanup(shutil.rmtree, self.media_dir, True)

        self.ana = User.objects.create_user("ana", password=PASSWORD)
        self.raj = User.objects.create_user("raj", password=PASSWORD)
        self.boss = User.objects.create_user("boss", password=PASSWORD, is_staff=True)

    def upload(self, name, content):
        """Post one file to the upload page and follow the redirect (so messages are visible)."""
        return self.client.post(
            reverse("files"), {"file": SimpleUploadedFile(name, content)}, follow=True
        )

    def make_session_request(self, learner, offer=None):
        if offer is None:
            offer = make_offer(owner=self.boss, skill_name="File Link Skill")
        return SessionRequest.objects.create(
            learner=learner,
            offer=offer,
            session_date=timezone.localdate() + timedelta(days=1),
            session_time="10:00",
            mode="online",
        )


class FileUploadTests(FileTestCase):
    def test_files_page_requires_login(self):
        response = self.client.get(reverse("files"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.client.post(reverse("files"), {"file": SimpleUploadedFile("a.pdf", b"%PDF-1.4 x")})
        self.assertEqual(UserFile.objects.count(), 0)

    def test_upload_saves_file_and_details(self):
        self.client.login(username="ana", password=PASSWORD)
        content = b"%PDF-1.4 hello"
        response = self.upload("report.pdf", content)
        self.assertContains(response, "uploaded successfully")

        item = UserFile.objects.get()
        self.assertEqual(item.owner, self.ana)
        self.assertEqual(item.original_name, "report.pdf")
        self.assertEqual(item.file_type, "PDF")
        self.assertEqual(item.file_size, len(content))
        self.assertTrue(os.path.exists(item.file.path))
        self.assertTrue(item.file.name.startswith(f"uploads/user_{self.ana.id}/"))
        self.assertNotIn("report", item.file.name)          # stored under a random name

    def test_all_allowed_types_are_accepted(self):
        self.client.login(username="ana", password=PASSWORD)
        samples = {
            "a.pdf": b"%PDF-1.7 x",
            "b.docx": b"PK\x03\x04 data",
            "c.xlsx": b"PK\x03\x04 data",
            "d.csv": b"name,age\nAna,20\n",
            "e.jpg": b"\xff\xd8\xff\xe0 data",
            "f.png": b"\x89PNG\r\n\x1a\n data",
        }
        for name, content in samples.items():
            self.upload(name, content)
        self.assertEqual(UserFile.objects.count(), len(samples))

    def test_disallowed_type_is_rejected(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.upload("program.exe", b"MZ fake program")
        self.assertContains(response, "This file type is not allowed")
        self.assertEqual(UserFile.objects.count(), 0)

    def test_file_content_must_match_its_extension(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.upload("fake.pdf", b"this is plain text, not a pdf")
        self.assertContains(response, "does not match")
        self.assertEqual(UserFile.objects.count(), 0)

    @override_settings(MAX_UPLOAD_SIZE=1024 * 1024)
    def test_too_large_file_is_rejected(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.upload("big.pdf", b"%PDF-" + b"x" * (1024 * 1024))
        self.assertContains(response, "too large")
        self.assertEqual(UserFile.objects.count(), 0)

    def test_empty_file_and_missing_file_are_rejected(self):
        self.client.login(username="ana", password=PASSWORD)
        self.upload("empty.pdf", b"")
        response = self.client.post(reverse("files"), {}, follow=True)
        self.assertContains(response, "Please choose a file")
        self.assertEqual(UserFile.objects.count(), 0)

    def test_table_shows_only_my_files(self):
        UserFile.objects.create(owner=self.raj, file="uploads/x.pdf", original_name="secret.pdf",
                                file_type="PDF", file_size=10)
        self.client.login(username="ana", password=PASSWORD)
        self.upload("mine.pdf", b"%PDF-1.4 x")
        response = self.client.get(reverse("files"))
        self.assertContains(response, "mine.pdf")
        self.assertNotContains(response, "secret.pdf")

    def test_empty_state(self):
        self.client.login(username="ana", password=PASSWORD)
        response = self.client.get(reverse("files"))
        self.assertContains(response, "No files or shared session materials are available yet")

    def test_upload_can_link_only_to_the_users_own_session_request(self):
        self.client.login(username="ana", password=PASSWORD)
        own_request = self.make_session_request(self.ana)
        response = self.client.post(
            reverse("files"),
            {
                "file": SimpleUploadedFile("linked.pdf", b"%PDF-1.4 linked"),
                "session_request": own_request.pk,
            },
            follow=True,
        )
        self.assertContains(response, "uploaded successfully")
        self.assertEqual(UserFile.objects.get().session_request, own_request)

        other_request = self.make_session_request(self.raj)
        response = self.client.post(
            reverse("files"),
            {
                "file": SimpleUploadedFile("not-linked.pdf", b"%PDF-1.4 rejected"),
                "session_request": other_request.pk,
            },
            follow=True,
        )
        self.assertContains(response, "Choose a session request you participate in.")
        self.assertEqual(UserFile.objects.count(), 1)

    def test_teacher_can_upload_and_learner_can_download_session_material(self):
        offer = make_offer(owner=self.raj, skill_name="Teacher Shared Material")
        session_request = self.make_session_request(self.ana, offer=offer)
        self.client.login(username="raj", password=PASSWORD)

        response = self.client.post(
            reverse("files"),
            {
                "file": SimpleUploadedFile("syllabus.pdf", b"%PDF-1.4 syllabus"),
                "session_request": session_request.pk,
            },
            follow=True,
        )

        self.assertContains(response, "uploaded successfully")
        shared_file = UserFile.objects.get()
        self.assertEqual(shared_file.owner, self.raj)
        self.assertEqual(shared_file.session_request, session_request)
        self.assertContains(
            self.client.get(reverse("incoming_session_requests")),
            "syllabus.pdf",
        )

        self.client.logout()
        self.client.login(username="ana", password=PASSWORD)
        self.assertContains(self.client.get(reverse("files")), "syllabus.pdf")
        self.assertContains(
            self.client.get(reverse("my_session_requests")),
            "syllabus.pdf",
        )
        download = self.client.get(reverse("file_download", args=[shared_file.pk]))
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), b"%PDF-1.4 syllabus")

    def test_upload_rejects_a_session_request_user_does_not_participate_in(self):
        unrelated_user = User.objects.create_user("unrelated", password=PASSWORD)
        unrelated_offer = make_offer(
            owner=self.boss,
            skill_name="Unrelated Shared Material",
        )
        unrelated_request = self.make_session_request(
            unrelated_user,
            offer=unrelated_offer,
        )
        self.client.login(username="ana", password=PASSWORD)

        response = self.client.post(
            reverse("files"),
            {
                "file": SimpleUploadedFile("notes.pdf", b"%PDF-1.4 notes"),
                "session_request": unrelated_request.pk,
            },
            follow=True,
        )

        self.assertContains(response, "Choose a session request you participate in.")
        self.assertFalse(UserFile.objects.exists())


class FileDownloadTests(FileTestCase):
    CONTENT = b"%PDF-1.4 download me"

    def setUp(self):
        super().setUp()
        self.client.login(username="ana", password=PASSWORD)
        self.upload("report.pdf", self.CONTENT)
        self.item = UserFile.objects.get()
        self.url = reverse("file_download", args=[self.item.pk])

    def test_owner_can_download(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), self.CONTENT)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("report.pdf", response["Content-Disposition"])

    def test_other_student_cannot_download(self):
        self.client.logout()
        self.client.login(username="raj", password=PASSWORD)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_related_teacher_can_download_but_not_edit_learner_attachment(self):
        offer = make_offer(owner=self.raj, skill_name="Shared Download Material")
        session_request = self.make_session_request(self.ana, offer=offer)
        self.item.session_request = session_request
        self.item.save(update_fields=["session_request"])
        self.client.logout()
        self.client.login(username="raj", password=PASSWORD)

        download = self.client.get(self.url)

        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), self.CONTENT)
        self.assertContains(self.client.get(reverse("files")), "report.pdf")
        self.assertEqual(
            self.client.get(reverse("file_edit", args=[self.item.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("file_delete", args=[self.item.pk])).status_code,
            404,
        )

    def test_staff_can_download(self):
        self.client.logout()
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_anonymous_user_is_sent_to_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_unknown_file_gives_404(self):
        self.assertEqual(self.client.get(reverse("file_download", args=[99999])).status_code, 404)

    def test_missing_file_on_disk_shows_error_message(self):
        os.remove(self.item.file.path)
        response = self.client.get(self.url, follow=True)
        self.assertContains(response, "missing from the server")

    def test_uploaded_files_have_no_public_url(self):
        # Files are only reachable through the download view, never through /media/...
        response = self.client.get("/media/" + self.item.file.name)
        self.assertEqual(response.status_code, 404)


class FileCrudTests(FileTestCase):
    CONTENT = b"%PDF-1.4 editable file"

    def setUp(self):
        super().setUp()
        self.client.login(username="ana", password=PASSWORD)
        self.upload("report.pdf", self.CONTENT)
        self.item = UserFile.objects.get()

    def test_owner_can_rename_file_and_link_owned_session_request(self):
        own_request = self.make_session_request(self.ana)
        stored_name = self.item.file.name
        response = self.client.post(
            reverse("file_edit", args=[self.item.pk]),
            {
                "original_name": "renamed.pdf",
                "session_request": own_request.pk,
            },
            follow=True,
        )
        self.assertContains(response, "File details updated.")
        self.item.refresh_from_db()
        self.assertEqual(self.item.original_name, "renamed.pdf")
        self.assertEqual(self.item.session_request, own_request)
        self.assertEqual(self.item.file.name, stored_name)
        self.assertTrue(os.path.exists(self.item.file.path))

    def test_owner_cannot_link_another_users_session_request(self):
        other_request = self.make_session_request(self.raj)
        response = self.client.post(
            reverse("file_edit", args=[self.item.pk]),
            {
                "original_name": "report.pdf",
                "session_request": other_request.pk,
            },
            follow=True,
        )
        self.assertContains(response, "involving this file&#x27;s user")
        self.item.refresh_from_db()
        self.assertIsNone(self.item.session_request)

    def test_student_cannot_edit_or_delete_another_users_file(self):
        self.client.logout()
        self.client.login(username="raj", password=PASSWORD)

        self.assertEqual(
            self.client.get(reverse("file_edit", args=[self.item.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(reverse("file_delete", args=[self.item.pk])).status_code,
            404,
        )
        self.assertTrue(UserFile.objects.filter(pk=self.item.pk).exists())
        self.assertTrue(os.path.exists(self.item.file.path))

    def test_staff_can_view_edit_delete_and_download_another_users_file(self):
        own_request = self.make_session_request(self.ana)
        staff_request = self.make_session_request(self.boss)
        self.item.session_request = own_request
        self.item.save(update_fields=["session_request"])
        self.client.logout()
        self.client.login(username="boss", password=PASSWORD)

        response = self.client.get(reverse("files"))
        self.assertContains(response, "Manage Files")
        self.assertContains(response, self.item.original_name)
        self.assertContains(response, self.ana.username)
        self.assertEqual(
            self.client.get(reverse("file_download", args=[self.item.pk])).status_code,
            200,
        )

        response = self.client.post(
            reverse("file_edit", args=[self.item.pk]),
            {
                "original_name": "staff-renamed.pdf",
                "session_request": staff_request.pk,
            },
            follow=True,
        )
        self.assertContains(response, "involving this file&#x27;s user")

        response = self.client.post(
            reverse("file_edit", args=[self.item.pk]),
            {
                "original_name": "staff-renamed.pdf",
                "session_request": own_request.pk,
            },
            follow=True,
        )
        self.assertContains(response, "File details updated.")
        self.item.refresh_from_db()
        self.assertEqual(self.item.owner, self.ana)
        self.assertEqual(self.item.original_name, "staff-renamed.pdf")
        self.assertEqual(self.item.session_request, own_request)

        response = self.client.post(
            reverse("file_delete", args=[self.item.pk]),
            follow=True,
        )
        self.assertContains(response, "File deleted.")
        self.assertFalse(UserFile.objects.filter(pk=self.item.pk).exists())
        self.assertFalse(os.path.exists(self.item.file.path))

    def test_delete_requires_confirmation_and_removes_record_and_physical_file(self):
        file_path = self.item.file.path
        response = self.client.get(reverse("file_delete", args=[self.item.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(UserFile.objects.filter(pk=self.item.pk).exists())
        self.assertTrue(os.path.exists(file_path))

        response = self.client.post(
            reverse("file_delete", args=[self.item.pk]),
            follow=True,
        )
        self.assertContains(response, "File deleted.")
        self.assertFalse(UserFile.objects.filter(pk=self.item.pk).exists())
        self.assertFalse(os.path.exists(file_path))

    def test_delete_preserves_physical_file_when_another_record_references_it(self):
        second_record = UserFile.objects.create(
            owner=self.raj,
            file=self.item.file.name,
            original_name="shared-copy.pdf",
            file_type="PDF",
            file_size=self.item.file_size,
        )
        file_path = self.item.file.path

        response = self.client.post(
            reverse("file_delete", args=[self.item.pk]),
            follow=True,
        )
        self.assertContains(response, "File deleted.")
        self.assertFalse(UserFile.objects.filter(pk=self.item.pk).exists())
        self.assertTrue(UserFile.objects.filter(pk=second_record.pk).exists())
        self.assertTrue(os.path.exists(file_path))

    def test_rename_rejects_paths_and_changed_file_types(self):
        response = self.client.post(
            reverse("file_edit", args=[self.item.pk]),
            {"original_name": "../unsafe.pdf", "session_request": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a file name, not a file path.")

        response = self.client.post(
            reverse("file_edit", args=[self.item.pk]),
            {"original_name": "renamed.png", "session_request": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "existing type when changing its name")
        self.item.refresh_from_db()
        self.assertEqual(self.item.original_name, "report.pdf")


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
class SessionTrackingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("ana", password=PASSWORD, first_name="Ana", last_name="Rao")
        self.client.login(username="ana", password=PASSWORD)

    def test_recent_pages_and_page_count_are_stored_in_the_session(self):
        self.client.get(reverse("skills"))
        self.client.get(reverse("home"))
        session = self.client.session
        self.assertEqual([e["name"] for e in session["recent_pages"]], ["home", "skills"])
        self.assertEqual(session["page_views"], 2)

    def test_same_page_twice_is_not_duplicated(self):
        self.client.get(reverse("skills"))
        self.client.get(reverse("skills"))
        self.assertEqual(len(self.client.session["recent_pages"]), 1)

    def test_only_the_last_five_pages_are_kept(self):
        for _ in range(4):
            self.client.get(reverse("home"))
            self.client.get(reverse("skills"))
        self.assertEqual(len(self.client.session["recent_pages"]), 5)

    def test_untracked_pages_are_not_recorded(self):
        self.client.get(reverse("login"))
        self.assertNotIn("recent_pages", self.client.session)

    def test_anonymous_visits_are_not_recorded_in_a_session(self):
        self.client.logout()
        self.client.get(reverse("home"))
        self.assertNotIn("recent_pages", self.client.session)

    def test_dashboard_shows_name_and_session_information(self):
        self.client.get(reverse("skills"))
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Ana Rao")
        self.assertContains(response, "Pages viewed in this session")
        self.assertContains(response, "Recently visited pages")
        self.assertContains(response, f"{settings.SESSION_COOKIE_AGE // 60} minutes")

    def test_logout_clears_session_data(self):
        self.client.get(reverse("skills"))
        self.client.post(reverse("logout"))
        session = self.client.session
        self.assertNotIn("recent_pages", session)
        self.assertNotIn("_auth_user_id", session)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_expired_session_logs_the_user_out(self):
        Session.objects.all().delete()            # what happens on the server when a session expires
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_session_settings(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)       # inactivity timer
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)

    def test_session_cookie_is_http_only_and_ends_with_the_browser(self):
        self.client.logout()
        response = self.client.post(reverse("login"), {"username": "ana", "password": PASSWORD})
        cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["max-age"], "")     # no max-age = deleted when the browser closes


# ---------------------------------------------------------------------------
# Cookies
# ---------------------------------------------------------------------------
class CookieTests(TestCase):
    def test_visit_cookies_are_set_with_safe_options(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.cookies[LAST_PAGE_COOKIE].value, "home")
        for name in (LAST_PAGE_COOKIE, LAST_VISIT_COOKIE):
            cookie = response.cookies[name]
            self.assertEqual(cookie["max-age"], COOKIE_MAX_AGE)     # expires after 30 days
            self.assertTrue(cookie["httponly"])
            self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(response.cookies[VISIT_ACTIVE_COOKIE]["max-age"], "")   # session-only

    def test_untracked_pages_do_not_set_visit_cookies(self):
        response = self.client.get(reverse("login"))
        self.assertNotIn(LAST_PAGE_COOKIE, response.cookies)

    def test_no_password_is_ever_stored_in_a_cookie(self):
        User.objects.create_user("ana", password=PASSWORD)
        self.client.post(reverse("login"), {"username": "ana", "password": PASSWORD})
        self.client.get(reverse("home"))
        for morsel in self.client.cookies.values():
            self.assertNotIn(PASSWORD, morsel.value)

    def test_welcome_back_for_a_returning_visitor(self):
        self.client.cookies[LAST_PAGE_COOKIE] = "skills"
        self.client.cookies[LAST_VISIT_COOKIE] = str(int(time.time()) - 3600)
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["welcome_back"]["name"], "skills")
        self.assertContains(response, "Welcome back")

    def test_no_welcome_back_on_a_first_visit(self):
        response = self.client.get(reverse("home"))
        self.assertIsNone(response.context["welcome_back"])
        self.assertNotContains(response, "Welcome back")

    def test_no_welcome_back_while_the_browser_visit_is_still_active(self):
        self.client.cookies[LAST_PAGE_COOKIE] = "skills"
        self.client.cookies[LAST_VISIT_COOKIE] = str(int(time.time()) - 3600)
        self.client.cookies[VISIT_ACTIVE_COOKIE] = "1"
        self.assertIsNone(self.client.get(reverse("home")).context["welcome_back"])

    def test_tampered_cookie_values_are_ignored(self):
        self.client.cookies[LAST_PAGE_COOKIE] = "not_a_real_page"
        self.client.cookies[LAST_VISIT_COOKIE] = "abc"
        self.assertIsNone(self.client.get(reverse("home")).context["welcome_back"])

        client_two = self.client_class()
        client_two.cookies[LAST_PAGE_COOKIE] = "skills"
        client_two.cookies[LAST_VISIT_COOKIE] = "9" * 30          # impossible date
        self.assertIsNone(client_two.get(reverse("home")).context["welcome_back"])
