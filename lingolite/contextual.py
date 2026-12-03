"""Offline evidence for the clicked English occurrence."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Cue:
    reason: str
    chinese: str
    part_of_speech: str = ""
    definition_pattern: str = ""
    fallback_definition: str = ""
    sense_key: str = ""


@dataclass(frozen=True)
class PhraseMatch:
    term: str
    cue: Cue
    definition: str
    span: tuple[int, int]
    certain: bool = True


_PULL_UP = r"\bpull[-\u2010\u2011 ]up\s+resistors?\b"
_PULL_UP_CUE = Cue("pull-up 修饰 resistor，表示用电阻让节点在无人驱动时保持高电平。", "上拉电阻",
                   definition_pattern=r"resistor.*(?:high|positive|supply voltage)")
_PULL_DOWN = r"\bpull[-\u2010\u2011 ]down\s+resistors?\b"
_PULL_DOWN_CUE = Cue("pull-down 修饰 resistor，表示用电阻让节点在无人驱动时保持低电平。", "下拉电阻",
                     definition_pattern=r"resistor.*(?:low|ground|negative supply)")
_SUPPLY_VOLTAGE_CUE = Cue("后面的数值以伏特计量，这里的 supply 指供电电压。", "供电电压", "n",
                          r"^(?:the\s+)?voltage\b.*(?:supply|power|circuit)",
                          "the voltage provided to a circuit by its power source")
_OUT_OF_BOX_READINESS = re.compile(
    r"\b(?P<verb>works?|runs?|functions?)\s+(?P<idiom>(?:right\s+)?out\s+of\s+the\s+box)\b"
    r"(?!\s+(?:that|which|it)\b)", re.I,
)
_DEVICE_SUBJECT = re.compile(
    r"\b(?:(?:app(?:lication)?|board|camera|computer|controller|device|driver|keyboard|library|machine|"
    r"module|monitor|package|plug-?in|printer|program|router|scanner|sensor|system|tool)s?|equipment|firmware|software)"
    r"\s+(?:(?:already|can|could|does|do|just|normally|not|should|still|typically|will|would)\s+){0,3}$",
    re.I,
)
_NOMINAL_RULE = re.compile(
    r"\b(?:the|a|an|my|your|his|her|its|our|their|new|old|current|existing|local)\s+$", re.I,
)
_UNDERSTANDING_COMPLEMENT = re.compile(
    r"\b(?:bas(?:e[sd]?|ing)|build(?:s|ing)?|built|depend(?:s|ed|ing)?|"
    r"rel(?:y|ies|ied|ying)|rest(?:s|ed|ing)?|focus(?:es|ed|ing)?|center(?:s|ed|ing)?|"
    r"centr(?:e[sd]?|ing)|draw(?:s|ing|n)?|drew|reflect(?:s|ed|ing)?)"
    r"(?:\s+(?:directly|largely|heavily|entirely|partly|primarily|mainly))?\s+$",
    re.I,
)
_ACCOUNT_FOR = re.compile(r"\baccount(?P<inflection>s|ed|ing)?\s+for\b", re.I)
_ACCOUNT_NOUN = re.compile(
    r"\b(?:an?|the|no|my|your|his|her|our|their|new|bank|online|personal|separate)\s+$", re.I,
)
_ACCOUNT_DEMONSTRATIVE = re.compile(r"\b(?:this|that)\s+$", re.I)
_ACCOUNT_AMOUNT = re.compile(
    r"\s+(?:(?:approximately|roughly|almost|nearly|about|just|over|under|more\s+than|less\s+than|"
    r"at\s+(?:least|most))\s+){0,2}"
    r"(?:\d+(?:[.,]\d+)?\s*(?:%|per\s*cent\b)|(?:one|a)\s+half\b|"
    r"(?:a|one|two|three|four)[\s-]+(?:thirds?|quarters?|fifths?)\b|"
    r"(?:half|most|the\s+(?:majority|bulk))(?=\s+of\b))",
    re.I,
)
_ACCOUNT_VARIANCE = re.compile(
    r"\s+of\s+(?:(?:the|this|that|total|observed|overall)\s+)*(?:variance|variation|variability)\b", re.I,
)
_ACCOUNT_INABILITY = re.compile(
    r"\b(?:cannot|can['’]t|could\s+not|couldn['’]t|failed\s+to|unable\s+to|tried\s+to|trying\s+to)\s+$", re.I,
)
_ACCOUNT_REASON = re.compile(
    r"\s+(?:why\b|how\b|(?:(?:the|a|an|this|that)\s+)?"
    r"(?:sudden|unexpected|unexplained|apparent)\s+"
    r"(?:drops?|falls?|declines?|rises?|surges?|increases?|decreases?|changes?|discrepanc(?:y|ies)|results?)\b)", re.I,
)
_ACCOUNT_EXPLANATION = Cue("后面是需要解释的现象或问题。", "解释……的原因；说明……",
                           definition_pattern=r"(?:explain|reason).*(?:why|something)", sense_key="explanation")
_ACCOUNT_SHARE = Cue("后面是部分所占的比例。", "占……；构成……的一部分",
                     definition_pattern=r"make(?:s)?\s+up|form(?:s)?\s+(?:a|the)\s+part", sense_key="proportion")
_ACCOUNT_STATISTICS = Cue("后面的比例指统计变异中可被解释的部分。", "可解释……（一定比例的变异）",
                          definition_pattern=r"explain.*(?:variance|variation)", sense_key="statistical-variation")
_ACCOUNT_CANDIDATES = Cue("原句线索不足，请按宾语和上下文选择词义。",
                          "请结合原句选择可能义项。解释原因、占一定比例、把某事纳入考虑，或说明人员下落。")
_ACCOUNT_NOUN_FRAGMENT = "这里的 account 是名词，可指账户或记录。for 引出相关对象。"
_PALE_IN_SIGNIFICANCE = re.compile(r"\b(?P<verb>pale[sd]?|paling)\s+in\s+significance\b", re.I)
_PALE_IMPORTANCE_COMPARISON = re.compile(_PALE_IN_SIGNIFICANCE.pattern + r"(?P<comparison>\s+beside\b)?", re.I)
_PALE_PARAPHRASES = {
    "pale": "seem less important",
    "pales": "seems less important",
    "paled": "seemed less important",
    "paling": "seeming less important",
}


def out_of_box_readiness(text):
    return (match for match in _OUT_OF_BOX_READINESS.finditer(text) if _DEVICE_SUBJECT.search(text[:match.start()]))


def understanding_as_condition(text, start):
    return not _UNDERSTANDING_COMPLEMENT.search(text[max(0, start - 52):start])


def clarify_relative_importance(text):
    def paraphrase(match):
        word = match["verb"]
        replacement = _PALE_PARAPHRASES[word.lower()]
        if match["comparison"]:
            replacement += " compared with"
        return replacement.capitalize() if word[0].isupper() else replacement

    return _PALE_IMPORTANCE_COMPARISON.sub(paraphrase, text)


PHRASES = (
    ("pale in significance", _PALE_IN_SIGNIFICANCE.pattern,
     Cue("in significance 指重要程度，整个表达是在比较重要性。", "相形之下显得不那么重要",
         definition_pattern=r"less\s+(?:important|significant)"),
     "to seem less important, especially when compared with something else"),
    ("rule out", r"\brul(?:e[sd]?|ing)\s+(?:(?:it|them|that|this|anything|something)\s+)?out\b(?!\s+of\b)",
     Cue("rule 和 out 在这里组成动词短语，表示排除一种可能。", "排除（某种可能）",
         definition_pattern=r"(?:exclude|eliminate|dismiss).*(?:possibilit|consideration)"),
     "to decide that a possibility cannot be true or does not need to be considered"),
    ("draw attention to",
     r"\b(?:draw(?:s|ing|n)?|drew)\s+(?:(?:more|special|particular|close|renewed)\s+)?attention\s+to\b",
     Cue("attention 是 draw 的宾语，to 引出希望别人注意的内容。", "引起对……的注意",
         definition_pattern=r"(?:notice|attention)"),
     "to make people notice or think about something"),
    ("on the understanding that", r"\bon\s+the\s+understanding\s+that\b",
     Cue("这个搭配引出双方约定或接受的前提。", "以……为前提；双方约定……",
         definition_pattern=r"condition|agreement"),
     "with the agreement that something will happen or a condition will be met"),
    ("pull-up resistor", _PULL_UP, _PULL_UP_CUE,
     "a resistor that connects a signal to a positive supply so it defaults to a high level when nothing else drives it"),
    ("pull-down resistor", _PULL_DOWN, _PULL_DOWN_CUE,
     "a resistor that connects a signal to ground so it defaults to a low level when nothing else drives it"),
    ("gain momentum", r"\b(?:gain(?:s|ed|ing)?|gather(?:s|ed|ing)?) momentum\b",
     Cue("gain 与 momentum 连用，可以描述事情逐渐形成推进的势头。", "逐渐形成势头",
         definition_pattern=r"progress|support|impelling"),
     "to build up energy or support and become more likely to keep progressing"),
    ("draw current", r"\b(?:draw(?:s|ing|n)?|drew)\s+(?:(?:less|more|some|enough|significant)\s+)?current\b",
     Cue("draw 与 current 连用，常见于设备从电源取得电流的描述。", "吸取电流",
         definition_pattern=r"electric current|electricity"),
     "to take electric current from a power source"),
    ("spill the beans", r"\bspill(?:s|ed|ing)? the beans\b",
     Cue("spill the beans 是固定表达，可用来描述泄露秘密。", "泄露秘密",
         definition_pattern=r"secret|confidential"), "to tell someone secret information"),
    ("break the ice", r"\b(?:break(?:s|ing)?|broke|broken) the ice\b",
     Cue("break the ice 是固定表达，可用来描述打破社交上的拘谨。", "打破僵局，缓解初次见面的拘谨",
         definition_pattern=r"conversation|social|comfortable"), "to help people relax and begin talking"),
)

# Restrict each cue to the immediate neighbors of the selected occurrence.
# These independently maintained rules also align Chinese with a verified sense.
WORD_CUES = {
    "finance": (
        (r"\b(?:(?:able|unable|need(?:s|ed)?|plan(?:s|ned)?|intend(?:s|ed)?|decid(?:e[sd]?|ing))\s+to"
         r"|can|could|will|would|must|may|might|should)\s+$", "left",
         Cue("前面的动词结构要求用 finance 作动词，这里指提供资金。", "资助", "v",
             r"provide (?:money|funds|financing)|supply with funds",
             "to provide the money needed for an activity or project")),
    ),
    "craft": (
        (r"\bspontaneity\s+(?:wins?\s+out\s+)?over\s+$", "left",
         Cue("这里把 craft 和自发发挥相比较，指经过练习和推敲的表达技巧。", "推敲过的表达技巧", "n",
             r"skill.*(?:work|occupation|profession|job)",
             "skill developed through practice and careful work")),
    ),
    "charge": (
        (r"^\s+(?:up\s+)?(?:(?:the|a|this|that|these|those|my|your|his|her|its|our|their)\s+)?"
         r"batter(?:y|ies)\b(?!\s+of\b)", "right",
         Cue("charge 的宾语是 battery，表示给电池充电。", "充电", "v",
             r"batter(?:y|ies).*(?:electrical energy|electric current|electricity|discharge)"
             r"|energiz\w+.*batter(?:y|ies)",
             "to put electrical energy into a battery so it can be used later")),
    ),
    "supply": (
        (r"^\s+(?:exceed(?:s|ed)?|reach(?:es|ed)?|is|was|(?:fall|falls|fell|drop|drops|dropped)\s+below)"
         r"\s+[+\-−]?\d+(?:\.\d+)?\s*(?:mv|kv|v|volts?)\b", "right",
         _SUPPLY_VOLTAGE_CUE),
    ),
    "code": (
        (r"\b(?:source|computer|python|software|javascript)\s+$", "left",
         Cue("前面的编程术语指向程序代码。", "程序代码", "n", r"computer|program|programming")),
        (r"\b(?:bug|error)\s+in\s+(?:the\s+)?$", "left",
         Cue("bug in the code 表示代码中的程序错误。", "程序代码", "n", r"computer|program|programming")),
    ),
    "current": (
        (r"^\s+(?:version|edition|policy|situation|price|year|issue)\b", "right",
         Cue("current 修饰紧随它的名词，表示目前的。", "当前的", "a", r"up to date|present time|existing")),
        (r"\b(?:draw(?:s|ing|n)?|drew)\s+(?:(?:less|more|some|enough|significant)\s+)?$", "left",
         Cue("draw 与 current 连用，表示设备从电源取得电流。", "电流", "n", r"electric|conductor")),
        (r"^\s+(?:through|into|across)\s+(?:(?:the|a|an)\s+)?(?:resistor|circuit|conductor|diode|wire)\b"
         r"|^\s+(?:is|was|of)\s+\d+(?:\.\d+)?\s*(?:ma|a|amps?)\b", "right",
         Cue("电路部件或安培量纲提示这里讨论电流。", "电流", "n", r"electric|conductor")),
        (r"\b(?:electric|electrical)\s+$", "left",
         Cue("electric 或 electrical 限定了这里的 current。", "电流", "n", r"electric|conductor")),
        (r"\b(?:ocean|river|water)\s+$", "left",
         Cue("current 前的水域名称提示流体的流动。", "水流", "n", r"fluid")),
    ),
    "bank": (
        (r"^\s+of\s+(?:the\s+)?(?:river|stream)\b", "right",
         Cue("of 后面的河流名称提示这里指水边的陆地。", "河岸", "n", r"river|body of water")),
        (r"\b(?:river|stream)\s+$", "left",
         Cue("前面的 river 或 stream 提示这里指水边的陆地。", "河岸", "n", r"river|body of water")),
        (r"^\s+(?:account|loan|branch)\b", "right",
         Cue("bank 与账户、贷款或分行有关，指提供金融服务的机构。", "银行", "n", r"money|financial")),
    ),
}

COMMON_WORDS = frozenset(("about after again also been before being could does from have into more only other "
                          "over some something such than that their them then there these they thing this those "
                          "through very were when where which while will with would your").split())


def phrase_at(text, span, *, exact=False, part_of_speech=""):
    start, end = span
    for term, pattern, cue, definition in PHRASES:
        for match in re.finditer(pattern, text, re.I):
            if (match.span() == span if exact else match.start() <= start and end <= match.end()):
                clicked = text[start:end].casefold()
                if term == "rule out":
                    leading = text[max(0, match.start() - 36):match.start()]
                    if (_NOMINAL_RULE.search(leading)
                            or (match.group().casefold().startswith("rule ") and re.search(r"\b(?:this|that)\s+$", leading, re.I))
                            or (start == match.start() and clicked.startswith("rul") and part_of_speech == "n")):
                        continue
                if term == "on the understanding that" and not understanding_as_condition(text, match.start()):
                    continue
                if term in {"pull-up resistor", "pull-down resistor"} and re.fullmatch(r"resistors?", clicked):
                    continue
                if term == "draw current" and clicked == "current":
                    continue
                if term == "gain momentum" and not re.search(
                    r"\b(?:proposal|campaign|project|initiative|movement|effort|talks|reform|research|progress|fundraiser)\b",
                    text[max(0, match.start()-70):match.start()], re.I
                ):
                    continue
                if term == "break the ice" and not re.search(
                    r"\b(?:joke|stranger|party|meeting|conversation|introduc\w+|awkward|group)\b", text, re.I
                ):
                    continue
                if term == "spill the beans" and re.search(
                    r"\b(?:floor|bowl|kitchen|pot|counter|bag|plate|cook\w+)\b", text, re.I
                ):
                    continue
                return PhraseMatch(term, cue, definition, match.span())
    return account_for_at(text, span, exact, part_of_speech)


def account_for_at(text, span, exact, part_of_speech):
    start, end = span
    for match in _ACCOUNT_FOR.finditer(text):
        begin, finish = match.span()
        if not (span == match.span() if exact else begin <= start < end <= finish):
            continue
        left = text[max(0, begin - 30):begin]
        if _ACCOUNT_NOUN.search(left) or (not match["inflection"] and _ACCOUNT_DEMONSTRATIVE.search(left)):
            if exact:
                cue = Cue("account 前有限定词，表明它是名词。", _ACCOUNT_NOUN_FRAGMENT)
                return PhraseMatch("account", cue, "", match.span())
            continue
        right = text[finish:finish + 95]
        if amount := _ACCOUNT_AMOUNT.match(right):
            if _ACCOUNT_VARIANCE.match(right, amount.end()):
                return PhraseMatch("account for", _ACCOUNT_STATISTICS,
                                   "to explain a measured share of the variation in an outcome", match.span())
            if not _ACCOUNT_INABILITY.search(left):
                return PhraseMatch("account for", _ACCOUNT_SHARE,
                                   "to make up a stated share or part of a total", match.span())
        if _ACCOUNT_REASON.match(right):
            return PhraseMatch("account for", _ACCOUNT_EXPLANATION,
                               "to explain why something happened or exists", match.span())
        if begin == start and part_of_speech == "n":
            continue
        return PhraseMatch(
            "account for", _ACCOUNT_CANDIDATES,
            "Possible meanings include explaining a result, making up part of a total, taking something into "
            "consideration, or knowing where everyone is. Choose using the surrounding sentence.",
            match.span(), certain=False,
        )
    return None


def fragment_cue(text, span):
    """Return the source expression and a brief, attested Chinese gloss."""
    start, end = span
    for match in out_of_box_readiness(text):
        if match.span("idiom") == span or match.span() == span:
            return text[start:end], "开箱即用"
    for match in re.finditer(r"\b(?:(a|the)\s+)?(?:bug|error)\s+in\s+(?:the\s+)?(?:(?:source|program)\s+)?code\b", text, re.I):
        if match.start() <= start and end <= match.end():
            selected = text[start:end]
            if re.search(r"\b(?:bug|error)\s+in\b", selected, re.I) and (
                end == match.end() or re.search(r"\s+in$", selected, re.I)
            ):
                expression = match.group() if end != match.end() else selected
                determiner = re.match(r"a\s+", expression, re.I)
                return expression, "代码里的一个错误" if determiner else "代码中的错误"
    match = phrase_at(text, span, exact=True)
    if match:
        meaning = match.cue.chinese
        if match.term == "draw current":
            for qualifier, chinese in (("less", "更少的"), ("more", "更多的"), ("some", "一些"),
                                       ("enough", "足够的"), ("significant", "相当大的")):
                if re.search(rf"\b{qualifier}\b", text[start:end], re.I):
                    return text[start:end], "吸取" + chinese + "电流"
        return text[start:end], meaning
    return None


def complete_preposition(parser, context, span):
    """Complete an unfinished preposition using its own nominal complement."""
    start, end = span
    if not re.search(
        r"\s(?:of|in|for|with|from|into|to|on|at|by|under|without|through|between|over|against|during|after|before)$",
        context[start:end], re.I
    ) or not context[end:].strip():
        return context[start:end]
    if parser is None:
        return context[start:end]
    for token in parser(context):
        if token.idx + len(token) != end or token.dep_ not in {"prep", "agent"}:
            continue
        complement = next((child for child in token.children if child.dep_ == "pobj"), None)
        if complement is None:
            break
        following = [part for part in complement.subtree if part.idx >= end]
        if not following or len(following) > 8 or any(
            part.is_punct or part.dep_ in {"relcl", "advcl", "conj", "cc"} for part in following
        ):
            break
        return context[start:max(part.idx + len(part) for part in following)]
    return context[start:end]


def word_cue(term, text, span):
    start, end = span
    windows = {"left": text[max(0, start - 60):start], "right": text[end:end+60]}
    for pattern, side, cue in WORD_CUES.get(term, ()):
        if re.search(pattern, windows[side], re.I):
            return cue
    return None


def electrical_term_spans(text):
    for pattern, cue in ((_PULL_UP, _PULL_UP_CUE), (_PULL_DOWN, _PULL_DOWN_CUE)):
        for match in re.finditer(pattern, text, re.I):
            yield *match.span(), cue.chinese
    for match in re.finditer(r"\bsupply(?:\s+voltage)?\b", text, re.I):
        if match.group().casefold() != "supply":
            yield *match.span(), _SUPPLY_VOLTAGE_CUE.chinese
        elif cue := word_cue("supply", text, match.span()):
            yield *match.span(), cue.chinese


def overlaps(term, text, span, senses):
    start, end = span
    # Only cite content words near this occurrence. Two distinct shared words
    # and a unique best result are required before presenting a recommendation.
    left = re.split(r"[.!?;\n]", text[:start])[-1]
    right = re.split(r"[.!?;\n]", text[end:])[0]
    neighbors = set(re.findall(r"[a-z]{4,}", left.casefold())[-5:] +
                    re.findall(r"[a-z]{4,}", right.casefold())[:5]) - COMMON_WORDS - {term}
    scores = [(len(matches), index, matches) for index, sense in enumerate(senses)
              if (matches := neighbors.intersection(re.findall(r"[a-z]{4,}", sense.definition.casefold())))]
    scores.sort(reverse=True)
    if scores and scores[0][0] >= 2 and (len(scores) == 1 or scores[0][0] > scores[1][0]):
        _, index, matches = scores[0]
        return index, "附近的英文词也出现在这条释义中：" + "、".join(sorted(matches)) + "。"
    return None
