"""Offline, source-bound clarifications for English reading passages."""
import re

from .contextual import clarify_relative_importance, understanding_as_condition


_SPEECH_CONTRAST = re.compile(
    r"\b(?P<speech>(?P<talking>talking)\s+is\s+triumphing\s+over\s+(?P<speaking>speaking))\s*,\s*"
    r"(?:and\s+)?(?P<craft>(?P<spontaneity>spontaneity)\s+(?:is winning out\s+)?over\s+(?P<skill>craft))\b",
    re.I,
)
_CRAFT_CONTRAST = re.compile(r"\bspontaneity\s+over\s+craft\b", re.I)
_LOCAL_CHARACTER = re.compile(
    r"\b(?:lose|loses|losing|lost|retain(?:s|ed|ing)?|preserv(?:e|es|ed|ing)|keep(?:s|ing)?|kept)"
    r"\s+(?:(?:its|their|the|a)\s+)?(?P<attribute>local character)\b",
    re.I,
)
_FOREIGN_COMPETITION_RULES = re.compile(r"\brules\s+against\s+foreign\s+competitors\b", re.I)
_PASSIVE_TRANSITION = re.compile(
    r",\s*became first (?P<first>a national event)\s+and then,\s*"
    r"after the (?P<condition>rules against foreign competitors) had been abolished,\s*international\b",
    re.I,
)
_PURPOSE_CONTRAST = re.compile(
    r"\bnot\s+so\s+much\s+(?P<lesser>to\s+[^.;!?,]{1,90}?)\s*,?\s+"
    r"as\s+(?P<greater>to\s+[^.;!?,]{1,110})(?=[.;!?,]|$)",
    re.I,
)
_ACADEMIC_FINANCE = re.compile(
    r"\bfinance\s+(?P<whose>[^,.;!?]{1,45}?[’']s\s+)medical studies\b(?=\s+in\b)", re.I,
)
_CONDITION_AGREEMENT = re.compile(r"\bon the understanding that\b", re.I)
_ACADEMIC_RECIPROCITY = re.compile(
    r"(?P<intro>\bon the understanding that\s+\w+\s+would),\s*in turn,\s*"
    r"(?P<action>(?:later\s+)?help\s+[^,.;!?]{1,120})",
    re.I,
)
_TEMPORAL_FOCUS = re.compile(r"\bnot\s+until\b", re.I)
_NEGATION = (
    r"(?:(?:do|does|did|is|are|was|were|has|have|had|can|could|would|will)\s+not"
    r"|(?:do|does|did|is|are|was|were|has|have|had|ca|could|would|wo)n['’]t|never)"
)
_NEGATED_UNTIL = re.compile(
    rf"\b(?P<negative>{_NEGATION})"
    r"\s+(?:(?!\b(?:not|never|no|but|and)\b)[^,.!?;]){1,55}?\buntil\b",
    re.I,
)
_EXPLICIT_NOT = re.compile(rf"\b{_NEGATION}\b", re.I)
_TARGET_NOT = re.compile(r"没有|并未|从未|从不|并不|没|未|不(?!但|过|仅|只|如)")
_CONTRAST_CLAUSES = re.compile(r"[,，]\s*(?:but|yet|and yet)\s+", re.I)
_MUTUAL_NEGATION = re.compile(r"(?:没有|并未|未曾|未|没有表示)[^,，。；;！？!?\n]{1,30}(?:或者|或|与|和)[^,，。；;！？!?\n]{1,18}")
_MONTHS = dict(zip(
    "january february march april may june july august september october november december".split(),
    ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"),
))
_MONTH_NUMBERS = {key: index for index, key in enumerate(_MONTHS, start=1)}
_SOURCE_MONTH = re.compile(r"\s+(?:(?i:early|late|mid)[-\s]+)?(" + "|".join(_MONTHS) + r")\b", re.I)
_NEGATED_BOUND = re.compile(r"\bno\s+(?P<direction>more|less)\s+than\b", re.I)
_ADDITION = re.compile(r"\bnot\s+only\b(?=[^.;!?]{1,120}?\bbut\s+also\b)", re.I)
_IMMEDIATE_SEQUENCE = re.compile(r"\bno\s+sooner\b(?=[^.;!?]{1,120}?\bthan\b)", re.I)
_WHETHER_FOCUS = re.compile(
    r"\b(?P<negative>not)\s+(?:(?P<prep>with|about|on|over|in|from)\s+)?whether\b"
    r"(?P<lesser>[^.!?;]{1,140}?)(?:,\s*|\s+)but\s+(?:rather\s+)?"
    r"(?(prep)(?P=prep)\s+)whether\b(?=(?:,\s*|\s+)[^.!?;])",
    re.I,
)
_WHETHER_FOCUS_ZH = re.compile(
    r"(?P<negative>并非|不是|不(?:在于|涉及|关心|看重|看|取决于|考虑|问))"
    r"[^。；;！？!?\n]{1,115}?(?:而(?:是|在于|涉及|关心|看重|看|取决于|考虑|问)|而要|重点在于)"
    r"|(?P<reverse>而非|而不是|而非在于|而不在于|而不取决于)(?=[^。；;！？!?\n]{1,90}(?:是否|能否|可否|会不会|有没有))"
)
_FINITE_LOW_CHANCE_PREFIX = r"\b(?P<verb>am|is|are|was|were)(?:\s+not|n['’]t)\s+likely\s+to"
_FINITE_LOW_CHANCE = re.compile(_FINITE_LOW_CHANCE_PREFIX + r"\b(?!\s+(?:have|be)\b)", re.I)
_PERFECT_LOW_CHANCE = re.compile(
    _FINITE_LOW_CHANCE_PREFIX + r"\s+have\b(?=\s+(?:(?:already|just|yet)\s+)?"
    r"(?:been\b|(?:[a-z]{3,}ed|gone|done|seen|left|made|finished|written|read|found|given|come|taken)\b"
    r"(?=\s*(?:$|[.,;!?])|\s+(?:by|before|after|until|since|when|in|on|at|"
    r"already|yet|the|a|an|this|that|their|his|her|its|it|them|him)\b)))",
    re.I,
)
_STATE_LOW_CHANCE = re.compile(
    _FINITE_LOW_CHANCE_PREFIX + r"\s+be(?=\s+(?:at|in|on|here|there|home|around|ready|available|true)\b)",
    re.I,
)
_PERFECT_AUXILIARY = {"am": "have", "is": "has", "are": "have", "was": "had", "were": "had"}
_LOW_CHANCE_THAT = re.compile(r"\bit\s+(?P<verb>is|was)(?:\s+not|n['’]t)\s+likely\s+that\b", re.I)
_BARE_LOW_CHANCE_THAT = re.compile(r"\Anot\s+likely\s+that\b(?=\s+\S)", re.I)
_MODAL_SUBJECT = re.compile(r"\b(?:I|you|he|she|it|we|they)\s+(?:am|is|are|was|were)\s*$", re.I)
_IMPERSONAL_SUBJECT = re.compile(r"\bit\s+(?:is|was)\s*$", re.I)
_LOW_CHANCE_PREFIX = r"\b(?P<negative>not|(?:is|are|was|were)n['’]t)\s+likely"
_LOW_CHANCE = re.compile(_LOW_CHANCE_PREFIX + r"\b(?=\s+(?:to|that)\b|\s*[,.;!?]?\s*$)", re.I)
_NESTED_LOW_CHANCE = re.compile(
    _LOW_CHANCE_PREFIX + r"\s+to\s+be\s+(?:impossible|unable|infeasible)\b", re.I,
)
_BARE_NESTED_LOW_CHANCE = re.compile(r"\Anot\s+likely\s+to\s+be\s+(?=impossible\b|unable\b|infeasible\b)", re.I)
_NESTED_LOW_CHANCE_ZH = re.compile(
    r"(?:不(?:太|大|怎么)可能|未必|不见得|(?<![不无])可能(?:并?不是|并非|不会))"
    r"[^,，。；;！？!?\n]{0,8}?(?:无法|不能|不可行|不可能|行不通|办不到)"
    r"|(?<![不无])(?<!没有)(?:可能|大概|也许|或许|多半)(?:可以|能够|能(?!否)|可(?!能))"
    r"|(?:很有希望|希望很大)",
)
_LOW_CHANCE_ZH = re.compile(
    r"不(?:太|大|甚|怎么|那么)(?:可能|会)|不是很可能|不见得|未必|(?:很|颇|比较|相当|挺)难|不容易|难以|难于"
    r"|(?:可能性|几率|概率|把握|机会)(?:并?不(?:太)?大|很小|较小|很低|较低|偏低)"
    r"|(?:很小|很低|不大|不高)的(?:可能性|几率|概率|把握|机会)"
    r"|(?<![不无])(?<!没有)(?:可能|也许|或许|大概|多半|大概率|恐怕)[^,，。；;！？!?\n]{0,7}?"
    r"(?:不会|不能|不在|无法|没有|未能|不(?:到|了|动|出|进|起|住|上|下|成|好))"
)
_TIME_FOCUS_ZH = re.compile(
    r"(?:直到|直至|等到|要到|要等到|到了?)[^\n。；;！？!?]{0,80}?(?:才|方|始)"
    r"|(?:之前|以前|前)[^。；;！？!?\n]{0,24}?(?P<negative>并未|并不|没有|未|没)"
)
_DEGREE_ZH = tuple(re.compile(pattern) for pattern in (
    r"与其说(?P<lesser>[^。；;!?！？\n]{1,125})不如说(?P<greater>[^。；;!?！？\n]{1,125})",
    r"(?:部分|一定程度|其次|较小程度)(?P<lesser>[^。；;!?！？\n]{1,125}?)"
    r"(?:主要|更重要|更大程度)(?P<greater>[^。；;!?！？\n]{1,125})",
    r"(?:主要|更重要)(?P<greater>[^。；;!?！？\n]{1,125}?)(?:其次|部分|一定程度)"
    r"(?P<lesser>[^。；;!?！？\n]{1,125})",
))
_PURPOSE_TERMS = tuple(
    (re.compile(english, re.I), re.compile(chinese))
    for english, chinese in (
        (r"\b(?:save money|reduce costs?)\b", r"省钱|节(?:省|约)(?:资金|钱财|金钱|开支|成本)|降低成本|减少开支"),
        (r"\bgive (?:local )?schools (?:more (?:control|autonomy)|a greater say)\b",
         r"(?:学校|校方).{0,15}(?:控制权|自主权|自主性|话语权|管理权)"),
    )
)
_COMPARATIVE = r"压过|胜过|战胜|强于|超过|优于|多于|取代"
_RELATION_GAP = r"[^,，。；;！？!?]{0,24}"
_SPEECH_MATERIAL = "随意说话正在压过讲究的表达"
_CRAFT_MATERIAL = "自发发挥压过精心推敲"


