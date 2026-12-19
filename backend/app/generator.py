"""Synthetic UPI transaction generator.

Produces ~30 days of ordinary behaviour for ~140 people, then plants labelled fraud
scenarios and deliberately benign look-alikes (so the system has false positives to
learn from, as a real one would). Labels are stored separately as ground truth.
"""
import math
import random
from datetime import datetime, timedelta

FIRST = ["Aarav", "Vivaan", "Aditya", "Diya", "Ananya", "Ishaan", "Kavya", "Rohan", "Meera", "Arjun",
         "Neha", "Karthik", "Priya", "Rahul", "Sneha", "Vikram", "Pooja", "Sanjay", "Divya", "Nikhil",
         "Isha", "Amit", "Riya", "Manish", "Tanvi", "Harsh", "Lakshmi", "Suresh", "Fatima", "Imran",
         "Gurpreet", "Simran", "Joseph", "Anita", "Deepak", "Shreya", "Varun", "Nandini", "Faisal", "Rekha"]
SURN = ["sharma", "verma", "iyer", "nair", "reddy", "khan", "singh", "patel", "das", "mehta",
        "joshi", "gupta", "rao", "menon", "kulkarni", "bose"]
HANDLES = ["axbank", "hdnbank", "sbnk", "icnb", "paynet"]  # fictional handles
CITIES = ["Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Lucknow"]
MERCHANT_KINDS = {  # name stem -> typical amount multiplier
    "freshmart": 1.5, "citygas": 3.0, "medplus": 1.0, "brewhouse": 0.5, "gadgethub": 5.0,
    "quickcab": 0.8, "telenet": 1.2, "powergrid": 3.0, "spicegarden": 1.5, "urbanwear": 3.0,
}


def _poisson(rng, lam):
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def _round_amt(a):
    a = max(10, a)
    return float(round(a / 10) * 10 if a > 200 else round(a))


