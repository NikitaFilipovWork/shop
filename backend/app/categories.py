"""Розділи магазину: до якого великого розділу належить група товарів з Vivat.

На Vivat десятки дрібних груп («Ручки гелеві», «Стержні гелеві»…). У шапці сайту — лише великі розділи,
а групи стають їхніми підкатегоріями. Менеджер може все змінити: Категорії → «Входить у категорію».
"""

from sqlalchemy import Connection, text

# (початки слів у назві групи, slug розділу). Перший збіг перемагає, тож точніші правила — вище.
RULES: list[tuple[tuple[str, ...], str]] = [
    (("документ", "папк", "дисплей-книг", "контейнер"), "kantseliariia"),
    (("рюкзак", "ранц", "ранец"), "riukzaky"),
    (("пенал",), "penaly"),
    (("термос", "термокруж", "термочаш", "термопляш"), "termosy"),
    (("пляшк",), "pliashky"),
    (("сумк", "шопер", "портфел"), "sumky"),
    (
        (
            "ручк", "стержн", "стрижн", "фломастер", "маркер", "олівц", "олівец", "гумк", "ластик", "точилк", "чинк",
            "бейдж", "таймер", "зошит", "блокнот", "щоденник", "альбом", "папір", "паперу", "картон", "фарб", "пензл",
            "пластилін", "крейд", "клей", "клею", "ножиц", "лінійк", "циркул", "коректор", "степлер", "скоб", "скріп",
            "діркопробив", "файл", "калькулятор", "дошк", "обкладинк", "закладк", "стікер", "наліпк", "скотч", "лотк",
            "канц", "креслен", "письмов",
        ),
        "kantseliariia",
    ),
]


def department_slug(name: str) -> str | None:
    """Розділ для групи; None — група сама є розділом."""
    words = name.casefold().replace("’", "'").split()
    for starts, slug in RULES:
        if any(word.startswith(starts) for word in words):
            return slug
    return None


def arrange(connection: Connection) -> None:
    """Розкласти групи, створені з Vivat по розділах. Викликає міграція — один раз."""
    rows = connection.execute(text("SELECT id, name, slug, parent_id FROM categories")).all()
    departments = {slug: cid for cid, _name, slug, parent in rows if parent is None}
    known = {slug for _starts, slug in RULES}
    for cid, name, slug, parent in rows:
        target = departments.get(department_slug(name) or "")
        if parent is None and slug not in known and target is not None:
            connection.execute(text("UPDATE categories SET parent_id = :p WHERE id = :id"), {"p": target, "id": cid})
