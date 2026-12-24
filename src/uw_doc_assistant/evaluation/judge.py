"""Optional LLM-as-judge: is each summary bullet supported by the (redacted) document?

Known biases of LLM judges, and what we do about them:
- Self-preference: models rate their own family's text higher -> the judge is a different,
  larger model than the summariser (gpt-4.1 vs gpt-4.1-mini); still the same vendor, a limit.
- Leniency / agreeableness: judges tend to say "supported" -> three labels with a strict
  definition, and an explanation is required for every verdict.
- Verbosity and position bias: longer or earlier bullets get rated better -> each bullet is judged
  on its own against the cited evidence, not compared with others.
- No ground truth of its own: the judge can be wrong -> its verdicts are spot-checked by a person
  (docs/judge_spotcheck.md) before any number is quoted.
"""

from __future__ import annotations

import copy
from typing import Literal

from pydantic import BaseModel, Field

from uw_doc_assistant.extract.llm import StructuredLLM
from uw_doc_assistant.extract.prompts import user_message
from uw_doc_assistant.redact import RedactedDocument


class Verdict(BaseModel):
    bullet: int = Field(description="1-based bullet number.")
    verdict: Literal["supported", "partially_supported", "unsupported"]
    explanation: str = Field(description="One sentence; quote the document where possible.")


class Judgement(BaseModel):
    verdicts: list[Verdict]


JUDGE_PROMPT = """You check a summary written for an insurance underwriter against the source \
medical report. The report is inside <document> tags with '=== PAGE n ===' markers.

For EACH bullet decide:
- "supported": every statement in the bullet is stated in the document (on the cited pages or \
elsewhere), with the same numbers and the same meaning (current vs past, current vs planned dose, \
applicant vs relative, present vs denied).
- "partially_supported": mostly right, but at least one detail is missing from the document, \
changed, or overstated.
- "unsupported": the main claim is not in the document or contradicts it.
Be strict: a wrong number, tense or person makes a bullet at most partially supported. Judge each \
bullet on its own. Give a one-sentence explanation for every verdict."""


def judge_summary(cfg: dict, cache_dir, doc: RedactedDocument, summary: dict, model: str):
    jcfg = copy.deepcopy(cfg)
    jcfg["llm"]["model"] = model
    llm = StructuredLLM(jcfg, cache_dir=cache_dir)
    bullets = "\n".join(
        f"{i}. {b['text']} (cited pages: {b['source_pages']})"
        for i, b in enumerate(summary["bullets"], 1)
    )
    user = user_message(doc.page_texts()) + f"\n\n<summary>\n{bullets}\n</summary>"
    res = llm.call(JUDGE_PROMPT, user, Judgement)
    return res.parsed, res
