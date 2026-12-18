// Closed intervals by default. Strict bounds matter when two ranges touch.
function bounds(phrase) {
  const range = phrase.replace(/^between (.+) and /, "$1 to ")
    .match(/^(?:from )?(\d+(?:\.\d+)?) *(?:[-–—]|to) *(\d+(?:\.\d+)?)$/);
  if (range && +range[1] <= +range[2]) return { low: +range[1], high: +range[2] };

  const single = phrase.match(/^(?:(within|up to|at least|exactly|under|less than|over|more than) )?(\d+(?:\.\d+)?)$/);
  if (!single) return;
  const value = Number(single[2]);
  switch (single[1]) {
    case "under": case "less than": return { low: 0, high: value, openHigh: true };
    case "within": case "up to": return { low: 0, high: value };
    case "over": case "more than": return { low: value, high: Infinity, openLow: true };
    case "at least": return { low: value, high: Infinity };
    default: return { low: value, high: value };
  }
}

const periods = { hourly: "hour", daily: "day", weekly: "week", monthly: "month", yearly: "year" };

// Parse the whole price phrase. A suffix like "including insurance" must
// prevent a match, even when the first few words give the right price.
function price(text) {
  const line = text
    .replace(/^it costs (.+) to rent (.+)$/, "renting $2 costs $1")
    .replace(/^(?:you pay|we charge) (.+) for (.+)$/, "$2 costs $1")
    .replace(/^(?:the )?(hourly|daily|weekly|monthly|yearly) (?:rate|price|fee) for (.+) is (.+)$/, "$2 costs $3 $1");
  const found = line.match(/^(.+?) (?:costs?|is|are|rents? for) (.+)$/);
  if (!found) return;
  const value = found[2]
    .replace(/(\d) *(?:\/| (?:a|an|each|for each|every) ) *([a-z]+)$/, "$1 per $2")
    .replace(/ (hourly|daily|weekly|monthly|yearly)$/, (_, word) => " per " + periods[word]);
  const [, amount, unit = ""] = value.match(/^(.+?)(?: per ([a-z]+))?$/);
  const item = unit ? found[1].replace(/^renting /, "").replace(/ rentals?$/, "") : found[1];
  const subject = item.replace(/^(?:the|an?) /, "").replace(/ (?:fee|price)$/, "")
    .replace(/([^sui])s$/, "$1");
  if (value === "free") return { kind: "price", subject, unit, low: 0, high: 0 };
  const currency = amount.match(/[$€£](?=\d)/)?.[0];
  if (!currency) return;
  const span = bounds(amount.replaceAll(currency, ""));
  if (span) return { kind: "price", subject, unit, currency, ...span };
}

// A service time is a promise. An eligibility window ("return within
// 14 days") is a rule for the customer, so don't widen it like a promise.
function duration(text) {
  const line = text.replace(/\ban hour and a half$/, "90 minutes")
    .replace(/\bhalf an hour$/, "30 minutes").replace(/\ban hour$/, "1 hour");
  const found = line.match(/^(.+?) (takes?|lasts?|is|are|within|in) (.+?) (business days?|minutes?|hours?|days?|weeks?|months?|years?)$/);
  if (!found) return;
  const [, topic, verb, value, rawUnit] = found;
  if (/\b(window|period|minimum|maximum|limit|deadline)\b/.test(topic) && !/^\d+$/.test(value)) return;
  const deadline = verb === "within" || verb === "in";
  if (deadline && !/\b(ship|dispatch|arrive|process|respond|deliver|issue|reply)(s|ed)?\b/.test(topic)) return;
  const subject = deadline ? topic : topic + " " + verb;
  const span = bounds(verb === "within" ? "within " + value : value);
  if (!span) return;
  let unit = rawUnit.replace(/s$/, "");
  if (unit === "hour") {
    unit = "minute";
    span.low *= 60;
    span.high *= 60;
  }
  return { kind: "duration", subject, unit, ...span };
}

function permission(text) {
  const found = text.match(/^(.+ can [^,]+?) (up to )?(\d+) ([a-z ]+)$/);
  if (!found || /\b(and|or|for|if|when|with|except)\b/.test(found[4])) return;
  const [, subject, limit, value, unit] = found;
  return { kind: "permission", subject, unit: unit.replace(/s\b/, ""), value: +value, limit: !!limit, label: value + " " + unit };
}

export function quantity(text) {
  if (/\b(may|might|could|should|must|not|never|usually|sometimes|about|around|typically|approximately)\b/.test(text)) return;
  if (/\bcan\b/.test(text)) return permission(text);
  return price(text) || duration(text);
}

function describe(fact, value) {
  if (fact.kind === "duration") return value + " " + fact.unit + (value === 1 ? "" : "s");
  if (!fact.currency) return "no charge";
  return fact.currency + value + (fact.unit ? " per " + fact.unit : "");
}

function before(a, b) {
  return a.high < b.low || (a.high === b.low && (a.openHigh || b.openLow));
}

export function compare(policy, answer) {
  if (!policy || !answer || policy.kind !== answer.kind || policy.subject !== answer.subject) return;
  if (policy.unit !== answer.unit || (policy.currency && answer.currency && policy.currency !== answer.currency)) {
    return { verdict: "unsupported", reason: "The amounts use different units or currencies." };
  }

  // A permission describes a choice, so a smaller request fits a larger cap.
  if (policy.kind === "permission") {
    if (!policy.limit) return;
    const allowed = answer.limit ? answer.value === policy.value : answer.value <= policy.value;
    return { verdict: allowed ? "supported" : "contradicted", reason: "The maximum is " + policy.label + "." };
  }

  // For a promise, *all* outcomes allowed by the policy must fit the answer.
  const exact = policy.low === policy.high && answer.low === answer.high;
  if (before(policy, answer) || before(answer, policy)) {
    const reason = exact
      ? "The policy gives " + describe(policy, policy.low) + ". The answer gives " + describe(answer, answer.low) + "."
      : "The two ranges have no value in common.";
    return { verdict: "contradicted", reason };
  }

  const below = policy.low < answer.low || (policy.low === answer.low && answer.openLow && !policy.openLow);
  const above = policy.high > answer.high || (policy.high === answer.high && answer.openHigh && !policy.openHigh);
  if (!below && !above) {
    const reason = exact
      ? "Both statements specify " + describe(policy, policy.low) + "."
      : "Every value allowed by the policy fits the answer.";
    return { verdict: "supported", reason };
  }

  // When the ranges overlap, show an outcome that breaks the promise.
  const witness = below ? policy.low : policy.high;
  const open = below ? policy.openLow : policy.openHigh;
  const reason = !open && Number.isFinite(witness) && witness > 0
    ? "The policy allows " + describe(policy, witness) + ". The answer rules that out."
    : "The policy does not guarantee that narrow a range.";
  return { verdict: "unsupported", reason };
}
