"""Language choices and script-aware selection, shared by UI and providers."""
import re

LANGUAGES = {"zh": "中文", "ja": "日语", "de": "德语", "en": "英语"}
MAX_LOOKUP_LENGTH = 1800
NATIVE_NAMES = {"zh": "中文", "ja": "日本語", "de": "Deutsch", "en": "English"}
PROMPT_NAMES = {"zh": "简体中文", "ja": "Japanese", "de": "German", "en": "English"}
BADGES = {"zh": "中", "ja": "日", "de": "德", "en": "英"}
LEARNING_VIEWS = {"learning", "english"}  # Read preferences from earlier versions.
GUIDED_VIEWS = {"structure", "chunks"}

_LATIN_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ž]+")
_CJK_SCRIPT = re.compile(r"[ぁ-ゖァ-ヺｦ-ﾝ㐀-鿿]")
_QUOTED_TEXT = re.compile(r'“[^”\r\n]+”|"[^"\r\n]+"|「[^」\r\n]+」|『[^』\r\n]+』')
_ENGLISH_CONTROL_COMMAND = (
    r"\s*(?:please\s+)?(?:click|tap|press|choose|select|open|close|enable|disable|double[- ]click)"
    r"(?:\s+on)?"
)
_UNQUOTED_CONTROL_LABEL = re.compile(
    rf"(?:^|(?<=[.!?。！？\n])){_ENGLISH_CONTROL_COMMAND}\s+(?:"
    r"(?P<label>[㐀-鿿]{1,16})(?=\s+(?:before|after|to|when|if|and|or|from|in|then)\b"
    r"|\s*[,，;；]\s*(?:then|and|or)\b)"
    r"|(?!是(?:指|要|点[击擊]|单[击擊])|(?:意[为為]|表示|指的是)[㐀-鿿])"
    r"(?P<short_label>[㐀-鿿]{1,6})(?=\s*(?:[.!?。！？](?=\s*(?:[A-Za-z]|$))|$)))",
    re.I,
)


def quoted_cjk_labels(text):
    return (match for match in _QUOTED_TEXT.finditer(text) if _CJK_SCRIPT.search(match.group()))


def cjk_label_spans(text):
    """Find literal labels in quotes or immediately after an English UI command."""
    labels = [(match.start() + 1, match.end() - 1, match.group()[1:-1]) for match in quoted_cjk_labels(text)]
    for match in _UNQUOTED_CONTROL_LABEL.finditer(text):
        start, end = match.span(match.lastgroup)
        if not any(start < right and end > left for left, right, _ in labels):
            labels.append((start, end, text[start:end]))
    return sorted(labels)


def language_name(code):
    return LANGUAGES.get(code, code)


def selection_language(text, learning="en", native="zh"):
    """Use the dominant script in mixed selections, ignoring numbers and punctuation."""
    unquoted = text
    labels = cjk_label_spans(text)
    for start, end, _ in reversed(labels):
        unquoted = unquoted[:start] + " " + unquoted[end:]
    if labels and not _CJK_SCRIPT.search(unquoted):
        before_label = text[:labels[0][0]].rstrip().rstrip('“"「『').rstrip()
        if re.fullmatch(_ENGLISH_CONTROL_COMMAND, before_label, re.I) or _UNQUOTED_CONTROL_LABEL.search(text):
            return "en"
        if len(_LATIN_WORD.findall(unquoted)) >= 3:
            text = unquoted
    latin = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ž]", text))
    kana = len(re.findall(r"[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9d]", text))
    han = len(re.findall(r"[\u3400-\u9fff]", text))
    words = set(re.findall(r"[a-zäöüß]+", text.casefold())) if latin else set()
    german = len(words & {"der", "die", "das", "ein", "eine", "ich", "du", "ist", "sind", "nicht", "und", "mit", "von", "für", "auf"})
    english = len(words & {"the", "a", "an", "i", "you", "is", "are", "not", "and", "with", "to", "of", "for", "on", "in", "this", "that"})
    # Long Latin product names or menu labels alone do not turn CJK text into English.
    latin_prose = latin > kana + han and max(english, german) >= 2
    if kana + han and not latin_prose:
        if kana:
            return "ja"
        return "ja" if learning == "ja" else "zh"
    if latin:
        if german >= 2 and german - english >= 2:
            return "de"
        if english >= 2 and english - german >= 2:
            return "en"
        if learning in {"en", "de"}:
            return learning
        return native if native in {"en", "de"} else "en"
    return learning


def is_supported_selection(text):
    return (bool(text.strip()) and len(text) <= MAX_LOOKUP_LENGTH
            and bool(re.search(r"[A-Za-zÀ-ž\u3040-\u30ff\u3400-\u9fff]", text)))
