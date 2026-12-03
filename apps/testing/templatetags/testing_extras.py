import re

from django import template

register = template.Library()

TRANSLATION_RE = re.compile(r"^(?P<main>.+?)\s*\[(?P<translation>[^\[\]]+)\]\s*$", re.DOTALL)


@register.filter
def question_parts(text):
    """Разделяет текст вопроса на основную часть и перевод в квадратных скобках.

    Возвращает словарь {"main": ..., "translation": ...}; перевод — только если
    квадратные скобки стоят в конце текста, иначе translation пустой.
    """
    text = (text or "").strip()
    match = TRANSLATION_RE.match(text)
    if match:
        return {
            "main": match.group("main").strip(),
            "translation": f"[{match.group('translation').strip()}]",
        }
    return {"main": text, "translation": ""}
