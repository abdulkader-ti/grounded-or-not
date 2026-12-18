// Keep each match local. A second policy fact must never supply a missing
// price, subject or condition to the first one.
const numbers = "zero one two three four five six seven eight nine ten".split(" ");
const condition = /\b(if|unless|when|except|provided|until|only|subject to|as long as)\b/i;

function normalize(text) {
  return text.toLowerCase()
    .replace(/[.!;]+$/, "")
    .replace(/’/g, "'")
    .replace(/\s+/g, " ")
    .replace(/\b(?:can't|cannot)\b/g, "can not")
    .replace(/\bwon't\b/g, "will not")
    .replace(/n't\b/g, " not")
    .replace(/^you (?:may|are allowed to) /, "you can ")
    .replace(/^you are required to /, "you must ")
    .replace(/[$£€]\d+\.\d+\b/g, price => price.replace(/0+$/, "").replace(/\.$/, ""))
    .replace(/\b[a-z]+\b/g, word => numbers.includes(word) ? numbers.indexOf(word) : word);
}

// Only split a conjunction if both halves look like statements. In
// particular, keep lists and conditions attached to the rest of the rule.
function clauses(sentence) {
  const predicate = /\S+\s+(?:is|are|can|cannot|can't|will|must|may|has|have|costs?|takes?|lasts?|includes?|requires?)\b/i;
  if (condition.test(sentence)) return [sentence];
  const parts = sentence.split(/,?\s+(?:and|but|yet)\s+/i);
  return parts.every(part => predicate.test(part)) ? parts : [sentence];
}

function split(text, isPolicy = false) {
  const facts = [];
  for (const [index, line] of text.split(/\r?\n/).entries()) {
    const content = line.trim().replace(/^[-*•]\s+/, "");
    const required = isPolicy && content.startsWith("! ");
    const body = required ? content.slice(2).trim() : content;
    // Don't drop a qualifier after a dotted abbreviation such as "p.m.".
    for (const sentence of body.split(/(?<=[.!?;])(?<!\b[a-z]\.[a-z]\.)\s+/i)) {
      for (const part of clauses(sentence)) {
        if (!/[\p{L}\p{N}]/u.test(part)) continue;
        facts.push({ text: part, line: index + 1, key: normalize(part), required });
      }
    }
  }
  return facts;
}

// Only compare a single fixed value. "Within 5 days" and "within 7 days"
// can both be true, so a changed number alone isn't a contradiction.
const fixedValue = /^(.*\b(?:costs?|lasts?|takes?|is|are)) ([$£€]?\d+(?:\.\d+)?%?)( (?:minutes?|hours?|days?|weeks?|months?|each|per \w+|business days?))?$/;

function conflict(claim, policy) {
  if (condition.test(claim) || condition.test(policy)) return;
  const negative = /\b(can|will|must|is|are) not\b/;
  if (claim.replace(negative, "$1") === policy || policy.replace(negative, "$1") === claim) {
    return "The policy states the opposite.";
  }

  if (/\b(may|might|can|could|should|not|never|usually|sometimes)\b/.test(claim)) return;
  const a = claim.match(fixedValue);
  const b = policy.match(fixedValue);
  if (a && b && a[1] === b[1] && a[3] === b[3] && a[2] !== b[2]) {
    return "The policy says " + b[2] + ". The answer says " + a[2] + ".";
  }
}

function cite({ line, text }) {
  return { line, text };
}

function assess({ text, key }, policy) {
  const match = policy.find(fact => fact.key === key);
  for (const fact of policy) {
    if (fact.key === key) continue;
    const reason = conflict(key, fact.key);
    if (!reason) continue;
    if (match) {
      return {
        text, verdict: "unsupported", reason: "The policy gives conflicting answers.",
        evidence: [cite(match), cite(fact)],
      };
    }
    return { text, verdict: "contradicted", reason, evidence: [cite(fact)] };
  }

  if (match) {
    return {
      text, verdict: "supported", evidence: [cite(match)],
      reason: text === match.text ? "Exact match." : "Matches after normalization.",
    };
  }
  return {
    text, verdict: "unsupported", reason: "No policy statement matches the whole claim.",
    evidence: [],
  };
}

export function check(reference, answer) {
  const policy = split(reference, true);
  const claims = split(answer).map(claim => assess(claim, policy));
  const covered = new Set(claims.filter(c => c.verdict === "supported").map(c => normalize(c.text)));
  const missing = policy.filter(fact => fact.required && !covered.has(fact.key)).map(cite);
  return { claims, missing };
}
