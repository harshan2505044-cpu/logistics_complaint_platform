"""
app.py — Unified Customer Complaint Platform (v3: Tracking + Analytics)
========================================================================
Routes added in this version:
  Pages : /tracking, /analytics
  APIs  : /api/track/<id>, /api/shipments, /api/analytics/kpis,
          /api/analytics/complaints, /api/analytics/shipments
"""

from flask import Flask, request, jsonify, render_template, redirect, url_for, session
import sqlite3, os
from datetime import datetime

from ai_analyzer      import analyze_complaint
from shipment_tracker import (init_tracking_tables, create_shipment,
                               get_shipment, get_all_shipments, seed_sample_shipments)
from analytics        import (get_kpis, complaints_over_time, complaints_by_category,
                               complaints_by_priority, complaints_by_status,
                               sla_compliance, delay_by_courier, delay_by_route,
                               shipment_status_breakdown, shipments_over_time)

app = Flask(__name__)
app.secret_key = "logistics_secret_key_2024"
DB_PATH = "complaints.db"


# ─────────────────────────────────────────────
# DATABASE
# ─────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'agent'
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS complaints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, email TEXT NOT NULL, tracking_id TEXT NOT NULL,
        complaint_type TEXT NOT NULL, description TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Open', submitted_at TEXT NOT NULL,
        ai_category TEXT DEFAULT 'other', ai_intent TEXT DEFAULT '',
        ai_priority TEXT DEFAULT 'Medium', ai_suggested_reply TEXT DEFAULT ''
    )""")

    existing = [row[1] for row in c.execute("PRAGMA table_info(complaints)").fetchall()]
    for col, default in [("ai_category","'other'"),("ai_intent","''"),
                         ("ai_priority","'Medium'"),("ai_suggested_reply","''")]:
        if col not in existing:
            c.execute(f"ALTER TABLE complaints ADD COLUMN {col} TEXT DEFAULT {default}")

    if not c.execute("SELECT 1 FROM users WHERE username='admin'").fetchone():
        c.execute("INSERT INTO users (username,password,role) VALUES (?,?,?)",
                  ("admin","admin123","agent"))
    conn.commit()

    # Init tracking tables and seed sample data
    init_tracking_tables(conn)
    conn.close()
    seed_sample_shipments(20)


# ─────────────────────────────────────────────
# PAGE ROUTES
# ─────────────────────────────────────────────

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u, p = request.form.get("username"), request.form.get("password")
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (u,p)).fetchone()
        conn.close()
        if user:
            session["user"] = u
            return redirect(url_for("dashboard"))
        return render_template("login.html", error="Invalid username or password.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/dashboard")
def dashboard():
    if "user" not in session: return redirect(url_for("login"))
    return render_template("dashboard.html", agent=session["user"])

@app.route("/tracking")
def tracking_page():
    if "user" not in session: return redirect(url_for("login"))
    return render_template("tracking.html", agent=session["user"])

@app.route("/analytics")
def analytics_page():
    if "user" not in session: return redirect(url_for("login"))
    return render_template("analytics.html", agent=session["user"])


# ─────────────────────────────────────────────
# COMPLAINT APIs
# ─────────────────────────────────────────────

@app.route("/api/submit_complaint", methods=["POST"])
def submit_complaint():
    data = request.get_json()
    for field in ["name","email","tracking_id","complaint_type","description"]:
        if not data.get(field):
            return jsonify({"success":False,"message":f"'{field}' is required."}), 400

    ai = analyze_complaint(data["name"], data["complaint_type"], data["description"])

    # Auto-create a shipment record for this tracking ID if it doesn't exist
    conn = get_db()
    exists = conn.execute("SELECT 1 FROM shipments WHERE tracking_id=?",
                          (data["tracking_id"],)).fetchone()
    conn.close()
    if not exists:
        create_shipment(data["tracking_id"], data["name"], data["email"])

    conn = get_db()
    conn.execute("""
        INSERT INTO complaints
          (name,email,tracking_id,complaint_type,description,status,submitted_at,
           ai_category,ai_intent,ai_priority,ai_suggested_reply)
        VALUES (?,?,?,?,?,'Open',?,?,?,?,?)
    """, (data["name"],data["email"],data["tracking_id"],data["complaint_type"],
          data["description"], datetime.now().strftime("%Y-%m-%d %H:%M"),
          ai["category"],ai["intent"],ai["priority"],ai["suggested_response"]))
    conn.commit()
    conn.close()

    return jsonify({"success":True,"message":"Complaint submitted!","ai":ai})


@app.route("/api/complaints")
def get_complaints():
    if "user" not in session: return jsonify({"success":False}), 401
    conn = get_db()
    rows = conn.execute("SELECT * FROM complaints ORDER BY id DESC").fetchall()
    conn.close()
    return jsonify({"success":True,"complaints":[dict(r) for r in rows]})


@app.route("/api/update_status", methods=["POST"])
def update_status():
    if "user" not in session: return jsonify({"success":False}), 401
    data = request.get_json()
    if data.get("status") not in ["Open","In Progress","Resolved","Closed"]:
        return jsonify({"success":False,"message":"Invalid status."}), 400
    conn = get_db()
    conn.execute("UPDATE complaints SET status=? WHERE id=?", (data["status"],data["id"]))
    conn.commit()
    conn.close()
    return jsonify({"success":True})


# ─────────────────────────────────────────────
# TRACKING APIs
# ─────────────────────────────────────────────

@app.route("/api/track/<tracking_id>")
def track_shipment(tracking_id):
    """Return shipment + events for a tracking ID."""
    if "user" not in session: return jsonify({"success":False}), 401
    result = get_shipment(tracking_id)
    if not result:
        # Create a new simulated shipment on-the-fly
        create_shipment(tracking_id, "Unknown Customer", "unknown@example.com")
        result = get_shipment(tracking_id)
    return jsonify({"success":True, **result})


@app.route("/api/shipments")
def all_shipments():
    if "user" not in session: return jsonify({"success":False}), 401
    return jsonify({"success":True,"shipments":get_all_shipments()})


# ─────────────────────────────────────────────
# ANALYTICS APIs
# ─────────────────────────────────────────────

@app.route("/api/analytics/kpis")
def api_kpis():
    if "user" not in session: return jsonify({"success":False}), 401
    return jsonify({"success":True,"kpis":get_kpis()})

@app.route("/api/analytics/complaints")
def api_complaint_analytics():
    if "user" not in session: return jsonify({"success":False}), 401
    return jsonify({
        "success":       True,
        "over_time":     complaints_over_time(30),
        "by_category":   complaints_by_category(),
        "by_priority":   complaints_by_priority(),
        "by_status":     complaints_by_status(),
    })

@app.route("/api/analytics/shipments")
def api_shipment_analytics():
    if "user" not in session: return jsonify({"success":False}), 401
    return jsonify({
        "success":          True,
        "sla":              sla_compliance(),
        "delay_by_courier": delay_by_courier(),
        "delay_by_route":   delay_by_route(),
        "status_breakdown": shipment_status_breakdown(),
        "over_time":        shipments_over_time(30),
    })


# ─────────────────────────────────────────────
# RUN
# ─────────────────────────────────────────────

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
