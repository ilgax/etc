#!/usr/bin/env python3
"""Generate diverse synthetic documents (.docx / .pdf / .txt) for ML spam & random-text evaluation."""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
import textwrap
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape


MODES = ("mixed", "spun", "markov", "filler", "noise", "satire")

GENRES = {
    "report": {
        "label": "Assessment Report",
        "title_templates": [
            "Review of {subject}",
            "{subject}: Observations and Findings",
            "Operational Notes on {subject}",
            "Evaluating {subject} Across Recent Cycles",
            "Summary Assessment: {subject}",
        ],
        "heading_pools": [
            ["Overview", "Background", "Key Observations", "Practical Implications", "Closing Summary"],
            ["Executive Context", "Scope and Framing", "Core Findings", "Risk Considerations", "Next Steps"],
            ["Introduction", "Current Landscape", "Comparative Notes", "Recommendations", "Conclusion"],
        ],
    },
    "manual": {
        "label": "Field Guide",
        "title_templates": [
            "Working With {subject}: A Practical Guide",
            "Reference Notes for {subject}",
            "Standard Approaches to {subject}",
            "Understanding {subject} in Practice",
            "A Practitioner's Handbook on {subject}",
        ],
        "heading_pools": [
            ["Purpose", "Core Concepts", "Recommended Workflow", "Common Pitfalls", "Review Checklist"],
            ["Orientation", "Preparation", "Execution Details", "Edge Cases", "Follow-Up"],
            ["Scope", "Baseline Conventions", "Applied Steps", "Verification", "Reference Summary"],
        ],
    },
    "memo": {
        "label": "Internal Brief",
        "title_templates": [
            "Briefing Note: {subject}",
            "Update Regarding {subject}",
            "Internal Discussion on {subject}",
            "Considerations Around {subject}",
            "Follow-Up Summary: {subject}",
        ],
        "heading_pools": [
            ["Purpose", "Context", "Assessment", "Proposed Direction", "Action Items"],
            ["Summary", "Current Status", "Open Questions", "Options Considered", "Next Steps"],
            ["Background", "Key Points", "Operational Impact", "Suggested Adjustments", "Timeline"],
        ],
    },
    "thesis": {
        "label": "Analytical Essay",
        "title_templates": [
            "Perspectives on {subject}",
            "Rethinking {subject} Under Changing Constraints",
            "Structure and Trade-offs in {subject}",
            "On the Role of {subject}",
            "Notes Toward a Framework for {subject}",
        ],
        "heading_pools": [
            ["Introduction", "Framing the Question", "Counterarguments", "Synthesis", "Conclusion"],
            ["Premise", "Theoretical Context", "Observed Tensions", "Implications", "Closing Remarks"],
            ["Opening Note", "Historical Context", "Methodological Limits", "A Balanced View", "Summary"],
        ],
    },
    "manifesto": {
        "label": "Position Paper",
        "title_templates": [
            "A Case for Revisiting {subject}",
            "Principles for Improving {subject}",
            "Priorities Around {subject}",
            "Toward Clearer Standards in {subject}",
            "Why {subject} Merits Closer Attention",
        ],
        "heading_pools": [
            ["Statement of Purpose", "Where Things Stand", "Core Principles", "Practical Commitments", "Closing Note"],
            ["Motivation", "Identified Gaps", "Design Goals", "Proposed Standards", "Final Remarks"],
            ["Premise", "Key Challenges", "Alternative Approach", "Implementation Path", "Conclusion"],
        ],
    },
}

# Synonym and phrase pools for combinatorial ('spun') and 'filler' generation.
POOLS = {
    "actor": [
        "teams", "practitioners", "reviewers", "analysts", "coordinators",
        "stakeholders", "engineers", "editors", "operators", "planners",
    ],
    "adj_pos": [
        "consistent", "transparent", "predictable", "measurable", "durable",
        "clear", "structured", "balanced", "practical", "coherent",
    ],
    "adj_crit": [
        "uneven", "fragmented", "ambiguous", "under-documented", "repetitive",
        "rigid", "opaque", "overstated", "unverified", "tentative",
    ],
    "verb_assess": [
        "examine", "evaluate", "revisit", "track", "compare",
        "clarify", "monitor", "document", "prioritize", "contextualize",
    ],
    "verb_improve": [
        "streamline", "stabilize", "refine", "standardize", "strengthen",
        "simplify", "align", "consolidate", "rationalize", "calibrate",
    ],
    "noun_evidence": [
        "recent observations", "historical records", "internal reviews",
        "comparative benchmarks", "routine audits", "operational logs",
        "qualitative feedback", "cross-team notes", "pilot outcomes",
    ],
    "noun_context": [
        "day-to-day workflows", "long-term planning", "resource allocation",
        "cross-functional handoffs", "routine maintenance", "service delivery",
        "quality assurance", "policy interpretation", "reporting cycles",
    ],
    "transition": [
        "At the same time,", "In practice,", "By contrast,", "Over time,",
        "From a practical standpoint,", "Taken together,", "More broadly,",
        "Within that context,", "Even so,", "Consequently,",
    ],
    "hedge": [
        "often", "generally", "tend to", "in many cases", "typically",
        "under normal conditions", "as a rule", "more frequently than not",
    ],
    "timeframe": [
        "across multiple quarters", "during transition periods",
        "under peak demand", "early in the cycle", "after initial rollout",
        "over successive iterations", "when priorities shift",
    ],
}

