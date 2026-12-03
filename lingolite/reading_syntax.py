"""Extract conservative reading hints from the optional English parser."""
import re


_SUBJECTS = {"nsubj", "nsubjpass", "csubj", "csubjpass"}
_VERB_DETAILS = {"aux", "auxpass", "neg", "prt"}
_PARTS = {"NOUN": "n", "PROPN": "n", "VERB": "v", "ADJ": "a", "ADV": "r"}
_CONNECTORS = re.compile(
    r"\b(?:not until|not so much|even though|even if|even as|so that|as long as|"
    r"although|though|because|unless|if|while|despite|however|therefore|whereas|since|"
    r"nevertheless|nonetheless|rather than|instead of|provided that|in contrast|on the other hand|but)\b",
    re.I,
)
_RESTRICTIVE = re.compile(r"\b(?:anything|nothing|everything|all|none|anyone|no one)\s*$", re.I)
_PAIRED_CONNECTORS = (
    re.compile(r"(?P<left>\bnot only\b)[^.!?;]{1,100}?(?P<right>\bbut also\b)", re.I),
    re.compile(r"(?P<left>\bnot so much\b)\s+to\b[^.!?;]{1,90}?(?P<right>\bas\b)\s+to\b", re.I),
    re.compile(r"(?P<left>\bthe (?:more|less|fewer)\b)[^,.!?;]{1,100},\s*"
               r"(?P<right>the (?:more|less|fewer)\b)", re.I),
)
_COORDINATION = {"and", "but", "or", "nor"}
_PAST_PARTICIPLES = {"hold", "publish", "found", "establish", "organize", "organise",
                     "create", "build", "conduct", "design", "produce", "develop", "write"}


def reading_connectors(text):
    pair_spans = {match.span(side) for pattern in _PAIRED_CONNECTORS for match in pattern.finditer(text)
                  for side in ("left", "right")}
    simple_spans = (match.span() for match in _CONNECTORS.finditer(text)
                    if match.group().casefold() != "but" or not _RESTRICTIVE.search(text[:match.start()]))
    return tuple(sorted(pair_spans | {span for span in simple_spans
                                     if not any(start <= span[0] and span[1] <= end for start, end in pair_spans)}))


def _span(token):
    return token.idx, token.idx + len(token)


def _verb(token):
    return token.pos_ in {"VERB", "AUX"}


def _finite(token):
    return "Fin" in token.morph.get("VerbForm") or any(
        child.dep_ in {"aux", "auxpass"} and "Fin" in child.morph.get("VerbForm")
        for child in token.children
    )


def _subjects(verb):
    return [child for child in verb.children if child.dep_ in _SUBJECTS]


def _time_cleft(sentence):
    root = sentence.root
    if not re.match(r"\s*it\s+(?:is|was)\s+not\s+until\b", sentence.text, re.I):
        return None
    return next((token for token in sentence
                 if _verb(token) and _finite(token) and _subjects(token) and token.i > root.i
                 and any(child.dep_ == "mark" and child.lower_ == "that" for child in token.children)), None)


def _predicate_chain(verb):
    yield verb
    for child in verb.children:
        if child.dep_ == "conj" and _verb(child) and (_finite(child) or _shares_predicate_context(verb, child)):
            yield from _predicate_chain(child)


def _shares_predicate_context(verb, child):
    if _subjects(child):
        return False
    if child.tag_ in {"VB", verb.tag_}:
        return True
    # spaCy sometimes tags a regular past-tense conjunct VBN. An overt
    # coordinator plus the conjunct's own direct object supports active VBD.
    return (verb.tag_ == "VBD" and child.tag_ == "VBN" and child.i > verb.i
            and any(token.lower_ in _COORDINATION for token in verb.doc[verb.i + 1:child.i])
            and any(token.dep_ == "dobj" for token in child.children))


def _main_predicates(sentence):
    root = sentence.root
    if not _verb(root):
        return (), ()
    if focus := _time_cleft(sentence):
        return tuple(_predicate_chain(focus)), ()
    if re.match(r"\s*it\s+(?:is|was)\s+not\s+until\b", sentence.text, re.I):
        return (), ()

    chain = tuple(_predicate_chain(root))
    loose = tuple(child for child in root.children if child.i > root.i
                  and child.dep_ == "dep" and _verb(child) and _finite(child))
    if not loose:
        return chain, ()

    # A reduced passive relative can be misread as the root. Require an
    # objectless participle directly after its noun, followed by separately
    # attached finite predicates before recovering the shared subject.
    subject = _subjects(root)
    candidate = loose[0]
    if (len(loose) == 1 and len(subject) == 1 and subject[0].i == root.i - 1
            and root.lemma_ in _PAST_PARTICIPLES and root.tag_ == "VBD"
            and not any(child.dep_ in {"dobj", "iobj", "attr", "aux", "auxpass"}
                        for child in root.children)
            and not _subjects(candidate)
            and any(child.text == "," for child in sentence.doc[root.i + 1:candidate.i])
            and any(item.i > candidate.i for item in chain[1:])):
        return (*_predicate_chain(candidate), *(item for item in chain[1:] if item.i > candidate.i)), subject
    return (), ()


def reading_spans(doc):
    main = set()
    uncertain = False
    for sentence in doc.sents:
        predicates, inherited_subjects = _main_predicates(sentence)
        if not predicates:
            uncertain = True
            continue
        main.update(map(_span, inherited_subjects))
        for verb in predicates:
            main.add(_span(verb))
            main.update(map(_span, _subjects(verb)))
            main.update(_span(child) for child in verb.children if child.dep_ in _VERB_DETAILS
                        or (verb.lemma_ == "be" and child.dep_ in {"attr", "acomp"}))
    return tuple(sorted(main)), uncertain


def reading_word_parts(doc):
    return tuple((token.idx, _PARTS[token.pos_]) for token in doc if token.pos_ in _PARTS
                 and not token.is_stop and token.is_alpha)
