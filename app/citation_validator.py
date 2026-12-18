
# app/citation_validator.py

import re


class CitationValidationError(Exception):
    pass


def validate_agent_citations(
    answer: str,
    allowed_source_ids: set[str],
) -> set[str]:
    """
    Verify that an evidence-based answer contains
    citations and all cited IDs were provided.
    """

    # Extract bracketed chunk IDs.
    cited_ids = set(
        re.findall(r"\[([A-Za-z0-9_:.-]+)\]", answer)
    )

    if not cited_ids:
        raise CitationValidationError(
            "Answer contains no citations."
        )

    unknown_ids = cited_ids - allowed_source_ids

    if unknown_ids:
        raise CitationValidationError(
            f"Unknown citation IDs: {sorted(unknown_ids)}"
        )

    return cited_ids
