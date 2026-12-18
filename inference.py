"""Local, three-way natural language inference on a single pair of statements."""

from functools import cache
from hashlib import sha256
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

import schedule

# Public Apache-2.0 checkpoint. Fetch only the tokenizer and quantized weights.
MODEL = "cross-encoder/nli-deberta-v3-xsmall"
REVISION = "a150876415327c80daeff35ca6f68f5ed8cf5c24"
FILES = {
    "tokenizer.json": "5124ef2ead1a10a717703bc436de7f353da76d6340e4587719b42b1693707964",
    "onnx/model_quint8_avx2.onnx": "21b14751a95520953bfcc607ceeb617de7cbeaeb6d60f4c8966716c743985337",
}


def artifact(name):
    folder = Path(__file__).parent / ".model"
    folder.mkdir(exist_ok=True)
    target = folder / Path(name).name
    if target.exists() and sha256(target.read_bytes()).hexdigest() == FILES[name]:
        return str(target)
    print(f"Downloading {name} from {MODEL} (cached after this run)", file=sys.stderr)
    url = f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}"
    with urlopen(url, timeout=60) as response:
        data = response.read()
    if sha256(data).hexdigest() != FILES[name]:
        raise OSError(f"Unexpected checksum for {name}")
    with NamedTemporaryFile(dir=folder, delete=False) as temp:
        temp.write(data)
    Path(temp.name).replace(target)
    return str(target)


