"""Local extractive text analysis tool. No external API calls are made."""

import re
from collections import Counter

from pydantic import BaseModel, Field

from app.tools.base import ToolError, ToolExecutionResult

MAX_KEY_POINTS = 4
MAX_TERMS = 8
MAX_POINT_LENGTH = 240
MAX_TERM_LENGTH = 280


class TextAnalyzerArgs(BaseModel):
    text: str = Field(
        ...,
        min_length=10,
        max_length=20000,
        description="The text to analyze locally. Returns word and sentence counts, important terms and key points.",
    )


class TextAnalysisError(ToolError):
    """Raised when the supplied text cannot be analyzed."""


# Common English stop words excluded from important-term extraction.
STOPWORDS: frozenset[str] = frozenset(
    """
    a about above after again against all also am an and any are aren't as at be because been before being
    below between both but by can cannot could couldn't did didn't do does doesn't doing don't down during
    each few for from further had hadn't has hasn't have haven't having he he'd he'll he's her here here's
    hers herself him himself his how how's i i'd i'll i'm i've if in into is isn't it it's its itself let's
    me more most mustn't my myself no nor not of off on once only or other ought our ours ourselves out over
    own same shan't she she'd she'll she's should shouldn't so some such than that that's the their theirs
    them themselves then there there's these they they'd they'll they're they've this those through to too
    under until up very was wasn't we we'd we'll we're we've were weren't what what's when when's where
    where's which while who who's whom why why's with won't would wouldn't you you'd you'll you're you've
    your yours yourself yourselves will can just may might must shall using used use one two three
    """.split()
)

_WORD_PATTERN = re.compile(r"[A-Za-z0-9]+(?:['\u2019-][A-Za-z0-9]+)*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def _meaningful_tokens(words: list[str]) -> list[str]:
    return [
        token
        for token in (word.lower().strip("'\u2019-") for word in words)
        if len(token) > 2 and token not in STOPWORDS and not token.isdigit()
    ]


def _trim_sentence(sentence: str, limit: int = MAX_POINT_LENGTH) -> str:
    cleaned = " ".join(sentence.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "\u2026"


def _extract_key_points(sentences: list[str], frequencies: Counter[str]) -> list[str]:
    """Pick the highest-scoring sentences, then restore their original order."""
    scored: list[tuple[float, int, str]] = []
    for index, sentence in enumerate(sentences):
        tokens = _meaningful_tokens(_WORD_PATTERN.findall(sentence))
        if not tokens:
            score = 0.0
        else:
            # Sum of term frequencies, normalized so long sentences do not dominate.
            score = sum(frequencies[token] for token in tokens) / (len(tokens) ** 0.65)
        scored.append((score, index, sentence))

    ranked = sorted(scored, key=lambda item: (-item[0], item[1]))[:MAX_KEY_POINTS]
    selected = sorted(ranked, key=lambda item: item[1])
    return [_trim_sentence(sentence) for _, _, sentence in selected]


def analyze_text(text: str) -> ToolExecutionResult:
    """Analyze a block of text locally and return statistics, terms and key points."""
    if not isinstance(text, str) or not text.strip():
        raise TextAnalysisError("No text was provided to analyze.")

    words = _WORD_PATTERN.findall(text)
    if not words:
        raise TextAnalysisError("The text does not contain any words to analyze.")

    raw_sentences = [part.strip() for part in _SENTENCE_SPLIT.split(text.strip()) if part.strip()]
    sentences = raw_sentences or [" ".join(text.split())]

    meaningful = _meaningful_tokens(words)
    frequencies: Counter[str] = Counter(meaningful)
    important_terms = frequencies.most_common(MAX_TERMS)
    key_points = _extract_key_points(sentences, frequencies)

    word_count = len(words)
    sentence_count = len(sentences)
    character_count = len(text.strip())

    output_lines = [
        "Local text analysis (computed without external APIs)",
        f"- Words: {word_count}",
        f"- Sentences: {sentence_count}",
        f"- Characters: {character_count}",
    ]
    if important_terms:
        terms_text = ", ".join(f"{term} ({count})" for term, count in important_terms)
        output_lines.append(f"- Important terms: {terms_text}")
    else:
        output_lines.append("- Important terms: none identified")
    output_lines.append("- Key points:")
    for index, point in enumerate(key_points, start=1):
        output_lines.append(f"  {index}. {point}")

    summary = f"{word_count} words, {sentence_count} sentences, {len(key_points)} key points extracted."
    return ToolExecutionResult(
        output="\n".join(output_lines),
        summary=summary,
        metadata={
            "word_count": word_count,
            "sentence_count": sentence_count,
            "character_count": character_count,
            "important_terms": [{"term": term, "count": count} for term, count in important_terms],
            "key_points": key_points,
        },
    )
