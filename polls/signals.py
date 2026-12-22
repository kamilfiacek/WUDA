import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Question
from .telemetry import questions_created_counter

logger = logging.getLogger(__name__)


@receiver(post_save, sender=Question)
def count_created_questions(sender, instance, created, **kwargs):
    if created:
        questions_created_counter.add(1)
        logger.info(
            "New poll question created",
            extra={"poll.question_id": instance.pk},
        )
