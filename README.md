# Printer Toner Management System

**English** | [Português](README.pt-BR.md) | [日本語](README.ja.md)

![Printer Toner Management System Dashboard](docs/screenshots/dashboard.png)

Corporate system for automated network printer monitoring, supply level and page counter collection via SNMP (Printer MIB RFC 3805 and vendor-specific OIDs), cartridge inventory control, and consumption forecasting.

Built with Python and Django for IT teams that need centralized visibility, preventive alerts, and supply replacement tracking.

---

## Key Features

- **Multi-version SNMP Monitoring:** Full support for SNMPv1, SNMPv2c, and SNMPv3 (with SHA/AES/DES authentication and encrypted privacy).
- **Credential Security:** SNMP communities and passwords are stored encrypted in the database using AES-128 symmetric encryption via Fernet (derived or custom key).
- **Secure by Default:** Enforces `DEBUG=0` by default, strict `SECRET_KEY` validation, and explicit `ALLOWED_HOSTS` in production.
- **Real-Time Dashboard:** Consolidated view of all registered printers, color-coded supply percentages, and immediate identification of critical or offline devices.
- **TV Mode Panel (NOC):** Dedicated interface at `/tv/` for office TVs and operations monitors, featuring a dark theme, zero-scroll full-screen layout, and 30-second JSON polling (`/tv/dados/`).
- **Automatic Replacement Detection:** Detects sudden increases in toner levels and automatically deducts the corresponding cartridge from inventory.
- **Autonomy Forecast:** Estimates remaining days of use for each cartridge based on actual consumption history over the last 30 days.
- **Scheduled Periodic Collection:** Automated polling via Docker daemon service or system cron job.
- **Test Coverage and CI:** Unit and integration test suite with mocked SNMP queries, executed via GitHub Actions across multiple Python versions.

---

## Architecture and Stack

- **Language:** Python 3.10+
- **Web Framework:** Django 5.x
- **WSGI Server:** Gunicorn
- **Network Communication:** Net-SNMP (`snmpwalk`)
- **Encryption:** Cryptography (Fernet)
- **Containerization:** Docker and Docker Compose
- **Testing & CI:** Django Test Suite, GitHub Actions

### Collection and Panel Update Flow

```mermaid
flowchart LR
    A["coletor_daemon.py / cron"] -->|snmpwalk v1/v2c/v3| B["Network Printers"]
    B -->|Levels and counters| C["Database (Django ORM)"]
    C -->|Initial render| D["GET /tv/"]
    C -->|30s polling| E["GET /tv/dados/ (JSON)"]
    D --> F["TV Mode Panel (NOC)"]
    E -->|Update without reload| F
```

### Application Routes

| Route | Description |
| :--- | :--- |
| `/` | Main dashboard with department filters, critical-only toggle, and manual collection |
| `/tv/` | Full-screen, zero-scroll TV Mode Panel (NOC) |
| `/tv/dados/` | JSON endpoint polled by the TV Mode every 30 seconds |
| `/impressora/<id>/` | Printer details, reading history, and replacement log |
| `/estoque/` | Toner model inventory control and low-stock alerts |
| `/coletar/` | Manual trigger for background SNMP collection |

---

## TV Mode Panel (NOC)

The `/tv/` route is designed for continuous display on TVs or IT monitors without manual interaction:

- **Header:** Displays total active printers, critical count, offline count, clock, and fullscreen toggle button.
- **Left Column (Attention):** Lists only offline, critical, or warning printers, ordered by priority (`offline` -> `critical` -> `warning`), showing only supplies below normal along with estimated remaining days.
- **Right Column (Mosaic):** Compact grid of all active printers showing name, department, and lowest current percentage (or `OFF` when unreachable).
- **Footer:** Displays low-stock toner models, last collection timestamp, and last screen sync timestamp.

### Status Classification Rules

Given `L = TONER_LIMITE_ALERTA` (default `15`):

| Status | Condition | Display in TV Mode |
| :--- | :--- | :--- |
| `off` | `online == False` | Highlighted in Attention column and marked `OFF` in mosaic |
| `crit` | `online == True` and lowest level `<= L` | Highlighted in Attention column and red in mosaic |
| `warn` | `online == True` and `L < lowest level <= 2 * L` | Listed in Attention column and yellow in mosaic |
| `ok` | `online == True` and lowest level `> 2 * L` | Shown only in mosaic with neutral styling |
| `nd` | No supply readings available | Shown in mosaic as `n/d` |

---

## Getting Started

### Option 1: Using Docker Compose (Recommended)

