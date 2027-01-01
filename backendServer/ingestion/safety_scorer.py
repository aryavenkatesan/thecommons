import logging
import os

from django.conf import settings
from google import genai

from ingestion.health import note_ai_result
from ingestion.models import StagedEvent
from ingestion.standardizer import generate_json

logger = logging.getLogger(__name__)

SAFETY_SCORE_THRESHOLD = float(os.environ.get("SAFETY_SCORE_THRESHOLD", "0.3"))

SAFETY_PROMPT = """You are a content moderator for The Commons, a local community events platform
serving small towns in North Carolina. Your job is to evaluate whether an event is problematic.

Score the following event on a scale of 0.0 to 1.0, where:
  0.0 = completely safe, normal community event
  1.0 = definitely problematic (spam, scam, hate speech, explicit content, dangerous activity)

Be permissive. This is a community board — err heavily toward publishing. Only flag content that
is genuinely harmful, explicitly offensive, clearly spam/commercial-only, or likely a scam.
Do NOT flag events just because they are political, religious, niche, or unconventional.

Return a JSON object with exactly these fields:
- "score": a float between 0.0 and 1.0
- "notes": a one or two sentence explanation of your reasoning (especially if score > 0.2)

Respond with ONLY the JSON object. No markdown, no backticks, no explanation.

Event title: {title}
Event description: {description}
Event location: {location}
"""


def score_event(staged: StagedEvent, prompt_suffix: str = "") -> tuple[float, str]:
    """Call Gemini to score a StagedEvent for problematic content. Returns (score, notes)."""
    client = genai.Client(api_key=settings.GEMINI_API_KEY)

    prompt = SAFETY_PROMPT.format(
        title=staged.title,
        description=staged.description[:2000],
        location=staged.location_name,
    )
    if prompt_suffix:
        prompt += f"\n\nADDITIONAL SOURCE-SPECIFIC INSTRUCTIONS:\n{prompt_suffix}\n"

    data = generate_json(client, prompt, log_label=staged.title)
    score = max(0.0, min(1.0, float(data["score"])))
    notes = data.get("notes", "")
    return score, notes


def score_all_unscored(source=None, prompt_suffix=None):
    """Score all pending StagedEvents that have not yet been safety-scored."""
    if prompt_suffix is None and source is not None:
        prompt_suffix = source.prompt_suffix
    prompt_suffix = prompt_suffix or ""

    unscored = StagedEvent.objects.filter(status="pending", safety_score__isnull=True)
    if source:
        unscored = unscored.filter(raw_event__source=source)
    count = failed = 0
    last_error = ""

    for staged in unscored:
        try:
            score, notes = score_event(staged, prompt_suffix=prompt_suffix)
            staged.safety_score = score
            staged.safety_notes = notes
            staged.save(update_fields=["safety_score", "safety_notes"])
            logger.info(f"Safety scored '{staged.title}': {score:.2f}")
            count += 1
        except Exception as e:
            logger.error(f"Failed to safety-score '{staged.title}': {e}")
            failed += 1
            last_error = str(e.__cause__ or e)

    if count or failed:
        note_ai_result("safety", failed, last_error)
    logger.info(f"Safety-scored {count} events")
    return count
