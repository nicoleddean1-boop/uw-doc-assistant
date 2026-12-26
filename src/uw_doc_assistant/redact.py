"""Phase 3: remove personal identifiers with Microsoft Presidio before any text reaches an LLM.

Kept on purpose (needed for underwriting, and not identifying on their own): conditions,
medications, measurements, smoking status, and clinical dates (exam, report, diagnosis years).
Removed: names (patient and clinicians), clinic names, addresses, postcodes, phone numbers,
record and policy numbers, and the date of birth. See docs/redaction.md for the reasoning.

Presidio = an analyzer (spaCy NER + regex recognizers find PII spans) and an anonymizer (replaces
each span with a typed placeholder such as <PERSON>).
"""

from __future__ import annotations

import re
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from pydantic import BaseModel

from uw_doc_assistant.ingest import Document
from uw_doc_assistant.synth.vocab import CONDITIONS, FREQ_TEXT

# Entities we redact. DATE_TIME is deliberately NOT here: clinical dates must survive.
ENTITIES = [
    "PERSON",
    "LOCATION",
    "PHONE_NUMBER",
    "EMAIL_ADDRESS",
    "US_SSN",
    "UK_NHS",
    "IBAN_CODE",
    "CREDIT_CARD",
    "MRN",
    "POLICY_NUMBER",
    "STREET_ADDRESS",
    "POSTCODE",
    "DATE_OF_BIRTH",
    "CLINIC",
]

_MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
_MONTH_WORD = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sep(?:t|tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b"
)
_DATE = (
    r"(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2} (?:" + _MONTHS + r")[a-z]* \d{4}"
    r"|[A-Z][a-z]+ \d{1,2}, \d{4})"
)
_UK_POSTCODE = r"\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b"
_CAP = r"(?!(?:Suite|Apt)\b)[A-Z][a-z]{2,}(?:-[A-Z][a-z]+)?"
_STREET = (
    rf"(?:(?:Flat|Studio) \d+[a-zA-Z]?, {_CAP}(?: {_CAP}){{0,3}}"
    rf"|(?<![/\-\d])\b\d{{1,5}}[a-z]? (?!{_MONTH_WORD}){_CAP}(?: {_CAP}){{0,3}}"
    rf"(?: (?:Suite|Apt\.) \d+)?)"
    rf"(?:, {_CAP}(?: {_CAP}){{0,2}}){{0,2}}"
    rf"(?:, (?:{_UK_POSTCODE[2:-2]}|[A-Z]{{2}} \d{{5}}))?"
)


class LongPhoneRecognizer(PatternRecognizer):
    """Phone numbers in many national formats; require 10+ digits so doses/BP/dates never match."""

    def validate_result(self, pattern_text: str) -> bool:
        return len(re.sub(r"\D", "", pattern_text.split("x")[0])) >= 10


CASE_SENSITIVE = re.DOTALL | re.MULTILINE  # Presidio's default adds IGNORECASE; we must not


def custom_recognizers() -> list[PatternRecognizer]:
    recs = [
        PatternRecognizer("MRN", patterns=[Pattern("mrn", r"\bMRN ?\d{6,10}\b", 0.9)]),
        PatternRecognizer(
            "POLICY_NUMBER", patterns=[Pattern("policy", r"\bPOL-\d{6}-[A-Z]\b", 0.9)]
        ),
        PatternRecognizer(
            "POSTCODE",
            patterns=[
                Pattern("uk", _UK_POSTCODE, 0.6),
                Pattern("us_state_zip", r"\b[A-Z]{2} \d{5}(?:-\d{4})?\b", 0.6),
            ],
        ),
        PatternRecognizer(
            "STREET_ADDRESS",
            patterns=[
                Pattern("street", _STREET, 0.7),
                Pattern(
                    "military",
                    r"\b(?:PSC|Unit|USNS|USNV|USS|USCGC) \d{3,5},? Box \d{3,5}"
                    r"(?:, (?:DPO|FPO|APO) [A-Z]{2} \d{5})?",
                    0.8,
                ),
                # Everything after an "Address" label on the same line, whatever OCR did to it
                # (added after a live test leaked "010 <PERSON> Union Apt. 333" from a scan).
                Pattern(
                    "after_address_label",
                    r"(?:(?<=Address )|(?<=Address: )|(?<=Address:)|(?<=Address\t))"
                    r"(?=\S)[^\n|]+?(?=\.\s*Tel\b|\s*\||\s*$)",
                    0.85,
                ),
            ],
        ),
        PatternRecognizer(
            "DATE_OF_BIRTH",
            patterns=[
                Pattern(
                    "dob_after_label",
                    rf"(?:(?<=DOB )|(?<=DOB: )|(?<=Date of birth )|(?<=Date of birth: )){_DATE}",
                    0.9,
                )
            ],
        ),
        PatternRecognizer(
            "CLINIC",
            patterns=[
                Pattern(
                    "clinic", rf"\b{_CAP} (?:Medical Practice|Family Clinic|Health Centre)\b", 0.8
                )
            ],
        ),
        LongPhoneRecognizer(
            "PHONE_NUMBER",
            patterns=[
                Pattern(
                    "phone",
                    # digits joined by <= 2 separator characters, ending in 3 adjacent digits
                    # (so "4960509 28 Feb" stops before the day); never a date or a BP value
                    r"(?<![\w/])(?!\d{4}-\d{2}-\d{2})(?!\d{2}/\d{2}/\d{4})"
                    r"\+?\(?\d(?:[ ().-]{0,2}\d)*\d\d(?:x\d{1,6})?(?![\d/])",
                    0.7,
                )
            ],
        ),
    ]
    for r in recs:
        r.global_regex_flags = CASE_SENSITIVE
    return recs