SPUN_SENTENCES = [
    "{Transition} {actor} {hedge} {verb_assess} {subj} before committing to broader changes in {noun_context}.",
    "When {noun_evidence} remain {adj_crit}, efforts to {verb_improve} {subj} can lose momentum {timeframe}.",
    "A more {adj_pos} approach to {subj} depends on keeping {noun_context} aligned with realistic capacity.",
    "Although {subj_ref} appears straightforward at first glance, {actor} frequently encounter {adj_crit} assumptions once implementation begins.",
    "{Transition} separating genuine signal from routine noise in {subj_ref} makes it easier to {verb_assess} progress.",
    "Rather than relying on broad generalizations, {actor} benefit from comparing {noun_evidence} {timeframe}.",
    "In environments shaped by {noun_context}, small adjustments to {subj} can yield {adj_pos} gains without adding overhead.",
    "Questions around {subj_ref} rarely have a single cause; they usually reflect competing constraints across {noun_context}.",
    "{Transition} keeping documentation {adj_pos} helps prevent {adj_crit} interpretations from spreading across {actor}.",
    "Where {noun_evidence} point to recurring friction, {actor} can {verb_improve} handoffs by clarifying ownership early.",
    "Even modest improvements in how {subj_ref} is tracked tend to surface patterns that would otherwise stay {adj_crit}.",
    "{Transition} treating {subj_ref} as an ongoing discipline rather than a one-off fix leads to {adj_pos} outcomes {timeframe}.",
]

FILLER_SENTENCES = [
    "From an operational perspective, aligning {subj} with broader organizational objectives remains an ongoing priority.",
    "Taking all relevant dimensions into account, {actor} continue to emphasize scalable frameworks across {noun_context}.",
    "It is worth noting that sustainable progress around {subj_ref} requires balanced governance and iterative refinement.",
    "Within dynamic environments, maintaining {adj_pos} visibility into {subj_ref} supports informed decision-making at every level.",
    "As stakeholders {verb_assess} emerging requirements, cross-cutting alignment ensures that key deliverables stay on track.",
    "Moving forward, integrating {noun_evidence} into standard review cadences will help {verb_improve} overall readiness.",
    "While individual circumstances vary, adopting a cohesive methodology around {subj} reduces unnecessary friction {timeframe}.",
    "Ultimately, the effectiveness of any initiative depends on disciplined execution, clear communication, and continuous feedback.",
    "In light of evolving expectations, proactive coordination across {actor} provides a durable foundation for future phases.",
    "By focusing on high-leverage improvements in {noun_context}, teams can preserve flexibility while delivering {adj_pos} results.",
]

BULLET_TEMPLATES = [
    "Clarify ownership and review criteria for {subj} prior to each milestone.",
    "Compare {noun_evidence} against baseline expectations rather than isolated anecdotes.",
    "Keep {noun_context} lightweight so {actor} can respond without unnecessary rework.",
    "Document open assumptions explicitly when conditions remain {adj_crit}.",
    "Revisit {subj_ref} periodically {timeframe} to confirm earlier choices still hold.",
]

# Diverse multi-domain seed corpus for word-level Markov text generation.
MARKOV_CORPUS = """
Careful record keeping begins with small habits that hold up under pressure. Most delays do not start as major failures; they begin as small ambiguities left unresolved between teams. When two groups interpret the same requirement differently, the mismatch surfaces weeks later as rework, missed handoffs, and conflicting status notes. Clear definitions written down early prevent much of that friction.

Software systems accumulate complexity unevenly. One module stays clean and predictable for years, while a neighboring component absorbs quick patches until nobody remembers why a fallback exists. Periodic refactoring works best when paired with concrete regression checks rather than sweeping rewrites. Smaller incremental changes make behavior easier to verify and reduce the blast radius of unexpected edge cases.

In empirical research, sample diversity matters at least as much as raw volume. A dataset collected from a single narrow source often encodes surface artifacts that models memorize effortlessly. When evaluated out of distribution, accuracy drops sharply because the classifier learned formatting quirks instead of underlying structure. Holding out entire domains or generators during validation exposes those shortcuts early.

Operational planning requires distinguishing urgent noise from slow structural drift. Weekly metrics fluctuate for ordinary seasonal reasons, and reacting to every dip creates needless churn. Tracking rolling baselines alongside qualitative incident notes gives reviewers a steadier view. Decisions grounded in longer horizons tend to be calmer, cheaper to reverse, and easier to explain.

Technical writing communicates best when each paragraph carries one clear claim supported by concrete context. Long sentences packed with abstract nouns obscure responsibility and force readers to guess what actually changed. Replacing vague qualifiers with specific observations improves comprehension across both specialist and general audiences. Concise structure respects the reader's attention.

Supply networks and logistics pipelines depend on buffer capacity that often looks wasteful during calm months. Yet the moment a single upstream link slows down, lean schedules amplify small variances into cascading bottlenecks. Resilient operators map critical dependencies ahead of time and test alternate routing before disruption arrives. Visibility across tiers matters more than optimistic forecasts.

Design reviews benefit from separating exploratory critique from final sign-off. Early conversations should surface risky assumptions, missing constraints, and simpler alternatives without locking authors into defensive positions. Once a direction settles, checklists and measurable acceptance criteria keep late revisions focused. Mixing those two modes slows down both creativity and delivery.

Economic and policy debates frequently stall because participants argue from incompatible baselines. One side measures immediate compliance cost while another weighs long-term institutional trust. Making measurement assumptions explicit rarely resolves every disagreement, yet it narrows the gap between genuine trade-offs and simple misunderstandings. Shared vocabulary is a prerequisite for productive analysis.

Effective moderation and spam filtering combine statistical signals with structural awareness. Surface rules catch obvious repetition quickly, while higher-level coherence features detect fluent boilerplate that says very little. As generators adapt to simple heuristics, training corpora need varied styles, mixed lengths, and realistic noise profiles. Continuous evaluation against fresh negative examples keeps thresholds well calibrated.
"""

