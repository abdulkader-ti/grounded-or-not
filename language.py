"""Keep a quote for the reader and a separate comparison key for the checker."""
import re
from dataclasses import dataclass

import quantities
import schedule


@dataclass(frozen=True)
class Fact:
    text: str
    line: int
    key: str
    amount: quantities.Quantity | None
    required: bool = False

    def cite(self):
        return {"line": self.line, "text": self.text}


_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
_NUMBERS = {word: i for i, word in enumerate(_SMALL.split())}
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_NUMBERS.update({word: i * 10 for i, word in enumerate(_TENS, 2)})


def _numbers(text):
    compound = r"\b(" + "|".join(_TENS) + r")[ -](" + "|".join(_SMALL.split()[1:10]) + r")\b"
    text = re.sub(compound, lambda m: str(_NUMBERS[m[1]] + _NUMBERS[m[2]]), text)
    text = re.sub(r"\b[a-z]+\b", lambda m: str(_NUMBERS.get(m[0], m[0])), text)
    text = re.sub(r"\b(\d+(?:\.\d+)?) dollars?\b", r"$\1", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?) euros?\b", r"€\1", text)
    return re.sub(r"([$£€]) +(\d)", r"\1\2", text)


# Use explicit pairs: "paid by" reverses the roles, "paid to" doesn't.
_VERBS = {
    "paid": "pay", "issued": "issue", "shipped": "ship", "provided": "provide",
    "sent": "send", "covered": "cover", "approved": "approve", "processed": "process",
    "refunded": "refund", "replaced": "replace", "returned": "return", "accepted": "accept",
    "delivered": "deliver", "charged": "charge", "collected": "collect", "signed": "sign",
    "cancelled": "cancel", "exchanged": "exchange", "requested": "request", "booked": "book",
    "received": "receive", "inspected": "inspect", "made": "make", "sold": "sell",
    "handled": "handle", "arranged": "arrange", "reviewed": "review", "scheduled": "schedule",
    "emailed": "email", "offered": "offer", "deducted": "deduct",
}
_ACTIVE = {form: verb for verb in _VERBS.values()
           for form in (verb, verb + ("es" if verb.endswith("s") else "s"))}
_ACTION = re.compile(r"(.+?) (?:do(?:es)? (not )?)?(" + "|".join(_ACTIVE) + r") (.+)")
_ADJECTIVES = {"refunded": "refundable", "transferred": "transferable", "returned": "returnable"}


def _voice(text):
    passive = re.fullmatch(r"(.+?) (?:is|are) (not )?(\w+) (for )?by (.+)", text)
    if passive and passive[3] in _VERBS:
        obj, neg, verb, prep, actor = passive.groups()
        actor = {"us": "we", "them": "they"}.get(actor, actor)
        return f"{actor} {neg or ''}{_VERBS[verb]} {prep or ''}{obj}"
    active = _ACTION.fullmatch(text)
    if active:
        actor, neg, verb, obj = active.groups()
        return f"{actor} {neg or ''}{_ACTIVE[verb]} {obj}"
    return text


def _requirements(text):
    # Preserve who the rule applies to, including "for members" qualifiers.
    need = re.fullmatch(r"(.+?) (?:is|are) (not )?(?:required|needed) for (.+)", text)
    if need:
        return f"{need[3]} {need[2] or ''}require {need[1]}"
    need = re.fullmatch(r"(.+?) (?:do(?:es)? (not )?)?requires? (.+)", text)
    if need:
        return f"{need[1]} {need[2] or ''}require {need[3]}"
    allowed = re.fullmatch(r"(.+?) (?:is|are) (not )?allowed(?: (.+))?", text)
    if allowed:
        return f"{allowed[1]} {allowed[2] or ''}allowed {allowed[3] or ''}".rstrip()
    return text


def _permission(text):
    # Put the condition in the same place without dropping it.
    text = re.sub(r"^(without [^,]+), (.+)$", r"\2 \1", text)
    text = re.sub(r"^(?:anyone|everyone) who is not (.+?) can not (.+)$", r"only \1 can \2", text)
    text = re.sub(r"^you must be (.+?) to (.+)$", r"only \1 can \2", text)
    # In a transfer, keep the sender first even if the reply leads with
    # the recipient. Swapping them can otherwise fool a similarity model.
    text = re.sub(r"^(.+?) can (not )?receive (.+?) from (.+)$", r"\4 can \2send \3 to \1", text)
    text = re.sub(r"^((?:the|a|an) [\w -]+?) may send (.+ to .+)$", r"\1 can send \2", text)
    if text.startswith("only ") and " can " in text:
        role, action = text[5:].split(" can ", 1)
        role = re.sub(r"^(?:the|an?) |(?<!s)s$", "", role)
        return "only " + role + " can " + re.sub(r" (?:the|an?) ", " ", action)
    return text


