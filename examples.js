const rentals = `You may rent a camera for up to 3 days.
A camera costs $18 per day.
A tripod costs $6 per day.
You cannot reserve equipment by phone.`;

export const examples = [
  {
    name: "Mixed",
    policy: rentals,
    answer: "You can rent a camera for up to three days. A tripod costs $18 per day, and delivery is free.",
    expected: ["supported", "contradicted", "unsupported"],
  },
  {
    name: "Supported",
    policy: rentals,
    answer: "A tripod costs $6 per day. You can't reserve equipment by phone.",
    expected: ["supported", "supported"],
  },
  {
    name: "Unsupported",
    policy: rentals,
    answer: "A camera costs $18 per day with insurance included.",
    expected: ["unsupported"],
  },
  {
    name: "Contradiction",
    policy: rentals,
    answer: "You can reserve equipment by phone.",
    expected: ["contradicted"],
  },
  {
    name: "Off topic",
    policy: rentals,
    answer: "The last ferry leaves at sunset.",
    expected: ["unsupported"],
  },
  {
    name: "Missing fact",
    policy: `Pickup is at the front desk.
! You must bring photo ID.`,
    answer: "Pickup is at the front desk.",
    expected: ["supported"],
    missing: ["You must bring photo ID."],
  },
];
