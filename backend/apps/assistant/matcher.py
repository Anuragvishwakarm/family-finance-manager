"""
Built-in help: match a question to the written help topics (no AI, no cost).

Words are lower-cased and trimmed of simple endings ("bills" -> "bill"), then
each topic is scored by how many of its keywords and title words appear.
"""

import re

from .topics import TOPICS

STOP = set(
    "a an the i we my our me to of in on for and or is are do does how can what where "
    "why when which it this that be with from at by kaise kya kahan hai ho mein "
    "me ko se ka ki ke please pls want need show tell".split()
)
MIN_SCORE = 2.0


def _stem(word: str) -> str:
    for end in ("ing", "ed", "es", "s"):
        if len(word) > len(end) + 2 and word.endswith(end):
            word = word[: -len(end)]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word  # change/changed


def words(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]


_INDEX = [(t, set(words(t["keywords"])), set(words(t["title"]))) for t in TOPICS]


def visible(topic: dict, can) -> bool:
    return topic["permission"] is None or can(topic["permission"])


def search(question: str, can, limit: int = 3) -> list[tuple[float, dict]]:
    asked = words(question)
    if not asked:
        return []
    scored = []
    for topic, keys, title in _INDEX:
        if not visible(topic, can):
            continue
        score = sum(2.0 if w in title else 1.0 for w in asked if w in keys or w in title)
        if score:
            scored.append((score, topic))
    scored.sort(key=lambda s: -s[0])
    return scored[:limit]


def suggestions(can, limit: int = 6) -> list[dict]:
    order = ["add-expense", "budgets", "bills", "invite", "reports", "loans", "recurring", "plans"]
    picked = [t for t in TOPICS if t["id"] in order and visible(t, can)]
    picked.sort(key=lambda t: order.index(t["id"]))
    return picked[:limit]


def ref(topic: dict) -> dict:
    return {"id": topic["id"], "title": topic["title"], "link": topic["link"]}


def _unique(refs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in refs:
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def answer(question: str, can) -> dict:
    hits = search(question, can)
    clear_winner = len(hits) == 1 or (len(hits) > 1 and hits[0][0] > hits[1][0])
    if hits and (hits[0][0] >= MIN_SCORE or clear_winner):
        best = hits[0][1]
        related = [ref(t) for s, t in hits[1:] if s >= MIN_SCORE]
        return {"answer": best["answer"], "topic": ref(best), "related": related, "source": "help"}
    return {
        "answer": "Sorry, I couldn't find that in the help. Try asking in other words, or "
        "pick one of these topics.",
        "topic": None,
        "related": _unique([ref(t) for _, t in hits] + [ref(t) for t in suggestions(can)])[:6],
        "source": "help",
    }
