"""Qidiruv uchun matnni moslashtirish va AI javobini Telegram HTML'iga tozalash."""

from __future__ import annotations

import html
import math
import re
from difflib import SequenceMatcher

_CYRILLIC = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
})


def normalize(text: str) -> str:
    """Lotin/kirill va talaffuz farqlarini yo'qotadi: "CeraVe" va "Цераве" bir xil bo'ladi."""
    text = re.sub(r"['‘’ʻʼ`´]", "", (text or "").lower()).translate(_CYRILLIC)
    text = text.replace("ph", "f").replace("ts", "s").replace("ch", "ç")
    text = re.sub(r"c(?=[eiy])", "s", text).replace("c", "k")
    return re.sub(r"([a-zç])\1+", r"\1", text)


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zç]+|\d+", normalize(text))


def _word(text: str) -> str:
    return "".join(tokenize(text))


_STOPWORDS = {_word(w) for w in (
    "narx narxi qancha bormi bor kerak sotib olish uchun va the for ml gr цена нархи сколько есть купить"
).split()}

_SYNONYMS = [
    {_word(w) for w in group.split()}
    for group in (
        "krem cream",
        "serum syvorotka сыворотка zardob",
        "shampun shampoo",
        "toner tonik",
        "penka foam",
        "maska mask",
    )
]


def query_terms(query: str) -> list[str]:
    tokens = tokenize(query)
    useful = [t for t in tokens if t not in _STOPWORDS and (len(t) > 1 or t.isdigit())]
    return list(dict.fromkeys(useful or tokens))


def similar_words(term: str, vocabulary: set[str]) -> set[str]:
    """Lug'atdagi so'rov so'ziga mos so'zlar (qo'shimcha va kichik imlo xatolari bilan)."""
    variants = {term}
    for group in _SYNONYMS:
        if term in group:
            variants |= group
    found = variants & vocabulary
    if term.isdigit():
        return found
    matcher = SequenceMatcher(autojunk=False)
    matcher.set_seq2(term)
    for word in vocabulary:
        if len(term) >= 4 and word.startswith(term):
            found.add(word)
        elif len(term) >= 5 and abs(len(word) - len(term)) <= 2:
            matcher.set_seq1(word)
            if matcher.quick_ratio() >= 0.8 and matcher.ratio() >= 0.8:
                found.add(word)
    return found


def required_matches(terms: int) -> int:
    return terms if terms <= 2 else math.ceil(terms * 2 / 3)


_TAG = re.compile(r"(</?(?:b|i|code)>|</a>|<a href=\"https?://[^\"<>]+\">)")


def sanitize_html(text: str) -> str:
    """AI matnida faqat <b>, <i>, <code>, <a> qoladi; teglar juftligi ta'minlanadi."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text or "")
    text = re.sub(r"(?m)^#{1,6}\s*(.+)$", r"<b>\1</b>", text)
    text = re.sub(r"(?m)^(\s*)\* ", r"\1• ", text)
    out: list[str] = []
    stack: list[str] = []
    for index, part in enumerate(_TAG.split(text)):
        if not index % 2:
            out.append(html.escape(html.unescape(part), quote=False))
            continue
        name = re.match(r"</?(\w+)", part).group(1)
        if not part.startswith("</"):
            stack.append(name)
            out.append(part)
        elif name in stack:
            while stack:
                top = stack.pop()
                out.append(f"</{top}>")
                if top == name:
                    break
    out.extend(f"</{name}>" for name in reversed(stack))
    return "".join(out)
