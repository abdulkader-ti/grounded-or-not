import test from "node:test";
import assert from "node:assert/strict";
import { check } from "./check.js";
import { examples } from "./examples.js";

for (const example of examples) {
  test("example: " + example.name, () => {
    const { claims, missing } = check(example.policy, example.answer);
    assert.deepEqual(claims.map(c => c.verdict), example.expected);
    assert.deepEqual(missing.map(f => f.text), example.missing ?? []);
  });
}

test("a price from the wrong product is a conflict, even if every word occurs", () => {
  const policy = "A camera costs $18 per day.\n\nA tripod costs $6 per day.";
  const { claims } = check(policy, "A tripod costs $18 per day.");
  assert.equal(claims[0].verdict, "contradicted");
  assert.deepEqual(claims[0].evidence, [{ line: 3, text: "A tripod costs $6 per day." }]);
});

test("equivalent price formatting does not create a conflict", () => {
  for (const amount of ["$6", "$6.50", "£12.05"]) {
    const display = amount.includes(".") ? amount + "0" : amount + ".00";
    const result = check("Entry costs " + display, "Entry costs " + amount);
    assert.equal(result.claims[0].verdict, "supported", display);
  }
});

test("split independent claims, preserve a decimal and a list", () => {
  const policy = "Delivery costs $2.50. We accept cash and cards.";
  const answer = "Delivery costs $2.50, but pickup is free. We accept cash and cards.";
  const { claims } = check(policy, answer);
  assert.deepEqual(claims.map(c => [c.text, c.verdict]), [
    ["Delivery costs $2.50", "supported"],
    ["pickup is free.", "unsupported"],
    ["We accept cash and cards.", "supported"],
  ]);
  assert.deepEqual(claims[1].evidence, []);
});

test("similar wording alone cannot establish support or contradiction", () => {
  const cases = [
    ["You can cancel if the shop is closed.", "You can cancel."],
    ["Refunds take 5 business days.", "Refunds take 5 days."],
    ["Repairs may take 7 days.", "Repairs will take 7 days."],
    ["The shop pays the courier.", "The courier pays the shop."],
    ["We ship within 7 days.", "We ship within 3 days."],
    ["Delivery may take 5 days.", "Delivery may take 6 days."],
    ["A pass does not cost $6.", "A pass does not cost $8."],
    ["You can cancel if delivery is late.", "You can cancel if delivery is not late."],
    ["Pickup ends at 5 p.m. on weekdays.", "Pickup ends at 5 p.m."],
    ["For members, parking is free and delivery is free.", "Delivery is free."],
    ["You may not receive a refund.", "You cannot receive a refund."],
    ["Returns are free for members.", "Returns are free."],
    ["A pass costs $10.", "A pass costs $10 and covers all guests."],
  ];
  for (const [policy, answer] of cases) {
    assert.deepEqual(check(policy, answer).claims.map(c => c.verdict), ["unsupported"], answer);
  }
});

test("a partial match provides context without approving an added promise", () => {
  const price = "A camera costs $18 per day.";
  const { claims } = check(price, "A camera costs $18 per day with insurance included.");
  assert.equal(claims[0].verdict, "unsupported");
  assert.deepEqual(claims[0].evidence, [{ line: 1, text: price }]);
  assert.match(claims[0].reason, /with insurance included/);
});

test("a supported fact covers a requirement even when the wording changes", () => {
  const policy = "- ! You must show ID.\r\n- Parking is free.";
  assert.deepEqual(check(policy, "You are required to show ID.").missing, []);
  assert.deepEqual(check(policy, "You must not show ID.").missing, [{ line: 1, text: "You must show ID." }]);
  assert.deepEqual(check(policy, "  ").missing, [{ line: 1, text: "You must show ID." }]);
});

test("disagreement inside the policy goes to review in either order", () => {
  const rule = "Parking is free.";
  const exception = "Parking isn't free.";
  for (const policy of [[rule, exception], [exception, rule]]) {
    const { claims } = check(policy.join("\n"), rule);
    assert.equal(claims[0].verdict, "unsupported");
    assert.equal(claims[0].evidence.length, 2);
  }
});

test("no answer makes no claims and no policy supplies no evidence", () => {
  assert.deepEqual(check("", "  \n  "), { claims: [], missing: [] });
  assert.equal(check("", "Parking is free.").claims[0].verdict, "unsupported");
});