def prepare_reading_english(text):
    text = _PASSIVE_TRANSITION.sub(
        r", first became \g<first>; once the \g<condition> had been lifted, it became an international event",
        text,
    )
    text = _SPEECH_CONTRAST.sub(r"\g<speech>, and spontaneity is winning out over craft", text)
    text = _PURPOSE_CONTRAST.sub(r"partly \g<lesser>, but mainly \g<greater>", text)
    text = _WHETHER_FOCUS.sub(_clarify_whether_focus, text)
    text = _BARE_NESTED_LOW_CHANCE.sub("probably not ", text)
    text = _BARE_LOW_CHANCE_THAT.sub("There is only a small chance that", text)
    text = _LOW_CHANCE_THAT.sub(lambda match: ("There " if match.group()[0].isupper() else "there ") +
                                match["verb"].lower() + " only a small chance that", text)
    text = _PERFECT_LOW_CHANCE.sub(lambda match: _probably_not(match, _PERFECT_AUXILIARY[match["verb"].lower()]), text)
    text = _STATE_LOW_CHANCE.sub(lambda match: _probably_not(match, match["verb"].lower()), text)
    text = _FINITE_LOW_CHANCE.sub(lambda match: _probably_not(match, match["verb"].lower()) + " going to", text)
    if _ACADEMIC_FINANCE.search(text):
        text = _ACADEMIC_RECIPROCITY.sub(r"\g<intro> \g<action> in return", text)
    text = _ACADEMIC_FINANCE.sub(r"pay for \g<whose>medical education", text)
    text = _CONDITION_AGREEMENT.sub(lambda match: "on the condition that"
                                   if understanding_as_condition(text, match.start()) else match.group(), text)
    return clarify_relative_importance(text)