def allow_list() -> list[str]:
    """Clinical words spaCy might mistake for names or places; never redact these.

    Built from the project vocabulary. A production system would use a full drug and diagnosis
    terminology (e.g. RxNorm, SNOMED CT) instead.
    """
    words: set[str] = set()
    for name, c in CONDITIONS.items():
        words.add(name)
        words.update(c["aliases"])
        for drug, _, _ in c["meds"]:
            words.update({drug, drug.capitalize(), f"{drug.capitalize()} inhaler"})
    for forms in FREQ_TEXT.values():
        words.update(forms)
    words.update(
        {
            "Hodgkin",
            "Hodgkin lymphoma",
            "SVR",
            "HbA1c",
            "eGFR",
            "TSH",
            "ALT",
            "LDL",
            "BMI",
            "PMH",
            "FHx",
            "S/P",
            "Albuterol inhaler",
            "Salbutamol",
            "CPAP",
            "Tel",
            "Ph",
            "FAX",
            "Phone",
            "Policy",
            "Applicant",
            "Examiner",
        }
    )
    return sorted(words)


@lru_cache(maxsize=1)
def _engines() -> tuple[AnalyzerEngine, AnonymizerEngine]:
    nlp = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_lg"}],
        }
    ).create_engine()
    analyzer = AnalyzerEngine(nlp_engine=nlp, supported_languages=["en"])
    for r in custom_recognizers():
        analyzer.registry.add_recognizer(r)
    return analyzer, AnonymizerEngine()


class RedactedSpan(BaseModel):
    entity: str
    text: str
    start: int
    end: int
    score: float


class RedactedPage(BaseModel):
    page_no: int
    text: str
    method: str
    ocr_confidence: float | None = None
    low_conf_tokens: list[str] = []  # uncertain OCR words still present after redaction
    spans: list[RedactedSpan] = []  # what was removed (kept locally for audit; never sent out)


class RedactedDocument(BaseModel):
    doc_id: str
    pages: list[RedactedPage]

    def page_texts(self) -> list[str]:
        return [p.text for p in self.pages]


def analyze(text: str, threshold: float = 0.5) -> list[RecognizerResult]:
    analyzer, _ = _engines()
    results = analyzer.analyze(
        text=text,
        language="en",
        entities=ENTITIES,
        allow_list=allow_list(),
        score_threshold=threshold,
    )
    # spaCy entities sometimes run across a line break into the next line; cut them there
    for r in results:
        nl = text.find("\n", r.start, r.end)
        if nl != -1:
            r.end = nl
    return [r for r in results if r.end > r.start and not _clinical_false_alarm(r, text)]


_CLINICAL_WORDS = None


def _clinical_false_alarm(r: RecognizerResult, text: str) -> bool:
    """Guards for spaCy NER (PERSON/LOCATION) only: a span that is just a date, or only clinical
    vocabulary (e.g. 'hx Hodgkin'), is not an identifier. Clinical dates must never be removed."""
    global _CLINICAL_WORDS
    if r.entity_type not in ("PERSON", "LOCATION"):
        return False
    span = text[r.start : r.end].strip()
    if re.fullmatch(_DATE, span):
        return True
    if _CLINICAL_WORDS is None:
        _CLINICAL_WORDS = {w.lower() for a in allow_list() for w in a.split()} | {
            "hx",
            "dx",
            "s/p",
            "pmh",
            "fhx",
            "tx",
        }
    return all(w.lower().strip(",.;:()") in _CLINICAL_WORDS for w in span.split())


def redact_text(text: str, threshold: float = 0.5) -> tuple[str, list[RedactedSpan]]:
    _, anonymizer = _engines()
    results = analyze(text, threshold)
    ops = {"DEFAULT": OperatorConfig("replace", {"new_value": "<PII>"})}
    for e in ENTITIES:
        ops[e] = OperatorConfig("replace", {"new_value": f"<{e}>"})
    out = anonymizer.anonymize(text=text, analyzer_results=results, operators=ops)
    spans = [
        RedactedSpan(
            entity=r.entity_type,
            text=text[r.start : r.end],
            start=r.start,
            end=r.end,
            score=round(r.score, 2),
        )
        for r in results
    ]
    return out.text, sorted(spans, key=lambda s: s.start)


def redact_document(doc: Document, threshold: float = 0.5) -> RedactedDocument:
    pages = []
    for p in doc.pages:
        text, spans = redact_text(p.text, threshold)
        pages.append(
            RedactedPage(
                page_no=p.page_no,
                text=text,
                method=p.method,
                ocr_confidence=p.ocr_confidence,
                spans=spans,
                low_conf_tokens=[
                    t for t in p.low_conf_tokens if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text)
                ],
            )
        )
    return RedactedDocument(doc_id=doc.doc_id, pages=pages)
