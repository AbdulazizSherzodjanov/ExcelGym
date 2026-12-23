from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile, UserStreak


@receiver(post_save, sender=get_user_model())
def create_learning_records(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)
        UserStreak.objects.get_or_create(user=instance)
