"""Remove subtitle language directions, preserving dialogue about languages."""
import re

_LANGUAGES = ('испанск', 'русск', 'английск', 'французск', 'немецк', 'итальянск',
              'португальск', 'китайск', 'японск', 'корейск', 'арабск', 'польск',
              'украинск', 'тайск', 'вьетнамск', 'турецк', 'креольск', 'латинск')
_ROOT = '(?:' + '|'.join(_LANGUAGES) + ')'
_LANGUAGE = rf'(?:по[\s\-‐‑–—]*{_ROOT}и|на\s+{_ROOT}ом(?:\s+языке)?)'
_DIRECTION = rf'(?i:(?:(?:говорит|говорят|говоря|разговаривает|разговаривают|речь)\s+)?{_LANGUAGE})'
_BRACKETS = re.compile(rf'(?:\(\s*{_DIRECTION}\s*\)|\[\s*{_DIRECTION}\s*\]|'
                       rf'\{{\s*{_DIRECTION}\s*\}})')
# OCR often drops the brackets. Require a new capitalized sentence, delimiter,
# or end-of-caption; "По-русски это называется..." remains actual dialogue.
_LEADING = re.compile(rf'^\s*(?:[—–-]\s*)?{_DIRECTION}'
                      rf'(?:\s*[:：;,.—–-]\s*|\s+(?=[А-ЯЁA-Z«"„])|\s*$)')


def strip_language_directions(text):
    text = _BRACKETS.sub(' ', text)
    while True:
        cleaned = _LEADING.sub('', text, count=1)
        if cleaned == text:
            break
        text = cleaned
    text = re.sub(r'\s+([,.!?;:])', r'\1', text)
    return ' '.join(text.split()).strip(' |')
