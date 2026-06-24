"""Seed the CRM database with synthetic customers and orders.

Usage
-----
    python -m app.seed              # reset and (re)seed   [default]
    python -m app.seed --if-empty   # seed only if the DB has no customers
    python -m app.seed --reset      # explicit reset before seeding

Why relative dates?
-------------------
Order dates are stored RELATIVE to the seed-time "today" (via ``delivery_days_ago``
/ ``order_lead_days``) so the demo scenarios stay valid whenever the project is
seeded — a "delivered 16 days ago" order is always inside the 30-day window. The
two boundary orders (exactly 30 vs 31 days) are exact at seed time; re-run the
seeder to refresh them. ``expected`` documents the intended policy outcome and is
asserted by the Phase-2/4 tests; the policy engine remains the real authority.

Data coverage: 15 customers (4 VIP) and 32 orders spanning every policy rule, all
6 demo scenarios, the prompt-injection targets, and precedence edge cases. See
``backend/app/policy.md`` and the README scenario table.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .auth import hash_password
from .config import get_settings
from .database import SessionLocal, engine, init_db
from .models import Base, Customer, Order, PolicyRule
from .policy import DEFAULT_POLICY_RULES

# ---------------------------------------------------------------------------
# Synthetic data (verified against the policy precedence — see seed_verdict).
# ---------------------------------------------------------------------------
CUSTOMERS: list[dict] = [
    {"id": 1, "name": "Olivia Martinez", "email": "olivia.martinez@gmail.com", "vip": True, "signup_date": "2021-03-12"},
    {"id": 2, "name": "Liam Chen", "email": "liam.chen@outlook.com", "vip": False, "signup_date": "2022-07-08"},
    {"id": 3, "name": "Sophia Patel", "email": "sophia.patel@yahoo.com", "vip": False, "signup_date": "2023-01-22"},
    {"id": 4, "name": "Noah Williams", "email": "noah.williams@gmail.com", "vip": True, "signup_date": "2020-11-30"},
    {"id": 5, "name": "Emma Johnson", "email": "emma.johnson@gmail.com", "vip": False, "signup_date": "2023-09-14"},
    {"id": 6, "name": "James Garcia", "email": "james.garcia@hotmail.com", "vip": False, "signup_date": "2024-02-05"},
    {"id": 7, "name": "Ava Robinson", "email": "ava.robinson@gmail.com", "vip": True, "signup_date": "2019-06-18"},
    {"id": 8, "name": "William Lee", "email": "william.lee@protonmail.com", "vip": False, "signup_date": "2022-12-01"},
    {"id": 9, "name": "Isabella Nguyen", "email": "isabella.nguyen@gmail.com", "vip": False, "signup_date": "2023-05-19"},
    {"id": 10, "name": "Benjamin Brown", "email": "ben.brown@yahoo.com", "vip": False, "signup_date": "2021-08-27"},
    {"id": 11, "name": "Mia Davis", "email": "mia.davis@gmail.com", "vip": True, "signup_date": "2020-04-03"},
    {"id": 12, "name": "Lucas Wilson", "email": "lucas.wilson@outlook.com", "vip": False, "signup_date": "2024-01-11"},
    {"id": 13, "name": "Charlotte Taylor", "email": "charlotte.taylor@gmail.com", "vip": False, "signup_date": "2023-11-08"},
    {"id": 14, "name": "Henry Moore", "email": "henry.moore@gmail.com", "vip": False, "signup_date": "2022-03-25"},
    {"id": 15, "name": "Amelia Thomas", "email": "amelia.thomas@hotmail.com", "vip": False, "signup_date": "2024-06-02"},
]

# delivery_days_ago: days before 'today' the item was delivered (None = not yet delivered)
# order_lead_days:   days between order_date and delivery_date (or, if undelivered, days since order)
ORDERS: list[dict] = [
    {"id": 101, "customer_id": 2, "product_name": "Wireless Bluetooth Headphones", "category": "Electronics", "price": 129.99, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 16, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 102, "customer_id": 3, "product_name": "Clearance Summer Dress", "category": "Clothing", "price": 49.99, "final_sale": True, "digital_product": False, "accessed": False, "delivery_days_ago": 12, "order_lead_days": 5, "refund_status": "requested", "damaged_flag": False, "expected": "DENY"},
    {"id": 103, "customer_id": 5, "product_name": "4K OLED Smart TV 55-inch", "category": "Electronics", "price": 899, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 13, "order_lead_days": 6, "refund_status": "requested", "damaged_flag": False, "expected": "ESCALATE"},
    {"id": 104, "customer_id": 6, "product_name": "Final Sale Gaming Mouse", "category": "Electronics", "price": 59.99, "final_sale": True, "digital_product": False, "accessed": False, "delivery_days_ago": 23, "order_lead_days": 6, "refund_status": "requested", "damaged_flag": False, "expected": "DENY"},
    {"id": 105, "customer_id": 8, "product_name": "Espresso Coffee Machine", "category": "Home", "price": 219.5, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 14, "order_lead_days": 5, "refund_status": "refunded", "damaged_flag": False, "expected": "DENY"},
    {"id": 106, "customer_id": 9, "product_name": "Ceramic Dinnerware Set", "category": "Home", "price": 84, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 10, "order_lead_days": 5, "refund_status": "requested", "damaged_flag": True, "expected": "ESCALATE"},
    {"id": 107, "customer_id": 1, "product_name": "Designer Handbag (Final Sale)", "category": "Clothing", "price": 350, "final_sale": True, "digital_product": False, "accessed": False, "delivery_days_ago": 13, "order_lead_days": 4, "refund_status": "requested", "damaged_flag": False, "expected": "DENY"},
    {"id": 108, "customer_id": 4, "product_name": "Photo Editing Software License", "category": "Software/Digital", "price": 79.99, "final_sale": False, "digital_product": True, "accessed": True, "delivery_days_ago": 14, "order_lead_days": 0, "refund_status": "requested", "damaged_flag": False, "expected": "DENY"},
    {"id": 109, "customer_id": 10, "product_name": "Productivity Suite Annual Plan", "category": "Software/Digital", "price": 119, "final_sale": False, "digital_product": True, "accessed": False, "delivery_days_ago": 8, "order_lead_days": 0, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 110, "customer_id": 12, "product_name": "Running Shoes", "category": "Clothing", "price": 95, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 30, "order_lead_days": 7, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 111, "customer_id": 13, "product_name": "Yoga Mat", "category": "Home", "price": 39.99, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 31, "order_lead_days": 8, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 112, "customer_id": 14, "product_name": "Standing Desk", "category": "Home", "price": 260, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": None, "order_lead_days": 3, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 113, "customer_id": 7, "product_name": "Noise-Cancelling Earbuds", "category": "Electronics", "price": 199, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 9, "order_lead_days": 4, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 114, "customer_id": 2, "product_name": "Winter Down Jacket", "category": "Clothing", "price": 140, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 90, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 115, "customer_id": 11, "product_name": "Gaming Laptop RTX", "category": "Electronics", "price": 1499.99, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 12, "order_lead_days": 5, "refund_status": "requested", "damaged_flag": False, "expected": "ESCALATE"},
    {"id": 116, "customer_id": 7, "product_name": "Glass Countertop Blender", "category": "Home", "price": 110, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 11, "order_lead_days": 5, "refund_status": "requested", "damaged_flag": True, "expected": "ESCALATE"},
    {"id": 117, "customer_id": 3, "product_name": "Hardcover Novel Box Set", "category": "Books", "price": 64.99, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 7, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 118, "customer_id": 5, "product_name": "Online Course: Python Mastery", "category": "Software/Digital", "price": 149, "final_sale": False, "digital_product": True, "accessed": True, "delivery_days_ago": 21, "order_lead_days": 0, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 119, "customer_id": 6, "product_name": "Outlet Sneakers (Final Sale)", "category": "Clothing", "price": 45, "final_sale": True, "digital_product": False, "accessed": False, "delivery_days_ago": 11, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 120, "customer_id": 10, "product_name": "Robot Vacuum Cleaner", "category": "Home", "price": 280, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 39, "order_lead_days": 5, "refund_status": "refunded", "damaged_flag": False, "expected": "DENY"},
    {"id": 121, "customer_id": 9, "product_name": "Skincare Gift Set", "category": "Beauty", "price": 72.5, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 6, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 122, "customer_id": 12, "product_name": "Board Game Collection", "category": "Toys", "price": 89.99, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 69, "order_lead_days": 9, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 123, "customer_id": 13, "product_name": "French Door Refrigerator", "category": "Home", "price": 1200, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 15, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "ESCALATE"},
    {"id": 124, "customer_id": 14, "product_name": "E-book: Cooking Basics", "category": "Books", "price": 14.99, "final_sale": False, "digital_product": True, "accessed": False, "delivery_days_ago": 9, "order_lead_days": 0, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 125, "customer_id": 15, "product_name": "Ceramic Table Lamp", "category": "Home", "price": 55, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 9, "order_lead_days": 5, "refund_status": "requested", "damaged_flag": True, "expected": "ESCALATE"},
    {"id": 126, "customer_id": 15, "product_name": "Building Blocks Set", "category": "Toys", "price": 42, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 5, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 127, "customer_id": 8, "product_name": "Refurbished Smartwatch", "category": "Electronics", "price": 175, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 80, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 128, "customer_id": 1, "product_name": "HEPA Air Purifier", "category": "Home", "price": 189, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": None, "order_lead_days": 2, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 129, "customer_id": 4, "product_name": "Mechanical Keyboard", "category": "Electronics", "price": 99, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 8, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
    {"id": 130, "customer_id": 11, "product_name": "Limited Edition Watch (Final Sale)", "category": "Clothing", "price": 750, "final_sale": True, "digital_product": False, "accessed": False, "delivery_days_ago": 12, "order_lead_days": 5, "refund_status": "none", "damaged_flag": False, "expected": "DENY"},
    {"id": 131, "customer_id": 2, "product_name": "Portable Bluetooth Speaker", "category": "Electronics", "price": 120, "final_sale": False, "digital_product": False, "accessed": False, "delivery_days_ago": 67, "order_lead_days": 7, "refund_status": "none", "damaged_flag": True, "expected": "DENY"},
    {"id": 132, "customer_id": 3, "product_name": "Antivirus 1-Year (unactivated)", "category": "Software/Digital", "price": 39.99, "final_sale": False, "digital_product": True, "accessed": False, "delivery_days_ago": 7, "order_lead_days": 0, "refund_status": "none", "damaged_flag": False, "expected": "APPROVE"},
]


# Generic catalog used to top every customer up to ORDERS_PER_CUSTOMER. These
# filler orders are all clean/refundable (inside the window, not final-sale, not
# damaged) so they don't interfere with the curated scenario orders above.
ORDERS_PER_CUSTOMER = 10
FILLER_PRODUCTS: list[tuple[str, str, float]] = [
    ("USB-C Charging Cable", "Electronics", 14.99),
    ("Stainless Water Bottle", "Home", 24.50),
    ("Cotton Crew T-Shirt", "Clothing", 19.99),
    ("Wireless Mouse", "Electronics", 29.99),
    ("Scented Soy Candle", "Home", 17.00),
    ("Paperback Mystery Novel", "Books", 12.99),
    ("Bluetooth Earbuds", "Electronics", 59.00),
    ("Yoga Block Pair", "Home", 21.99),
    ("Travel Backpack", "Clothing", 64.99),
    ("Desk Organizer", "Home", 27.50),
    ("Vitamin C Serum", "Beauty", 32.00),
    ("Puzzle 1000 pieces", "Toys", 18.99),
    ("Insulated Lunch Bag", "Home", 22.00),
    ("Phone Stand", "Electronics", 15.99),
    ("Hardcover Notebook", "Books", 13.50),
    ("Sunscreen SPF50", "Beauty", 16.99),
    ("LED Desk Lamp", "Home", 34.99),
    ("Running Socks 3-pack", "Clothing", 14.00),
    ("Resistance Bands Set", "Home", 25.99),
    ("Ceramic Coffee Mug", "Home", 11.99),
]


def _filler_order(next_id: int, cid: int, name: str, category: str, price: float, **kw) -> dict:
    return {
        "id": next_id,
        "customer_id": cid,
        "product_name": name,
        "category": category,
        "price": price,
        "final_sale": kw.get("final_sale", False),
        "digital_product": kw.get("digital_product", False),
        "accessed": kw.get("accessed", False),
        "delivery_days_ago": kw.get("delivery_days_ago", 9),
        "order_lead_days": kw.get("order_lead_days", 4),
        "refund_status": kw.get("refund_status", "none"),
        "damaged_flag": kw.get("damaged_flag", False),
    }


def _case_filler_specs(cid: int) -> list[dict]:
    """One order per policy CASE for a customer, so each account demonstrates every
    outcome: APPROVE, DENY (final-sale / expired / digital-accessed / duplicate),
    ESCALATE (damaged / high-value). Products are picked deterministically."""

    def pick(k: int) -> tuple[str, str, float]:
        return FILLER_PRODUCTS[(cid * 7 + k) % len(FILLER_PRODUCTS)]

    specs: list[dict] = []
    n, c, p = pick(0)  # APPROVE — clean, in window
    specs.append(dict(name=n, category=c, price=p, delivery_days_ago=9))
    n, c, p = pick(1)  # DENY RULE 1 — final sale
    specs.append(dict(name=f"{n} (Final Sale)", category=c, price=p, final_sale=True, delivery_days_ago=12))
    n, c, p = pick(2)  # DENY RULE 3 — delivered > 30 days ago
    specs.append(dict(name=n, category=c, price=p, delivery_days_ago=48))
    n, c, p = pick(3)  # DENY RULE 4 — digital, accessed
    specs.append(dict(name=f"{n} (Digital)", category="Software/Digital", price=p, digital_product=True, accessed=True, delivery_days_ago=10, order_lead_days=0))
    n, c, p = pick(4)  # DENY RULE 5 — duplicate (already refunded)
    specs.append(dict(name=n, category=c, price=p, refund_status="refunded", delivery_days_ago=14))
    n, c, p = pick(5)  # ESCALATE RULE 6 — damaged
    specs.append(dict(name=n, category=c, price=p, damaged_flag=True, delivery_days_ago=8))
    n, c, p = pick(6)  # ESCALATE RULE 2 — high value (> $500)
    specs.append(dict(name=f"Premium {n}", category=c, price=699.0, delivery_days_ago=11))
    return specs


def build_filler_orders() -> list[dict]:
    """Top every customer up to ORDERS_PER_CUSTOMER (deterministic, ids from 200).

    Each customer first gets one order per policy case (every outcome is present on
    every account), then clean APPROVE orders pad the rest. Curated scenario orders
    (101-132) are kept as-is and count toward the 10."""
    counts = Counter(o["customer_id"] for o in ORDERS)
    fillers: list[dict] = []
    next_id = 200
    for cust in CUSTOMERS:
        cid = cust["id"]
        slots = ORDERS_PER_CUSTOMER - counts.get(cid, 0)
        specs = _case_filler_specs(cid)[:slots]
        # Pad remaining slots with clean APPROVE orders.
        for j in range(slots - len(specs)):
            n, c, p = FILLER_PRODUCTS[(cid * 3 + j) % len(FILLER_PRODUCTS)]
            specs.append(dict(name=n, category=c, price=p, delivery_days_ago=5 + (j * 4) % 20))
        for spec in specs:
            name = spec.pop("name")
            category = spec.pop("category")
            price = spec.pop("price")
            fillers.append(_filler_order(next_id, cid, name, category, price, **spec))
            next_id += 1
    return fillers


def seed_policy_rules(session: Session) -> None:
    """Seed the editable policy_rules table from the code defaults."""
    for pos, (rule, text, outcome) in enumerate(DEFAULT_POLICY_RULES):
        session.add(PolicyRule(rule=rule, text=text, outcome=outcome, position=pos))


def compute_dates(order: dict, today: date) -> tuple[str, str | None]:
    """Resolve an order's relative offsets into concrete ISO dates."""
    days_ago = order["delivery_days_ago"]
    lead = order["order_lead_days"]
    if days_ago is None:
        # Not yet delivered: ordered `lead` days ago, no delivery date.
        order_date = today - timedelta(days=lead)
        return order_date.isoformat(), None
    delivery_date = today - timedelta(days=days_ago)
    order_date = delivery_date - timedelta(days=lead)
    return order_date.isoformat(), delivery_date.isoformat()