def _probably_not(match, auxiliary):
    adverb = "Probably" if match.group()[0].isupper() else "probably"
    return f"{adverb} {auxiliary} not"


def reading_modal_fragment(text, span):
    """Return a source span plus whether an explicit subject is needed."""
    start, end = span
    selected = text[start:end]
    if _PERFECT_LOW_CHANCE.match("is " + selected):
        subject = _MODAL_SUBJECT.search(text, 0, start)
        return (subject.start(), end) if subject else span, subject is None
    if _BARE_LOW_CHANCE_THAT.match(selected):
        subject = _IMPERSONAL_SUBJECT.search(text, 0, start)
        return (subject.start(), end) if subject else span, False
    return None


def _clarify_whether_focus(match):
    # Stating the operands as questions helps the model preserve which option is rejected.
    question = (f"{match['prep']} " if match["prep"] else "") + "the question of whether"
    return f"{match['negative']} {question}{match['lesser'].rstrip()}, but {question}"


def reading_term_spans(text):
    paired_craft = set()
    for match in _SPEECH_CONTRAST.finditer(text):
        paired_craft.add(match.span("craft"))
        yield (*match.span("talking"), "随意说话")
        yield (*match.span("speaking"), "讲究的表达")
        yield (*match.span("spontaneity"), "自发发挥")
        yield (*match.span("skill"), "精心推敲")
    for match in _CRAFT_CONTRAST.finditer(text):
        if match.span() not in paired_craft:
            yield (*match.span(), _CRAFT_MATERIAL)
    for match in _LOCAL_CHARACTER.finditer(text):
        yield (*match.span("attribute"), "地方特色")
    for match in _FOREIGN_COMPETITION_RULES.finditer(text):
        yield (*match.span(), "外籍选手的参赛限制")