def normalize(text):
    text = " ".join(text.casefold().replace("’", "'").rstrip(".!;").split())
    text = _numbers(text.replace("can't", "cannot").replace("won't", "will not").replace("n't", " not"))
    text = re.sub(r"\bcannot\b", "can not", text)
    text = re.sub(r"^(you|members|guests|customers|users|visitors|passengers|renters) may (?!not\b)", r"\1 can ", text)
    text = re.sub(r"\b(?:is|are) (not )?(?:allowed|permitted) to ", r"can \1", text)
    text = re.sub(r"\b(?:is|are) (?:forbidden|prohibited) from (enter|bring|park|visit)ing\b",
                  r"can not \1", text)
    text = re.sub(r"\bdo(?:es)? not (?:have|need) to ", "need not ", text)
    text = re.sub(r"\b(?:(?:is|are) required to|have to|has to|need to|needs to) ", "must ", text)
    text = re.sub(r"\b(?:not permitted|forbidden|prohibited|banned)\b", "not allowed", text)
    text = re.sub(r"\bpermitted\b", "allowed", text)
    text = re.sub(r"\boptional\b", "not required", text)
    text = re.sub(r"\bmandatory\b", "required", text)
    text = re.sub(r"\bunavailable\b", "not available", text)
    text = re.sub(r"\bnon[- ]?(refundable|transferable|returnable)\b", r"not \1", text)
    text = _permission(text)
    action = re.fullmatch(r"you can (not )?(return|transfer) (.+?)( (?:within|if|before|after|for|to|\d+) .+)?", text)
    if action:
        neg, verb, obj, scope = action.groups()
        text = f"{obj} are {neg or ''}{verb}able{scope or ''}"
    text = re.sub(r"\b(?:can|may(?! not)) (not )?be (refunded|transferred|returned)\b",
                  lambda m: "are " + (m[1] or "") + _ADJECTIVES[m[2]], text)
    text = re.sub(r"\bis ((?:not )?(?:refundable|transferable|returnable))\b", r"are \1", text)
    text = re.sub(r"^no (.+?) (?:are|is) allowed$", r"\1 are not allowed", text)
    text = re.sub(r"^(?:we|the store) (?:allow|permit)s? (.+)$", r"\1 are allowed", text)
    text = re.sub(r"^(?:we|the store) (?:do not allow|ban|prohibit)s? (.+)$", r"\1 are not allowed", text)
    text = re.sub(r"^(?:there is |there's )?no (?:charge|fee|cost) for (.+)$", r"\1 is free", text)
    text = re.sub(r"^we do not charge for (.+)$", r"\1 is free", text)
    text = re.sub(r" (?:costs? nothing|(?:is|are) (?:free of charge|at no cost|complimentary))$", " is free", text)
    text = re.sub(r"\b(?:covers?|pays? for) (?:the )?cost of ", "pay for ", text)
    text = re.sub(r"\bcovers? (?:the )?(return shipping|return postage|shipping costs?)$", r"pay for \1", text)
    text = re.sub(r"^(.+?) (?:get|receive)s? free (.+)$", r"\2 is free for \1", text)
    text = re.sub(r"\breturn postage\b", "return shipping", text)
    text = re.sub(r"\b(?:for )?each (day|night|week|month|year|hour)\b", r"per \1", text)
    return _voice(_requirements(text))


SCOPE = re.compile(r"\b(if|unless|when|except|provided|until|only|subject to|as long as)\b", re.I)
_VERB = re.compile(r"\S\s+(?:is|are|can|cannot|can't|will|must|may|has|have|costs?|takes?|lasts?|includes?|requires?)\b", re.I)
_BOUNDARY = re.compile(r"(?<=[.!?;])(?<!\b[a-z]\.[a-z]\.)\s+", re.I)


def _clauses(sentence):
    if SCOPE.search(sentence) or re.match(r"(for|on|during|before|after|with|in|at|without)\b", sentence, re.I):
        return [sentence]
    parts = re.split(r",?\s+(?:and|but|yet)\s+", sentence, flags=re.I)
    return parts if all(_VERB.search(p) for p in parts) else [sentence]


def _subjects(text):
    # "Tickets are final and cannot be transferred" shares the subject.
    # Keep the original sentence intact as the source for both facts.
    if not SCOPE.search(text):
        pair = re.fullmatch(r"(.+?) (is|are) (\w+) and ((?:can(?:not)?|must) .+)", text, re.I)
        if pair:
            subject = re.sub("^all ", "", pair[1], flags=re.I)
            return [f"{subject} {pair[2]} {pair[3]}", f"{subject} {pair[4]}"]
    return [text]


def _sentences(text, policy):
    sentences = []
    for line, raw in enumerate(text.splitlines(), 1):
        body = re.sub(r"^[-*•]\s+", "", raw.strip())
        required = policy and body.startswith("! ")
        if required:
            body = body[2:].strip()
        for sentence in _BOUNDARY.split(body):
            if not re.search(r"\w", sentence):
                continue
            # A short restriction on the next line can change a whole rule.
            qualifier = r"(?:(?:this applies to )?[\w-]+(?: [\w-]+)? only|only (?:for|if) .+|except .+)[.!]?"
            if sentences and re.fullmatch(qualifier, sentence, re.I):
                start, previous, marked = sentences.pop()
                sentences.append((start, previous + " " + sentence, marked or required))
            else:
                sentences.append((line, sentence, required))
    return sentences


def split(text, *, policy=False):
    facts = []
    previous = ""
    for line, sentence, required in _sentences(text, policy):
        for part in _clauses(sentence):
            for phrase in _subjects(part):
                key = normalize(schedule.resolve(previous, phrase))
                facts.append(Fact(part if policy else phrase, line, key, quantities.parse(key), required))
        previous = sentence
    return facts
