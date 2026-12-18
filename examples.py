"""Fictional policies shared by the demo and the tests."""

RENTALS = """You may rent a camera for up to 3 days.
A camera costs $18 per day.
A tripod costs $6 per day.
You cannot reserve equipment by phone."""

examples = [
    dict(name="Mixed", policy=RENTALS,
         answer="You can rent a camera for up to three days. Tripods cost $18 each day, and delivery is free.",
         expected=["supported", "contradicted", "unsupported"]),
    dict(name="Overpromise", policy="Refunds take 3–5 business days.",
         answer="Refunds take at most 4 business days.", expected=["unsupported"]),
    dict(name="Paraphrase", policy="We send an email when the repair is finished.",
         answer="You'll get an email when the repair is complete.", expected=["supported"]),
    dict(name="Supported", policy=RENTALS,
         answer="The daily rate for a tripod is six dollars. You can't reserve equipment by phone.",
         expected=["supported", "supported"]),
    dict(name="Unsupported", policy=RENTALS,
         answer="A camera costs $18 per day with insurance included.", expected=["unsupported"]),
    dict(name="Contradiction", policy=RENTALS,
         answer="You can reserve equipment by phone.", expected=["contradicted"]),
    dict(name="Rental limit", policy="You may rent a canoe for up to 3 days.",
         answer="You can rent a canoe for 2 days. You can rent a canoe for 4 days.",
         expected=["supported", "contradicted"]),
    dict(name="Off topic", policy=RENTALS,
         answer="The last ferry leaves at sunset.", expected=["unsupported"]),
    dict(name="Missing fact", policy="Pickup is at the front desk.\n! You must bring photo ID.",
         answer="Pickup is at the front desk.", expected=["supported"], missing=["You must bring photo ID."]),
    dict(name="Who pays?", policy="The seller pays for return shipping. The buyer pays for gift wrapping.",
         answer="Return shipping is paid for by the seller. The seller pays for gift wrapping.",
         expected=["supported", "unsupported"]),
]
