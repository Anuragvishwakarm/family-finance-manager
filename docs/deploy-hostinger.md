# Going live: GitHub, then a Hostinger VPS

This guide takes the app from your Windows PC to a real website with HTTPS,
for example `https://familyfinance.in`. Plan about one hour the first time.

**What you need**

* A GitHub account (free).
* A domain name (from Hostinger or anywhere else).
* A **Hostinger VPS**. Shared or "Web" hosting cannot run Docker, so it will
  not work. Pick a VPS with **at least 2 CPU cores and 8 GB RAM (KVM 2 or
  bigger)** and the operating system template **"Ubuntu 24.04 with Docker"**.
  Choose the data centre closest to your users (India, if offered).
* An email mailbox for sending emails, e.g. `no-reply@yourdomain` (Hostinger
  Email, or any SMTP service).

---

## Part 1: Put the code on GitHub (on your Windows PC)

The secrets in your `.env` file must **never** go to GitHub. The file
`.gitignore` already keeps `.env` out; step 4 below lets you double-check.

1. Install **Git for Windows** from https://git-scm.com/download/win (keep the
   default options).
2. On https://github.com click **New repository**:
   * Name: `family-finance-manager`
   * Choose **Private**
   * Do **not** add a README, .gitignore or licence (the code has them).
   * Click **Create repository**.
3. Open **PowerShell** in your `family-finance-manager` folder
   (in File Explorer: click the address bar, type `powershell`, press Enter).
4. Run these one by one:

   ```powershell
   git init
   git add .
   git status
   ```

   Read the list `git status` prints. **If you see `.env` (without
   `.example`) in it, stop** and run `git rm --cached .env`. Files ending in
   `.env.example` and `.env.production.example` are fine: they hold no secrets.

5. Save and upload (replace `YOUR-GITHUB-NAME`):

   ```powershell
   git config --global user.name "Your Name"
   git config --global user.email "you@example.com"
   git commit -m "Family Finance Manager"
   git branch -M main
   git remote add origin https://github.com/YOUR-GITHUB-NAME/family-finance-manager.git
   git push -u origin main
   ```

   A browser window asks you to sign in to GitHub the first time.

6. On GitHub, open the **Actions** tab: the automatic tests (CI) run on every
   push. A green tick means everything passed.

**Later changes:** after you replace files with a new download, run
`git add .`, `git commit -m "what changed"` and `git push`.

---

## Part 2: Point your domain at the server

1. In Hostinger **hPanel → VPS**, copy your server's **IP address**.
2. In your domain's **DNS settings**, add two records:

   | Type | Name | Points to |
   | --- | --- | --- |
   | A | `@` | your VPS IP |
   | A | `www` | your VPS IP |

   Delete any older A records for `@` and `www`. It can take from a few
   minutes to a few hours to work everywhere.

---

## Part 3: Set up the server (once)

1. In hPanel → VPS, set a **root password** if you haven't yet.
2. From PowerShell on your PC, log in to the server (replace the IP):

   ```powershell
   ssh root@123.45.67.89
   ```

   Type `yes` the first time, then the root password. Everything below runs
   **on the server**.
3. Check Docker is there (the Docker template installs it):

   ```bash
   docker --version && docker compose version
   ```

   If not found, install it: `curl -fsSL https://get.docker.com | sh`
4. Turn on the firewall (only SSH and the website are open):

   ```bash
   ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable
   ```

5. Download the code. The repository is private, so GitHub needs a token:
   on GitHub go to **Settings → Developer settings → Personal access tokens →
   Fine-grained tokens → Generate new token**, give it access to **only**
   `family-finance-manager` with **Contents: Read-only**, and copy it.

   ```bash
   cd /opt
   git clone https://github.com/YOUR-GITHUB-NAME/family-finance-manager.git
   cd family-finance-manager
   ```

   Username: your GitHub name. Password: **paste the token**.

6. Create the settings file and fill it in:

   ```bash
   cp .env.production.example .env
   openssl rand -base64 48 | tr -d '/+=' | cut -c1-48   # run 5 times, one value per secret
   nano .env
   ```

   * `DOMAIN`, `DJANGO_ALLOWED_HOSTS`, `FRONTEND_URL`, `CSRF_TRUSTED_ORIGINS`,
     `CORS_ALLOWED_ORIGINS`: your real domain.
   * `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, `POSTGRES_PASSWORD`,
     `FFM_OWNER_PASSWORD`, `FFM_APP_PASSWORD`: five **different** random values.
   * The `EMAIL_*` lines: your mailbox and its password.
   * `PAYMENT_*` and `GRIEVANCE_OFFICER_*`: your details.

   In nano: **Ctrl+O**, Enter to save, **Ctrl+X** to close.
   Keep a copy of this `.env` somewhere safe (a password manager). Without it,
   the backups can't be restored.

7. Start everything (the first build takes 5 to 10 minutes):

   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml ps
   ```

   Every service should say `Up` (`migrate` says `Exited (0)`: that's
   correct, it runs once and stops).

