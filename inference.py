"""Local, three-way natural language inference on a single pair of statements."""

from functools import cache
from hashlib import sha256
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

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


def predict(premise, hypothesis):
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
    if weights[index] / weights.sum() >= 0.90:
        return ("contradicted", "supported", None)[index]


def compatible(a, b):
    """Block distinctions that even a confident model can overlook."""
    for pattern in (
        r"[$£€]?\d+(?:\.\d+)?%?",
        r"\b(?:(?:business |calendar |working )?days?|hours?|minutes?|weeks?|months?|years?)\b",
        r"\b(?:may|might|possibly|could|typically|sometimes|usually)\b",
        r"\b(?:not must|must not|pay for|and|or)\b",
    ):
        if sorted(re.findall(pattern, a)) != sorted(re.findall(pattern, b)):
            return False
    if a.startswith(b + " ") or b.startswith(a + " ") or a.endswith(" " + b):
        return False  # Added conditions and unsupported suffixes.
    conditions = r"\b(?:if|when|unless|except|provided)\b"
    if re.search(conditions, a) or re.search(conditions, b):
        # Changing a condition doesn't establish the opposite rule.
        if re.split(conditions, a, maxsplit=1)[0] == re.split(conditions, b, maxsplit=1)[0]:
            return False
        if bool(re.search(conditions, a)) != bool(re.search(conditions, b)):
            return False
    # Reordering the same words can swap the payer and recipient.
    return sorted(a.split()) != sorted(b.split())


def infer(rule, claim):
    """Only accept confident two-way matches on otherwise unresolved text."""
    a, b = rule.key, claim.key
    if not compatible(a, b):
        return None
    forward = predict(rule.text, claim.text)
    if not forward or predict(claim.text, rule.text) != forward:
        return None
    if forward == "supported":
        return forward, "The local model recognized a paraphrase in both directions."
    # Different people or objects can trigger a spurious model contradiction.
    negative = r"\b(not|never|no|without|excluded|before|unable|cannot|free|only)\b"
    if bool(re.search(negative, a)) != bool(re.search(negative, b)):
        return forward, "The local model found a two-way conflict and the wording changes polarity."
