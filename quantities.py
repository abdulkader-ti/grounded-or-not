"""Compare like quantities from simple English policy statements."""

import re
from dataclasses import dataclass
from decimal import Decimal


# At a boundary, <5 ends just before 5 and >5 starts just after 5.
# Tuples give us that ordering without a floating-point tolerance.
Point = tuple[Decimal, int]
ZERO = (Decimal(0), 0)
INFINITY = (Decimal("Infinity"), 0)
NUMBER = r"\d+(?:\.\d+)?"
PERIODS = {"hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month", "yearly": "year"}


@dataclass(frozen=True)
class Quantity:
    kind: str
    subject: str
    unit: str
    low: Point
    high: Point
    currency: str = ""

    def show(self, point):
        number = point[0]
        if self.kind == "price":
            rate = f" per {self.unit}" if self.unit else ""
            return f"{self.currency}{number}{rate}" if self.currency else "no charge"
        if self.unit.startswith("time per "):
            return f"{number} {'time' if number == 1 else 'times'} per {self.unit[9:]}"
        plural = "s" if self.unit in {"day", "business day", "calendar day", "minute", "week", "month", "year"} and number != 1 else ""
        return f"{number} {self.unit}{plural}"


def _bounds(text, scale=1):
    text = re.sub(r"^between (.+) and ", r"\1 to ", text)
    if m := re.fullmatch(rf"(?:from )?({NUMBER}) *(?:[-–—]|to) *({NUMBER})", text):
        low, high = (Decimal(n) * scale for n in m.groups())
        if low <= high:
            return (low, 0), (high, 0)
    elif m := re.fullmatch(rf"(?:([\w ]+) )?({NUMBER})", text):
        qualifier, value = m.groups()
        n = Decimal(value) * scale
        if qualifier in (None, "exactly"):
            return (n, 0), (n, 0)
        if qualifier in ("within", "up to", "at most", "no more than", "a maximum of"):
            return ZERO, (n, 0)
        if qualifier in ("at least", "no less than", "a minimum of"):
            return (n, 0), INFINITY
        if qualifier in ("less than", "under") and n > 0:
            return ZERO, (n, -1)
        if qualifier in ("more than", "over"):
            return (n, 1), INFINITY


def _price(text):
    text = re.sub(r"^it costs (.+) to rent (.+)$", r"renting \2 costs \1", text)
    text = re.sub(r"^(.+) rents? for (.+)$", r"renting \1 costs \2", text)
    text = re.sub(r"^(?:you pay|we charge) (.+) for (.+)$", r"\2 costs \1", text)
    if m := re.fullmatch(r"(?:the )?(\w+) (?:rate|price|fee) for (.+) is (.+)", text):
        if m[1] in PERIODS:
            text = f"{m[2]} costs {m[3]} per {PERIODS[m[1]]}"
    match = re.fullmatch(r"(.+?) (?:costs?|is|are) (.+)", text)
    if not match:
        return
    item, amount = match.groups()
    unit = ""
    if m := re.search(r"(?: */ *| (?:per|a|an|for each|each|every) )([a-z]+)$", amount):
        amount, unit = amount[:m.start()], m[1]
    elif amount.rpartition(" ")[2] in PERIODS:
        amount, _, period = amount.rpartition(" ")
        unit = PERIODS[period]
    # A purchase price and a rental fee are distinct without a billing period.
    if unit:
        item = re.sub(r"^renting | rentals?$", "", item)
    item = re.sub(r"^(?:the|an?) | (?:fee|price)$", "", item)
    item = re.sub(r"(?<![sui])s$", "", item)
    if amount in ("free", "free of charge", "complimentary", "no charge"):
        return Quantity("price", item, unit, ZERO, ZERO)
    if m := re.search(r"[$€£](?=\d)", amount):
        value = re.sub(rf"(?<!\d){re.escape(m[0])}(?=\d)", "", amount)
        if span := _bounds(value):
            return Quantity("price", item, unit, *span, m[0])


def _duration(text):
    text = text.replace("an hour and a half", "90 minutes").replace("half an hour", "30 minutes")
    text = text.replace("an hour", "1 hour").replace("working days", "business days")
    match = re.fullmatch(r"(.+?) ((?:business |calendar )?day|minute|hour|week|month|year)s?", text)
    if not match:
        return
    body, unit = match.groups()
    # Widening a delivery estimate can be sound. Widening a return window isn't.
    if m := re.fullmatch(r"(.+) (within|in) (.+)", body):
        subject = m[1]
        if re.search(r"\b(you|customers|returns?|cancel|deadline|eligible)\b", subject):
            return
        if not re.search(r"\b(?:ship|dispatch|arrive|process|respond|deliver|issue|reply)\w*\b", subject):
            return
        amount = ("within " if m[2] == "within" else "") + m[3]
    elif m := re.fullmatch(r"(.+ (?:takes?|lasts?|is|are)) (.+)", body):
        subject, amount = m.groups()
        if re.search(r"\b(window|period|minimum|maximum|limit|deadline)\b", subject) and not amount.isdigit():
            return
    else:
        return
    scale, target = {"hour": (60, "minute"), "week": (7, "day")}.get(unit, (1, unit))
    if span := _bounds(amount, scale):
        return Quantity("duration", subject, target, *span)


