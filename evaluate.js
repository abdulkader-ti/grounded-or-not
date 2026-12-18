// Separate from the regression tests. Print every miss so reviewers can
// inspect the labels as well as the checker. Each answer has one claim.
import { check } from "./check.js";

const cases = [
  ["A canoe costs $14 per hour. A paddleboard costs $9 per hour.", "A canoe costs $14 each hour.", "supported"],
  ["The monthly fee for a mailbox is £12.", "A mailbox costs £12 a month.", "supported"],
  ["Key cutting costs $3.50.", "Key cutting costs $3.5.", "supported"],
  ["The safety briefing lasts two hours.", "The safety briefing lasts 120 minutes.", "supported"],
  ["Inspections take 4 to 8 business days.", "Inspections take at most eight business days.", "supported"],
  ["Members may borrow up to six puzzles.", "Members can borrow four puzzles.", "supported"],
  ["Guests cannot enter the kitchen.", "Guests aren't allowed to enter the kitchen.", "supported"],
  ["Bicycle parking is free.", "There's no charge for bicycle parking.", "supported"],
  ["You can reschedule if you give 24 hours' notice.", "You are allowed to reschedule if you give twenty-four hours' notice.", "supported"],
  ["Visitors must wear a helmet.", "Visitors are required to wear a helmet.", "supported"],
  ["A small print costs €8. A large print costs €15.", "A small print costs €15.", "contradicted"],
  ["A single room costs £70 per night. A double room costs £95 per night.", "A double room is £70 a night.", "contradicted"],
  ["Folding chairs cost $4 per day.", "Folding chairs cost $5 each day.", "contradicted"],
  ["The tour lasts 75 minutes.", "The tour lasts one hour.", "contradicted"],
  ["Replacements take between three and seven days.", "Replacements take at least nine days.", "contradicted"],
  ["You may reserve up to four courts.", "You can reserve five courts.", "contradicted"],
  ["A photo permit is required.", "A photo permit is not required.", "contradicted"],
  ["Customers can redeem vouchers online.", "Customers can't redeem vouchers online.", "contradicted"],
  ["Bag storage costs $2.", "Bag storage is free.", "contradicted"],
  ["All studio bookings are final and cannot be refunded.", "Studio bookings are refundable.", "contradicted"],
  ["A workstation costs $20 per hour.", "A workstation costs $20 per day.", "unsupported"],
  ["Coffee is free during morning workshops.", "Coffee is free.", "unsupported"],
  ["A replacement key costs $9.", "A replacement key costs €9.", "unsupported"],
  ["A season pass costs $55.", "A season pass costs $55 including equipment hire.", "unsupported"],
  ["The renter pays the owner.", "The owner pays the renter.", "unsupported"],
  ["Staff members can use the freight elevator.", "Visitors can use the freight elevator.", "unsupported"],
  ["Approval takes 3 business days.", "Approval takes three calendar days.", "unsupported"],
  ["We respond within 48 hours.", "We respond within 24 hours.", "unsupported"],
  ["You may bring your own tools.", "You must bring your own tools.", "unsupported"],
  ["Day tickets are valid until the museum closes.", "The museum closes at 6 pm.", "unsupported"],
];

let correct = 0;
for (const [policy, answer, expected] of cases) {
  const { claims } = check(policy, answer);
  const actual = claims.map(c => c.verdict).join(", ");
  if (actual === expected) {
    correct++;
  } else {
    console.log("Policy:  " + policy);
    console.log("Answer:  " + answer);
    console.log("Expected " + expected + ", got " + actual + "\n");
  }
}
console.log(correct + " of " + cases.length + " verdicts matched.");
