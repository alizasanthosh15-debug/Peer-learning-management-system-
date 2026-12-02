from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from peerlearn.models import Category, Review, SessionRequest, Skill, SkillOffer, UserFile


class Command(BaseCommand):
    help = "Creates synthetic PeerLearn demo data only."

    def handle(self, *args, **options):
        password = "PeerLearn123!"
        admin, _ = User.objects.get_or_create(
            username="admin",
            defaults={"is_staff": True, "is_superuser": True, "email": "admin@peerlearn.test"},
        )
        admin.is_staff = True
        admin.is_superuser = True
        admin.set_password(password)
        admin.save()

        students = []
        for index in range(1, 9):
            user, _ = User.objects.get_or_create(
                username=f"student{index}",
                defaults={"email": f"student{index}@peerlearn.test"},
            )
            user.is_staff = False
            user.set_password(password)
            user.save()
            students.append(user)

        category_names = [
            "Programming", "Languages", "Music", "Design", "Mathematics",
        ]
        categories = {}
        for name in category_names:
            categories[name], _ = Category.objects.get_or_create(name=name)

        skill_specs = [
            ("Python", "Programming"), ("JavaScript", "Programming"), ("SQL", "Programming"),
            ("Spanish", "Languages"), ("French", "Languages"),
            ("Guitar", "Music"), ("Piano", "Music"),
            ("UI/UX Design", "Design"), ("Figma", "Design"),
            ("Calculus", "Mathematics"), ("Statistics", "Mathematics"),
            ("Photography", "Design"),
        ]
        skills = []
        for name, category_name in skill_specs:
            skill, _ = Skill.objects.get_or_create(
                name=name, defaults={"category": categories[category_name]}
            )
            skills.append(skill)

        offers = []
        levels = ["beginner", "intermediate", "advanced", "all"]
        durations = [30, 45, 60, 90]
        for index in range(15):
            skill = skills[index % len(skills)]
            teacher = students[index % len(students)]
            offer, _ = SkillOffer.objects.get_or_create(
                teacher=teacher,
                skill=skill,
                defaults={
                    "level": levels[index % len(levels)],
                    "duration_minutes": durations[index % len(durations)],
                    "description": f"Synthetic {skill.name} lesson.",
                },
            )
            offers.append(offer)

        today = timezone.localdate()
        statuses = ["pending", "accepted", "declined", "completed", "cancelled"]
        modes = ["online", "in_person"]
        requests = []
        for index in range(20):
            offer = offers[index % len(offers)]
            learner = students[(index + 1) % len(students)]
            if learner.id == offer.teacher_id:
                learner = students[(index + 2) % len(students)]
            status = statuses[index % len(statuses)]
            request, _ = SessionRequest.objects.get_or_create(
                learner=learner,
                offer=offer,
                session_date=today + timedelta(days=index + 1),
                session_time="10:30",
                defaults={
                    "mode": modes[index % len(modes)],
                    "status": status,
                    "message": f"Synthetic session request {index + 1}.",
                },
            )
            requests.append(request)

        review_count = 0
        for index, request in enumerate(requests):
            if request.status == "completed":
                _, created = Review.objects.get_or_create(
                    session_request=request,
                    defaults={"rating": (index % 5) + 1, "comment": "Synthetic review."},
                )
                review_count += int(created)

        self.stdout.write(self.style.SUCCESS(
            "Synthetic demo data: 1 admin, 8 students, 5 categories, 12 skills, "
            "15 offers, 20 requests, "
            f"{review_count} reviews."
        ))
        self.stdout.write("Admin: admin / PeerLearn123!")
        for index in range(1, 9):
            self.stdout.write(f"Student: student{index} / PeerLearn123!")