# Original satire material kept exclusively for --mode satire.
SATIRE_PLAN = [
    ("The Small Promise", [
        "A digital library is opened for an old-fashioned reason: somebody wants to read. This piece turns that simple hope into a fictional comic inquiry about {subject}. The narrator, committee, records, and mishaps are invented; the subject is a prompt for satire, not a source of factual allegations.",
        "The imagined reader asks for no parade, no orchestra, and no ceremonial ribbon. They would simply like the path from curiosity to a page to feel like a path, rather than a brief course in municipal paperwork.",
        "Small irritations become excellent comic material because they arrive wearing sensible shoes. Each one seems too minor to justify a formal complaint, yet together they can make an ordinary task feel like a hearing with assigned seating.",
        "The argument begins with a modest principle: a tool should make its purpose easier to reach. In this imaginary case, {subject} stands beneath a spotlight while a reader, a pencil, and an unreasonable number of folders wait for the opening statement.",
    ]),
    ("An Imaginary Inquiry", [
        "The inquiry appoints a chairperson, a clerk, and one witness whose only qualification is having arrived with a notebook. The witness describes an entirely fictional afternoon in which a straightforward errand gradually acquires the posture of a constitutional matter.",
        "First comes the statement of purpose. Then comes a request to clarify the statement of purpose. A second form asks whether the first form was understood, and the clerk begins to suspect the forms have organized themselves into a small but ambitious society.",
        "The hearing's most dramatic moment involves a rubber stamp that refuses to approve a blank line. It is not a real event or a claim about {subject}; it is merely the sort of tiny absurdity that gives a comic grievance somewhere to sit.",
    ]),
    ("A Fair Reading", [
        "A fair satire should admit what it does not know. This one describes no verified feature, policy, or customer experience associated with {subject}; it invents a reader and a comic office to make a general point about friction.",
        "Digital services have real constraints: rights, accessibility, reliability, and the work of keeping a large collection organized. A joke about paperwork does not erase those responsibilities or prove that any particular service has failed them.",
        "So the hearing narrows its claim. It does not declare {subject} guilty of a real offense; it argues, in a playful voice, that the reader's attention is valuable and deserves a clear route to the material they came for.",
    ]),
    ("Closing Note", [
        "By the end of the hearing, the clerk has reduced the complaint to its honest size: people value their time, and a reading tool should respect it. The folders are returned to their shelf, where they may continue their private society in peace.",
        "The record ends here. The imaginary reader returns to the page, the clerk retires the ceremonial stamp, and the committee agrees that a small complaint can be funny without pretending to be evidence.",
    ]),
]

DISCLAIMER = "Satire disclosure: this is original fictional commentary, not a factual review, report, or statement about any service's actual systems."

DOCX_PROFILES = [
    {"font": "Calibri", "body_sz": 22, "title_sz": 36, "h1_sz": 26, "h_color": "1F4E79", "sub_color": "595959", "line": 276, "margin": 1440},
    {"font": "Cambria", "body_sz": 24, "title_sz": 40, "h1_sz": 28, "h_color": "2F5597", "sub_color": "666666", "line": 288, "margin": 1260},
    {"font": "Times New Roman", "body_sz": 24, "title_sz": 34, "h1_sz": 26, "h_color": "222222", "sub_color": "444444", "line": 300, "margin": 1440},
    {"font": "Arial", "body_sz": 21, "title_sz": 36, "h1_sz": 24, "h_color": "333333", "sub_color": "666666", "line": 264, "margin": 1152},
    {"font": "Georgia", "body_sz": 22, "title_sz": 38, "h1_sz": 24, "h_color": "44546A", "sub_color": "5F5F5F", "line": 288, "margin": 1320},
    {"font": "Segoe UI", "body_sz": 21, "title_sz": 36, "h1_sz": 25, "h_color": "2B579A", "sub_color": "595959", "line": 276, "margin": 1200},
]

PDF_PROFILES = [
    {"reg": "Helvetica", "bold": "Helvetica-Bold", "italic": "Helvetica-Oblique", "mono": False, "page": (612, 792), "margin": 64, "body": 10.5, "title": 18, "h1": 13, "leading": 15.0, "h_rgb": (0.12, 0.31, 0.47)},
    {"reg": "Times-Roman", "bold": "Times-Bold", "italic": "Times-Italic", "mono": False, "page": (612, 792), "margin": 72, "body": 11.0, "title": 19, "h1": 13.5, "leading": 15.5, "h_rgb": (0.13, 0.13, 0.13)},
    {"reg": "Helvetica", "bold": "Helvetica-Bold", "italic": "Helvetica-Oblique", "mono": False, "page": (595, 842), "margin": 56, "body": 10.5, "title": 17, "h1": 12.5, "leading": 14.8, "h_rgb": (0.18, 0.33, 0.59)},
    {"reg": "Times-Roman", "bold": "Times-Bold", "italic": "Times-Italic", "mono": False, "page": (595, 842), "margin": 60, "body": 11.5, "title": 18, "h1": 13.0, "leading": 16.0, "h_rgb": (0.27, 0.33, 0.42)},
    {"reg": "Courier", "bold": "Courier-Bold", "italic": "Courier-Oblique", "mono": True, "page": (612, 792), "margin": 58, "body": 10.0, "title": 15, "h1": 12.0, "leading": 14.2, "h_rgb": (0.20, 0.20, 0.20)},
]

SYNTHETIC_AUTHORS = [
    "Editorial Desk", "Operations Review", "Planning Group", "Research Notes",
    "Documentation Team", "Systems Analyst", "Project Coordinator", "Program Office",
]

