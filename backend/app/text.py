"""Робота з текстом: адреси сторінок (slug) з українських назв."""

import re

# Офіційна транслітерація (постанова КМУ №55), спрощено. Перше значення — на початку слова.
_START = {"є": "ye", "ї": "yi", "й": "y", "ю": "yu", "я": "ya"}
_MIDDLE = {"є": "ie", "ї": "i", "й": "i", "ю": "iu", "я": "ia"}
_TABLE = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "ж": "zh", "з": "z",
    "и": "y", "і": "i", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "shch", "ь": "", "'": "", "’": "", "ʼ": "",
    # російські літери, що трапляються в назвах з Торгсофту
    "ы": "y", "э": "e", "ё": "yo", "ъ": "",
}


def slugify(text: str, fallback: str = "tovar") -> str:
    out = []
    prev_letter = False
    for ch in text.casefold():
        if ch in _START:
            out.append(_MIDDLE[ch] if prev_letter else _START[ch])
        else:
            out.append(_TABLE.get(ch, ch))
        prev_letter = ch.isalpha()
    slug = re.sub(r"[^a-z0-9]+", "-", "".join(out)).strip("-")
    return slug[:180] or fallback
