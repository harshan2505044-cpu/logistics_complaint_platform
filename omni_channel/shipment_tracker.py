"""
shipment_tracker.py — Shipment Tracking Simulation Module
==========================================================
Simulates realistic shipment lifecycle:
  - Creates shipments with origin/destination
  - Generates tracking events (checkpoints)
  - Simulates delays, damages, lost packages
  - SLA tracking (promised vs actual delivery)
  - Used by Flask routes to serve tracking data
"""

import sqlite3
import random
from datetime import datetime, timedelta

DB_PATH = "complaints.db"

# ── Shipment status progression ─────────────────────────────────────────────
SHIPMENT_STAGES = [
    "Order Placed",
    "Picked Up",
    "In Transit",
    "At Sorting Facility",
    "Out for Delivery",
    "Delivered",
]

# Possible delay reasons
DELAY_REASONS = [
    "Weather conditions causing route disruption",
    "High volume at sorting facility",
    "Vehicle breakdown",
    "Customs clearance delay",
    "Address verification required",
    "Road construction on delivery route",
]

# Indian cities for simulation
CITIES = [
    "Mumbai", "Delhi", "Bangalore", "Chennai", "Hyderabad",
    "Pune", "Kolkata", "Ahmedabad", "Jaipur", "Surat"
]

# Courier partners
COURIERS = ["BlueDart", "DTDC", "Delhivery", "Ekart", "FedEx India"]


# ─────────────────────────────────────────────
# DATABASE INIT
# ─────────────────────────────────────────────

