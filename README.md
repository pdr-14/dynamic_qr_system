<div align="center">

<img src="app/static/favicon.svg" width="72" height="72" alt="Dynamic QR logo" />

# Dynamic QR

**Dynamic QR codes and short links on your own server.**<br/>
One small Python app. One SQLite file. Zero lock-in.

[![License: MIT](https://img.shields.io/badge/license-MIT-18181b?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-18181b?style=flat-square&logo=python&logoColor=white)](#quick-start)
[![FastAPI](https://img.shields.io/badge/FastAPI-18181b?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Vue 3](https://img.shields.io/badge/Vue_3-18181b?style=flat-square&logo=vuedotjs&logoColor=white)](https://vuejs.org)
[![SQLite](https://img.shields.io/badge/SQLite-18181b?style=flat-square&logo=sqlite&logoColor=white)](https://sqlite.org)

[Features](#features) · [Quick start](#quick-start) · [Deploy](#deploy) · [Configuration](#configuration) · [API](#api)

<br/>

![QR codes dashboard](docs/screenshots/qr-codes-dark.png)

</div>

<br/>

## Why

Print a QR code once and change where it points whenever you like. No subscriptions, no per-scan limits, and no third party between you and your visitors.

| | |
| --- | --- |
| **Tiny** | FastAPI, SQLite and a prebuilt Vue UI. No Redis, no Postgres, no Node on the server. |
| **Private** | No cookies, no third-party scripts, no visitor IPs stored by default. |
| **Portable** | Docker, VPS, Render, Railway, or plain cPanel shared hosting over SFTP. |
| **Yours** | All data lives in a single folder you can copy and back up. |

## Features

<table>
<tr>
<td width="50%" valign="top">

### Dynamic QR codes
The code encodes a short link, so you can change the destination after printing. Or choose **Destination URL** to encode the final address directly (static, never touches your server).

### Short links
Custom or auto-generated slugs, one-click copy, and turn any short link into a QR code.

### Files: menus, flyers, price lists
Point a QR code or short link at an uploaded **PDF or image** instead of a website. The file is served at the short link itself; upload a new version and every printed code shows it.

### Tags and search
Tag codes and links (`menu`, `offers`, `events`), filter by tag with one click, and search across titles, tags, file names, slugs and URLs.

### Analytics
Total and per-day clicks, devices, operating systems, browsers and referrers. Bots and link-preview crawlers are filtered out.

</td>
<td width="50%" valign="top">

### QR designer
Live preview, with:
- Square, rounded or dot body; square, rounded or circle eyes
- Solid, linear or radial gradient colours, plus a separate eye colour
- Centre logo (error correction switches to H automatically)
- Custom or transparent background, six presets
- Scan warnings for low contrast or inverted colours
- Export **PNG** (up to 4096 px) or **SVG**

</td>
</tr>
</table>

- **Doesn't leak your server address.** Links use your public domain, the dashboard warns if codes would contain a raw IP or `localhost`, and responses don't advertise the server software.
- **Settings page.** Theme (system, light or dark), public address and admin password, all from the dashboard. Responsive down to phone width.
- **Pause** a link or QR code without deleting it.
- **REST API** with interactive docs at `/api/docs`.

<div align="center">

| Designer | Analytics |
| --- | --- |
| ![QR designer](docs/screenshots/designer-dark.png) | ![Analytics](docs/screenshots/analytics-dark.png) |
| **Short links (light theme)** | **Mobile** |
| ![Short links](docs/screenshots/short-links-light.png) | <img src="docs/screenshots/mobile-dark.png" width="260" alt="Mobile view" /> |

</div>

## Quick start

You need **Python 3.10+**. The frontend is already built and committed in `app/static`, so Node is only needed if you change the UI.

```bash
git clone https://github.com/pdr-14/dynamic_qr_system.git
cd dynamic_qr_system
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then edit ADMIN_PASSWORD
python main.py
```

Open <http://127.0.0.1:8000> and sign in with your `ADMIN_PASSWORD`.

If you don't set a password, one is generated on first start, printed in the log, and saved to `data/.admin_password`.

## Deploy

All data lives in `DATA_DIR` (default `./data`): the SQLite database, uploaded logos and generated secrets. **Whatever host you use, make sure that folder is on persistent storage and is backed up.**

Set `BASE_URL` to your public address (for example `https://go.example.com`) so that QR codes and short links use the right domain.

<details open>
<summary><b>🐳 Docker</b></summary>

```bash
ADMIN_PASSWORD=change-me BASE_URL=https://go.example.com docker compose up -d
```

Data is stored in `./data` next to `docker-compose.yml`. Or without compose:

```bash
docker build -t dynamic-qr .
docker run -d -p 8000:8000 -v $(pwd)/data:/data \
  -e ADMIN_PASSWORD=change-me -e BASE_URL=https://go.example.com dynamic-qr
```

</details>

<details>
<summary><b>🖥️ VPS (systemd + nginx)</b></summary>

```bash
sudo useradd --system --create-home --home-dir /opt/dynamic-qr dynamicqr
sudo -u dynamicqr git clone https://github.com/pdr-14/dynamic_qr_system.git /opt/dynamic-qr/app
cd /opt/dynamic-qr/app
sudo -u dynamicqr python3 -m venv .venv
sudo -u dynamicqr .venv/bin/pip install -r requirements.txt
sudo -u dynamicqr cp .env.example .env   # set ADMIN_PASSWORD and BASE_URL
```

`/etc/systemd/system/dynamic-qr.service`:

```ini
[Unit]
Description=Dynamic QR
After=network.target

[Service]
User=dynamicqr
WorkingDirectory=/opt/dynamic-qr/app
ExecStart=/opt/dynamic-qr/app/.venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now dynamic-qr
```

nginx site (add HTTPS with `certbot --nginx`):

```nginx
server {
    server_name go.example.com;
    client_max_body_size 25m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

The app listens on `127.0.0.1:8000` by default, so it is only reachable through nginx.

</details>

<details>
<summary><b>☁️ Render</b></summary>

1. Push this repo to GitHub.
2. In Render choose **New → Blueprint** and select the repo. [`render.yaml`](render.yaml) sets up the service, a 1 GB persistent disk at `/var/data`, and generates `ADMIN_PASSWORD` and `SECRET_KEY`.
3. Set `BASE_URL` to your Render URL or custom domain.
4. Find the generated password under the service's **Environment** tab.

Persistent disks need a paid instance. On the free plan the database is wiped on every deploy.

</details>

<details>
<summary><b>🚆 Railway</b></summary>

1. **New Project → Deploy from GitHub repo**. Railway builds the [`Dockerfile`](Dockerfile) automatically.
2. Add a **Volume** to the service, mounted at `/data`. Without it, data is lost on redeploy.
3. Add variables: `ADMIN_PASSWORD`, `BASE_URL` (your Railway domain or custom domain).
4. Under **Settings → Networking**, generate a domain.

</details>

<details>
<summary><b>📂 Shared hosting (cPanel / SFTP only)</b></summary>

Works on hosts that offer **"Setup Python App"** (Phusion Passenger), which is common on cPanel. You don't need SSH or Node.

1. In cPanel open **Setup Python App → Create Application**:
   - Python version: 3.10 or newer
   - Application root: `dynamic-qr` (a folder in your home directory)
   - Application URL: your domain or subdomain
   - Application startup file: `passenger_wsgi.py`
   - Application entry point: `application`
2. Upload the project files into the application root over SFTP. You can skip `frontend/`, `.venv/` and `data/`.
3. Back in **Setup Python App**, enter `requirements.txt` under "Configuration files" and click **Run Pip Install**.
4. Add environment variables: `ADMIN_PASSWORD`, `BASE_URL` (for example `https://go.example.com`).
5. Click **Restart**.

To update later, upload the changed files and click **Restart** again.

</details>

## Configuration

Set these as environment variables or in a `.env` file in the project root. Real environment variables take precedence.

| Variable | Default | Description |
| --- | --- | --- |
| `ADMIN_PASSWORD` | generated | Dashboard password. If unset, it is generated and saved to `DATA_DIR/.admin_password`. |
| `SECRET_KEY` | generated | Signs login tokens. If unset, it is generated and saved to `DATA_DIR/.secret_key`. |
| `BASE_URL` | from request | Public URL used in short links and QR codes. An address saved on the **Settings** page overrides it. |
| `DATA_DIR` | `./data` | Database, uploads and generated secrets. |
| `HOST` | `127.0.0.1` | Bind address. Use `0.0.0.0` in containers (the Dockerfile already does). |
| `PORT` | `8000` | Port to listen on. Render and Railway set this for you. |
| `STORE_IP` | `false` | Store the visitor IP with each click. |
| `TOKEN_TTL_HOURS` | `168` | How long a login stays valid. |
| `MAX_FILE_MB` | `20` | Largest PDF or image a link can serve. Raise `client_max_body_size` in nginx to match. |

### Changing the admin password

**From the dashboard (easiest):** open **Settings** (gear icon in the top bar), enter your current password and the new one (at least 8 characters). The new password is stored as a salted PBKDF2 hash in the database and from then on takes priority over `ADMIN_PASSWORD`.

**Locked out?** Run this on the server, then sign in with `ADMIN_PASSWORD` (or the generated password) again:

```bash
python main.py --reset-password
# Docker: docker compose exec dynamic-qr python main.py --reset-password
```

**From the server instead:** if you never changed it in the dashboard, change `ADMIN_PASSWORD` (or edit `data/.admin_password`) and restart.

Any password change signs out every other open session, because login tokens are signed with it.

### Keeping your server address private

What people see when they scan a code depends on what it contains:

| QR content | What the code contains | Editable after printing | Tracked | Reveals |
| --- | --- | --- | --- | --- |
| **Short link** (default) | `https://go.example.com/menu` | Yes | Yes | Your short-link domain |
| **Destination URL** | `https://example.com/menu` | No | No | Nothing about your server |

Pick this per QR code under **Design → QR content**. To keep the server's IP out of your codes:

1. **Set your public address to a domain** (for example `https://go.example.com`), either under **Settings → Public address** or with the `BASE_URL` variable. Without it, links use whatever address you opened the dashboard with, which might be `http://203.0.113.7:8000`. The dashboard shows a warning banner while that's the case.
2. **Optional: put the domain behind a proxy/CDN** such as Cloudflare (orange-cloud DNS). A domain always resolves to *some* IP; with a proxy that's the CDN's IP, not your VPS's.
3. The redirect itself only sends the visitor to the destination with a `302`. No server name, version or IP is included in the response.

### Backups

Everything is in `DATA_DIR`. To back up while the app is running:

```bash
sqlite3 data/app.db ".backup 'backup.db'"
```

Copy `data/uploads/` as well if you use logos.

## API

Interactive docs are at **`/api/docs`**. Get a token, then send it as a bearer token:

```bash
TOKEN=$(curl -s -X POST https://go.example.com/api/login \
  -H 'Content-Type: application/json' -d '{"password":"change-me"}' | jq -r .token)

# create a short link
curl -X POST https://go.example.com/api/links \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"target_url":"https://example.com","slug":"hello","kind":"link"}'

# download its QR code as SVG
curl -H "Authorization: Bearer $TOKEN" -o hello.svg https://go.example.com/api/links/1/qr.svg
```

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/login` | Exchange the password for a token |
| `POST` | `/api/password` | Change the admin password (returns a fresh token) |
| `GET` | `/api/overview` | Totals for the dashboard |
| `GET` | `/api/links?kind=qr\|link&q=&tag=` | List, search and filter by tag |
| `GET` | `/api/tags?kind=` | Tags in use, with counts |
| `POST` | `/api/links` | Create a QR code or short link |
| `GET` `PATCH` `DELETE` | `/api/links/{id}` | Read, update (destination URL or `file_id`, slug, title, tags, style, active) or delete |
| `GET` | `/api/links/{id}/stats?days=30` | Click analytics |
| `GET` | `/api/links/{id}/qr.png` / `.svg` | Download the QR code (`?size=` up to 4096). Contains the short link, or the destination if the style has `"encode": "direct"` |
| `POST` | `/api/qr/render` | Render a preview for any data and style |
| `POST` | `/api/uploads` | Upload a logo (PNG, JPEG, WebP, GIF, max 5 MB) |
| `POST` | `/api/files` | Upload a PDF or image for a link to serve; pass the returned `id` as `file_id` |
| `GET` | `/{slug}` | Public redirect (302), or the link's file |

## Development

```bash
# backend with auto-reload
uvicorn app.main:app --reload

# frontend dev server (proxies /api to :8000)
cd frontend
npm install
npm run dev
```

`npm run build` writes the production bundle into `app/static/`. Commit that folder, so hosts without Node can serve the UI.

**Stack:** FastAPI, SQLite (WAL mode), [segno](https://github.com/heuer/segno) and Pillow for QR rendering, Vue 3 and Vite. There are no other runtime services.

```
app/
  main.py      API routes, redirect handler, static files
  qr.py        QR renderer (PNG + SVG, shapes, gradients, logo)
  db.py        SQLite schema and migrations
  auth.py      single-admin token auth
  config.py    settings from env / .env
  static/      built frontend (generated)
frontend/      Vue 3 source
main.py        `python main.py` entry point
passenger_wsgi.py  entry point for cPanel / Passenger
```

## Contributing

Issues and pull requests are welcome. For bigger changes, please open an issue first to discuss the idea. If this project is useful to you, a ⭐ helps others find it.

## License

[MIT](LICENSE)