class _Gen:
    def __init__(self, seed, now, days, n_people):
        self.rng = random.Random(seed)
        self.now = now
        self.start = now - timedelta(days=days)
        self.accounts = {}
        self.txns = []
        self.used = set()
        self._make_people(n_people)
        self._make_merchants()
        self._assign_relationships()

    # ---- accounts -------------------------------------------------------
    def _vpa(self, first):
        while True:
            v = f"{first.lower()}.{self.rng.choice(SURN)}{self.rng.randint(10, 99)}@{self.rng.choice(HANDLES)}"
            if v not in self.used:
                self.used.add(v)
                return v

    def _add_account(self, vpa, kind, city, opened_days_ago):
        self.accounts[vpa] = {"vpa": vpa, "kind": kind, "city": city,
                              "opened_at": self.now - timedelta(days=opened_days_ago)}

    def _make_people(self, n):
        self.people = []
        for _ in range(n):
            city = self.rng.choice(CITIES)
            vpa = self._vpa(self.rng.choice(FIRST))
            self._add_account(vpa, "INDIVIDUAL", city, self.rng.randint(200, 2500))
            self.people.append({
                "vpa": vpa, "city": city,
                "device": f"dev-{self.rng.randint(10**7, 10**8 - 1):x}",
                "median": min(4000, max(120, math.exp(self.rng.gauss(math.log(600), 0.6)))),
                "rate": self.rng.uniform(0.6, 2.0),
                "center": self.rng.choice([10, 12, 14, 17, 19, 21]),
                "switch": None, "trips": [],
            })

    def _make_merchants(self):
        self.merchants = []
        for stem, mult in MERCHANT_KINDS.items():
            for i in range(1, 4):
                vpa = f"{stem}{i}@{self.rng.choice(HANDLES)}"
                self.used.add(vpa)
                self._add_account(vpa, "MERCHANT", self.rng.choice(CITIES), self.rng.randint(400, 3000))
                self.merchants.append((vpa, mult))

    def _assign_relationships(self):
        for p in self.people:
            p["favs"] = self.rng.sample(self.merchants, self.rng.randint(4, 8))
            p["friends"] = [x["vpa"] for x in self.rng.sample(self.people, 5) if x["vpa"] != p["vpa"]][:4]

    # ---- txn helpers ----------------------------------------------------
    def mk(self, ts, payer, payee, amount, kind, device, city, status="SUCCESS", scenario=None, sid=None):
        self.txns.append({"ts": ts, "payer": payer, "payee": payee, "amount": _round_amt(amount),
                          "kind": kind, "device_id": device, "city": city, "status": status,
                          "scenario": scenario, "scenario_id": sid})

    def _ctx(self, p, ts):
        dev, city = p["device"], p["city"]
        if p["switch"] and ts >= p["switch"][0]:
            dev = p["switch"][1]
        for a, b, c in p["trips"]:
            if a <= ts < b:
                city = c
        return dev, city

    # ---- ordinary behaviour --------------------------------------------
    def normal(self):
        rng = self.rng
        for p in self.people:
            day = self.start.replace(hour=0, minute=0, second=0, microsecond=0)
            while day < self.now:
                for _ in range(_poisson(rng, p["rate"])):
                    hour = int(rng.gauss(p["center"], 3)) % 24
                    ts = day + timedelta(hours=hour, minutes=rng.randint(0, 59), seconds=rng.randint(0, 59))
                    if ts >= self.now or ts < self.start:
                        continue
                    dev, city = self._ctx(p, ts)
                    r = rng.random()
                    if r < 0.03:   # a friend requests money
                        friend = rng.choice(p["friends"])
                        self.mk(ts, p["vpa"], friend, p["median"] * 1.2, "COLLECT", dev, city,
                                "SUCCESS" if rng.random() < 0.9 else "DECLINED")
                        continue
                    if r < 0.62:
                        payee, mult = rng.choice(p["favs"]); mult = mult
                    elif r < 0.88:
                        payee, mult = rng.choice(p["friends"]), 1.4
                    elif r < 0.95:
                        payee, mult = rng.choice(self.merchants)
                    else:
                        payee, mult = rng.choice(self.people)["vpa"], 1.4
                    if payee == p["vpa"]:
                        continue
                    amt = p["median"] * mult * math.exp(rng.gauss(0, 0.35))
                    if rng.random() < 0.02:
                        amt *= 3
                    self.mk(ts, p["vpa"], payee, amt, "PAY", dev, city,
                            "SUCCESS" if rng.random() < 0.96 else "FAILED")
                day += timedelta(days=1)

    # ---- benign look-alikes --------------------------------------------
    def benign(self, pool):
        rng, now = self.rng, self.now
        # phone upgrades: new device from some point onward
        for p in pool[:6]:
            p["switch"] = (now - timedelta(days=rng.uniform(2, 10)), f"dev-{rng.randint(10**7, 10**8 - 1):x}")
        # travel: a different city for ~2 days
        for p in pool[6:11]:
            a = now - timedelta(days=rng.uniform(3, 12))
            p["trips"].append((a, a + timedelta(days=2), rng.choice([c for c in CITIES if c != p["city"]])))
        # large legitimate purchases / rent to a new payee
        for p in pool[11:19]:
            ts = (now - timedelta(days=rng.uniform(1, 13))).replace(hour=rng.randint(10, 20), minute=rng.randint(0, 59))
            dev, city = self._ctx(p, ts)
            payee = rng.choice(self.merchants)[0] if rng.random() < 0.5 else rng.choice(self.people)["vpa"]
            if payee != p["vpa"]:
                self.mk(ts, p["vpa"], payee, rng.uniform(15000, 60000), "PAY", dev, city)
        # festival shopping bursts
        for p in pool[19:25]:
            ts = (now - timedelta(days=rng.uniform(1, 13))).replace(hour=rng.randint(11, 19), minute=rng.randint(0, 40))
            dev, city = self._ctx(p, ts)
            for _ in range(6):
                ts += timedelta(minutes=rng.uniform(0.5, 1.6))
                self.mk(ts, p["vpa"], rng.choice(self.merchants)[0], p["median"] * rng.uniform(0.6, 1.4), "PAY", dev, city)
        # night owls
        for p in pool[25:28]:
            for _ in range(6):
                ts = (now - timedelta(days=rng.uniform(1, 13))).replace(hour=rng.randint(0, 3), minute=rng.randint(0, 59))
                dev, city = self._ctx(p, ts)
                self.mk(ts, p["vpa"], rng.choice(p["favs"])[0], p["median"], "PAY", dev, city)

    # ---- planted fraud --------------------------------------------------
    def _fresh_account(self, city=None):
        vpa = self._vpa(self.rng.choice(FIRST))
        self._add_account(vpa, "INDIVIDUAL", city or self.rng.choice(CITIES), self.rng.randint(2, 20))
        return vpa

    def _when(self, hour_lo, hour_hi):
        d = self.now - timedelta(days=self.rng.uniform(1, 13))
        return d.replace(hour=self.rng.randint(hour_lo, hour_hi), minute=self.rng.randint(0, 59), second=self.rng.randint(0, 59))

    def takeovers(self, victims):
        rng = self.rng
        devices = ["dev-atk-" + format(rng.randint(10**6, 10**7), "x") for _ in range(2)]
        for i, v in enumerate(victims):
            sid, ts = f"ATO-{i + 1}", None
            if i == len(victims) - 1:      # subtle variant: small amounts, daytime, same city
                ts = self._when(13, 17)
                self.mk(ts, v["vpa"], self._fresh_account(v["city"]), rng.uniform(3500, 4800), "PAY",
                        "dev-atk-" + format(rng.randint(10**6, 10**7), "x"), v["city"], scenario="account_takeover", sid=sid)
                continue
            dev = devices[0 if i < 3 else 1]
            city = rng.choice([c for c in CITIES if c != v["city"]])
            ts = self._when(1, 4)
            for _ in range(rng.randint(2, 4)):
                self.mk(ts, v["vpa"], self._fresh_account(), rng.uniform(18000, 49000), "PAY", dev, city,
                        scenario="account_takeover", sid=sid)
                ts += timedelta(minutes=rng.uniform(3, 12))

    def mule_rings(self, count, victims_pool):
        rng = self.rng
        for j in range(count):
            sid = f"MULE-{j + 1}"
            mule = self._fresh_account()
            mdev = f"dev-mul-{rng.randint(10**6, 10**7):x}"
            mcity = self.accounts[mule]["city"]
            victims = [victims_pool.pop() for _ in range(rng.randint(8, 11))]
            ts = self._when(10, 15)
            total = 0.0
            for v in victims:
                ts += timedelta(minutes=rng.uniform(6, 20))
                amt = rng.uniform(2000, 9000)
                total += amt
                dev, city = self._ctx(v, ts)
                self.mk(ts, v["vpa"], mule, amt, "PAY", dev, city, scenario="mule_ring", sid=sid)
            ts += timedelta(minutes=rng.uniform(8, 25))
            for dest_share in (0.5, 0.42):
                self.mk(ts, mule, self._fresh_account(), total * dest_share, "PAY", mdev, mcity, scenario="mule_ring", sid=sid)
                ts += timedelta(minutes=rng.uniform(3, 9))

    def collect_scams(self, victims):
        rng = self.rng
        for k, v in enumerate(victims):
            sid, req = f"COLLECT-{k + 1}", self._fresh_account()
            ts = self._when(10, 20)
            n = rng.randint(3, 5)
            for q in range(n):
                dev, city = self._ctx(v, ts)
                status = "SUCCESS" if q >= n - 1 else rng.choice(["DECLINED", "DECLINED", "FAILED"])
                self.mk(ts, v["vpa"], req, rng.uniform(1500, 7500), "COLLECT", dev, city, status, "collect_scam", sid)
                ts += timedelta(minutes=rng.uniform(4, 14))

    def structuring(self, actors):
        rng = self.rng
        for k, p in enumerate(actors):
            sid = f"STRUCT-{k + 1}"
            ts = self._when(11, 19)
            dev, city = self._ctx(p, ts)
            dests = [self._fresh_account(), self._fresh_account()]
            for _ in range(rng.randint(6, 8)):
                self.mk(ts, p["vpa"], rng.choice(dests), rng.uniform(9000, 9990), "PAY", dev, city, scenario="structuring", sid=sid)
                ts += timedelta(minutes=rng.uniform(0.8, 2.2))


def generate(seed=42, now=None, days=30, n_people=140):
    now = (now or datetime.now()).replace(microsecond=0)
    g = _Gen(seed, now, days, n_people)
    rng = g.rng
    pool = g.people[:]
    rng.shuffle(pool)
    benign_pool, fraud_pool = pool[:30], pool[30:]
    g.benign(benign_pool)          # sets device switches / trips before normal() reads them
    g.normal()
    g.takeovers([fraud_pool.pop() for _ in range(7)])
    g.mule_rings(3, fraud_pool)
    g.collect_scams([fraud_pool.pop() for _ in range(5)])
    g.structuring([fraud_pool.pop() for _ in range(4)])

    g.txns.sort(key=lambda t: t["ts"])
    for i, t in enumerate(g.txns, 1):
        t["id"] = f"T{i:06d}"
    return {"accounts": list(g.accounts.values()), "txns": g.txns}