def init_tracking_tables(conn):
    """Create shipments and tracking_events tables."""
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS shipments (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_id      TEXT UNIQUE NOT NULL,
            customer_name    TEXT NOT NULL,
            customer_email   TEXT NOT NULL,
            origin           TEXT NOT NULL,
            destination      TEXT NOT NULL,
            courier          TEXT NOT NULL,
            weight_kg        REAL NOT NULL,
            current_status   TEXT NOT NULL DEFAULT 'Order Placed',
            is_delayed       INTEGER NOT NULL DEFAULT 0,   -- 0=No, 1=Yes
            is_damaged       INTEGER NOT NULL DEFAULT 0,
            is_lost          INTEGER NOT NULL DEFAULT 0,
            sla_days         INTEGER NOT NULL DEFAULT 5,   -- promised delivery days
            created_at       TEXT NOT NULL,
            expected_by      TEXT NOT NULL,
            delivered_at     TEXT                          -- NULL until delivered
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS tracking_events (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_id  TEXT NOT NULL,
            status       TEXT NOT NULL,
            location     TEXT NOT NULL,
            description  TEXT NOT NULL,
            event_time   TEXT NOT NULL,
            is_delay     INTEGER NOT NULL DEFAULT 0
        )
    """)

    conn.commit()


# ─────────────────────────────────────────────
# SHIPMENT CREATION
# ─────────────────────────────────────────────

def create_shipment(tracking_id: str, customer_name: str, customer_email: str,
                    origin: str = None, destination: str = None) -> dict:
    """
    Create a new simulated shipment with auto-generated tracking events.
    Returns the created shipment as a dict.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Random simulation parameters
    origin      = origin      or random.choice(CITIES)
    destination = destination or random.choice([c for c in CITIES if c != origin])
    courier     = random.choice(COURIERS)
    weight      = round(random.uniform(0.5, 25.0), 2)
    sla_days    = random.choice([3, 5, 7])
    created_at  = datetime.now()
    expected_by = created_at + timedelta(days=sla_days)

    # Randomly simulate problems (realistic probabilities)
    is_delayed  = random.random() < 0.30   # 30% chance of delay
    is_damaged  = random.random() < 0.08   # 8% chance
    is_lost     = random.random() < 0.05   # 5% chance

    # Determine current status based on simulation
    if is_lost:
        current_status = "In Transit"       # stuck in transit
    elif is_damaged:
        current_status = "Delivered"        # delivered but damaged
    else:
        # Random progress through stages
        current_status = random.choice(SHIPMENT_STAGES[1:])

    delivered_at = None
    if current_status == "Delivered" and not is_lost:
        # Delivered either on time or late
        delay_extra = random.randint(1, 4) if is_delayed else 0
        delivered_at = (expected_by + timedelta(days=delay_extra)).strftime("%Y-%m-%d %H:%M")

    c.execute("""
        INSERT OR IGNORE INTO shipments
          (tracking_id, customer_name, customer_email, origin, destination,
           courier, weight_kg, current_status, is_delayed, is_damaged, is_lost,
           sla_days, created_at, expected_by, delivered_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        tracking_id, customer_name, customer_email, origin, destination,
        courier, weight, current_status,
        int(is_delayed), int(is_damaged), int(is_lost),
        sla_days,
        created_at.strftime("%Y-%m-%d %H:%M"),
        expected_by.strftime("%Y-%m-%d"),
        delivered_at
    ))

    # Generate realistic timeline of tracking events
    _generate_events(c, tracking_id, origin, destination,
                     created_at, current_status, is_delayed, is_lost)

    conn.commit()

    # Return the created shipment
    row = c.execute("SELECT * FROM shipments WHERE tracking_id=?", (tracking_id,)).fetchone()
    conn.close()
    return dict(row) if row else {}


def _generate_events(c, tracking_id, origin, destination,
                     start_time, current_status, is_delayed, is_lost):
    """Generate a realistic sequence of tracking events."""
    events = []
    t = start_time
    stage_index = SHIPMENT_STAGES.index(current_status) if current_status in SHIPMENT_STAGES else 2

    # Only generate events up to current status
    for i, stage in enumerate(SHIPMENT_STAGES):
        if i > stage_index:
            break

        t += timedelta(hours=random.randint(3, 18))

        # Pick a location relevant to stage
        if i == 0:
            loc = origin
        elif i == len(SHIPMENT_STAGES) - 1:
            loc = destination
        else:
            loc = random.choice(CITIES)

        description = _stage_description(stage, loc, origin, destination)
        is_delay_event = 0

        # Insert a delay event mid-transit if delayed
        if is_delayed and i == 2:
            delay_time = t + timedelta(hours=random.randint(6, 24))
            events.append((tracking_id, "Delay Alert", loc,
                           random.choice(DELAY_REASONS),
                           delay_time.strftime("%Y-%m-%d %H:%M"), 1))
            t = delay_time

        events.append((tracking_id, stage, loc, description,
                       t.strftime("%Y-%m-%d %H:%M"), is_delay_event))

    # Insert all events
    c.executemany("""
        INSERT INTO tracking_events
          (tracking_id, status, location, description, event_time, is_delay)
        VALUES (?,?,?,?,?,?)
    """, events)


def _stage_description(stage, location, origin, destination):
    descriptions = {
        "Order Placed":         f"Order confirmed. Package will be picked up from {origin}.",
        "Picked Up":            f"Package picked up from sender at {origin}.",
        "In Transit":           f"Package is in transit at {location} facility.",
        "At Sorting Facility":  f"Package arrived at {location} sorting hub. Being processed.",
        "Out for Delivery":     f"Package out for final delivery in {destination}.",
        "Delivered":            f"Package successfully delivered at {destination}.",
    }
    return descriptions.get(stage, f"Package update at {location}.")


# ─────────────────────────────────────────────
# FETCH TRACKING DATA
# ─────────────────────────────────────────────

def get_shipment(tracking_id: str) -> dict:
    """Fetch shipment + its events by tracking ID."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    shipment = conn.execute(
        "SELECT * FROM shipments WHERE tracking_id=?", (tracking_id,)
    ).fetchone()

    if not shipment:
        conn.close()
        return {}

    events = conn.execute(
        "SELECT * FROM tracking_events WHERE tracking_id=? ORDER BY event_time ASC",
        (tracking_id,)
    ).fetchall()

    conn.close()
    return {
        "shipment": dict(shipment),
        "events":   [dict(e) for e in events]
    }


def get_all_shipments() -> list:
    """Return all shipments (for analytics)."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM shipments ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def seed_sample_shipments(n: int = 20):
    """
    Create n sample shipments for demo/testing.
    Only seeds if fewer than n shipments already exist.
    """
    conn = sqlite3.connect(DB_PATH)
    count = conn.execute("SELECT COUNT(*) FROM shipments").fetchone()[0]
    conn.close()

    if count >= n:
        return  # Already seeded

    sample_customers = [
        ("Arjun Sharma",   "arjun@example.com"),
        ("Priya Nair",     "priya@example.com"),
        ("Rahul Gupta",    "rahul@example.com"),
        ("Sneha Patel",    "sneha@example.com"),
        ("Vikram Iyer",    "vikram@example.com"),
        ("Ananya Reddy",   "ananya@example.com"),
        ("Karan Mehta",    "karan@example.com"),
        ("Deepa Joshi",    "deepa@example.com"),
        ("Suresh Kumar",   "suresh@example.com"),
        ("Meena Pillai",   "meena@example.com"),
    ]

    for i in range(n - count):
        name, email = random.choice(sample_customers)
        tid = f"TRK-{random.randint(10000, 99999)}"
        create_shipment(tid, name, email)
