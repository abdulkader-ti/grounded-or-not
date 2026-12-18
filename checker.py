"""Check a support reply against a short English policy, one claim at a time."""
import argparse
from collections import Counter
import json
from math import log, sqrt
from pathlib import Path
import re
import sys

from language import Fact, SCOPE, split
import quantities
import schedule
from inference import infer


def terms(fact):
    # Exclude amounts: a matching dollar amount on the wrong product is a trap.
    words = re.findall(r"[a-z]+", fact.key)
    ignore = "the a an to is are be can must not you we for on of in and it per".split()
    return Counter(re.sub(r"(?<![sui])s$", "", w) if len(w) > 4 else w
                   for w in words if w not in ignore)


class Policy:
    """Rank quotes by TF-IDF cosine similarity, independently of the verdict."""

    def __init__(self, reference):
        self.facts = split(reference, policy=True)
        documents = [terms(fact) for fact in self.facts]
        counts = Counter(word for doc in documents for word in doc)
        self.weights = {word: 1 + log((len(documents) + 1) / (count + 1))
                        for word, count in counts.items()}
        self.vectors = [self.vector(doc) for doc in documents]

    def vector(self, counts):
        values = {word: count * self.weights.get(word, 1) for word, count in counts.items()}
        norm = sqrt(sum(v * v for v in values.values())) or 1
        return {word: v / norm for word, v in values.items()}

    def rank(self, claim):
        query = self.vector(terms(claim))
        scores = [sum(v * doc.get(word, 0) for word, v in query.items()) for doc in self.vectors]
        return sorted(zip(scores, self.facts), key=lambda pair: -pair[0])


def compare(rule: Fact, claim: Fact):
    a, b = rule.key, claim.key
    if a == b:
        return "supported", "The wording matches." if rule.text == claim.text else "The normalized statements match."
    if result := schedule.compare(a, b):
        return result
    if read := re.fullmatch(r"(.+?) (?:has|have) read-only access to (.+)", a):
        access = re.fullmatch(r"(.+?) can (not )?(read|view|edit|modify|write to|delete) (.+)", b)
        if access and (read[1], read[2]) == (access[1], access[4]):
            allowed = access[3] in {"read", "view"}
            ok = allowed != bool(access[2])
            return ("supported" if ok else "contradicted"), "Read-only access permits viewing but excludes changes."
    if re.fullmatch(r".+ only (?:before|after) .+", a):
        opposite = a.replace(" only before ", " after ").replace(" only after ", " before ")
        if opposite == b:
            return "contradicted", "The answer reverses the timing restriction."
    if SCOPE.search(a) or SCOPE.search(b):
        return None
    if a.replace(" not ", " ", 1) == b or b.replace(" not ", " ", 1) == a:
        return "contradicted", "The policy states the opposite."
    return quantities.compare(rule.amount, claim.amount) or quantities.conditional_price(a, b)


def difference(rule, claim):
    """Explain an added promise or a dropped condition without granting support."""
    a, b = rule.text.rstrip(".!;"), claim.text.rstrip(".!;")
    if b.casefold().startswith(a.casefold() + " "):
        return f'The answer adds "{b[len(a)+1:]}".'
    if a.casefold().startswith(b.casefold() + " "):
        return f'The policy continues with "{a[len(b)+1:]}".'
    return "Related wording, but the full claim cannot be verified."