SUBJECT_POOL = [
    "workflow coordination", "API rate limiting", "inventory forecasting",
    "onboarding checklists", "incident response", "release scheduling",
    "data retention policies", "vendor evaluation", "service reliability",
    "budget reconciliation", "cross-team handoffs", "automated testing",
    "capacity planning", "access governance", "support ticket routing",
    "schema migrations", "quality assurance", "resource allocation",
    "field maintenance", "compliance reporting", "supply chain buffers",
    "customer feedback loops", "documentation hygiene", "audit preparation",
    "network latency", "model validation", "deployment rollbacks",
    "billing disputes", "contract renewals", "shift scheduling",
    "search relevance", "content moderation", "caching strategies",
    "telemetry pipelines", "risk assessments", "procurement timelines",
    "training programs", "performance baselines", "archive indexing",
    "queue backlogs",
]


@dataclass
class Block:
    """One logical block in a generated document (paragraph or bullet item)."""

    heading: str
    text: str
    is_bullet: bool = False


@dataclass
class Document:
    """Generated synthetic document container."""

    title: str
    subtitle: str | None
    genre: str
    mode: str
    blocks: list[Block]
    footer: str | None
    word_count: int
    created_at: datetime


def count_words(text: str) -> int:
    """Count word-like tokens."""
    return len(re.findall(r"\b[\w'-]+\b", text))


def compute_text_metrics(text: str) -> dict[str, float | int]:
    """Compute basic intrinsic text statistics useful for ML evaluation manifests."""
    tokens = re.findall(r"\b[\w'-]+\b", text.lower())
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
    word_n = len(tokens)
    sent_n = len(sentences)
    ttr = round(len(set(tokens)) / word_n, 4) if word_n else 0.0
    avg_sent_len = round(word_n / sent_n, 2) if sent_n else 0.0
    if text:
        counts = Counter(text)
        total_chars = len(text)
        entropy = -sum((c / total_chars) * math.log2(c / total_chars) for c in counts.values())
        char_entropy = round(entropy, 4)
    else:
        char_entropy = 0.0
    return {
        "word_count": word_n,
        "sentence_count": sent_n,
        "avg_sentence_len": avg_sent_len,
        "type_token_ratio": ttr,
        "char_entropy": char_entropy,
    }


def subject_variants(subject: str) -> list[str]:
    """Return surface variations so the target subject is not repeated identically."""
    clean = subject.strip()
    return [
        clean,
        f"the {clean}" if not clean.lower().startswith(("the ", "a ", "an ")) else clean,
        "this area",
        "the process",
        "this workflow",
        "the underlying setup",
    ]


class MarkovGenerator:
    """Word-level trigram/bigram Markov text generator with backoff."""

    def __init__(self, corpus: str, rng: random.Random) -> None:
        self.rng = rng
        self.trigrams: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.bigrams: dict[str, list[str]] = defaultdict(list)
        self.starts: list[tuple[str, str]] = []
        self._train(corpus)

    def _train(self, corpus: str) -> None:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", corpus.strip()) if s.strip()]
        for sent in sentences:
            tokens = sent.split()
            if len(tokens) < 3:
                continue
            self.starts.append((tokens[0], tokens[1]))
            for i in range(len(tokens) - 1):
                self.bigrams[tokens[i]].append(tokens[i + 1])
            for i in range(len(tokens) - 2):
                self.trigrams[(tokens[i], tokens[i + 1])].append(tokens[i + 2])

    def sentence(self, min_words: int = 10, max_words: int = 24) -> str:
        """Generate one locally coherent sentence."""
        if not self.starts:
            return "Additional context remains under review."
        w1, w2 = self.rng.choice(self.starts)
        out = [w1, w2]
        for _ in range(max_words - 2):
            tri = self.trigrams.get((w1, w2))
            bi = self.bigrams.get(w2)
            # Blend occasional bigram transitions so output does not copy corpus sentences verbatim.
            if tri and (not bi or self.rng.random() > 0.18):
                candidates = tri
            else:
                candidates = bi
            if not candidates:
                break
            nxt = self.rng.choice(candidates)
            out.append(nxt)
            w1, w2 = w2, nxt
            if len(out) >= min_words and nxt.endswith((".", "!", "?")):
                break
        text = " ".join(out).strip()
        text = re.sub(r"[,;:]+$", "", text)
        if not text.endswith((".", "!", "?")):
            text += "."
        return text[0].upper() + text[1:]

    def paragraph(self, rng: random.Random, subject: str, sentence_count: int) -> str:
        """Generate a multi-sentence Markov paragraph occasionally anchored on subject."""
        sents: list[str] = []
        seen: set[str] = set()
        for _ in range(sentence_count):
            cand = self.sentence()
            for _ in range(4):
                if cand not in seen:
                    break
                cand = self.sentence()
            seen.add(cand)
            sents.append(cand)
        if subject and rng.random() < 0.45 and sents:
            lead = rng.choice([
                f"In relation to {subject},",
                f"With respect to {subject},",
                f"Regarding {subject},",
            ])
            first = sents[0]
            if not first.lower().startswith(("in ", "with ", "regarding ")):
                sents[0] = f"{lead} {first[0].lower()}{first[1:]}"
        return " ".join(sents)


def fill_template(template: str, rng: random.Random, subject: str) -> str:
    """Render one combinatorial sentence template using synonym pools."""
    variants = subject_variants(subject)
    trans = rng.choice(POOLS["transition"])
    mapping = {
        "subj": variants[0],
        "subj_ref": rng.choice(variants),
        "Transition": trans,
        "transition": trans.lower(),
        "actor": rng.choice(POOLS["actor"]),
        "adj_pos": rng.choice(POOLS["adj_pos"]),
        "adj_crit": rng.choice(POOLS["adj_crit"]),
        "verb_assess": rng.choice(POOLS["verb_assess"]),
        "verb_improve": rng.choice(POOLS["verb_improve"]),
        "noun_evidence": rng.choice(POOLS["noun_evidence"]),
        "noun_context": rng.choice(POOLS["noun_context"]),
        "hedge": rng.choice(POOLS["hedge"]),
        "timeframe": rng.choice(POOLS["timeframe"]),
    }
    rendered = template.format(**mapping)
    return rendered[0].upper() + rendered[1:]