def clarify_unmasked_reading_english(text):
    text = _SPEECH_CONTRAST.sub(
        "casual conversation is triumphing over carefully prepared expression, "
        "and improvisation is triumphing over carefully refined expression", text,
    )
    text = _LOCAL_CHARACTER.sub(lambda match: match.group().removesuffix(match["attribute"]) + "local identity", text)
    return _FOREIGN_COMPETITION_RULES.sub("restrictions on participation by foreign competitors", text)


def reading_fragment_hint(text, span):
    for match in _SPEECH_CONTRAST.finditer(text):
        if match.span("speech") == span:
            return span, _SPEECH_MATERIAL
    if _CRAFT_CONTRAST.fullmatch(text[slice(*span)]):
        return span, _CRAFT_MATERIAL
    for start, end, gloss in reading_term_spans(text):
        if (start, end) == span:
            return span, gloss
    for match in _PURPOSE_CONTRAST.finditer(text):
        if match.start() <= span[0] and span[1] <= match.end() and span[0] < match.start("lesser"):
            return match.span(), "与其说是为了前一个目的，不如说是为了后一个目的。后者是主要动机。"
    return None


def reading_translation_issues(source, translated):
    issues = []
    temporal = sorted((*_TEMPORAL_FOCUS.finditer(source), *_NEGATED_UNTIL.finditer(source)),
                      key=lambda match: match.start())
    negations = [match.span("negative") if "negative" in match.groupdict() else match.span() for match in temporal]
    used_target_negations = []
    if temporal:
        boundaries = list(_TIME_FOCUS_ZH.finditer(translated))
        if len(temporal) > len(boundaries) or any(
            not _month_preserved(source, translated, original, boundary)
            for original, boundary in zip(temporal, boundaries)
        ):
            issues.append("时间范围")
        used_target_negations.extend(match.span("negative") for match in boundaries if match["negative"])
    for pattern, equivalent, label in (
        (_ADDITION, r"(?P<negative>不仅|不但|不只|既)[^。；;!?！？\n]{0,90}(?:还|而且|也|又)", "递进关系"),
        (_IMMEDIATE_SEQUENCE, r"(?:刚|一)[^。；;!?！？\n]{0,80}(?:就|便)|紧接着|随即", "紧接发生的关系"),
    ):
        if matches := list(pattern.finditer(source)):
            negations.extend(match.span() for match in matches)
            target_matches = list(re.finditer(equivalent, translated))
            if len(matches) > len(target_matches):
                issues.append(label)
            used_target_negations.extend(match.span("negative") for match in target_matches
                                         if match.groupdict().get("negative"))
    missing_bound = False
    for match in _NEGATED_BOUND.finditer(source):
        negations.append(match.span())
        target = (r"至多|最多|不超过|不得超过|不多于|不大于|不高于|不过|只|仅|<=|≤" if match["direction"].lower() == "more"
                  else r"至少|最少|不低于|不得低于|不少于|不小于|>=|≥")
        if equivalent := re.search(target, translated):
            used_target_negations.append(equivalent.span())
        else:
            missing_bound = True
    if missing_bound:
        issues.append("比较范围")
    if purposes := list(_PURPOSE_CONTRAST.finditer(source)):
        target_degree = next((match for pattern in _DEGREE_ZH if (match := pattern.search(translated))), None)
        if target_degree is None or any(_purpose_reversed(purpose, target_degree) for purpose in purposes):
            issues.append("侧重关系")
        negations.extend((match.start(), match.start("lesser")) for match in purposes)
        used_target_negations.extend(match.span() for match in re.finditer("不如说", translated))
    if choices := list(_WHETHER_FOCUS.finditer(source)):
        contrasts = list(_WHETHER_FOCUS_ZH.finditer(translated))
        if len(choices) > len(contrasts):
            issues.append("取舍关系")
        negations.extend(match.span("negative") for match in choices)
        used_target_negations.extend(match.span("negative" if match["negative"] else "reverse")
                                     for match in contrasts)
    if low_chances := list(_LOW_CHANCE.finditer(source)):
        nested_chances = list(_NESTED_LOW_CHANCE.finditer(source))
        nested_targets = [match.span() for match in _NESTED_LOW_CHANCE_ZH.finditer(translated)] if nested_chances else []
        probabilities = [match.span() for match in _LOW_CHANCE_ZH.finditer(translated)
                         if not any(start < match.end() and match.start() < end for start, end in nested_targets)]
        if len(nested_chances) > len(nested_targets) or len(low_chances) > len(probabilities) + len(nested_targets):
            issues.append("可能性程度")
        negations.extend(match.span("negative") for match in low_chances)
        used_target_negations.extend(probabilities + nested_targets)
    for pattern, preferred, lesser in (
        (_CRAFT_CONTRAST, r"自发|即兴|自然发挥", r"推敲|精心|技巧|讲究|斟酌"),
        (_SPEECH_CONTRAST, r"随意|随口|闲谈|闲聊|日常交谈", r"讲究|精心|正式|打磨"),
    ):
        if pattern.search(source) and not _preference_preserved(translated, preferred, lesser):
            issues.append("对比关系")
            break
    source_polarity = _without_spans(source, negations)
    target_polarity = _without_spans(translated, used_target_negations)
    if _loses_parallel_negation(source_polarity, target_polarity):
        issues.append("并列否定关系")
    if _LOCAL_CHARACTER.search(source) and not re.search(r"地方(?:性|特[色征点])|地域(?:性|特[色征点])", translated):
        issues.append("地方特色")
    if _FOREIGN_COMPETITION_RULES.search(source) and not re.search(
        r"(?:外国|外籍)[^\n。；;]{0,24}(?:限制|禁令|禁赛)|(?:限制|禁令|禁止)[^\n。；;]{0,24}(?:外国|外籍)",
        translated,
    ):
        issues.append("参赛限制")
    if _PASSIVE_TRANSITION.search(source):
        if not re.search(
            r"(?:限制|禁令)[^,，。；;\n]{0,12}(?:不再|取消|解除|废除)"
            r"|(?:取消|解除|废除)[^,，。；;\n]{0,24}(?:限制|禁令)", translated,
        ):
            issues.append("参赛限制已解除")
        if not re.search(r"(?:全国|国家[级性])[\s\S]{0,120}国际", translated):
            issues.append("发展先后")
    return issues, source_polarity, target_polarity


