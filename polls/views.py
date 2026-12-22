import logging
import time

from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views import generic

from .models import Choice, Question
from .telemetry import (
    tracer,
    vote_duration_histogram,
    vote_errors_counter,
    votes_counter,
)

logger = logging.getLogger(__name__)


class IndexView(generic.ListView):
    template_name = "polls/index.html"
    context_object_name = "latest_question_list"

    def get_queryset(self):
        """
        Return the last five published questions (not including those set to be
        published in the future).
        """
        return Question.objects.filter(pub_date__lte=timezone.now()).order_by(
            "-pub_date"
        )[:5]


class DetailView(generic.DetailView):
    model = Question
    template_name = "polls/detail.html"

    def get_queryset(self):
        """
        Excludes any questions that aren't published yet.
        """
        return Question.objects.filter(pub_date__lte=timezone.now())


class ResultsView(generic.DetailView):
    model = Question
    template_name = "polls/results.html"


def vote(request, question_id):
    started = time.perf_counter()
    outcome = "error"
    try:
        question = get_object_or_404(Question, pk=question_id)
        try:
            selected_choice = question.choice_set.get(pk=request.POST["choice"])
        except (KeyError, Choice.DoesNotExist) as exc:
            error_type = (
                "missing_choice" if isinstance(exc, KeyError) else "invalid_choice"
            )
            vote_errors_counter.add(
                1, {"poll.question_id": question.id, "error.type": error_type}
            )
            logger.warning(
                "Vote rejected for question %s: %s",
                question.id,
                error_type,
                extra={"poll.question_id": question.id, "error.type": error_type},
            )
            # Redisplay the question voting form.
            return render(
                request,
                "polls/detail.html",
                {
                    "question": question,
                    "error_message": "You didn't select a choice.",
                },
            )

        with tracer.start_as_current_span("vote.save") as span:
            span.set_attribute("poll.question_id", question.id)
            span.set_attribute("poll.choice_id", selected_choice.id)
            selected_choice.votes += 1
            selected_choice.save()

        votes_counter.add(1, {"poll.question_id": question.id})
        logger.info(
            "Vote recorded for question %s (choice %s)",
            question.id,
            selected_choice.id,
            extra={
                "poll.question_id": question.id,
                "poll.choice_id": selected_choice.id,
            },
        )
        outcome = "success"

        # Always return an HttpResponseRedirect after successfully dealing
        # with POST data. This prevents data from being posted twice if a
        # user hits the Back button.
        return HttpResponseRedirect(reverse("polls:results", args=(question.id,)))
    finally:
        vote_duration_histogram.record(
            time.perf_counter() - started, {"poll.vote.outcome": outcome}
        )