The repository includes a ready-to-use setup to run the web application and the periodic collector in isolated containers with persistent database volume storage.

1. **Clone the repository:**
   ```bash
   git clone https://github.com/Yoshi-404/Printer_Toner_manage_system.git
   cd Printer_Toner_manage_system
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

3. **Start the services:**
   ```bash
   docker compose up -d --build
   ```

4. **Create an administrator user:**
   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

5. **Access the application:**
   - Monitoring Dashboard: `http://localhost:8000/`
   - TV Mode Panel (NOC): `http://localhost:8000/tv/`
   - Admin Panel: `http://localhost:8000/admin/`

6. **Follow collector logs:**
   ```bash
   docker compose logs -f coletor
   ```

---

### Option 2: Manual Setup / Virtual Environment

#### OS Prerequisites

Install the `snmpwalk` utility on the host OS:
- **Ubuntu/Debian:**
  ```bash
  sudo apt update && sudo apt install -y snmp
  ```
- **Red Hat/CentOS/Fedora:**
  ```bash
  sudo dnf install -y net-snmp-utils
  ```
- **macOS:**
  ```bash
  brew install net-snmp
  ```
- **Windows:** Install Net-SNMP binaries and add the `bin` folder to the system `PATH`.

#### Step by Step

1. **Create and activate a virtual environment:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   For local testing, set `DJANGO_DEBUG=1` or provide a key in `DJANGO_SECRET_KEY`.

4. **Run migrations:**
   ```bash
   python manage.py migrate
   ```

5. **Create an administrator user:**
   ```bash
   python manage.py createsuperuser
   ```

6. **Start the development server:**
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```

---

## Automated Collection on the Server

For non-Docker deployments, configure a `cron` job to run collection every 3 hours:

```bash
0 */3 * * * cd /path/to/project && /path/to/project/venv/bin/python manage.py coletar_toner >> /var/log/toner_coleta.log 2>&1
```

Or run an ad-hoc collection anytime from the terminal:
```bash
python manage.py coletar_toner
```

---

## Demo Mode

To evaluate the system without physical printers on the network, use the sample dataset:

```bash
# Populate the database with simulated printers and history
python manage.py popular_demo

# Run in demo mode
TONER_DEMO=1 python manage.py runserver
```

---

## Running Automated Tests

The test suite validates:
- Encryption and decryption of SNMP credentials
- Parameter building and execution for SNMPv1, SNMPv2c, and SNMPv3
- Printer MIB OID parsing and Brother supply rules
- Parallel collection, error handling, and connection failures
- Alert level classification, remaining days estimation, and inventory deduction
- TV Mode panel rendering (`/tv/`), alert ordering, and JSON payload (`/tv/dados/`)

Run the test suite:
```bash
DJANGO_DEBUG=1 python manage.py test toner --verbosity=2
```

---

## Configuration and Environment Variables (.env)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `DJANGO_DEBUG` | `0` | Debug mode (`0` for production, `1` for dev) |
| `DJANGO_SECRET_KEY` | *(Required in production)* | Unique application cryptographic key |
| `DJANGO_ALLOWED_HOSTS` | *(Required in production)* | Comma-separated list of allowed domains/IPs |
| `DJANGO_DB_PATH` | `db.sqlite3` | SQLite file path (or Docker volume) |
| `TONER_DEMO` | `0` | If `1`, simulates data without querying the network |
| `TONER_LIMITE_ALERTA` | `15` | Minimum percentage that triggers critical level and alerts |
| `TONER_SALTO_TROCA` | `30` | Percentage jump threshold to record an automatic replacement |
| `SNMP_ENCRYPTION_KEY` | *(Derived from SECRET_KEY)* | 32-byte base64 Fernet key for SNMP credentials |
| `COLETA_INTERVALO_SEGUNDOS` | `10800` | Docker daemon polling interval (10800s = 3 hours) |

---

## GitHub Repository Setup

When publishing the repository on GitHub:

1. **Description and Topics:**
   - On the repository main page, click the gear icon next to **About** (top right).
   - **Description:** `Corporate Django system for monitoring and managing printer toner levels via SNMP with Docker and SNMPv3 support.`
   - **Topics:** add tags: `django`, `python`, `snmp`, `snmpv3`, `printer-management`, `toner-monitoring`, `docker`, `devops`.
2. **License:** The MIT `LICENSE` file is included in the project root.
3. **Continuous Integration:** `.github/workflows/django.yml` automatically runs tests on every push or pull request to `main`.

---

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for more information.
