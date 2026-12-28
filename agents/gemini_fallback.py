import os
import logging

from google.genai import errors

logger = logging.getLogger(__name__)


def generate_with_fallback(
    client,
    primary_model,
    contents,
    config=None
):

    fallback_model = os.getenv(
        "GEMINI_FALLBACK_MODEL",
        "gemini-3.1-flash-lite"
    )

    unhealthy = {"gemini-3.8-flash", "gemini-3.7-flash", "local-feasibility-v1"}
    preferred = "gemini-3.5-flash-lite" if primary_model in unhealthy else primary_model
    models = list(dict.fromkeys([
        preferred,
        "gemini-3.5-flash-lite",
        fallback_model,
    ]))

    last_error = None

    for model in models:

        try:

            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config
            )

            print(f"Gemini model successful: {model}")

            return response

        except errors.APIError as error:

            last_error = error

            if error.code not in (
                429, 500, 502, 503, 504
            ):
                raise

            logger.warning(
                "Gemini model %s failed: %s",
                model,
                error
            )

            print(f"Gemini model unavailable: {model}")

    raise RuntimeError(
        "All configured Gemini models are unavailable."
    ) from last_error