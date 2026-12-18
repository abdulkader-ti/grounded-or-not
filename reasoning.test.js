// Edits to the wording should preserve the verdict. Edits to the fact
// should change it, even if the wrong number is elsewhere in the policy.
import test from "node:test";
import assert from "node:assert/strict";
import { check } from "./check.js";

test("same price, different wording, then change just the price", () => {
  const policy = "A light costs $20 per day.\nA stand costs $8 per day.";
  const variants = [
    "A stand costs $8 each day.", "A stand is $8 a day.", "Stands cost $8/day.",
    "It costs $8 per day to rent a stand.", "The daily rate for a stand is $8.",
    "You pay $8 per day for a stand.", "A stand costs $8.00 daily.",
  ];
  for (const phrasing of variants) {
    for (const [price, verdict] of [["$8", "supported"], ["$20", "contradicted"]]) {
      const answer = phrasing.replace("$8", price);
      const { claims } = check(policy, answer);
      assert.deepEqual(claims.map(c => c.verdict), [verdict], answer);
      assert.equal(claims[0].evidence[0].line, 2, answer);
    }
  }
});

test("change the subject, currency, unit or scope and the proof no longer holds", () => {
  for (const answer of [
    "A tent costs $6 a day.", "A stand costs £6 a day.", "A stand costs $6 per week.",
    "A stand costs $6.", "A stand costs $6 a day including tax.",
  ]) {
    assert.equal(check("Stands are $6/day.", answer).claims[0].verdict, "unsupported", answer);
  }
});

test("a deadline is a promise about every allowed outcome", () => {
  const policy = "Refunds take 3–5 business days.";
  for (const [limit, verdict] of [[2, "contradicted"], [3, "unsupported"], [4, "unsupported"], [5, "supported"], [6, "supported"]]) {
    const [claim] = check(policy, "Refunds take at most " + limit + " business days.").claims;
    assert.equal(claim.verdict, verdict, claim.text);
    if (limit === 4) assert.match(claim.reason, /5 business days/);
  }
  assert.equal(check(policy, "Refunds take 3 to 5 days.").claims[0].verdict, "unsupported");
});

test("a permission limit and a processing time have different directions", () => {
  const rule = "You may rent a scooter for up to 3 days.";
  assert.equal(check(rule, "You can rent a scooter for two days.").claims[0].verdict, "supported");
  assert.equal(check(rule, "You can rent a scooter for 4 days.").claims[0].verdict, "contradicted");
  assert.equal(check("Repairs take up to 3 days.", "Repairs take 2 days.").claims[0].verdict, "unsupported");
});

test("a weaker promise can be true and still omit the required detail", () => {
  const policy = "! Repairs take 3 to 5 days.";
  assert.equal(check(policy, "Repairs take between three and five days.").missing.length, 0);
  const { claims, missing } = check(policy, "Repairs take at most 6 days.");
  assert.equal(claims[0].verdict, "supported");
  assert.equal(missing.length, 1);
});

test("each proposed correction passes a second check and preserves the wording", () => {
  const policy = "A light costs $20 per day. A stand costs $8 per day.";
  const [claim] = check(policy, "Stands cost $20 each day.").claims;
  assert.equal(claim.edit.text, "Stands cost $8 each day.");
  assert.equal(check(policy, claim.edit.text).claims[0].verdict, "supported");
  const conflict = policy + " Stands cost $12 each day.";
  assert.equal(check(conflict, claim.text).claims[0].edit, undefined);
  assert.equal(check(policy, "Stands cost $20 each week.").claims[0].edit, undefined);
});

test("conversions and strict endpoints", () => {
  const policy = "The tour lasts 1 hour.";
  for (const [time, verdict] of [
    ["60 minutes", "supported"], ["at least 60 minutes", "supported"],
    ["under 60 minutes", "contradicted"], ["over 60 minutes", "contradicted"],
    ["an hour and a half", "contradicted"],
  ]) {
    assert.equal(check(policy, "The tour lasts " + time + ".").claims[0].verdict, verdict, time);
  }
});

test("do not widen a return window or confuse renting with buying", () => {
  const pairs = [
    ["We accept returns within 14 days.", "We accept returns within 30 days."],
    ["You must return the kit within 3 days.", "You must return the kit within 10 days."],
    ["Renting a bike costs $20.", "A bike costs $20."],
  ];
  for (const [rule, reply] of pairs) assert.equal(check(rule, reply).claims[0].verdict, "unsupported");
});

test("compare all 441 pairs of short windows against a brute-force calendar", () => {
  // Enumerate possible delivery days independently of the interval algorithm.
  const windows = [];
  for (let start = 1; start <= 6; start++) {
    for (let end = start; end <= 6; end++) {
      windows.push({
        text: "Delivery takes " + start + " to " + end + " days.",
        days: [1, 2, 3, 4, 5, 6].filter(day => day >= start && day <= end),
      });
    }
  }
  for (const policy of windows) {
    for (const answer of windows) {
      const fits = policy.days.filter(day => answer.days.includes(day));
      const expected = !fits.length ? "contradicted" : fits.length === policy.days.length ? "supported" : "unsupported";
      assert.equal(check(policy.text, answer.text).claims[0].verdict, expected, policy.text + " vs " + answer.text);
    }
  }
});
