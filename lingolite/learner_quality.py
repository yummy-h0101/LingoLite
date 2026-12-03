"""Editorial corrections shared by the learner dictionary builder and reader."""
import re


_RULE_DEFINITION = "A rule is an instruction that says what is allowed or what people must do."
_RULE_EXAMPLES = ("The library has a rule about keeping phones silent.",)
_WITHDRAWN_RULE = re.compile(r"\bspanked\s+for\s+master[\s-]+baiting\s+in\s+class\b", re.I)
_WORDING_CORRECTIONS = {
    "local": (
        "Something is local if it comes from a specific place. It often it means a place near the person who is speaking.",
        "Something is local if it comes from a specific place. It often means a place near the person who is speaking.",
    ),
    "model": (
        "A model is a something that is made to look or act like something else, usually being smaller or simpler than the original.",
        "A model is something made to look or act like something else, usually in a smaller or simpler form.",
    ),
    "policy": (
        "A policy is an official rule or idea that explain how to act in certain situations.",
        "A policy is an official rule or plan that explains how to act in certain situations.",
    ),
    "progress": (
        "Progress is moving forward or getting better (more good).",
        "Progress is improvement or movement toward a goal.",
    ),
}


def is_withdrawn_learner_definition(definition, source):
    return source.startswith("Simple English Wiktionary contributors") and bool(_WITHDRAWN_RULE.search(definition))


def revise_learner_fields(term, definition, examples, synonyms):
    if term == "rule" and _WITHDRAWN_RULE.search(definition):
        return _RULE_DEFINITION, _RULE_EXAMPLES, ()
    correction = _WORDING_CORRECTIONS.get(term)
    if correction and definition == correction[0]:
        definition = correction[1]
    return definition, examples, synonyms


def is_revised_learner_definition(term, definition):
    if term == "rule":
        return definition == _RULE_DEFINITION
    correction = _WORDING_CORRECTIONS.get(term)
    return correction is not None and definition == correction[1]
