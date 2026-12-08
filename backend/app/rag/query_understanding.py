import re
from dataclasses import dataclass
from typing import List, Sequence

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "how", "i", "in", "is", "it", "its", "me", "my", "of", "on", "or",
    "our", "tell", "that", "the", "their", "them", "these", "this", "to", "us",
    "was", "we", "what", "when", "where", "which", "who", "why", "will", "with",
    # Quantifiers, auxiliaries and filler that carry no retrieval signal but
    # otherwise leak into evidence-coverage scoring as "uncovered terms".
    "many", "much", "more", "most", "any", "all", "some", "should", "must", "may",
    "might", "shall", "would", "could", "have", "has", "had", "been", "being", "there",
    "here", "also", "than", "then", "about", "into", "over", "under", "per", "but",
    "not", "no", "yes", "if", "so", "such", "very", "just", "only", "own", "same",
    "long", "often", "need", "needs", "required", "require", "say", "says", "stated",
    "according", "please", "give", "explain", "describe", "list", "show", "find",
    "get", "make", "made", "take", "taken", "apply", "applies", "did", "done",
}


@dataclass
class QueryAnalysis:
    original_query: str
    rewritten_query: str
    intent: str
    key_terms: List[str]
    follow_up_resolved: bool
    sub_queries: List[str] | None = None


def decompose_query(question: str) -> List[str]:
    """Split multi-part or comparison questions cleanly into bounded sub-queries."""
    cleaned = " ".join(question.strip().split())
    if len(cleaned) < 28:
        return [cleaned] if cleaned else []

    # Check explicit comparison pattern: "compare X and Y" / "difference between X and Y"
    comp_match = re.search(r"(?:compare|difference between|differences between)\s+(.+?)\s+(?:and|vs\.?|versus)\s+(.+?)[\?\.!]*$", cleaned, re.IGNORECASE)
    if comp_match:
        part_a = comp_match.group(1).strip(" ,;.")
        part_b = comp_match.group(2).strip(" ,;.")
        if len(part_a) >= 6 and len(part_b) >= 6:
            return [cleaned, part_a, part_b]

    # Split on semicolons or coordinated clauses with question/action verbs
    parts = [p.strip(" ?.!;,") for p in re.split(r";|\band\s+(?=(?:what|how|which|who|when|where|compare|summarize|list|does|do|is|are)\b)", cleaned, flags=re.IGNORECASE) if p.strip()]
    sub_queries = [p for p in parts if len(p) >= 12]
    if len(sub_queries) > 1:
        return [cleaned, *sub_queries[:3]]
    return [cleaned]


def extract_key_terms(text: str) -> List[str]:
    tokens = re.findall(r"[A-Za-z0-9_-]{2,}", text.lower())
    seen: set[str] = set()
    terms: List[str] = []
    for tok in tokens:
        if tok not in STOPWORDS and tok not in seen:
            seen.add(tok)
            terms.append(tok)
    return terms


def detect_intent(query: str) -> str:
    q = query.lower()
    if any(k in q for k in ("compare", "difference", "differ", "conflict", "versus", "vs", "changed")):
        return "comparison"
    if any(k in q for k in ("summarize", "summary", "overview", "key findings", "highlights")):
        return "summarization"
    if any(k in q for k in ("how to", "procedure", "steps", "process", "workflow", "escalat", "incident")):
        return "procedural"
    if any(k in q for k in ("which department", "list", "all ", "where", "who is responsible")):
        return "exploratory"
    return "factual"


def analyze_query(question: str, recent_user_turns: Sequence[str] | None = None) -> QueryAnalysis:
    cleaned = " ".join(question.strip().split())
    intent = detect_intent(cleaned)
    key_terms = extract_key_terms(cleaned)

    follow_up_markers = ("that policy", "this policy", "that document", "it", "its", "those", "them", "same")
    has_pronoun_ref = any(re.search(rf"\b{re.escape(m)}\b", cleaned.lower()) for m in follow_up_markers)
    follow_up_resolved = False
    rewritten = cleaned

    if has_pronoun_ref and recent_user_turns:
        prev_terms: List[str] = []
        for turn in reversed(list(recent_user_turns)[-3:]):
            prev_terms.extend(extract_key_terms(turn))
        extra = [t for t in dict.fromkeys(prev_terms) if t not in key_terms][:6]
        if extra:
            rewritten = f"{cleaned} (context: {' '.join(extra)})"
            key_terms = list(dict.fromkeys(key_terms + extra))
            follow_up_resolved = True

    return QueryAnalysis(
        original_query=cleaned,
        rewritten_query=rewritten,
        intent=intent,
        key_terms=key_terms,
        follow_up_resolved=follow_up_resolved,
        sub_queries=decompose_query(rewritten),
    )