def pseudo_word(rng: random.Random) -> str:
    """Create a pronounceable pseudo-word (harder than naive keyboard-mash)."""
    onsets = ["b", "c", "d", "f", "g", "h", "l", "m", "n", "p", "r", "s", "t", "v", "br", "cl", "cr", "dr", "fl", "pr", "st", "tr"]
    vowels = ["a", "e", "i", "o", "u", "ea", "io", "ou", "ai"]
    codas = ["", "n", "r", "s", "t", "l", "m", "nd", "nt", "st", "ck", "rt"]
    syllables = rng.choices([1, 2, 3], weights=[3, 5, 1], k=1)[0]
    parts = [rng.choice(onsets) + rng.choice(vowels) + rng.choice(codas) for _ in range(syllables)]
    return "".join(parts)


def perturb_word(word: str, rng: random.Random) -> str:
    """Apply subtle character-level noise to a token."""
    if len(word) < 4 or not word.isalpha():
        return word
    op = rng.randrange(3)
    idx = rng.randint(1, len(word) - 2)
    if op == 0:  # adjacent swap
        chars = list(word)
        chars[idx], chars[idx + 1] = chars[idx + 1], chars[idx]
        return "".join(chars)
    if op == 1:  # drop character
        return word[:idx] + word[idx + 1:]
    # duplicate character
    return word[:idx] + word[idx] + word[idx:]


def make_noise_paragraph(rng: random.Random, markov: MarkovGenerator, subject: str, chaos: int, sent_n: int) -> str:
    """Generate controlled random/perturbed text scaled by chaos (0..100)."""
    vocab = re.findall(r"[a-zA-Z]{3,12}", MARKOV_CORPUS)
    noise_rate = max(0.08, chaos / 100.0)
    sentences: list[str] = []
    for _ in range(sent_n):
        if rng.random() > noise_rate * 0.85:
            base = markov.sentence(min_words=8, max_words=18)
            words_list = base[:-1].split()
            for i in range(len(words_list)):
                if rng.random() < noise_rate * 0.35:
                    words_list[i] = pseudo_word(rng) if rng.random() < 0.5 else perturb_word(words_list[i], rng)
            sent = " ".join(words_list) + "."
        else:
            length = rng.randint(7, 17)
            tokens: list[str] = []
            for pos in range(length):
                if pos == 2 and rng.random() < 0.3:
                    tokens.append(subject.split()[0])
                elif rng.random() < noise_rate * 0.65:
                    tokens.append(pseudo_word(rng))
                else:
                    tokens.append(rng.choice(vocab).lower())
            sent = " ".join(tokens) + "."
        sentences.append(sent[0].upper() + sent[1:])
    return " ".join(sentences)


def make_paragraph(
    mode: str,
    rng: random.Random,
    markov: MarkovGenerator,
    subject: str,
    chaos: int,
) -> str:
    """Generate one paragraph in the chosen synthetic regime."""
    sent_n = rng.randint(3, 5)
    active_mode = mode
    if mode == "mixed":
        weights = [("spun", 0.38), ("markov", 0.32), ("filler", 0.24), ("noise", max(0.02, (chaos / 100.0) * 0.20))]
        r = rng.random() * sum(w for _, w in weights)
        acc = 0.0
        for name, w in weights:
            acc += w
            if r <= acc:
                active_mode = name
                break

    if active_mode == "spun":
        chosen = rng.sample(SPUN_SENTENCES, k=min(sent_n, len(SPUN_SENTENCES)))
        return " ".join(fill_template(t, rng, subject) for t in chosen)
    if active_mode == "filler":
        chosen = rng.sample(FILLER_SENTENCES, k=min(sent_n, len(FILLER_SENTENCES)))
        return " ".join(fill_template(t, rng, subject) for t in chosen)
    if active_mode == "markov":
        return markov.paragraph(rng, subject, sent_n)
    if active_mode == "noise":
        return make_noise_paragraph(rng, markov, subject, chaos, sent_n)

    # Fallback: satire pool (sampled rather than fixed order)
    all_satire = [p for _, group in SATIRE_PLAN for p in group]
    picked = rng.sample(all_satire, k=min(2, len(all_satire)))
    return " ".join(t.format(subject=subject) for t in picked)


def build_corpus(subject: str, detail: str | None) -> str:
    """Combine base Markov corpus with optional user-supplied detail text."""
    extra = f" Concerning {subject}, practical outcomes depend on clear context and consistent execution."
    if detail:
        extra += f" {detail.strip()}"
    return MARKOV_CORPUS + "\n" + extra


def format_title_subject(subject: str) -> str:
    """Capitalize lowercase words in a title subject while keeping acronyms intact."""
    minor = {"a", "an", "and", "as", "at", "for", "in", "of", "on", "or", "the", "to", "with"}
    words_out: list[str] = []
    for idx, token in enumerate(subject.split()):
        if token.isupper() and len(token) > 1:
            words_out.append(token)
        elif idx > 0 and token.lower() in minor:
            words_out.append(token.lower())
        elif token.islower():
            words_out.append(token.capitalize())
        else:
            words_out.append(token)
    return " ".join(words_out)


