# LogiCare — Unified Customer Complaint & Communication Platform

A simple, beginner-friendly logistics complaint management system built with:
- **Frontend**: HTML, CSS, JavaScript
- **Backend**: Python Flask
- **Database**: SQLite

---

## 📁 Project Structure

```
logistics_platform/
├── app.py                  # Flask backend (routes, DB logic)
├── complaints.db           # SQLite DB (auto-created on first run)
├── requirements.txt        # Python dependencies
├── static/
│   └── style.css           # All styles
└── templates/
    ├── index.html          # Customer complaint submission page
    ├── login.html          # Agent login page
    └── dashboard.html      # Agent complaint dashboard
```

---

## 🚀 Getting Started

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the app
```bash
python app.py
```

### 3. Open in browser
- **Customer Portal**: http://127.0.0.1:5000/
- **Agent Login**:     http://127.0.0.1:5000/login
- **Dashboard**:       http://127.0.0.1:5000/dashboard (requires login)

---

## 🔑 Default Login
| Field    | Value      |
|----------|------------|
| Username | `admin`    |
| Password | `admin123` |

---

## 📡 API Routes

| Method | Endpoint               | Description              |
|--------|------------------------|--------------------------|
| GET    | `/`                    | Complaint submission page |
| GET    | `/login`               | Login page               |
| POST   | `/login`               | Process login            |
| GET    | `/logout`              | Logout                   |
| GET    | `/dashboard`           | Agent dashboard          |
| POST   | `/api/submit_complaint`| Submit new complaint     |
| GET    | `/api/complaints`      | Fetch all complaints     |
| POST   | `/api/update_status`   | Update complaint status  |

---

## 🗃️ Database Tables

**users**
- `id`, `username`, `password`, `role`

**complaints**
- `id`, `name`, `email`, `tracking_id`, `complaint_type`, `description`, `status`, `submitted_at`
