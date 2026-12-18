import { quantity, compare } from "./quantity.js";

const small = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const tens = "twenty thirty forty fifty sixty seventy eighty ninety".split(" ");
const currency = { dollar: "$", euro: "€" };
const condition = /\b(if|unless|when|except|provided|until|only|subject to|as long as)\b/i;
const sharedScope = /^(for|on|during|before|after|with|in|at|without)\b/i;
const ending = /[.!;]+$/;

function numbers(text) {
  return text
    .replace(/\b[a-z]+\b/g, word => small.includes(word) ? small.indexOf(word) : word)
    .replace(/\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -]([1-9])\b)?\b/g,
      (_, ten, one) => (tens.indexOf(ten) + 2) * 10 + Number(one || 0))
    .replace(/(\d+(?:\.\d+)?) (dollar|euro)s?\b/g, (_, n, unit) => currency[unit] + n)
    .replace(/([$£€])\s+(\d)/g, "$1$2")
    .replace(/[$£€]\d+\.\d+\b/g, price => price.replace(/0+$/, "").replace(/\.$/, ""));
}

function normalize(text) {
  return numbers(text.toLowerCase().replace(ending, "").replace(/’/g, "'").replace(/\s+/g, " "))
    .replace(/\b(?:can't|cannot)\b/g, "can not")
    .replace(/\bwon't\b/g, "will not")
    .replace(/n't\b/g, " not")
    .replace(/^(you|members|guests|customers|users|visitors) may (?!not\b)/, "$1 can ")
    .replace(/\b(?:is|are) (not )?(?:allowed|permitted) to /, "can $1")
    .replace(/\bpermitted$/, "allowed")
    .replace(/\b(?:is|are) required to /, "must ")
    .replace(/^(?:there is |there's )?no (?:charge|fee|cost) for (.+)$/, "$1 is free")
    .replace(/^we do not charge for (.+)$/, "$1 is free")
    .replace(/ (?:costs? nothing|(?:is|are) (?:free of charge|at no cost|free|complimentary))$/, " is free")
    .replace(/ are not free$/, " is not free")
    .replace(/\b(?:for )?each (day|night|week|month|year|hour)\b/g, "per $1")
    .replace(/\bno less than (\d)/g, "at least $1")
    .replace(/\b(?:at most|a maximum of|no more than) (\d)/g, "up to $1");
}

// Keep shared conditions and lists together. Only split when all parts
// look like independent statements.
function clauses(sentence) {
  const predicate = /\S\s+(?:is|are|can|cannot|can't|will|must|may|has|have|costs?|takes?|lasts?|includes?|requires?)\b/i;
  if (condition.test(sentence) || sharedScope.test(sentence)) return [sentence];
  const parts = sentence.split(/,?\s+(?:and|but|yet)\s+/i);
  return parts.every(part => predicate.test(part)) ? parts : [sentence];
}

function split(text, isPolicy = false) {
  const facts = [];
  for (const [index, line] of text.split(/\r?\n/).entries()) {
    const content = line.trim().replace(/^[-*•]\s+/, "");
    const required = isPolicy && content.startsWith("! ");
    const body = required ? content.slice(2).trim() : content;
    // Keep qualifiers after dotted abbreviations such as "p.m.".
    for (const sentence of body.split(/(?<=[.!?;])(?<!\b[a-z]\.[a-z]\.)\s+/i)) {
      for (const part of clauses(sentence)) {
        if (!/[\p{L}\p{N}]/u.test(part)) continue;
        const key = normalize(part);
        facts.push({ text: part, line: index + 1, key, required, value: quantity(key) });
      }
    }
  }
  return facts;
}

function relation(fact, claim) {
  if (fact.key === claim.key) {
    if (fact.text !== claim.text && fact.value) {
      const proof = compare(fact.value, claim.value);
      if (proof) return proof;
    }
    const reason = fact.text === claim.text ? "Exact match." : "Matches after normalization.";
    return { verdict: "supported", reason };
  }
  if (condition.test(fact.key) || condition.test(claim.key)) return;
  const negative = /\b(can|will|must|is|are) not\b/;
  if (claim.key.replace(negative, "$1") === fact.key || fact.key.replace(negative, "$1") === claim.key) {
    return { verdict: "contradicted", reason: "The policy states the opposite." };
  }
  return compare(fact.value, claim.value);
}

// Try changing one number, keeping the customer's wording intact. Only
// suggest a change if the entire policy supports the resulting claim.
function correction(claim, result, policy) {
  if (!claim.value || result.verdict === "supported" || result.evidence.length !== 1) return;
  const numeral = /[$£€]?\d+(?:\.\d+)?/g;
  const tokens = claim.text.match(numeral);
  if (tokens?.length !== 1) return;
  const [from] = tokens;
  for (const to of result.evidence[0].text.match(numeral) ?? []) {
    if (to === from || from.match(/^\D/)?.[0] !== to.match(/^\D/)?.[0]) continue;
    const text = claim.text.replace(from, to);
    const [trial] = split(text);
    if (assess(trial, policy).verdict === "supported") return { from, to, text };
  }
}

// A shared opening can explain a miss, but never proves the claim.
function extraWords(longer, shorter) {
  const opening = shorter.replace(ending, "") + " ";
  if (longer.toLowerCase().startsWith(opening.toLowerCase())) {
    return longer.slice(opening.length).replace(ending, "");
  }
}

function cite({ line, text }) {
  return { line, text };
}

function assess(claim, policy) {
  const { text } = claim;
  const matches = {};
  for (const fact of policy) {
    const result = relation(fact, claim);
    if (result) matches[result.verdict] ??= { text, ...result, evidence: [cite(fact)] };
  }
  const { supported, contradicted, unsupported } = matches;
  if (supported && contradicted) {
    return {
      text, verdict: "unsupported", reason: "The policy gives conflicting answers.",
      evidence: [...supported.evidence, ...contradicted.evidence],
    };
  }
  const best = supported || contradicted || unsupported;
  if (best) return best;

  for (const fact of policy) {
    const added = extraWords(text, fact.text);
    const omitted = extraWords(fact.text, text);
    if (added || omitted) {
      const reason = added
        ? "The answer adds “" + added + "”."
        : "The policy continues with “" + omitted + "”.";
      return { text, verdict: "unsupported", reason, evidence: [cite(fact)] };
    }
  }
  return {
    text, verdict: "unsupported", reason: "No policy statement matches the whole claim.",
    evidence: [],
  };
}

export function check(reference, answer) {
  const policy = split(reference, true);
  const parts = split(answer);
  const claims = parts.map(part => {
    const result = assess(part, policy);
    const edit = correction(part, result, policy);
    if (edit) result.edit = edit;
    return result;
  });
  // Coverage goes in the reverse direction. A true but vague answer can
  // still leave out a required detail.
  const supported = parts.filter((_, i) => claims[i].verdict === "supported");
  const missing = policy.filter(fact => fact.required &&
    !supported.some(part => relation(part, fact)?.verdict === "supported"));
  return { claims, missing: missing.map(cite) };
}