def _window(text):
    # An eligibility window has a starting event. Purchase and delivery can
    # happen days apart, even when the number of days is identical.
    m = re.fullmatch(r"(.+ are (?:returnable|refundable|transferable)) (within )?"
                     r"(\d+) ((?:business )?day|week)s? (of|from|after) (.+)", text)
    if m:
        action, cap, n, unit, _, event = m.groups()
        event = re.sub(r"^(?:they arrive|it arrives|the delivery)$", "delivery", event)
        high = (Decimal(n), 0)
        return Quantity("permission", f"{action} from {event}", unit, ZERO if cap else high, high)


def conditional_price(policy, claim):
    """Apply a free-service threshold to a particular purchase total."""
    rule = re.fullmatch(rf"(\w+)s (?:of |totaling )?(over |at least )?([$£€])({NUMBER})( or more)? "
                        r"(?:qualify for|get|include) free ([\w -]+)", policy)
    order = re.fullmatch(rf"(?:an?|the) (\w+) (?:of|totaling) (?:exactly )?([$£€])({NUMBER}) "
                         rf"(?:incurs a [$£€]({NUMBER}) ([\w -]+) (?:charge|fee)|gets free ([\w -]+))", claim)
    if rule and order and (rule[1], rule[3], rule[6]) == (order[1], order[2], order[5] or order[6]):
        bounds = _bounds(("at least " if rule[5] else rule[2] or "") + rule[4])
        if not bounds[0] <= (Decimal(order[3]), 0) <= bounds[1]:
            return "unsupported", "This price rule does not cover the stated total."
        verdict = "contradicted" if Decimal(order[4] or 0) else "supported"
        return verdict, f"The total qualifies for free {rule[6]}."


def parse(text: str) -> Quantity | None:
    if re.search(r"\b(may|might|could|should|must|not|never|usually|sometimes|about|around|"
                 r"typically|approximately|if|unless|except|when)\b", text):
        return None
    if " can " in text:
        # Compare frequencies within the same period, preserving "calendar".
        text = re.sub(r"\bonce\b(?= (?:per|in|a) )", "1 time", text)
        text = re.sub(r"\btwice\b", "2 times", text)
        if rate := re.fullmatch(r"(.+ can .+?) (?:up to )?(\d+) times? (?:per|a|in (?:the same|a)) "
                                r"((?:calendar )?(?:day|week|month|year))", text):
            action = re.sub(r" (?:a|an|your) ", " ", rate[1])
            high = (Decimal(rate[2]), 0)
            return Quantity("permission", action, "time per " + rate[3], ZERO, high)
        m = re.fullmatch(r"(.+ can [^,]+?) (up to |at most |a maximum of |no more than )?(\d+) ([a-z ]+)", text)
        if not m or re.search(r"\b(and|or|for|with)\b", m[4]):
            return None
        point = (Decimal(m[3]), 0)
        return Quantity("permission", m[1], m[4], ZERO if m[2] else point, point)
    return _window(text) or _price(text) or _duration(text)


def compare(policy: Quantity | None, claim: Quantity | None) -> tuple[str, str] | None:
    if not policy or not claim or policy.kind != claim.kind or policy.subject != claim.subject:
        return None
    # An explicit cap permits smaller requests. A smaller stated cap is a different rule.
    if policy.kind == "permission":
        def singular(unit):
            return re.sub(r"(?<![sui])s\b", "", unit, count=1)

        if policy.low != ZERO or singular(policy.unit) != singular(claim.unit):
            return None
        ok = claim.high == policy.high if claim.low == ZERO else claim.high <= policy.high
        return ("supported" if ok else "contradicted"), f"The maximum is {policy.show(policy.high)}."

    # A guarantee must cover every possible outcome allowed by the policy.
    if policy.unit != claim.unit or (policy.currency and claim.currency and policy.currency != claim.currency):
        return "unsupported", "The units or currencies differ."
    if policy.low == policy.high and claim.low == claim.high:
        if policy.low == claim.low:
            return "supported", f"Both specify {policy.show(policy.low)}."
        return "contradicted", f"The policy gives {policy.show(policy.low)}. The answer gives {claim.show(claim.low)}."
    if policy.high < claim.low or claim.high < policy.low:
        return "contradicted", "The two ranges do not overlap."
    if claim.low <= policy.low and policy.high <= claim.high:
        return "supported", "Every value allowed by the policy fits the answer."
    witness = policy.low if policy.low < claim.low else policy.high
    if ZERO < witness < INFINITY and witness[1] == 0:
        return "unsupported", f"The policy allows {policy.show(witness)}. The answer rules that out."
    return "unsupported", "The policy does not guarantee such a narrow range."