def generate_document(
    subject: str,
    title: str | None,
    genre: str,
    mode: str,
    target: int,
    chaos: int,
    seed: int | None,
    detail: str | None,
    include_disclaimer: bool = False,
) -> Document:
    """Assemble a synthetic document meeting the approximate word-count target."""
    rng = random.Random(seed)
    kind = GENRES[genre]
    doc_title = title or rng.choice(kind["title_templates"]).format(subject=format_title_subject(subject))
    created_at = datetime.now(timezone.utc) - timedelta(days=rng.randint(0, 180), minutes=rng.randint(0, 1440))

    subtitle: str | None = None
    if mode == "satire" and include_disclaimer:
        subtitle = f"Fictional satirical commentary about {subject}; characters and inquiry are invented."
    elif rng.random() < 0.45:
        subtitle = rng.choice([
            f"Summary notes and observations on {subject}",
            f"Working draft covering {subject}",
            f"Prepared for internal reference ({created_at:%B %Y})",
        ])

    footer = DISCLAIMER if include_disclaimer else None
    header_text = " ".join(filter(None, [doc_title, subtitle, footer]))
    count = count_words(header_text)

    blocks: list[Block] = []
    if detail:
        note = detail.strip()
        note_heading = rng.choice(["Context Note", "Scope Input", "Initial Notes"])
        blocks.append(Block(note_heading, note))
        count += count_words(note_heading + " " + note)

    markov = MarkovGenerator(build_corpus(subject, detail), rng)
    headings = list(rng.choice(kind["heading_pools"]))
    if len(headings) > 3 and target < 300:
        headings = headings[:3]

    if mode == "satire":
        satire_sections = list(SATIRE_PLAN)
        for idx, (_, templates) in enumerate(satire_sections):
            heading = headings[idx % len(headings)]
            shuffled = list(templates)
            rng.shuffle(shuffled)
            first = True
            for tmpl in shuffled:
                para = tmpl.format(subject=subject)
                h = heading if first else ""
                blocks.append(Block(h, para))
                count += count_words(h + " " + para)
                first = False
                if count >= target:
                    break
            if count >= target:
                break
    else:
        use_headings = rng.random() < 0.85
        section_idx = 0
        paras_in_section = 0
        section_target = rng.randint(2, 3)

        while count < target:
            heading = ""
            if use_headings and paras_in_section == 0 and section_idx < len(headings):
                heading = headings[section_idx]
                section_idx += 1

            # Occasionally insert short bulleted takeaways in spun/filler/mixed modes
            if (
                mode in ("mixed", "spun", "filler")
                and paras_in_section > 0
                and rng.random() < 0.14
                and target - count > 60
            ):
                bullet_count = rng.randint(2, 4)
                for b_tmpl in rng.sample(BULLET_TEMPLATES, k=bullet_count):
                    b_text = fill_template(b_tmpl, rng, subject)
                    blocks.append(Block("", b_text, is_bullet=True))
                    count += count_words(b_text)
                    if count >= target:
                        break
                paras_in_section += 1
            else:
                para = make_paragraph(mode, rng, markov, subject, chaos)
                blocks.append(Block(heading, para))
                count += count_words(heading + " " + para)
                paras_in_section += 1

            if paras_in_section >= section_target:
                paras_in_section = 0
                section_target = rng.randint(2, 4)

    full_text = blocks_to_plain_text(doc_title, subtitle, blocks, footer)
    return Document(
        title=doc_title,
        subtitle=subtitle,
        genre=kind["label"],
        mode=mode,
        blocks=blocks,
        footer=footer,
        word_count=count_words(full_text),
        created_at=created_at,
    )


def blocks_to_plain_text(title: str, subtitle: str | None, blocks: list[Block], footer: str | None) -> str:
    """Render document parts into plain text."""
    lines = [title]
    if subtitle:
        lines.append(subtitle)
    lines.append("")
    for block in blocks:
        if block.heading:
            lines.append(block.heading)
        prefix = "- " if block.is_bullet else ""
        lines.append(f"{prefix}{block.text}")
        if not block.is_bullet:
            lines.append("")
    if footer:
        lines.extend(["", footer])
    return "\n".join(lines).strip() + "\n"


def as_text(document: Document) -> str:
    """Serialize Document to plain text."""
    return blocks_to_plain_text(document.title, document.subtitle, document.blocks, document.footer)


def xml_paragraph(text: str, style: str = "Normal", bold_lead: bool = False) -> str:
    """Create one WordprocessingML paragraph, optionally bolding the opening phrase."""
    if bold_lead and ":" in text and text.index(":") < 45:
        head, tail = text.split(":", 1)
        runs = (
            f'<w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">{escape(head)}:</w:t></w:r>'
            f'<w:r><w:t xml:space="preserve">{escape(tail)}</w:t></w:r>'
        )
    else:
        runs = f'<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>{runs}</w:p>'


