from django.contrib.auth.models import Group
from django.db.models.signals import post_migrate
from django.dispatch import receiver


@receiver(post_migrate)
def create_students_group(sender, **kwargs):
    if sender.label == "peerlearn":
        Group.objects.get_or_create(name="Students")
