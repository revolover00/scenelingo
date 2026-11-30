"""Shared structural checks for generated and transcript-selected expressions."""
import re


def useful_expression(text, language):
    if not isinstance(text, str) or '\n' in text or not 2 <= len(text.strip()) <= 60:
        return False
    words = text.split()
    if language not in {'zh', 'ja'} and not 2 <= len(words) <= 7:
        return False
    if len({w.casefold() for w in words}) != len(words):
        return False
    lowered = text.casefold()
    return not any(term in lowered for term in (
        'fossil', 'photosynthesis', 'requires very', 'special circumstances',
        'requires special', 'evolution requires', 'mitosis'))