def write_docx(document: Document, path: Path, seed: int | None = None) -> None:
    """Serialize Document to a varied, valid .docx archive."""
    rng = random.Random(seed)
    profile = rng.choice(DOCX_PROFILES)
    author = rng.choice(SYNTHETIC_AUTHORS)
    iso_time = document.created_at.strftime("%Y-%m-%dT%H:%M:%SZ")

    body: list[str] = [xml_paragraph(document.title, "Title")]
    if document.subtitle:
        body.append(xml_paragraph(document.subtitle, "Subtitle"))

    for block in document.blocks:
        if block.heading:
            body.append(xml_paragraph(block.heading, "Heading1"))
        if block.is_bullet:
            body.append(xml_paragraph(f"•  {block.text}", "ListParagraph"))
        else:
            body.append(xml_paragraph(block.text, "Normal", bold_lead=rng.random() < 0.2))

    if document.footer:
        body.append(xml_paragraph(document.footer, "Caption"))

    margin = profile["margin"]
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body)}<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
        f'<w:pgMar w:top="{margin}" w:right="{margin}" w:bottom="{margin}" w:left="{margin}"/>'
        '</w:sectPr></w:body></w:document>'
    )
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:docDefaults><w:rPrDefault><w:rPr>'
        f'<w:rFonts w:ascii="{profile["font"]}" w:hAnsi="{profile["font"]}"/>'
        f'<w:sz w:val="{profile["body_sz"]}"/></w:rPr></w:rPrDefault>'
        f'<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="{profile["line"]}" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
        '</w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        f'<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:rPr><w:b/><w:sz w:val="{profile["title_sz"]}"/></w:rPr><w:pPr><w:spacing w:after="200"/></w:pPr></w:style>'
        f'<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:rPr><w:i/><w:color w:val="{profile["sub_color"]}"/><w:sz w:val="{profile["body_sz"]}"/></w:rPr><w:pPr><w:spacing w:after="200"/></w:pPr></w:style>'
        f'<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:rPr><w:b/><w:color w:val="{profile["h_color"]}"/><w:sz w:val="{profile["h1_sz"]}"/></w:rPr><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="90"/></w:pPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="420"/><w:spacing w:after="100"/></w:pPr></w:style>'
        f'<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="caption"/><w:rPr><w:color w:val="{profile["sub_color"]}"/><w:sz w:val="18"/></w:rPr></w:style>'
        '</w:styles>'
    )
    core_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>{escape(document.title)}</dc:title>'
        f'<dc:creator>{escape(author)}</dc:creator>'
        f'<cp:lastModifiedBy>{escape(author)}</cp:lastModifiedBy>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{iso_time}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{iso_time}</dcterms:modified>'
        '</cp:coreProperties>'
    )
    app_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        '<Application>Document Writer</Application>'
        f'<Words>{document.word_count}</Words>'
        '</Properties>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
        '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
        '</Types>'
    )
    relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>'
    )
    document_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", document_xml)
        archive.writestr("word/styles.xml", styles_xml)
        archive.writestr("word/_rels/document.xml.rels", document_rels)
        archive.writestr("docProps/core.xml", core_xml)
        archive.writestr("docProps/app.xml", app_xml)


def pdf_escape(text: str) -> bytes:
    """Encode text as WinAnsi (cp1252) and escape PDF literal string delimiters."""
    raw = text.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def wrap_pdf_lines(text: str, max_width: float, font_size: float, is_mono: bool) -> list[str]:
    """Wrap text cleanly to fit within max_width points."""
    avg_char = font_size * (0.60 if is_mono else 0.49)
    cols = max(24, int(max_width / avg_char))
    return textwrap.wrap(text, width=cols, break_long_words=True, break_on_hyphens=True) or [""]


def write_pdf(document: Document, path: Path, seed: int | None = None) -> None:
    """Serialize Document to a varied, multi-page PDF 1.4 file using stdlib only."""
    rng = random.Random(seed)
    profile = rng.choice(PDF_PROFILES)
    author = rng.choice(SYNTHETIC_AUTHORS)
    width, height = profile["page"]
    margin = float(profile["margin"])
    usable_w = width - 2 * margin
    is_mono = bool(profile["mono"])

    pages: list[list[bytes]] = [[]]
    y = height - margin

    def new_page() -> None:
        nonlocal y
        pages.append([])
        y = height - margin

    def draw_lines(
        lines: list[str],
        font_tag: str,
        size: float,
        leading: float,
        rgb: tuple[float, float, float] = (0.10, 0.10, 0.10),
        indent: float = 0.0,
    ) -> None:
        nonlocal y
        r, g, b = rgb
        for line in lines:
            if y - leading < margin:
                new_page()
            y -= leading
            cmd = (
                f"BT /{font_tag} {size:.1f} Tf {r:.2f} {g:.2f} {b:.2f} rg "
                f"1 0 0 1 {margin + indent:.1f} {y:.1f} Tm (".encode("ascii")
                + pdf_escape(line)
                + b") Tj ET\n"
            )
            pages[-1].append(cmd)

    # Title & subtitle
    title_sz = float(profile["title"])
    draw_lines(wrap_pdf_lines(document.title, usable_w, title_sz, is_mono), "F2", title_sz, title_sz * 1.25, (0.05, 0.05, 0.05))
    y -= 4
    if document.subtitle:
        sub_sz = float(profile["body"])
        draw_lines(wrap_pdf_lines(document.subtitle, usable_w, sub_sz, is_mono), "F3", sub_sz, sub_sz * 1.3, (0.38, 0.38, 0.38))
        y -= 6
    y -= 6

    body_sz = float(profile["body"])
    h1_sz = float(profile["h1"])
    leading = float(profile["leading"])

    for block in document.blocks:
        if block.heading:
            if y - (h1_sz * 1.6 + leading * 2) < margin:
                new_page()
            y -= 8
            draw_lines(wrap_pdf_lines(block.heading, usable_w, h1_sz, is_mono), "F2", h1_sz, h1_sz * 1.3, profile["h_rgb"])
            y -= 3

        if block.is_bullet:
            b_lines = wrap_pdf_lines(block.text, usable_w - 18, body_sz, is_mono)
            for idx, b_line in enumerate(b_lines):
                prefix = "\u2022  " if idx == 0 else ""
                draw_lines([prefix + b_line], "F1", body_sz, leading, indent=14.0 if idx == 0 else 23.0)
            y -= 3
        else:
            draw_lines(wrap_pdf_lines(block.text, usable_w, body_sz, is_mono), "F1", body_sz, leading)
            y -= 7

    if document.footer:
        y -= 6
        draw_lines(wrap_pdf_lines(document.footer, usable_w, 9.0, is_mono), "F3", 9.0, 12.5, (0.42, 0.42, 0.42))

    # Assemble PDF objects
    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3..5: Fonts, 6: Info
    page_obj_start = 7
    page_ids = [page_obj_start + i * 2 for i in range(len(pages))]
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"))
    objects.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{profile['reg']} /Encoding /WinAnsiEncoding >>".encode("ascii"))
    objects.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{profile['bold']} /Encoding /WinAnsiEncoding >>".encode("ascii"))
    objects.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{profile['italic']} /Encoding /WinAnsiEncoding >>".encode("ascii"))

    creation_date = document.created_at.strftime("D:%Y%m%d%H%M%SZ")
    info_obj = (
        b"<< /Title (" + pdf_escape(document.title)
        + b") /Author (" + pdf_escape(author)
        + b") /Creator (Document Writer) /Producer (Document Writer) /CreationDate ("
        + creation_date.encode("ascii") + b") >>"
    )
    objects.append(info_obj)

    for idx, page_cmds in enumerate(pages):
        content_id = page_obj_start + idx * 2 + 1
        stream_data = b"".join(page_cmds)
        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        stream_obj = f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii") + stream_data + b"endstream"
        objects.append(page_dict)
        objects.append(stream_obj)

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj_num, obj_body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        out.extend(obj_body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 6 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(bytes(out))


def slugify(value: str) -> str:
    """Create a clean filename stem."""
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", value.lower())).strip("-")[:60] or "synthetic-document"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Generate diverse synthetic documents for ML spam & random-text detection benchmarks.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--subject", help="topic or anchor phrase (randomly selected per document if omitted)")
    parser.add_argument("--title", help="custom document title (otherwise varied by style)")
    parser.add_argument("--detail", help="optional custom note blended into the opening and Markov corpus")
    parser.add_argument("--style", choices=GENRES, default="report", help="document genre/structure")
    parser.add_argument("--mode", choices=MODES, default="mixed", help="synthetic text generation regime")
    parser.add_argument("--words", type=int, default=700, help="approximate word count (50 to 5000)")
    parser.add_argument("--chaos", type=int, default=35, help="noise/perturbation intensity from 0 to 100")
    parser.add_argument("--seed", type=int, help="optional RNG seed for reproducibility")
    parser.add_argument("--count", type=int, default=1, help="number of documents to generate")
    parser.add_argument("--format", choices=("docx", "pdf", "txt"), help="output type; inferred from --output extension")
    parser.add_argument("--output", type=Path, help="output file (or directory when --count > 1)")
    parser.add_argument("--manifest", type=Path, help="write JSONL metadata/metrics for generated samples")
    parser.add_argument("--disclaimer", action="store_true", help="include explicit satire/synthetic disclaimer")
    return parser.parse_args(argv)


