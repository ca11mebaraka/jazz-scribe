"""Offline WER/CER scorer with utterance alignment and speaker attribution."""

from __future__ import annotations

from dataclasses import dataclass, field

from jazz_scribe.selftest.normalize import normalize_text, tokenize


@dataclass(frozen=True)
class ReferenceUtterance:
    id: str
    speaker: str
    text: str


@dataclass(frozen=True)
class HypothesisUtterance:
    text: str
    participant_id: str | None = None
    participant_name: str | None = None
    t_asr_first: float | None = None
    t_asr_final: float | None = None


@dataclass
class UtteranceScore:
    ref_id: str
    ref_text: str
    hyp_text: str
    wer: float
    cer: float
    aligned: bool
    attribution_ok: bool
    expected_speaker: str | None = None
    hyp_speaker: str | None = None


@dataclass
class ScoreResult:
    wer: float
    cer: float
    attribution_accuracy: float
    speaker_confusion_count: int
    utterances: list[UtteranceScore] = field(default_factory=list)
    ref_token_count: int = 0
    hyp_token_count: int = 0
    # Share of reference words whose utterance was attributed to the correct speaker.
    word_attribution_accuracy: float = 1.0
    attributed_word_count: int = 0
    total_attr_word_count: int = 0


def _levenshtein(a: list[str] | str, b: list[str] | str) -> int:
    """Classic Levenshtein distance (tokens or characters)."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def wer(ref: str, hyp: str, *, yo_to_ye: bool = True) -> float:
    r = tokenize(ref, yo_to_ye=yo_to_ye)
    h = tokenize(hyp, yo_to_ye=yo_to_ye)
    if not r:
        return 0.0 if not h else 1.0
    return _levenshtein(r, h) / len(r)


def cer(ref: str, hyp: str, *, yo_to_ye: bool = True) -> float:
    r = normalize_text(ref, yo_to_ye=yo_to_ye).replace(" ", "")
    h = normalize_text(hyp, yo_to_ye=yo_to_ye).replace(" ", "")
    if not r:
        return 0.0 if not h else 1.0
    return _levenshtein(r, h) / len(r)


def _names_match(expected: str | None, actual: str | None) -> bool:
    if expected is None:
        return True
    if actual is None:
        return False
    return normalize_text(expected) == normalize_text(actual)


def _align_hypotheses(
    refs: list[ReferenceUtterance],
    hyps: list[HypothesisUtterance],
    *,
    yo_to_ye: bool,
    positional: bool = False,
) -> list[tuple[ReferenceUtterance, HypothesisUtterance | None, bool]]:
    """Align refs to hyps.

    When ``positional`` and lengths match (offline 1:1 ASR), pair by index so
    high-WER dumps are not dropped as ``hyp=None`` (false empty_hyp). Otherwise
    greedy order-preserving match with a 0.75 WER look-ahead (live skips/extras).
    """
    if positional and len(refs) == len(hyps):
        return [(ref, hyp, True) for ref, hyp in zip(refs, hyps, strict=True)]

    pairs: list[tuple[ReferenceUtterance, HypothesisUtterance | None, bool]] = []
    j = 0
    for ref in refs:
        ref_norm = normalize_text(ref.text, yo_to_ye=yo_to_ye)
        best_j: int | None = None
        best_cost = None
        # Look ahead a few hyps for skips.
        for k in range(j, min(len(hyps), j + 4)):
            hyp_norm = normalize_text(hyps[k].text, yo_to_ye=yo_to_ye)
            cost = wer(ref_norm, hyp_norm, yo_to_ye=False)
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_j = k
        if best_j is None or best_cost is None or best_cost > 0.75:
            pairs.append((ref, None, False))
            continue
        # Consume skipped hyps as unmatched extras (ignored for ref metrics).
        j = best_j + 1
        pairs.append((ref, hyps[best_j], True))
    return pairs


def score_transcript(
    refs: list[ReferenceUtterance],
    hyps: list[HypothesisUtterance],
    *,
    speaker_map: dict[str, str] | None = None,
    yo_to_ye: bool = True,
    positional: bool | None = None,
) -> ScoreResult:
    """Score reference utterances against hypothesis transcript lines.

    Default: positional 1:1 when ``len(refs)==len(hyps)`` (offline selftest),
    else greedy live alignment. Pass ``positional=False`` to force greedy.
    """
    speaker_map = speaker_map or {}
    if positional is None:
        positional = len(refs) == len(hyps)
    pairs = _align_hypotheses(refs, hyps, yo_to_ye=yo_to_ye, positional=positional)

    utterance_scores: list[UtteranceScore] = []
    ref_token_total = 0
    hyp_token_total = 0
    edit_token_total = 0
    ref_char_total = 0
    edit_char_total = 0
    attr_ok = 0
    attr_total = 0
    confusion = 0
    word_attr_ok = 0
    word_attr_total = 0

    for ref, hyp, aligned in pairs:
        expected_name = speaker_map.get(ref.speaker)
        hyp_text = hyp.text if hyp else ""
        hyp_name = hyp.participant_name if hyp else None
        ref_toks = tokenize(ref.text, yo_to_ye=yo_to_ye)
        hyp_toks = tokenize(hyp_text, yo_to_ye=yo_to_ye) if aligned else []
        ref_chars = normalize_text(ref.text, yo_to_ye=yo_to_ye).replace(" ", "")
        hyp_chars = (
            normalize_text(hyp_text, yo_to_ye=yo_to_ye).replace(" ", "") if aligned else ""
        )
        tok_edits = _levenshtein(ref_toks, hyp_toks) if aligned else len(ref_toks)
        char_edits = _levenshtein(ref_chars, hyp_chars) if aligned else len(ref_chars)
        u_wer = (tok_edits / len(ref_toks)) if ref_toks else (0.0 if not hyp_toks else 1.0)
        u_cer = (char_edits / len(ref_chars)) if ref_chars else (0.0 if not hyp_chars else 1.0)
        if not aligned:
            u_wer = 1.0 if ref_toks else 0.0
            u_cer = 1.0 if ref_chars else 0.0
        ok_attr = bool(aligned and _names_match(expected_name, hyp_name))
        if expected_name is not None:
            attr_total += 1
            if ok_attr:
                attr_ok += 1
            elif aligned:
                confusion += 1
            # Word-level: every ref token inherits utterance attribution.
            n_words = len(ref_toks)
            word_attr_total += n_words
            if ok_attr:
                word_attr_ok += n_words
        utterance_scores.append(
            UtteranceScore(
                ref_id=ref.id,
                ref_text=ref.text,
                hyp_text=hyp_text,
                wer=u_wer,
                cer=u_cer,
                aligned=aligned,
                attribution_ok=ok_attr if expected_name is not None else True,
                expected_speaker=expected_name,
                hyp_speaker=hyp_name,
            )
        )
        ref_token_total += len(ref_toks)
        hyp_token_total += len(hyp_toks)
        edit_token_total += tok_edits if aligned else len(ref_toks)
        ref_char_total += len(ref_chars)
        edit_char_total += char_edits if aligned else len(ref_chars)

    # True micro-average: sum(edits) / sum(ref lengths), not concat Levenshtein.
    micro_wer = edit_token_total / ref_token_total if ref_token_total else 0.0
    micro_cer = edit_char_total / ref_char_total if ref_char_total else 0.0
    attribution = (attr_ok / attr_total) if attr_total else 1.0
    word_attribution = (word_attr_ok / word_attr_total) if word_attr_total else 1.0

    return ScoreResult(
        wer=micro_wer,
        cer=micro_cer,
        attribution_accuracy=attribution,
        speaker_confusion_count=confusion,
        utterances=utterance_scores,
        ref_token_count=ref_token_total,
        hyp_token_count=hyp_token_total,
        word_attribution_accuracy=word_attribution,
        attributed_word_count=word_attr_ok,
        total_attr_word_count=word_attr_total,
    )
