import random
from uuid import uuid4
from .policy import Transaction

NAMES = [
    "Atlas Rail",
    "Northline Coffee",
    "Linden Market",
    "Cobalt Air",
    "Birch Books",
    "Meridian Hotel",
    "Cove Outfitters",
    "Fieldwork Studio",
    "Solstice Bikes",
    "Olive Kitchen",
]


def generate(n, seed=None, prefix=None):
    rng = random.Random(seed)
    batch = prefix or uuid4().hex[:8]
    for i in range(n):
        cents = rng.choice(
            [
                rng.randint(300, 25000),
                rng.randint(100, 8000),
                rng.randint(1000, 35000),
                rng.randint(4000, 90000),
            ]
        )
        if rng.random() < 0.07:
            cents = rng.randint(200000, 500000)
        yield Transaction(
            id=f"TX-{batch}-{i:04}",
            account=f"A-{rng.randrange(1,201):03}",
            merchant=rng.choice(NAMES),
            cents=cents,
            foreign=rng.random() < 0.19,
            channel=rng.choice(["web", "store", "mobile"]),
        )