@cache
def load():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(artifact("tokenizer.json"))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(artifact("onnx/model_quint8_avx2.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


def predict(premise, hypothesis, threshold=0.90):
    import numpy as np

    tokenizer, session = load()
    pair = tokenizer.encode(premise, hypothesis)
    if len(pair.ids) > 512:
        return None  # Never truncate a potentially decisive condition.
    inputs = {"input_ids": np.array([pair.ids], dtype=np.int64),
              "attention_mask": np.array([pair.attention_mask], dtype=np.int64)}
    logits = session.run(None, inputs)[0][0]
    weights = np.exp(logits - logits.max())
    index = weights.argmax()
    # The label order comes from this checkpoint's config.json.
    if weights[index] / weights.sum() >= threshold:
        return ("contradicted", "supported", None)[index]


def durations(text):
    """Use a common unit for simple elapsed times, never rates or business days."""
    def hours(m):
        n = int(m[1]) * {"day": 24, "week": 168}[m[2]]
        return f"{n} hours"
    return re.sub(r"(?<![\d.£€$])\b(\d{1,9}) (day|week)s?\b(?! (?:per|of|a)\b)", hours, text)


NUMBER = r"[$£€]?\d+(?:\.\d+)?%?"
CONDITION = r"\b(?:if|when|unless|except|provided|before|after|from the time)\b"
JOIN = r"\b(?:and|or)\b"


def aligned(a, b):
    """Block changes of roles, units and obligation even if the model is confident."""
    for pattern in (
        r"\b((?:business |calendar |working )?day|hour|minute|week|month|year)s?\b",
        r"\b(?:must not|pay for|own)\b",
        r"\b(?:plus|including|excluding|before|after) tax\b",
    ):
        if sorted(re.findall(pattern, a)) != sorted(re.findall(pattern, b)):
            return False
    if a.startswith(b + " ") or b.startswith(a + " ") or a.endswith(" " + b):
        return False
    # Changing only the condition doesn't establish the opposite rule.
    if re.split(CONDITION, a, maxsplit=1)[0] == re.split(CONDITION, b, maxsplit=1)[0]:
        return False
    return sorted(a.split()) != sorted(b.split())


def select_option(policy, reply):
    """Remove the other option, keeping the original subject and restrictions."""
    if re.search(r"\b(must|require\w*|need\w*|not|only|either|unless)\b", policy, re.I):
        return
    # E.g. "choose a bike or a seat on the bus" -> "choose a bike".
    offer = re.fullmatch(r"(.+\b(?:choose|select|pick) )(.+?) or (.+?)[.!]?", policy, re.I)
    if offer:
        for option in offer.group(2, 3):
            if option.casefold() in reply.casefold():
                return offer[1] + option + "."
    pair = re.search(r"\b(?:both )?(the )?(\w+) (?:or|and) (\w+)\b", policy, re.I)
    if pair:
        choices = [w for w in pair.group(2, 3) if re.search(rf"\b{w}\b", reply, re.I)]
        if len(choices) == 1:
            return policy[:pair.start()] + (pair[1] or "") + choices[0] + policy[pair.end():]


def numeric_conflict(a, b, original):
    """Can one substitution turn a conflict into entailment? Check the bound too."""
    x, y = re.findall(NUMBER, a), re.findall(NUMBER, b)
    if len(x) != 1 or len(y) != 1 or not all(re.fullmatch(r"\d{1,9}", n) for n in x + y):
        return
    actual, claimed = int(x[0]), int(y[0])
    if "up to" in a and "before" in a:
        return  # The count runs backwards from an event.
    under = re.search(r"\b(?:minimum|at least|until)\b", a) and claimed < actual
    over = re.search(r"\b(?:maximum|at most|up to)\b", a) and claimed > actual
    if not (under or over or "exactly" in a):
        return
    if "until" in a and ("before" not in a or "before" not in b):
        return
    trial = re.sub(NUMBER, x[0], b)
    if predict(*original) == "contradicted" and predict(a, trial) == "supported":
        return "contradicted", f"Changing {y[0]} to {x[0]} flips the model from conflict to support."


def conflict_cue(a, b):
    # A different product, person or location often yields a confident
    # contradiction even though both claims could be true.
    for pattern in (r"\b(?:not|never|no|without|excluded|unable|cannot|invalidates?)\b",
                    r"\b(?:before|free|(?<!-)only|closed|too late)\b"):
        if bool(re.search(pattern, a)) != bool(re.search(pattern, b)):
            return True
    return ("automatically" in a and "manually" in b) or ("must" in a and "enough" in b)


def both(pair, label):
    return predict(*pair) == label and predict(*pair[::-1]) == label


def infer(rule, claim):
    a, b = rule.key, claim.key
    raw = rule.text, claim.text
    if re.findall(NUMBER, a) != re.findall(NUMBER, b):
        left, right = durations(a), durations(b)
        if re.findall(NUMBER, left) == re.findall(NUMBER, right):
            a, b = raw = left, right
        elif aligned(a, b):
            priced = r"[$£€][1-9]"
            free = r"\b(?:free|no charge|no fee)\b"
            if (re.search(priced, a) and re.search(free, b)) or (re.search(free, a) and re.search(priced, b)):
                if both(raw, "contradicted"):
                    return "contradicted", "The model found a conflict between a charge and a free service."
            return numeric_conflict(a, b, raw)
        else:
            return
    if not aligned(a, b):
        return
    if conflict_cue(a, b) and (both(raw, "contradicted") or both((a, b), "contradicted")):
        # If even the positive version conflicts, a different subject may be
        # responsible (e.g. a billing address vs a shipping address).
        if " not " in b and "only" not in a and predict(a, b.replace(" not ", " ", 1)) == "contradicted":
            return
        return "contradicted", "The model found a two-way conflict and the wording changes a restriction."
    for pattern in (r"\b(?:may|might|possibly|could|typically|sometimes|usually)\b", rf"\b{schedule.PERIOD}\b"):
        if sorted(re.findall(pattern, a)) != sorted(re.findall(pattern, b)):
            return
    if re.findall(JOIN, a) != re.findall(JOIN, b):
        if not re.search(JOIN, b) and (selected := select_option(*raw)):
            if (predict(*raw) == predict(selected, raw[1]) == "supported"
                    and predict(raw[1], selected, threshold=0.80) == "supported"):
                return "supported", "The full policy statement and its selected option both support this claim."
        return
    if both(raw, "supported"):
        return "supported", "The local model recognized a paraphrase in both directions."
