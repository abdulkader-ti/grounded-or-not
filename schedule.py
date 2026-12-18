"""Small English schedules. Compare sets of days and minutes after midnight."""
import re

WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
DAY = "(?:" + "|".join(WEEK) + ")"
PERIOD = rf"(?:weekdays?|weekends?|daily|every day|{DAY}s?(?:(?: through | to |[-–]){DAY}s?)?)"
TIME = r"(?:noon|midnight|(?:0?[1-9]|1[0-2])(?::[0-5]\d)?\s*[ap]m|(?:[01]?\d|2[0-3]):[0-5]\d)"


def _clean(text):
    return re.sub(r"([ap])\.m\.?", r"\1m", text.casefold()).strip().rstrip(".!;")


def _minutes(time):
    if time in (None, "midnight", "noon"):
        return {None: None, "midnight": 0, "noon": 720}[time]
    hour, _, minute = time.rstrip("apm ").partition(":")
    h = int(hour)
    if time.endswith("m"):
        h = h % 12 + (12 if time.endswith("pm") else 0)
    return h * 60 + int(minute or 0)


def _days(period):
    if period in ("daily", "every day"):
        return set(WEEK)
    if period.startswith("week"):
        return set(WEEK[:5] if period.startswith("weekday") else WEEK[5:])
    dates = re.findall(DAY, period)
    start, end = WEEK.index(dates[0]), WEEK.index(dates[-1])
    return set((WEEK * 2)[start:start + (end - start) % 7 + 1])


def _hours(text):
    match = re.fullmatch(rf"(?:(?:on )?({PERIOD}),? )?([\w' -]+?) "
                         rf"((?:is|are) (?:open|closed)|opens|closes|starts|ends)"
                         rf"(?: at ({TIME}))?(?: (?:on )?({PERIOD}))?", _clean(text))
    if match:
        prefix, subject, verb, time, suffix = match.groups()
        if (prefix and suffix) or re.search(r"\b(if|unless|except|only|usually|when)\b", subject):
            return None
        if prefix or suffix:
            return subject, verb, _minutes(time), _days(prefix or suffix)


def resolve(previous: str, current: str) -> str:
    """Resolve 'it' only between two adjacent schedule statements."""
    if re.search(r"\bit\b", current, re.I):
        old, new = _hours(previous), _hours(current)
        if old and new and new[0] == "it" and " and " not in old[0]:
            return re.sub(r"\bit\b", old[0], current, count=1, flags=re.I)
    return current


def _bound(policy, claim):
    limit = re.fullmatch(rf"(?:the )?(earliest|latest) ([\w -]+?) time is ({TIME})", policy)
    event = re.fullmatch(rf"you (?:can|may) ([\w -]+?) at ({TIME})", claim)
    if limit and event and limit[2].replace("-", " ") == event[1].replace("-", " "):
        start, requested = _minutes(limit[3]), _minutes(event[2])
        if start == requested:
            return "supported", f"The stated {limit[1]} time is {limit[3]}."
        if (requested < start) == (limit[1] == "earliest"):
            return "contradicted", f"The {limit[1]} time is {limit[3]}."
        return "unsupported", "One time limit does not establish the whole schedule."


def _cutoff(policy, claim):
    rule = re.fullmatch(rf"we (ship|dispatch) ([\w-]+)s (placed|received|submitted) "
                        rf"(before|by) ({TIME}) on ({PERIOD}) (?:the )?same day", policy)
    if rule:
        verb, item, action, boundary, cutoff, days = rule.groups()
        # The text normalizer can reduce 'ships' to 'ship'.
        present = verb + ("es" if verb.endswith("ch") else "s")
        order = re.fullmatch(rf"(?:an?|the|your) {item} {action} at ({TIME}) on ({DAY}) "
                             rf"(?:{present}|(?:will )?{verb}) (?:that \2|the same day)", claim)
        if order:
            t, limit = _minutes(order[1]), _minutes(cutoff)
            if order[2] in _days(days) and (t < limit or (boundary == "by" and t == limit)):
                return "supported", f"{order[2].title()} is covered and {order[1]} meets the {cutoff} cutoff."
            return "unsupported", "The same-day rule does not cover this day and time."


def compare(policy: str, answer: str) -> tuple[str, str] | None:
    rule, claim = _hours(policy), _hours(answer)
    if rule and claim and re.sub(r"^our ", "the ", rule[0]) == re.sub(r"^our ", "the ", claim[0]):
        _, action, time, days = rule
        _, other, at, requested = claim
        if requested <= days and (action, time) == (other, at):
            return "supported", "The stated schedule covers every day in the claim."
        if requested & days:
            if {action, other} in ({"is open", "is closed"}, {"are open", "are closed"}) and time == at:
                return "contradicted", "The opening status is reversed on a day covered by the policy."
            if action == other and action.endswith("s") and time != at and None not in (time, at):
                return "contradicted", "The scheduled times differ for the same day."
        return "unsupported", "The cited schedule does not establish the claimed hours."
    a, b = _clean(policy), _clean(answer)
    return _bound(a, b) or _cutoff(a, b)
