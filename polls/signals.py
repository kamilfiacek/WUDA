import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from mysite.observability import get_questions_counter

from .models import Question

logger = logging.getLogger(__name__)


@receiver(post_save, sender=Question)
def count_created_questions(sender, instance, created, **kwargs):
    counter = get_questions_counter()

    if created:
        logger.info(
            "New poll question created",
            extra={"question_id": instance.pk},
        )

        if counter is not None:
            counter.add(1)