def resolve_format(args: argparse.Namespace) -> str:
    """Determine output format from flags and optional file suffix."""
    if args.format:
        return args.format
    if args.count == 1 and args.output:
        ext = args.output.suffix.lower()
        if ext in (".txt", ".docx", ".pdf"):
            return ext[1:]
    return "docx"


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    if not 50 <= args.words <= 5_000:
        print("error: --words must be between 50 and 5000", file=sys.stderr)
        return 2
    if not 0 <= args.chaos <= 100:
        print("error: --chaos must be between 0 and 100", file=sys.stderr)
        return 2
    if args.count < 1 or args.count > 10_000:
        print("error: --count must be between 1 and 10000", file=sys.stderr)
        return 2
    if args.detail and len(args.detail) > 2_000:
        print("error: --detail must be 2000 characters or fewer", file=sys.stderr)
        return 2

    fixed_subject = args.subject.strip() if args.subject and args.subject.strip() else None
    detail = args.detail.strip() if args.detail and args.detail.strip() else None
    output_format = resolve_format(args)
    suffix = f".{output_format}"

    base_rng = random.Random(args.seed)
    manifest_records: list[dict[str, object]] = []

    if args.count > 1:
        if args.output and args.output.suffix.lower() in (".txt", ".docx", ".pdf"):
            print("error: --output must be a directory path when --count > 1", file=sys.stderr)
            return 2
        out_dir = args.output or Path("generated_docs")
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = args.manifest or (out_dir / "manifest.jsonl")
    else:
        manifest_path = args.manifest

    for index in range(args.count):
        item_seed = base_rng.randrange(2**31) if args.seed is not None else None
        doc_subject = fixed_subject or base_rng.choice(SUBJECT_POOL)
        document = generate_document(
            subject=doc_subject,
            title=args.title,
            genre=args.style,
            mode=args.mode,
            target=args.words,
            chaos=args.chaos,
            seed=item_seed,
            detail=detail,
            include_disclaimer=args.disclaimer,
        )

        if args.count > 1:
            filename = out_dir / f"{index + 1:04d}-{slugify(document.title)}{suffix}"
        else:
            filename = args.output or Path(f"{slugify(document.title)}-{datetime.now():%Y%m%d-%H%M%S}{suffix}")
            if filename.suffix and filename.suffix.lower() not in (".txt", ".docx", ".pdf"):
                print("error: --output must end in .txt, .docx, or .pdf", file=sys.stderr)
                return 2
            if not filename.suffix:
                filename = filename.with_suffix(suffix)
            elif filename.suffix.lower() != suffix:
                print(f"error: --format {output_format} requires an {suffix} output filename", file=sys.stderr)
                return 2
            filename.parent.mkdir(parents=True, exist_ok=True)

        plain_text = as_text(document)
        if output_format == "txt":
            filename.write_text(plain_text, encoding="utf-8")
        elif output_format == "pdf":
            write_pdf(document, filename, seed=item_seed)
        else:
            write_docx(document, filename, seed=item_seed)

        metrics = compute_text_metrics(plain_text)
        manifest_records.append({
            "id": index + 1,
            "file": str(filename),
            "format": output_format,
            "mode": document.mode,
            "style": args.style,
            "subject": doc_subject,
            "chaos": args.chaos,
            "seed": item_seed,
            "title": document.title,
            **metrics,
        })

        if args.count == 1:
            print(f"Created {filename} · {document.word_count:,} words · {document.genre} ({document.mode})")

    if manifest_path:
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("w", encoding="utf-8") as fh:
            for rec in manifest_records:
                fh.write(json.dumps(rec) + "\n")

    if args.count > 1:
        print(f"Created {args.count} {output_format} files in {out_dir} (manifest: {manifest_path})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
