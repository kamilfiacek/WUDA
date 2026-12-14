from django.db.models.signals import post_save
from django.dispatch import receiver

from mysite.observability import get_questions_counter

from .models import Question


@receiver(post_save, sender=Question)
def count_created_questions(sender, instance, created, **kwargs):
    counter = get_questions_counter()

    if created and counter is not None:
        counter.add(1)
