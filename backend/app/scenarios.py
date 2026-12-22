"""The five demo scenarios: customer, message, agents and tools that must appear."""
SCENARIOS = [
    ("CUS-1", "Where is my order ORD-1001?", {"order"}, set()),
    ("CUS-1", "What is your refund policy?", {"knowledge"}, set()),
    ("CUS-1", "I was charged twice for ORD-1002. Please refund one charge.", {"payment"},
     {"create_refund_request"}),
    ("CUS-3", "I want to talk to a human.", {"escalation"}, {"create_support_ticket"}),
    ("CUS-2", "Can I cancel ORD-1004, and what is your cancellation policy? Don't cancel yet.",
     {"order", "knowledge"}, set()),
]
