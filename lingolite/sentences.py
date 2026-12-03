"""Offline sentence translation and dictionary/grammar reading aids. No LLM.

The small CTranslate2 translation package is independent of the dictionary.
An English reading guide is analysis plus attested definitions, never a fabricated
whole-sentence paraphrase. Optional libraries are loaded only for sentences.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from unicodedata import normalize as unicode_normalize

from .contextual import electrical_term_spans, out_of_box_readiness
from .dictionary import DATA_DIR, OfflineDictionary, normalize
from .languages import MAX_LOOKUP_LENGTH, cjk_label_spans
from .models import Capability, Clause, FragmentTranslation, GlossaryItem, LookupResult, ReadingGuide
from .paths import application_directory
from .reading_syntax import reading_connectors, reading_spans, reading_word_parts
from .reading_translation import (clarify_unmasked_reading_english, prepare_reading_english, reading_fragment_hint,
                                  reading_modal_fragment, reading_term_spans, reading_translation_issues)

PROJECT_MODELS = application_directory() / "models"
_HEX_LITERAL = re.compile(r"(?<![A-Za-z0-9_])0x[0-9a-f]+(?![A-Za-z0-9_])", re.I)
_NUMBER = r"(?<![A-Za-z0-9_.])[-−+]?(?:0[xX][0-9a-fA-F]+|\d+(?:[.,]\d+)*(?:[eE][-+]?\d+)?)"
_PSI_QUANTITY = re.compile(rf"({_NUMBER})\s*psi(?![A-Za-z0-9_])", re.I)
_BARE_FAN_STATUS = re.compile(r"\Afans?\s+stopped(?=[.!]?\Z)", re.I)
_CONTINUE_COMMAND = re.compile(
    r"\A((?:please\s+)?(?:select|choose|click|tap|press)\s+(?:on\s+)?(?:[㐀-鿿]+|0x[0-9a-f]+))"
    r"\s+to continue(?=[.!]?\Z)", re.I,
)
_TECHNICAL_ID = re.compile(r"`([A-Za-z_][A-Za-z0-9_.]*)`|\b((?=[A-Z0-9_]*[0-9_])[A-Z][A-Z0-9_]{2,})\b")
_ELECTRICAL_DRAW = re.compile(
    r"(?:(?P<device>(?<![\w-])(?:fans?|boards?)\s+))?(?P<verb>\b(?:draws?|drawing|drew|drawn)\b)(?=\s+(?:"
    r"(?:(?:no (?:more|less) than|(?:more|less) than|at (?:most|least)|up to|"
    r"under|over|about|approximately)\s+)?\d+(?:\.\d+)?\s*(?:(?-i:[µμumnk]?A)|amps?|amperes?)\b|"
    r"(?:(?:less|more|additional|some|enough|no|too much|too little)\s+)?(?:electrical\s+)?current\b"
    r"(?=\s*(?:[.,;:!?)]|$)|\s+(?:from|through|when|while|in|at|than|to)\b)))",
    re.I,
)
_CONSUME = {"draw": "consume", "draws": "consumes", "drawing": "consuming",
            "drew": "consumed", "drawn": "consumed"}
_POWER_OFF = re.compile(
    r"\b(?:power(?:\s+supply)?\s+"
    r"(?:(?:must|should|can|may|will|shall|would|could|needs?\s+to|has\s+to|have\s+to)\s+)?"
    r"(?P<not_remain>not\s+)?(?:remain|remains|stay|stays)\s+|"
    r"(?P<not_keep>\b(?:do not|don['’]t|never)\s+)?keep\s+(?:the\s+)?power(?:\s+supply)?\s+)"
    r"(?P<state>(?:(?:switched|turned|powered)\s+)?off)\b"
    r"(?=\s*(?:$|[.,;:!?)]|\b(?:until|before|after|when|while|during|throughout|for|if|unless|and|or|but)\b))",
    re.I,
)
_NOT_NEGATED = r"(?<![不勿未别])(?<!不能)(?<!不得)(?<!不要)(?<!不应)(?<!无需)(?<!禁止)"
_OFF_ACTION = _NOT_NEGATED + r"(?:关闭|关掉|关断|关着|断开|切断|停用|断电)"
_POWER_STATE_PREFIX = (
    r"(?:电源|供电)(?:(?:在)?[^,，。；;!?！？\n]{1,10}(?:前|期间))?"
    r"(?:\s|必须|需要|应当|应该|一直|始终|保持|处于|仍然|请|应|须|要|需|被)*"
)
_POWER_OFF_IN_CHINESE = re.compile(
    rf"{_POWER_STATE_PREFIX}{_OFF_ACTION}"
    rf"|{_OFF_ACTION}(?:\s|了|该|主|的|设备)*(?:电源|供电)"
    rf"|{_NOT_NEGATED}(?:保持|持续|一直|必须|应当|请)\s*(?:断电|不通电)"
    r"|(?:勿|不得|不要|禁止|不能|别)\s*(?:接通|打开|开启|恢复)\s*(?:电源|供电)"
    r"|(?:电源|供电)\s*(?:不得|勿|不能|不要|别)\s*(?:接通|打开|开启|恢复)"
)
_POWER_ON_IN_CHINESE = re.compile(
    rf"{_POWER_STATE_PREFIX}{_NOT_NEGATED}(?:开启|打开|接通|通电|启动|运行)"
    rf"|{_NOT_NEGATED}(?:接通|开启|打开|恢复)\s*(?:电源|供电)"
)
_WIRE_COLORS = {
    "red": "红", "black": "黑", "white": "白", "blue": "蓝", "green": "绿",
    "yellow": "黄", "brown": "棕", "orange": "橙", "gray": "灰", "grey": "灰",
}
_WIRING_ACTION = r"connect|reconnect|attach|disconnect|detach"
_WIRE_REFERENCE = (
    rf"\b(?:(?:the|a|an)\s+)?(?:(?P<color>{'|'.join(_WIRE_COLORS)})\s+)?"
    r"(?:wire(?![\s\u2010\u2011-]+service\b)|cable(?![\s\u2010\u2011-]+(?:cars?|railway|trams?|network|service)\b)"
    r"|lead(?![\s\u2010\u2011-]+singer\b))\b"
)
_TERMINAL_NUMBER = r"(?:[A-Za-z]{1,8}[-_]?)?\d+[A-Za-z]?"
_TERMINAL_REFERENCE = (
    rf"\b(?:the\s+)?(?P<terminal>terminal\s+(?P<number>{_TERMINAL_NUMBER}))\b(?![.-][A-Za-z0-9])"
)
_WIRING_PREPOSITION = r"\s+(?:to|from)\s+"
_PASSIVE_WIRING_ACTION = (
    r"\s+(?:is|are|was|were|(?:must|should|may|can|will|shall)\s+(?:not\s+)?be)"
    r"\s+(?:not\s+)?(?:connected|reconnected|attached|disconnected|detached)"
)
_WIRE_TERMINAL = re.compile(
    rf"\b(?:(?P<action>{_WIRING_ACTION})\s+)?{_WIRE_REFERENCE}{_WIRING_PREPOSITION}{_TERMINAL_REFERENCE}", re.I,
)
_OTHER_WIRE_TERMINAL_ORDERS = (
    re.compile(rf"{_WIRE_REFERENCE}{_PASSIVE_WIRING_ACTION}{_WIRING_PREPOSITION}{_TERMINAL_REFERENCE}", re.I),
    re.compile(rf"{_TERMINAL_REFERENCE}{_PASSIVE_WIRING_ACTION}{_WIRING_PREPOSITION}{_WIRE_REFERENCE}", re.I),
    re.compile(rf"\b(?:{_WIRING_ACTION})\s+{_TERMINAL_REFERENCE}{_WIRING_PREPOSITION}{_WIRE_REFERENCE}", re.I),
)
_WIRE_IN_CHINESE = r"(?:色(?:的)?)?(?:电线|导线|电缆|引线|线)"
_COLORED_WIRE_IN_CHINESE = rf"([{''.join(sorted(set(_WIRE_COLORS.values())))}]){_WIRE_IN_CHINESE}"
_TERMINAL_LABEL_IN_CHINESE = (
    r"端子\s*({number})(?![A-Za-z0-9_]|[.-][A-Za-z0-9])"
    r"|(?<![A-Za-z0-9_.-])({number})\s*(?:号|#)?\s*(?:接线)?端子"
)


def _wiring_terminals(text):
    previous_end = None
    for match in _WIRE_TERMINAL.finditer(text):
        if match["action"] or (previous_end is not None and re.fullmatch(
            r"\s*,?\s*(?:and|or)\s+|\s*,\s*", text[previous_end:match.start()], re.I,
        )):
            yield match
            previous_end = match.end()
    for pattern in _OTHER_WIRE_TERMINAL_ORDERS:
        yield from pattern.finditer(text)


def _clarify_device_instructions(text):
    for match in reversed(list(_wiring_terminals(text))):
        # With masked terminal labels, "attach" keeps the wire as the object of the command.
        action = match.groupdict().get("action")
        if action and action.casefold() == "connect":
            start, end = match.span("action")
            text = text[:start] + ("Attach" if action[0].isupper() else "attach") + text[end:]
    for match in reversed(list(_POWER_OFF.finditer(text))):
        start, end = match.span("state")
        if match["state"].lower().split()[0] not in ("switched", "turned"):
            text = text[:start] + "switched off" + text[end:]
    return text


def _wiring_terminal_preserved(match, translated, parallel_pairs):
    number = re.escape(match["number"])
    label = "(?:" + _TERMINAL_LABEL_IN_CHINESE.format(number=number) + ")"
    if not match["color"]:
        return re.search(label, translated) is not None
    color = _WIRE_COLORS[match["color"].casefold()]
    if (color, match["number"]) in parallel_pairs:
        return True
    wire = color + _WIRE_IN_CHINESE
    gap = rf"(?:(?!端子|{_COLORED_WIRE_IN_CHINESE})[^,，。；;.!?！？\n]){{0,12}}?"
    modifier = r"(?:(?:不得|不能|必须|应该|应当|尚未|没有|未|不|须|需|应|被)\s*)*"
    return re.search(
        rf"{wire}{gap}{label}|{label}\s*{modifier}(?:(?:连接|接|连)(?:至|到|上)?|与)\s*{wire}", translated,
    ) is not None


def _parallel_wiring_pairs(translated):
    for clause in re.split(r"[,，。；;.!?！？\n]", translated):
        if "分别" not in clause:
            continue
        colors = re.findall(_COLORED_WIRE_IN_CHINESE, clause)
        numbers = [after or before for after, before in
                   re.findall(_TERMINAL_LABEL_IN_CHINESE.format(number=_TERMINAL_NUMBER), clause)]
        if len(colors) == len(numbers) >= 2:
            yield from zip(colors, numbers)


def _power_off_preserved(translated):
    power_off = _POWER_OFF_IN_CHINESE.search(translated)
    power_on = _POWER_ON_IN_CHINESE.search(translated)
    return power_off is not None and (power_on is None or power_off.start() < power_on.start())


def _prepare_technical_english(text):
    def replace_verb(match):
        verb = match.group("verb")
        replacement = _CONSUME[verb.lower()]
        device = match.group("device") or ""
        if device:
            qualifier = "cooling " if device.casefold().startswith("fan") else "circuit "
            if not text[:match.start()].casefold().endswith(qualifier):
                device = (qualifier.capitalize() if device[0].isupper() else qualifier) + device.lower()
        return device + (replacement.capitalize() if verb[0].isupper() else replacement)

    text = _BARE_FAN_STATUS.sub(lambda match: "The " + match.group().lower(), text)
    text = _CONTINUE_COMMAND.sub(lambda match: "To continue, " + match[1][0].lower() + match[1][1:], text)
    for match in reversed(list(out_of_box_readiness(text))):
        start, end = match.span("idiom")
        text = text[:start] + "immediately without any setup" + text[end:]
    return _ELECTRICAL_DRAW.sub(replace_verb, text)


def _mask_literals(text):
    spans = cjk_label_spans(text)
    hex_matches = list(_HEX_LITERAL.finditer(text))
    existing = {match.group().casefold() for match in hex_matches}
    identifiers = [match.span(1 if match.group(1) else 2) for match in _TECHNICAL_ID.finditer(text)]
    originals = [(start, end, text[start:end]) for start, end in identifiers + [match.span() for match in hex_matches]]
    pressure = [(match.start(), match.end(), match.group()) for match in _PSI_QUANTITY.finditer(text)]
    terminals = [(*match.span("terminal"), f"端子 {match['number']}") for match in _wiring_terminals(text)]
    # A terminal label such as TB1 is already protected by the larger wiring span.
    for start, end, value in (*terminals, *pressure, *originals, *electrical_term_spans(text), *reading_term_spans(text)):
        if not any(start < right and end > left for left, right, _ in spans):
            spans.append((start, end, value))
    # Use short hex values as anchors. Check that each anchor survives
    # decoding exactly once before restoring the original values.
    anchors = (f"0x{value:02X}" for value in range(255, 15, -1)
               if f"0x{value:02x}" not in existing)
    replacements = {}
    parts = []
    cursor = 0
    for (start, end, value), anchor in zip(sorted(spans), anchors):
        parts.extend((text[cursor:start], anchor))
        replacements[anchor.casefold()] = value
        cursor = end
    return "".join(parts) + text[cursor:], replacements


def _restore_literals(text, replacements):
    if not replacements:
        return text
    matches = Counter(match.group().casefold()
                      for match in _HEX_LITERAL.finditer(text) if match.group().casefold() in replacements)
    if matches != Counter(replacements.keys()):
        return None
    return _HEX_LITERAL.sub(lambda match: replacements.get(match.group().casefold(), match.group()), text)


class SentenceUnavailable(RuntimeError):
    pass


def install_translation_package(archive: Path, destination: Path) -> Path:
    """Import validated data files only; never extract paths or execute model code."""
    archive, destination = Path(archive).resolve(), Path(destination).resolve()
    with zipfile.ZipFile(archive) as source:
        metadata_names = [name for name in source.namelist() if name.count("/") == 1 and name.endswith("/metadata.json")]
        if len(metadata_names) != 1:
            raise ValueError("此包不是受支持的 Argos 单语言对数据包。")
        meta_name = metadata_names[0]
        if source.getinfo(meta_name).file_size > 64 * 1024:
            raise ValueError("模型元数据过大。")
        prefix = meta_name.rsplit("/", 1)[0] + "/"
        meta = json.loads(source.read(meta_name))
        language = meta.get("to_code", "")
        source_language = meta.get("from_code", "")
        from .languages import LANGUAGES
        if source_language not in LANGUAGES or language not in LANGUAGES or source_language == language:
            raise ValueError("请选择中、日、德、英之间的不同语言对离线包。")
        required = ("metadata.json", "sentencepiece.model", "model/model.bin")
        if any(prefix + name not in source.namelist() for name in required):
            raise ValueError("需要 CTranslate2 + SentencePiece 格式，其他架构暂不支持。")
        if not any(prefix + "model/" + name in source.namelist() for name in
                   ("config.json", "shared_vocabulary.txt", "shared_vocabulary.json")):
            raise ValueError("离线模型缺少配置或词表。")
        permitted = [name for name in source.namelist() if name.startswith(prefix) and
                     (name[len(prefix):] in {"metadata.json", "sentencepiece.model", "README.md", "LICENSE", "LICENSE.txt"}
                      or name[len(prefix):].startswith("model/")) and not name.endswith("/")]
        if any(source.getinfo(name).file_size > 600 * 1024 * 1024 for name in permitted):
            raise ValueError("模型文件过大，超出首版导入范围。")
        if sum(source.getinfo(name).file_size for name in permitted) > 800 * 1024 * 1024:
            raise ValueError("模型包展开大小超出范围。")
        destination.mkdir(parents=True, exist_ok=True)
        target = (destination / f"{source_language}-{language}").resolve()
        if not target.is_relative_to(destination):
            raise ValueError("模型目标路径越界。")
        with tempfile.TemporaryDirectory(prefix="import-", dir=destination) as temporary:
            staging = Path(temporary).resolve()
            if not staging.is_relative_to(destination):
                raise ValueError("临时模型路径越界。")
            for name in permitted:
                raw = name[len(prefix):]
                relative = PurePosixPath(raw)
                if relative.is_absolute() or ".." in relative.parts or ":" in raw or "\\" in raw:
                    raise ValueError("模型包包含非法路径。")
                file = staging.joinpath(*relative.parts)
                file.parent.mkdir(parents=True, exist_ok=True)
                with source.open(name) as reader, file.open("wb") as writer:
                    shutil.copyfileobj(reader, writer)
            (staging / "import.json").write_text(json.dumps({"archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                "from_code": source_language, "to_code": language, "package_version": meta.get("package_version"),
                "format": "CTranslate2 + SentencePiece; stanza weights not imported"}, indent=2), encoding="utf-8")
            if target.exists():
                # Stable explicit path; an import is not allowed to overwrite a live model.
                raise ValueError("此语言对已经安装，请选择另一个模型目录。")
            shutil.move(str(staging), target)
    return target


class OfflineSentenceTranslator:
    def __init__(self, model_dirs: tuple[Path, ...] = (PROJECT_MODELS,)):
        self.model_dirs = tuple(Path(p) for p in model_dirs)
        self._loaded: dict[str, tuple] = {}
        self._engine_lock = threading.Lock()
        self.last_used = 0.0

    def release_if_idle(self, now=None, idle_seconds=180):
        if not self._engine_lock.acquire(blocking=False):
            return False
        try:
            if not self._loaded or (time.monotonic() if now is None else now) - self.last_used < idle_seconds:
                return False
            for translator, _, _ in self._loaded.values():
                translator.unload_model(to_cpu=False)
            self._loaded.clear()
            return True
        finally:
            self._engine_lock.release()

    def find_package(self, target: str, source: str = "en") -> Path | None:
        for directory in self.model_dirs:
            for candidate in (directory / f"{source}-{target}", directory / f"translate-{source}_{target}-1_9"):
                metadata = candidate / "metadata.json"
                if metadata.exists():
                    meta = json.loads(metadata.read_text(encoding="utf-8"))
                    if meta.get("from_code") == source and meta.get("to_code") == target:
                        return candidate
        return None

    def translate(self, text: str, target: str, source: str = "en") -> str:
        with self._engine_lock:
            try:
                route = self.route(target, source)
                keep = {a + "-" + b for a,b in zip(route, route[1:])}
                for key in list(self._loaded):
                    if key not in keep:
                        self._loaded.pop(key)[0].unload_model(to_cpu=False)
                return self._translate(text, target, source)
            finally:
                self.last_used = time.monotonic()

    def route(self, target, source="en"):
        if self.find_package(target, source) is None and source != "en" and target != "en":
            if self.find_package("en", source) and self.find_package(target, "en"):
                return (source, "en", target)
        return (source, target)

    def _translate(self, text: str, target: str, source: str = "en") -> str:
        if source == target:
            return text
        path = self.find_package(target, source)
        if path is None:
            if len(self.route(target, source)) == 3:
                intermediate = self._translate(text, "en", source)
                return self._translate(intermediate, target, "en")
            from .languages import language_name
            raise SentenceUnavailable(f"尚未安装{language_name(source)} ({source}) → {language_name(target)} ({target}) 的离线翻译包，可在设置中导入，或配置联网句子服务。学习语言阅读仍可使用。")
        key = f"{source}-{target}"
        if key not in self._loaded:
            try:
                import ctranslate2
                import sentencepiece
            except ImportError as error:
                raise SentenceUnavailable("离线翻译运行时未安装，请按 README 安装 requirements-sentences.txt。") from error
            meta = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
            # Some Windows runtimes cannot open a non-ASCII model path.
            tokenizer = sentencepiece.SentencePieceProcessor(model_proto=(path / "sentencepiece.model").read_bytes())
            model_path = str(path / "model")
            files = None if model_path.isascii() else {p.name: p.read_bytes() for p in (path / "model").iterdir() if p.is_file()}
            translator = ctranslate2.Translator(model_path, device="cpu", compute_type="int8", files=files,
                                                inter_threads=1, intra_threads=min(4, os.cpu_count() or 1))
            self._loaded[key] = (translator, tokenizer, meta.get("target_prefix", ""))
        translator, tokenizer, prefix = self._loaded[key]
        pieces = [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if part.strip()]

        def decode(parts):
            tokens = [tokenizer.encode(part, out_type=str) for part in parts]
            if any(len(sequence) > 180 for sequence in tokens):
                raise SentenceUnavailable("句子过长，请选择更短的句子，以保持离线翻译质量。")
            batches = translator.translate_batch(tokens, target_prefix=[[prefix]] * len(tokens) if prefix else None,
                        beam_size=4, replace_unknowns=True, max_decoding_length=256)
            return [tokenizer.decode(batch.hypotheses[0]).replace("▁", " ").removeprefix(prefix).strip()
                    for batch in batches]

        if source == "en" and target == "zh":
            pieces = [_clarify_device_instructions(prepare_reading_english(part)) for part in pieces]
            masked = [_mask_literals(part) for part in pieces]
            values = [_restore_literals(value, replacements) for value, (_, replacements)
                      in zip(decode([_prepare_technical_english(part) for part, _ in masked]), masked)]
            retry = [index for index, value in enumerate(values) if value is None]
            if retry:
                originals = [_prepare_technical_english(clarify_unmasked_reading_english(pieces[index])) for index in retry]
                for index, value in zip(retry, decode(originals)):
                    values[index] = value
        else:
            values = decode(pieces)
        if not any(values):
            raise SentenceUnavailable("离线引擎没有返回译文，请重试或缩短选区。")
        for value in values:
            repeated = re.search(r"(.{2,24}?)\1{7,}", value)
            if repeated and len(repeated.group()) > len(value) * .45:
                raise SentenceUnavailable("离线译文出现异常重复，已停止显示。请调整选句，或使用已配置的联网句子服务。")
        return "\n".join(values)


CONNECTORS = {
    "although": "Although introduces a contrast: the main statement is still true despite this clause.",
    "though": "Though introduces a contrast or concession.",
    "because": "Because introduces a reason for another part of the sentence.",
    "unless": "Unless introduces a condition: except if the following situation happens.",
    "if": "If introduces a condition or an indirect question; use the surrounding clause to decide.",
    "while": "While can relate two events in time or contrast two statements.",
    "despite": "Despite introduces a circumstance that does not prevent the main event.",
    "however": "However signals a contrast with the previous idea.",
    "therefore": "Therefore introduces a result or conclusion.",
}


class DictionaryReadingGuide:
    def __init__(self, dictionary: OfflineDictionary):
        self.dictionary = dictionary
        self._parser = None

    def read(self, text: str) -> ReadingGuide:
        """Immediate continuous reading. Resolve dictionary senses only on click.

        The compact view no longer displays syntax analysis, so loading a parser
        and looking up every token on every selection would only add latency.
        """
        words = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", text)[:180]
        phrases = [" ".join(words[i:i+size]) for size in (3, 2) for i in range(len(words)-size+1)]
        attested = self.dictionary.exact_terms(phrases)
        expressions = tuple(GlossaryItem(term, "", "") for term in dict.fromkeys(phrases) if normalize(term) in attested)
        return ReadingGuide(expressions=expressions, source="Offline dictionaries · on-demand lookup",
                            limitations="Original sentence with on-demand word definitions; not a whole-sentence explanation.")

    def _load_parser(self):
        if self._parser is None:
            try:
                import spacy
                self._parser = spacy.load("en_core_web_sm", exclude=["ner"])
            except (ImportError, OSError, ValueError):
                return None
        return self._parser

    def structure(self, text):
        connectors = reading_connectors(text)
        main, parts = (), ()
        notice = "未安装英文句法模型，仍可点词。"
        if (parser := self._load_parser()) is not None:
            doc = parser(text)
            main, uncertain = reading_spans(doc)
            parts = reading_word_parts(doc)
            notice = "部分结构待核对，仍可点词。" if uncertain and main else "结构待核对，仍可点词。" if uncertain else ""
        return ReadingGuide(main_spans=main, connector_spans=connectors, word_parts=parts,
                            source="离线阅读", structure_notice=notice,
                            limitations="高亮供阅读参考，可点词或拖选短语。")

    def explain(self, text: str) -> ReadingGuide:
        parser = self._load_parser()
        clauses: list[Clause] = []
        notes: list[str] = []
        candidates: list[tuple[str, str]] = []
        words = re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", text)
        if parser is not None:
            doc = parser(text)
            for sentence in list(doc.sents)[:3]:
                root = sentence.root
                subjects = [child for child in root.children if child.dep_ in {"nsubj", "nsubjpass", "csubj"}]
                if subjects:
                    subject = subjects[0]
                    # A noun chunk retains determiners/modifiers but excludes relative clauses.
                    chunk = next((chunk for chunk in doc.noun_chunks if chunk.root == subject), None)
                    clauses.append(Clause("Subject", chunk.text if chunk else subject.text))
                verb_parts = sorted([root] + [c for c in root.children if c.dep_ in {"aux", "auxpass", "neg", "prt"}], key=lambda t:t.i)
                clauses.append(Clause("Main verb", " ".join(t.text for t in verb_parts)))
                for child in root.children:
                    if child.dep_ in {"dobj", "attr", "acomp", "oprd", "dative"}:
                        subtree = sorted(child.subtree, key=lambda t:t.i)
                        clauses.append(Clause("Object / complement", doc[subtree[0].i:subtree[-1].i+1].text))
                for token in sentence:
                    if token.dep_ in {"relcl", "advcl", "ccomp", "xcomp"}:
                        subtree = sorted(token.subtree, key=lambda t:t.i)
                        role = {"relcl":"Relative clause", "advcl":"Adverbial clause", "ccomp":"Content clause", "xcomp":"Verb complement"}[token.dep_]
                        clauses.append(Clause(role, doc[subtree[0].i:subtree[-1].i+1].text))
                        if token.dep_ == "relcl":
                            relative = next((t for t in subtree if t.lower_ in {"who", "whom", "whose", "which", "that"}), None)
                            if relative:
                                notes.append(f'“{relative.text}” introduces more information about “{token.head.text}”.')
                if any(t.dep_ == "auxpass" for t in verb_parts):
                    notes.append("Passive voice: the grammatical subject receives the action; the doer may be omitted.")
            for token in doc:
                particles = [c.text for c in token.children if c.dep_ == "prt"]
                if particles:
                    candidates.append((token.lemma_ + " " + " ".join(particles), "v"))
            candidates.extend((token.lemma_, {"VERB":"v", "NOUN":"n", "ADJ":"a", "ADV":"r"}[token.pos_])
                              for token in doc if token.pos_ in {"VERB","NOUN","ADJ","ADV"} and not token.is_stop)
        phrase_candidates = [(" ".join(words[i:i+length]), "") for length in range(5, 1, -1)
                             for i in range(max(0,len(words)-length+1))]
        exact = self.dictionary.exact_terms(term for term, _ in phrase_candidates)
        candidates = [(term, pos) for term, pos in phrase_candidates if normalize(term) in exact] + candidates
        if parser is None:
            notes.append("Grammar parser is not installed. This view currently shows dictionary expressions only.")
            candidates.extend((word, "") for word in words if len(word) > 4)
        for word in words:
            if word.casefold() in CONNECTORS and CONNECTORS[word.casefold()] not in notes:
                notes.append(CONNECTORS[word.casefold()])
        expressions = []
        seen = set()
        for term, pos in candidates:
            key = normalize(term)
            if key in seen:
                continue
            seen.add(key)
            if " " not in key and any(" " in item.term and key in normalize(item.term).split() for item in expressions):
                continue
            result = self.dictionary.lookup(term)
            if not result.entries:
                continue
            entry = result.entries[0]
            # Keep explicit phrase matches; reject accidental reductions of whole clauses.
            if " " in term and entry.match != "exact":
                continue
            sense = next((s for s in entry.senses if not pos or s.part_of_speech == pos), entry.senses[0])
            expressions.append(GlossaryItem(entry.headword, sense.definition, sense.part_of_speech))
            if len(expressions) >= 6:
                break
        return ReadingGuide(tuple(clauses[:8]), tuple(expressions), tuple(notes[:4]),
                            "WordNet 3.0 + spaCy dependency parser" if parser else "WordNet 3.0",
                            "Dictionary senses and syntax are reading aids, not a verified whole-sentence paraphrase. Context and pronoun references may remain ambiguous.")


def translation_warning(source, translated, source_language="en"):
    """Flag observable fidelity risks in an offline Chinese translation."""
    source = unicode_normalize("NFKC", source)
    translated = unicode_normalize("NFKC", translated)
    def values(text):
        return Counter(value.replace(",", "").replace("−", "-") for value in re.findall(_NUMBER, text))

    missing = values(source) - values(translated)
    units = {"μA": "微安", "mA": "毫安", "A": "安", "mV": "毫伏", "V": "伏", "MHz": "兆赫",
             "kHz": "千赫", "Hz": "赫", "ms": "毫秒", "μs": "微秒", "ns": "纳秒", "mm": "毫米",
             "Ω": "欧姆", "kΩ": "千欧姆", "°C": "摄氏度", "%": "%"}
    changed_units = []
    translated_quantities = translated.replace("−", "-")
    for unit, chinese in units.items():
        for quantity in re.findall(f"({_NUMBER})\\s*{re.escape(unit)}(?![A-Za-z])", source):
            value = re.escape(quantity.replace("−", "-"))
            unit_pattern = f"(?:{re.escape(unit)}(?![A-Za-z])|{chinese})"
            if not re.search(r"(?<![\d.])" + value + r"\s*" + unit_pattern, translated_quantities):
                changed_units.append(f"{quantity} {unit}")
    for match in _PSI_QUANTITY.finditer(source):
        value = re.escape(match[1].replace("−", "-"))
        if not re.search(
            rf"(?<![\d.+-]){value}\s*(?:psi(?![A-Za-z0-9_])|磅力?\s*(?:/|每)\s*平方英[寸吋])"
            rf"|每平方英[寸吋]\s*{value}\s*磅力?", translated_quantities, re.I,
        ):
            changed_units.append(match.group())
    identifiers = set(_TECHNICAL_ID.findall(source))
    missing_ids = sorted({quoted or raw for quoted, raw in identifiers
                          if not re.search(r"(?<![A-Za-z0-9_])" + re.escape(quoted or raw) +
                                           r"(?![A-Za-z0-9_])", translated)})
    issues = (["数值 " + ", ".join(missing)] if missing else [])
    if changed_units:
        issues.append("量值与单位 " + ", ".join(dict.fromkeys(changed_units)))
    if missing_ids:
        issues.append("标识符 " + ", ".join(missing_ids))
    polarity_source, polarity_translation = source, translated
    if source_language == "en":
        reading_issues, polarity_source, polarity_translation = reading_translation_issues(source, translated)
        issues.extend(reading_issues)
        missing_labels = [label for _, _, label in cjk_label_spans(source) if label not in translated]
        if missing_labels:
            issues.append("界面标签 " + ", ".join(dict.fromkeys(missing_labels)))
        missing_terms = {value for _, _, value in electrical_term_spans(source) if value not in translated}
        wiring = list(_wiring_terminals(source))
        if wiring:
            parallel_pairs = set(_parallel_wiring_pairs(translated))
            missing_terms.update(f"端子 {match['number']}" for match in wiring
                                 if not _wiring_terminal_preserved(match, translated, parallel_pairs))
        if missing_terms:
            issues.append("术语 " + ", ".join(sorted(missing_terms)))
        if (any(not (match["not_remain"] or match["not_keep"]) for match in _POWER_OFF.finditer(source))
                and not _power_off_preserved(translated)):
            issues.append("电源关闭状态")
        if _ELECTRICAL_DRAW.search(source) and not re.search(
            r"消耗|耗[电流]|用电|吸取|吸收|抽取|取用|(?:通过|流经).{0,12}电流", translated
        ):
            issues.append("取电含义")
    if re.search(r"\b(?:not|never|no(?!\.)|without)\b|n['’]t\b", polarity_source, re.I) and not re.search(
        r"[不无未没勿非禁零]|不得|切勿", polarity_translation
    ):
        issues.append("否定关系")
    if re.search(r"\b(?:unless|only if|provided that|if and only if)\b", source, re.I) and not re.search(
        r"如果|若|如|只[要有]|仅[当在]|除非|否则|当.*时|条件", translated
    ):
        issues.append("条件关系")
    comparisons = (
        (r"(?:\b(?:below|less than|lower than|under)\b|<(?![=]))", r"低于|小于|少于|不到|低过|<(?![=])"),
        (r"(?:\b(?:above|more than|greater than|higher than|over)\b|>(?![=]))", r"高于|大于|多于|超过|>(?![=])"),
        (r"(?:\b(?:at most|no more than)\b|<=|≤)", r"至多|最多|不[大高]于|不超过|小于等于|<=|≤"),
        (r"(?:\b(?:at least|no less than)\b|>=|≥)", r"至少|最少|不[小低少]于|大于等于|>=|≥"),
    )
    source_values = [(match.group(1), target_pattern)
                     for source_pattern, target_pattern in comparisons
                     for match in re.finditer(r"(?<!no )" + source_pattern + r"\s*(" + _NUMBER + ")", source, re.I)]
    if any(not re.search(r"(?<!不)(?:" + target_pattern + r")\s*(?:为\s*)?" + re.escape(quantity) + r"(?![\d.])",
                         translated)
           for quantity, target_pattern in source_values):
        issues.append("比较关系")
    return "请核对：" + "、".join(issues) + "可能与原文不一致。" if issues else ""


@dataclass(frozen=True)
class SentenceRequest:
    text: str
    view: str
    source: str
    target: str
    native_language: str
    learning_language: str


class LookupService:
    def __init__(self, dictionary=None, translator=None, guide=None, sentence_service=None):
        from .local_dictionary import LocalDictionary
        self.dictionary = dictionary or LocalDictionary(DATA_DIR)
        self.translator = translator or OfflineSentenceTranslator()
        self.guide = guide or DictionaryReadingGuide(self.dictionary)
        self.sentence_service = sentence_service

    def lookup(self, text: str, native_language: str = "zh", sentence_view: str = "native",
               learning_language: str = "en") -> LookupResult:
        request = self.prepare_lookup(text, native_language, sentence_view, learning_language)
        return self.lookup_sentence(request) if isinstance(request, SentenceRequest) else request

    def prepare_lookup(self, text: str, native_language: str, sentence_view: str,
                       learning_language: str) -> LookupResult | SentenceRequest:
        from .languages import GUIDED_VIEWS, LEARNING_VIEWS, selection_language
        text = text.strip()
        if sentence_view == "chunks":
            sentence_view = "structure"
        source = selection_language(text, learning_language, native_language)
        learning_view = sentence_view in LEARNING_VIEWS | GUIDED_VIEWS
        target = learning_language if learning_view else native_language
        if not text or len(text) > MAX_LOOKUP_LENGTH:
            return LookupResult(text, message=f"请选择 {MAX_LOOKUP_LENGTH} 字以内的单词、短语或句子。",
                                source_language=source, target_language=target)
        lookup = getattr(self.dictionary, "lookup_languages", None)
        if lookup:
            lexical = lookup(text, source, learning_language)
        elif source == "en" and learning_language == "en":
            lexical = self.dictionary.lookup(text)
        else:
            from .multilingual_dictionary import MultilingualLexicon
            lexical = MultilingualLexicon(getattr(self.dictionary, "data_dir", DATA_DIR)).lookup(text, source, learning_language)
        # A missing monolingual sense must not turn an attested word into a sentence.
        if not lexical.entries and lookup:
            bilingual = lookup(text, source, native_language)
            if bilingual.entries:
                return replace(bilingual, message="暂无学习语言释义，当前显示母语词典释义。", view=sentence_view)
        cjk = bool(re.search(r"[\u3040-\u30ff\u3400-\u9fff]", text))
        words = re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", text)
        single = len(words) <= 1 and (not cjk or (len(text) <= 4 and not re.search(r"[。！？、，,.!?\s]", text)))
        if lexical.entries or single:
            return lexical
        return SentenceRequest(text, sentence_view, source, target, native_language, learning_language)

    def lookup_sentence(self, request: SentenceRequest) -> LookupResult:
        from .languages import GUIDED_VIEWS, LEARNING_VIEWS, language_name
        text, view = request.text, request.view
        source, target = request.source, request.target
        native_language, learning_language = request.native_language, request.learning_language
        learning_view = view in LEARNING_VIEWS | GUIDED_VIEWS
        if view in GUIDED_VIEWS:
            guide = self.guide.structure(text) if source == "en" else ReadingGuide(
                fragment_spans=((0, len(text)),), source="离线阅读", limitations="目前主干标注支持英文。",
                structure_notice="目前主干标注支持英文，仍可点词。")
            return LookupResult(text, kind="sentence", view=view, source_language=source, target_language=source,
                                reading_guide=guide, source_provider=guide.source,
                                available_capabilities=frozenset({Capability.READING_GUIDE}))
        if not learning_view and source == native_language:
            name = "English" if native_language == "en" else language_name(native_language)
            return LookupResult(text, kind="sentence", view="native", source_language=source, target_language=target,
                message=f"母语当前设为 {name}，原文已经是该语言。可切换到学习语言视图。",
                source_provider="母语设置为 " + name, available_capabilities=frozenset())
        if self.sentence_service and self.sentence_service.config.enabled:
            from .providers import ProviderError
            try:
                return self.sentence_service.lookup(text, native_language, view, source, learning_language)
            except (ProviderError, ValueError) as error:
                return LookupResult(text, kind="sentence", view=view, message=str(error), source_language=source,
                        target_language=target, source_provider="联网句子服务", available_capabilities=frozenset())
        if learning_view and source == learning_language:
            guide = self.guide.read(text) if source == "en" else ReadingGuide(
                source="WikDict · on-demand lookup", limitations="原文点词阅读；连贯整句解释需要配置联网句子服务。")
            return LookupResult(text, kind="sentence", reading_guide=guide, view=view,
                    source_language=source, target_language=target, source_provider=guide.source,
                    available_capabilities=frozenset({Capability.READING_GUIDE}))
        try:
            translation = self.translator.translate(text, target) if source == "en" else self.translator.translate(text, target, source)
            route = self.translator.route(target, source) if hasattr(self.translator, "route") else (source, target)
            intermediate_note = "经英语中转；请结合原文核对含义。" if len(route) == 3 else ""
            return LookupResult(text, kind="sentence", translation=translation, view=view, source_language=source,
                    message=" ".join(filter(None, (translation_warning(text, translation, source) if target == "zh" else "", intermediate_note))),
                    target_language=target, source_provider="Argos " + "→".join(route) + " · CPU / offline",
                    source_attribution="Argos Open Technologies · model package attribution in settings",
                    available_capabilities=frozenset({Capability.SENTENCE_TRANSLATION}))
        except (SentenceUnavailable, RuntimeError, ValueError) as error:
            return LookupResult(text, kind="sentence", view=view, message=str(error), source_language=source,
                    target_language=target, source_provider="Offline sentence translation unavailable",
                    available_capabilities=frozenset())

    def translate_fragment(self, text, source, target, context=None, span=None):
        return self.translate_fragment_result(text, source, target, context, span).display

    def translate_fragment_result(self, text, source, target, context=None, span=None):
        if source == target:
            return FragmentTranslation("所选片段与母语相同。")
        from .contextual import complete_preposition, fragment_cue
        valid_span = (context is not None and span is not None and 0 <= span[0] < span[1] <= len(context)
                      and context[span[0]:span[1]] == text)
        selected = span if valid_span else (0, len(text))
        original = context if valid_span else text
        expression = text
        modal = None

        def fragment_result(definition, attribution, warning=""):
            if modal and warning:
                return FragmentTranslation("这段离线译文待核对。请查看原句。\n" + warning)
            actual_span = selected
            if expression != text:
                matches = [match.span() for match in re.finditer(re.escape(expression), original)
                           if match.start() <= selected[0] and selected[1] <= match.end()]
                actual_span = matches[0] if len(matches) == 1 else None
            prefix = "按原句：" + expression + "\n" if expression != text else ""
            display = prefix + "\n".join(filter(None, (definition, warning)))
            return FragmentTranslation(display, definition, actual_span if valid_span else None, attribution)

        if source == "en" and target == "zh":
            if hint := reading_fragment_hint(original, selected):
                (start, end), meaning = hint
                expression = original[start:end]
                return fragment_result(meaning, "离线阅读提示")
            if match := fragment_cue(original, selected):
                expression, meaning = match
                return fragment_result(meaning, "离线语境提示")
            modal = reading_modal_fragment(original, selected)
            if modal:
                (start, end), needs_subject = modal
                if needs_subject:
                    return FragmentTranslation("这段表示在此前已经发生或完成的可能性较低。请结合原句确认主语和时间。")
                expression = original[start:end]
        if source == "en" and valid_span and modal is None:
            # Guided reading already initialized the parser. Don't cold-start it for this optional hint.
            expression = complete_preposition(getattr(self.guide, "_parser", None), context, span)
        lookup = getattr(self.dictionary, "lookup_languages", None)
        if lookup:
            lexical = lookup(expression, source, target)
            exact = next((entry for entry in lexical.entries if entry.match == "exact"), None)
            if exact and exact.senses:
                sense = exact.senses[0]
                warning = translation_warning(expression, sense.definition, source) if target == "zh" else ""
                return fragment_result(sense.definition, sense.source, warning)
        try:
            translation = self.translator.translate(expression, target, source)
        except (SentenceUnavailable, RuntimeError, ValueError) as error:
            return FragmentTranslation(str(error))
        warning = translation_warning(expression, translation, source) if target == "zh" else ""
        return fragment_result(translation, "Argos · 离线译文", warning)