8. Create your Super Admin account:

   ```bash
   docker compose -f docker-compose.prod.yml exec api python manage.py createsuperuser
   ```

9. Open `https://your-domain`. The padlock (HTTPS) appears by itself: Caddy
   gets a free certificate from Let's Encrypt in the first minute. Then open
   `https://your-domain/admin-console` and set up the 6-digit code.

---

## Updating to a new version

On your PC: push the new code to GitHub (Part 1, "Later changes"). Then on the server:

```bash
cd /opt/family-finance-manager
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

Database changes (migrations) run by themselves. The site is down for
about a minute while the new version starts.

---

## Backups

* A copy of the database is saved **every day**, and the last **14 days** are
  kept (inside the server, in the `backups` volume).
* See them:

  ```bash
  docker compose -f docker-compose.prod.yml exec backup ls -lh /backups
  ```

* **Also keep copies off the server.** Turn on Hostinger's weekly VPS backup in
  hPanel, and now and then download the latest file to your PC:

  ```bash
  docker compose -f docker-compose.prod.yml cp backup:/backups ./backups-copy
  ```
  ```powershell
  scp -r root@123.45.67.89:/opt/family-finance-manager/backups-copy .
  ```

* **Restore** (replaces ALL current data with the backup, so be careful).
  Replace the file name with the one you want from the list above:

  ```bash
  docker compose -f docker-compose.prod.yml stop api worker beat web
  docker compose -f docker-compose.prod.yml exec backup sh -c '
    psql -h db -U postgres -d postgres -c "DROP DATABASE ffm WITH (FORCE);" -c "CREATE DATABASE ffm OWNER ffm_owner;" &&
    gunzip -c /backups/ffm_2026-12-19_0300.sql.gz | psql -h db -U postgres -d ffm -v ON_ERROR_STOP=0'
  docker compose -f docker-compose.prod.yml up -d
  ```

---

## When something goes wrong

| Problem | What to check |
| --- | --- |
| Site doesn't open | `docker compose -f docker-compose.prod.yml ps`: is everything `Up`? Has the DNS record had time to work (`ping your-domain` shows your VPS IP)? |
| No padlock / certificate error | `docker compose -f docker-compose.prod.yml logs caddy`. Ports 80 and 443 must be open and the domain must point to this server. |
| "Bad Request (400)" | Your domain is missing from `DJANGO_ALLOWED_HOSTS` in `.env`. Fix it, then `docker compose -f docker-compose.prod.yml up -d`. |
| Verification emails don't arrive | `docker compose -f docker-compose.prod.yml logs worker`. Check the `EMAIL_*` values and the mailbox password. |
| See what the app is doing | `docker compose -f docker-compose.prod.yml logs -f api` (Ctrl+C to stop watching) |

---

## What runs on the server

| Service | Job |
| --- | --- |
| caddy | The only door to the internet (ports 80/443). HTTPS certificate, sends visitors to the website. |
| web | The website (Next.js, production build). Passes `/api` calls to Django. |
| api | Django API (gunicorn). |
| worker, beat | Background jobs: emails, nightly reminders, big exports. |
| db | PostgreSQL. Not reachable from the internet. |
| redis | Job queue and cache. Not reachable from the internet. |
| backup | Daily database copy, 14 days kept. |

Everything restarts by itself after a crash or a server reboot.

---

## Option B: a server that already runs Nginx and other websites

Use this when ports 80/443 already belong to the server's own Nginx (for
example next to other apps managed by PM2). Your other sites are not touched.

* Family Finance listens only on `127.0.0.1:8090` (change with
  `FFM_LOCAL_PORT` in `.env`). Its database, Redis and backend stay inside
  Docker's private network and open no port on the server.
* Start it with **both** files (use the same two `-f` in every command):

  ```bash
  docker compose -f docker-compose.prod.yml -f docker-compose.nginx.yml up -d --build
  ```

* Add the Nginx site and the HTTPS certificate:

  ```bash
  sudo cp infra/nginx/family-finance.conf /etc/nginx/sites-available/family-finance
  sudo ln -s /etc/nginx/sites-available/family-finance /etc/nginx/sites-enabled/family-finance
  sudo nginx -t && sudo systemctl reload nginx
  sudo certbot --nginx -d finance.avtechworks.cloud
  ```

  Edit `server_name` in the file first if your domain is different.
  Certbot renews the certificate by itself.
* In `.env`, `DOMAIN` and `ACME_EMAIL` are still required but not used for
  HTTPS (Nginx does it).
