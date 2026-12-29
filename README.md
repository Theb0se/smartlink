# SmartLink – URL Shortener and Link Analytics System

SmartLink is a complete, locally operated full-stack web application built with **Python (Flask)**, **SQLite**, **Bootstrap 5**, and **Chart.js**. It is designed as an **MCA 3rd Semester Academic Project (2026–2027)** with clean modular architecture, real-time click tracking, offline QR code generation, and zero cloud or third-party API dependencies.

---

## Features

- **Dashboard Overview** — Real-time KPIs (total links, total clicks, active links, average clicks per link), click activity chart, browser/OS/device charts, recent links, and top-performing links computed directly from SQLite.
- **URL Shortening** — Backend validation allowing only `http://` and `https://` URLs, cryptographic Base62 short code generation with collision handling, optional custom short codes, custom titles, and optional UTC expiration dates.
- **Dynamic Redirection (`/<short_code>`)** — Uses HTTP `302 Found` redirects so clicks are always tracked accurately. Invalid codes return a clean `404` page; disabled or expired links return a `410 Gone` page without redirecting.
- **Link Management** — Search by title/URL/code, filter by status (All / Active / Inactive / Expired), sort by date or click count, paginate results, toggle active/inactive state, download QR codes, and delete links with cascading click cleanup inside a confirmation modal.
- **Click Analytics** — Tracks click timestamp (UTC), browser name & version, operating system, device category (`desktop`, `mobile`, `tablet`, `unknown`), and HTTP referrer. Interactive Chart.js visualizations with selectable time ranges (`7d`, `14d`, `30d`, `90d`). Total clicks represent actual recorded redirects, not unique visitors.
- **Offline QR Code Generation** — Locally rendered PNG QR codes with live preview and one-click download powered by `qrcode` and `Pillow`.
- **100% Local & Offline Ready** — Bootstrap 5, Bootstrap Icons, and Chart.js are bundled locally in `app/static/vendor/`. No CDNs, external databases, or IP geolocation APIs are used.
- **Security & UX** — CSRF protection on all state-changing `POST` requests, SQLAlchemy ORM queries, Jinja2 autoescaping, dark/light theme toggle, and responsive sidebar navigation.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Backend | Python 3, Flask, Flask-SQLAlchemy, Werkzeug |
| Database | SQLite (`instance/smartlink.db`) |
| Frontend | HTML5, CSS3, JavaScript, Bootstrap 5, Bootstrap Icons, Chart.js |
| QR & Metadata | `qrcode`, `Pillow`, `user-agents` |

---

## Project Structure

```text
smartlink/
├── app/
│   ├── __init__.py              # Flask app factory, SQLite FK pragma, CSRF, error handlers
│   ├── models/
│   │   ├── __init__.py
│   │   ├── url.py               # URL model
│   │   └── click.py             # Click model (CASCADE delete)
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── main.py              # Dashboard, settings, about, /<short_code> redirect
│   │   ├── urls.py              # Link CRUD, toggle, QR preview/download
│   │   └── analytics.py         # Global analytics page
│   ├── services/
│   │   ├── __init__.py
│   │   ├── url_service.py       # Validation, code generation, local settings
│   │   ├── analytics_service.py # UA parsing, click recording, SQLite aggregations
│   │   └── qr_service.py        # Local PNG QR code generation
│   ├── templates/               # Jinja2 HTML templates
│   └── static/
│       ├── css/style.css
│       ├── js/app.js
│       ├── js/charts.js
│       ├── images/logo.svg
│       └── vendor/              # Local Bootstrap 5, Icons, Chart.js
├── instance/                    # Created automatically (smartlink.db, settings.json, .secret_key)
├── tests/
│   └── test_app.py              # Automated unittest suite
├── config.py
├── requirements.txt
├── run.py
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python 3.10+** (tested on Python 3.12)
- `pip`

---

## Setup & Local Startup

### 1. Create and Activate a Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Initialize the SQLite Database

The database is created automatically on startup inside `instance/smartlink.db`, or you can initialize it explicitly:

```bash
flask --app run init-db
```

### 4. Start the Application

```bash
python run.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

---

## Local Wi-Fi (LAN) Demonstration

To scan QR codes or test short links from a smartphone on the same Wi-Fi network:

1. Start SmartLink bound to all network interfaces:
   ```bash
   python run.py --host 0.0.0.0 --port 5000
   ```
2. Check the printed **LAN Demo** address (for example `http://192.168.1.25:5000`).
3. Open **Settings** in SmartLink and set **Public / LAN Base URL** to that exact address.
4. Generated QR codes and copied short links will now point to a URL reachable by other devices on the same Wi-Fi network.

---

## Running Automated Tests

```bash
python -m unittest discover -s tests -v
```

---

## Troubleshooting

- **PowerShell activation blocked:** Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` or invoke `.\venv\Scripts\python.exe run.py` directly.
- **Port 5000 already in use:** Run `python run.py --port 5050`.
- **QR code not opening on phone:** Make sure the phone and laptop are on the same Wi-Fi network, **Settings → Base URL** uses your laptop's LAN IP (not `127.0.0.1`), and port `5000` is allowed through your firewall.
- **Resetting the database:** Stop the server, delete `instance/smartlink.db`, and start `python run.py` again.

---

## Academic & Privacy Notes

- Designed as a single-user local web application suitable for classroom/viva demonstration.
- Total click counts reflect actual HTTP redirect requests logged in SQLite; they are not presented as unique visitors.
- No IP addresses are stored and no external IP geolocation APIs are called.
