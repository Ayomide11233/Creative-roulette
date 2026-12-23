"""Ask the user's AI for new brief material, one kind at a time, and keep what passes the rules.

One call per kind keeps each answer small, which matters for local models, and
means one bad answer only costs that kind.
"""

from __future__ import annotations

import json
import logging
import random
from dataclasses import dataclass, field

from app.generator.engine import Term
from app.services.llm.errors import AIError
from app.services.llm.providers import Provider
from app.services.material.rules import SPECS, Accepted, KindSpec, Vocab, accept_items, batch_schema

log = logging.getLogger("cbr.material")

SYSTEM = (
    "You invent ingredients for Creative Roulette, an app that gives designers random but coherent practice "
    "briefs. Be specific, surprising and culturally varied, never generic. Avoid real companies, real people "
    "and anything offensive. Answer with JSON only, exactly in the requested shape."
)
TEMPERATURE = 0.9
MAX_EXISTING_LISTED = 120
# Kinds other kinds refer to come first, so e.g. a new client type can use a mood made in the same run.
ORDER = ["mood", "project", "constraint", "location", "name_word", "client_type", "visual_language",
         "audience_template", "era", "energy"]


@dataclass
class GenerationReport:
    accepted: list[Accepted] = field(default_factory=list)
    added: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)       # per-kind problems, safe to show
    failed_kinds: list[str] = field(default_factory=list)


def _examples(spec: KindSpec, terms: list[Term], n: int = 3) -> list[str]:
    """A few real items of this kind, so the model copies the style, not just the shape."""
    same = [t for t in terms if t.kind == spec.kind and not t.slug.startswith("u-")]
    picks = random.Random().sample(same, min(n, len(same))) if same else []
    return [json.dumps({"label": t.label, **t.payload}, ensure_ascii=False)[:500] for t in picks]


def build_prompt(spec: KindSpec, vocab: Vocab, terms: list[Term], count: int) -> str:
    existing = sorted(vocab.labels.get(spec.kind, set()))
    rng = random.Random()
    if len(existing) > MAX_EXISTING_LISTED:
        existing = rng.sample(existing, MAX_EXISTING_LISTED)
    lines = [
        f"Invent {count} NEW {spec.brief}.",
        "",
        "Do NOT repeat or lightly reword any of these that already exist: " + (", ".join(existing) or "(none)") + ".",
        "",
        "Tags must come only from these lists (anything else is thrown away):",
        f"- industries: {', '.join(vocab.industries)}",
        f"- moods / tone: {', '.join(vocab.moods)}",
        f"- projects: {', '.join(vocab.projects)}",
        f"- constraints (for conflicts): {', '.join(vocab.constraints)}",
        "- mediums: geometry, illustration, motion, photography, texture, typography",
        "- sizes: quick, standard, deep (quick needs 1 deliverable, standard 3, deep 5)",
    ]
    examples = _examples(spec, terms)
    if examples:
        lines += ["", "Existing examples. Match their style and length exactly, but invent new ones:", *examples]
    lines += ["", 'Return {"items": [ ... ]}.']
    return "\n".join(lines)


def generate_material(
    provider: Provider, model: str, terms: list[Term], kinds: list[str], counts: dict[str, int] | None = None,
) -> GenerationReport:
    """`terms` = everything the user's catalog already holds (built-in + theirs, active or not)."""
    report = GenerationReport()
    vocab = Vocab.from_terms(terms)
    for kind in sorted(set(kinds), key=lambda k: ORDER.index(k) if k in ORDER else 99):
        spec = SPECS.get(kind)
        if spec is None:
            continue
        count = (counts or {}).get(kind, spec.per_run)
        prompt = build_prompt(spec, vocab, terms, count)
        data = None
        for attempt in range(2):
            try:
                data, _raw = provider.chat_json(model=model, system=SYSTEM, user=prompt, schema=batch_schema(spec),
                                                num_predict=2500, temperature=TEMPERATURE)
                break
            except AIError as exc:
                if exc.kind == "bad_output" and attempt == 0:
                    prompt += "\n\nYour last answer wasn't valid JSON. Reply with only the JSON object."
                    continue
                if exc.kind != "bad_output" and exc.fix_in_settings:
                    raise  # unreachable server, bad key, missing model: stop the whole run
                report.notes.append(f"{spec.title}: {exc}")
                report.failed_kinds.append(kind)
                break
        if data is None:
            continue
        accepted, rejected = accept_items(spec, (data or {}).get("items"), vocab)
        if rejected:
            log.info("Material %s: %d accepted, %d rejected (%s)", kind, len(accepted), len(rejected),
                     "; ".join(rejected[:5]))
        if not accepted:
            report.notes.append(f"{spec.title}: the AI's suggestions didn't fit the rules, so none were added.")
            report.failed_kinds.append(kind)
            continue
        report.accepted += accepted
        report.added[kind] = len(accepted)
        # Later kinds may refer to what was just made (e.g. a constraint conflicting with a new one).
        for a in accepted:
            vocab.labels.setdefault(kind, set()).add(a.label.lower())
            if kind == "mood":
                vocab.moods.append(a.slug)
            elif kind == "project":
                vocab.projects.append(a.slug)
            elif kind == "constraint":
                vocab.constraints.append(a.slug)
    return report