def assess(policy, claim, use_model=False):
    ranked = policy.rank(claim)
    hits = {}
    # Keep going after a match: a different passage could contradict it.
    for _, rule in ranked:
        result = compare(rule, claim)
        if result:
            verdict, reason = result
            hits.setdefault(verdict, (verdict, reason, [rule.cite()], "rules"))
    if "supported" in hits and "contradicted" in hits:
        evidence = hits["supported"][2] + hits["contradicted"][2]
        return "unsupported", "The policy gives conflicting answers.", evidence, "rules"
    for verdict in ("supported", "contradicted", "unsupported"):
        if verdict in hits:
            return hits[verdict]
    if ranked:
        score, rule = ranked[0]
        if use_model:
            for similarity, candidate in ranked[:2]:
                if similarity <= 0 or similarity < score * 0.5:
                    break
                result = infer(candidate, claim)
                if result:
                    return *result, [candidate.cite()], "model"
        if score > 0 and (len(terms(rule) & terms(claim)) >= 2 or score >= 0.65):
            return "unsupported", difference(rule, claim), [rule.cite()], "review"
    return "unsupported", "No policy statement verifies this claim.", [], "review"


def correction(policy, claim, evidence):
    """Try one numeric substitution. Keep it only if the whole policy agrees."""
    numeral = r"[$£€]?\d+(?:\.\d+)?"
    tokens = re.findall(numeral, claim.text)
    if len(tokens) != 1:
        return None
    old = tokens[0]
    for new in re.findall(numeral, evidence["text"]):
        if new == old or old[0].isdigit() != new[0].isdigit():
            continue
        if not old[0].isdigit() and old[0] != new[0]:
            continue
        text = claim.text.replace(old, new, 1)
        trial = split(text)
        if len(trial) == 1 and assess(policy, trial[0])[0] == "supported":
            return {"from": old, "to": new, "text": text}


def check(reference: str, answer: str, *, use_model=True) -> dict:
    policy = Policy(reference)
    results, supported = [], []
    for claim in split(answer):
        verdict, reason, evidence, method = assess(policy, claim, use_model)
        result = dict(text=claim.text, verdict=verdict, method=method, reason=reason, evidence=evidence)
        if verdict == "supported":
            supported.append(claim)
        elif claim.amount and len(evidence) == 1:
            if edit := correction(policy, claim, evidence[0]):
                result["edit"] = edit
        results.append(result)

    # Reverse the comparison: a true but weaker promise can omit required detail.
    missing = []
    for rule in policy.facts:
        if rule.required and not any(covers(c, rule, use_model) for c in supported):
            missing.append(rule.cite())
    return {"claims": results, "missing": missing}


def covers(claim, rule, use_model):
    result = compare(claim, rule)
    if not result and use_model and terms(claim).keys() & terms(rule).keys():
        result = infer(claim, rule)
    return result and result[0] == "supported"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", nargs="?", type=Path, help="UTF-8 policy file")
    parser.add_argument("answer", nargs="?", type=Path, help="UTF-8 answer file")
    parser.add_argument("--demo", action="store_true", help="run the examples (default)")
    parser.add_argument("--rules-only", action="store_true", help="skip the model and use only standard Python")
    args = parser.parse_args()
    if args.policy and args.answer and not args.demo:
        try:
            report = check(args.policy.read_text(encoding="utf-8-sig"), args.answer.read_text(encoding="utf-8-sig"),
                           use_model=not args.rules_only)
        except (OSError, UnicodeError) as error:
            parser.error(str(error))
        print(json.dumps(report, indent=2))
    elif args.policy or args.answer:
        parser.error("provide both policy and answer files, or use --demo")
    else:
        from examples import examples
        for example in examples:
            print("\n" + example["name"])
            report = check(example["policy"], example["answer"], use_model=not args.rules_only)
            for claim in report["claims"]:
                print(f'  {claim["verdict"]:14}{claim["text"]}')
                for source in claim["evidence"]:
                    print(f'    Line {source["line"]}: {source["text"]}')
                if claim["verdict"] != "supported" or claim["method"] == "model":
                    print("    " + claim["reason"])
                if "edit" in claim:
                    print("    Checked edit: " + claim["edit"]["text"])
            for fact in report["missing"]:
                print("  missing       " + fact["text"])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (ImportError, OSError) as error:
        sys.exit(f"{error}\nUse 'uv run checker.py' to install dependencies or add --rules-only to skip the model.")
