"""Central configuration: rule weights, thresholds and the rule catalogue.

Weights live here (not scattered through the code) so that a change is one
reviewable diff, and the version string is stamped on every score and audit entry.
"""

RULE_VERSION = "rules-v1.0+iforest-v1"

ALERT_THRESHOLD = 40   # score >= this creates an alert
BAND_HIGH = 70         # score >= this is High priority; ALERT_THRESHOLD..69 is Medium
HISTORY_MIN = 5        # prior transactions needed before behavioural rules apply
ANOMALY_MAX_POINTS = 15

WEIGHTS = {
    "unusual_amount_high": 30,
    "unusual_amount": 20,
    "new_payee": 10,
    "new_payee_large": 10,
    "new_device": 20,
    "new_device_high_value": 10,
    "new_location": 8,
    "odd_hour": 8,
    "burst": 20,
    "structuring": 12,
    "young_payee_account": 8,
    "mule_cashout": 35,
    "collecting_many_payers": 15,
    "collect_unknown": 10,
    "collect_repeat": 25,
}

# What the Rules page shows. `codes` are the reason codes each entry can emit.
RULE_CATALOGUE = [
    {"code": "unusual_amount", "label": "Unusual amount", "group": "Amount",
     "codes": ["unusual_amount", "unusual_amount_high"],
     "description": "Amount is at least 8x the payer's typical (median) amount and at least ₹5,000; "
                    "stronger at 15x and ₹10,000.",
     "points": f"{WEIGHTS['unusual_amount']} / {WEIGHTS['unusual_amount_high']}"},
    {"code": "new_payee", "label": "New payee", "group": "Beneficiary", "codes": ["new_payee"],
     "description": "The payer has never paid this account before.",
     "points": str(WEIGHTS["new_payee"])},
    {"code": "new_payee_large", "label": "Large first-time transfer", "group": "Beneficiary",
     "codes": ["new_payee_large"],
     "description": "First payment to a payee and the amount is ₹10,000 or more.",
     "points": str(WEIGHTS["new_payee_large"])},
    {"code": "young_payee_account", "label": "Recently opened payee account", "group": "Beneficiary",
     "codes": ["young_payee_account"],
     "description": "Payee account is under 30 days old and the amount is ₹5,000 or more.",
     "points": str(WEIGHTS["young_payee_account"])},
    {"code": "new_device", "label": "New or recently added device", "group": "Device",
     "codes": ["new_device"],
     "description": "Device never seen on this account, or first seen within the last 60 minutes.",
     "points": str(WEIGHTS["new_device"])},
    {"code": "new_device_high_value", "label": "High-value payment on new device", "group": "Device",
     "codes": ["new_device_high_value"],
     "description": "New or recent device combined with an amount of ₹5,000 or more.",
     "points": str(WEIGHTS["new_device_high_value"])},
    {"code": "new_location", "label": "New location", "group": "Context", "codes": ["new_location"],
     "description": "Transaction city has not been seen on this account before.",
     "points": str(WEIGHTS["new_location"])},
    {"code": "odd_hour", "label": "Unusual hour", "group": "Context", "codes": ["odd_hour"],
     "description": "Between 00:00 and 04:59 for an account that almost never transacts then.",
     "points": str(WEIGHTS["odd_hour"])},
    {"code": "burst", "label": "Burst of transactions", "group": "Frequency", "codes": ["burst"],
     "description": "Five or more transactions from the same account within 10 minutes.",
     "points": str(WEIGHTS["burst"])},
    {"code": "structuring", "label": "Amounts just under ₹10,000", "group": "Frequency",
     "codes": ["structuring"],
     "description": "Three or more payments between ₹9,000 and ₹9,999 within an hour.",
     "points": str(WEIGHTS["structuring"])},
    {"code": "mule_cashout", "label": "Possible mule: fast cash-out", "group": "Network",
     "codes": ["mule_cashout"],
     "description": "Account received money from 4+ different payers in 6 hours and is now sending "
                    "a large share onward within an hour of the last deposit.",
     "points": str(WEIGHTS["mule_cashout"])},
    {"code": "collecting_many_payers", "label": "Collecting from many payers", "group": "Network",
     "codes": ["collecting_many_payers"],
     "description": "Non-merchant account that has received money from 5+ different payers in 6 hours.",
     "points": str(WEIGHTS["collecting_many_payers"])},
    {"code": "collect_unknown", "label": "Collect request from unknown account", "group": "Collect requests",
     "codes": ["collect_unknown"],
     "description": "A collect request from an account the payer has never dealt with.",
     "points": str(WEIGHTS["collect_unknown"])},
    {"code": "collect_repeat", "label": "Repeated collect requests", "group": "Collect requests",
     "codes": ["collect_repeat"],
     "description": "Three or more collect requests from the same account within 24 hours.",
     "points": str(WEIGHTS["collect_repeat"])},
    {"code": "anomaly", "label": "Anomaly model", "group": "Model", "codes": ["anomaly"],
     "description": "Isolation Forest score over amount, timing, frequency and counterparty features. "
                    f"Only the top 10% most unusual transactions score, capped at {ANOMALY_MAX_POINTS} points.",
     "points": f"0-{ANOMALY_MAX_POINTS}"},
]

CLOSING_STATES = {"CONFIRMED", "FALSE_POSITIVE"}
MIN_NOTE_LENGTH = 15