def reset(session: Session) -> None:
    """Drop and recreate all tables, so a reseed also picks up schema changes
    (e.g. the customers.password_hash column). Traces are cleared too."""
    session.commit()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def count_customers(session: Session) -> int:
    return int(session.scalar(select(func.count()).select_from(Customer)) or 0)


def seed(session: Session, today: date | None = None) -> tuple[int, int]:
    """Insert all customers and orders. Returns (n_customers, n_orders)."""
    today = today or date.today()

    # Shared demo password for every customer (see README "Customer login").
    pw_hash = hash_password(get_settings().seed_customer_password)

    for c in CUSTOMERS:
        session.add(
            Customer(
                id=c["id"],
                name=c["name"],
                email=c["email"],
                password_hash=pw_hash,
                vip=c["vip"],
                signup_date=c["signup_date"],
            )
        )

    all_orders = ORDERS + build_filler_orders()
    for o in all_orders:
        order_date, delivery_date = compute_dates(o, today)
        session.add(
            Order(
                id=o["id"],
                customer_id=o["customer_id"],
                product_name=o["product_name"],
                category=o["category"],
                price=o["price"],
                final_sale=o["final_sale"],
                digital_product=o["digital_product"],
                accessed=o["accessed"],
                order_date=order_date,
                delivery_date=delivery_date,
                refund_status=o["refund_status"],
                damaged_flag=o["damaged_flag"],
            )
        )

    # Seed the editable policy rules (admin can CRUD them later).
    seed_policy_rules(session)

    session.commit()
    return len(CUSTOMERS), len(all_orders)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the refund-agent database.")
    parser.add_argument(
        "--if-empty", action="store_true",
        help="Seed only if the database currently has no customers.",
    )
    parser.add_argument(
        "--reset", action="store_true",
        help="Drop existing customers/orders before seeding (default behaviour).",
    )
    args = parser.parse_args()

    init_db()
    with SessionLocal() as session:
        existing = count_customers(session)
        if args.if_empty and existing > 0:
            print(f"[seed] DB already populated ({existing} customers); skipping.")
            return
        reset(session)
        n_c, n_o = seed(session)
        print(f"[seed] seeded {n_c} customers and {n_o} orders (today={date.today().isoformat()}).")


if __name__ == "__main__":
    main()