def _without_spans(text, spans):
    characters = list(text)
    for start, end in spans:
        characters[start:end] = " " * (end - start)
    return "".join(characters)


def _month_preserved(source, translated, original, boundary):
    month = _SOURCE_MONTH.match(source, original.end())
    if not month:
        return True
    key = month[1].casefold()
    timing = translated[max(0, boundary.start() - 13):boundary.start()] if boundary["negative"] else boundary.group()
    return re.search(rf"(?<![0-9一二三四五六七八九十])(?:{_MONTH_NUMBERS[key]}|{_MONTHS[key]})\s*月", timing) is not None


def _purpose_reversed(source, translated):
    preferred = next((chinese for english, chinese in _PURPOSE_TERMS if english.search(source["greater"])), None)
    secondary = next((chinese for english, chinese in _PURPOSE_TERMS if english.search(source["lesser"])), None)
    return (preferred is not None and secondary is not None and preferred is not secondary
            and preferred.search(translated["lesser"]) and secondary.search(translated["greater"]))


def _preference_preserved(translated, preferred, lesser):
    return re.search(
        rf"(?:{preferred}){_RELATION_GAP}(?:{_COMPARATIVE}){_RELATION_GAP}(?:{lesser})"
        rf"|(?:{preferred}){_RELATION_GAP}比{_RELATION_GAP}(?:{lesser}){_RELATION_GAP}(?:更|还)"
        rf"|比起?{_RELATION_GAP}(?:{lesser}){_RELATION_GAP}[,，]?\s*(?:{preferred}){_RELATION_GAP}(?:更|还)",
        translated,
    ) is not None


def _loses_parallel_negation(source, translated):
    clauses = _CONTRAST_CLAUSES.split(source)
    return (len(clauses) == 2 and all(_EXPLICIT_NOT.search(clause) for clause in clauses)
            and len(_TARGET_NOT.findall(translated)) < 2
            and _MUTUAL_NEGATION.search(translated) is None)
