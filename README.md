# CommuteCircle

CommuteCircle is a Delhi NCR workplace ride-sharing application built with React, TypeScript, FastAPI, and SQLAlchemy.

## What it does

- Phone-first account signup with India +91 numbers, password guidance, company selection from a list or by typing a name, and one-time verification
- Commuter profiles with optional profile photo, free-text company and workplace with suggestions, work-email verification with a one-time code, ride search, bookings, and dashboards
- Driver onboarding for two-wheelers and four-wheelers with suggested brand and model lists (or typed values), licence expiry, private driving-licence review, and vehicle registration checks
- Work-email verification: listed company domains are checked automatically; a company typed by hand goes to an administrator for review
- Free or paid rides (price per person), with in-app chat between the driver and commuter to agree on the price, pickup point, and drop point
- Phone numbers are shared between the driver and commuter only after the driver accepts a booking
- In-app notifications for new chat messages, booking requests and decisions, accepted rides, cancellations, published rides, and verification or licence reviews
- Admin dashboard with verification/licence analytics, searchable review queues, a searchable user directory, audit activity, and confirmation dialogs before decisions
- One-off and recurring rides, seat reservation, and approximate pickup privacy until a booking is accepted
- Modern UI: hero quick-search, ride filters/sorting, multi-step offer form, tabbed dashboard and profile, loading skeletons, empty states, and accessible confirmation dialogs
- Interactive ride map with approximate Delhi NCR positions (drawn locally, no external map tiles or tracking) and filters for route, date, time range, fare type, maximum price, seats, and vehicle type
- Saved searches and favourite routes for signed-in users
- Ratings and reviews after a ride has departed, with average rating shown on ride cards and the profile
- Booking history tab, cancellation policy, and a late-cancellation flag recorded on the booking and audit log
- Emergency/SOS panel in ride chats and accepted bookings: helpline buttons, safety guidance, optional location, and a safety alert record that notifies the ride partner
- Admin analytics: new users, rides, completed rides, bookings by status, frequent routes, reviews with average rating, and recent safety alerts
- Suggested pickup and destination locations across Delhi, Noida, Greater Noida, Gurugram, Faridabad, Ghaziabad, and nearby NCR towns

## Local development

```powershell
Copy-Item .env.example .env
py -m pip install -r backend/requirements.txt
npm install
npm run dev:full
```

The app is available at `http://localhost:5173`. Development OTPs are shown in the signup flow and printed to the local API console. No SMS is sent. The known demo administrator (`admin@commutecircle.local` / `Admin123!`) is created only when `APP_ENV=development` or `APP_ENV=test`; never use demo credentials outside a local environment.

## Security

- Passwords are stored with Argon2id. Existing PBKDF2 hashes still verify and are upgraded to Argon2id on the next successful sign-in.
- Sign-in is rate limited per identifier and IP. After `LOGIN_MAX_ATTEMPTS` failures the identifier is locked for `LOGIN_LOCKOUT_SECONDS`.
- All `/api` routes have a per-IP sliding-window rate limit: `API_RATE_LIMIT_PER_MINUTE` (default 300) for general routes and `AUTH_RATE_LIMIT_PER_MINUTE` (default 60) for `/api/auth/*`. `/api/health` is exempt. These counters are in process memory, so multi-worker or multi-host deployments should also limit at the edge proxy.
- Every token has a server-side session record (`jti`). Logout revokes that session, expired sessions are rejected, and token lifetime follows `SESSION_MAX_AGE_HOURS`.
- Cookie-authenticated unsafe requests must send an allowed `Origin` or `Referer`, or the `X-Requested-With: XMLHttpRequest` header that the frontend adds. Cross-origin requests are rejected.
- Uploads check declared type, size, and file signatures (PDF end marker, JPEG end marker, PNG header). Files are stored with random names in a private directory, served only to the owner or an administrator, and returned with `no-store` and sandbox headers.
- Access checks run on every protected endpoint: bookings are driver/passenger only, chat is participant only, notifications are owner only, and admin routes require the admin role.
- API responses include security headers and a restrictive Content Security Policy. The frontend has its own CSP meta tag.
- Important events (sign-ins, failed sign-ins, logout, profile/vehicle/licence changes, bookings, ride publish/cancel, admin decisions and licence views) are written to the `audit_logs` table without secrets or full tokens.
- Production requires explicit secrets, HTTPS origins, and PostgreSQL; demo credentials are created only in development/test.

## Database migrations

The app applies additive, idempotent schema updates at startup for compatibility with existing development databases. Alembic migrations live in `backend/migrations`:

```powershell
python -m alembic upgrade head      # new database
python -m alembic stamp head        # existing database created by the app
python -m alembic revision --autogenerate -m "describe change"
```

The baseline revision creates all tables, indexes, and partial unique constraints. Indexes cover ride search (`status`, `departure_time`), driver schedules, booking status, chat history, notifications, verification queues, and audit logs. Revision `0002` adds ride reviews, saved searches, favourite routes, emergency events, and the cancellation columns on bookings. Existing development databases get the same additions from the startup schema check.

## Production and staging configuration

Set `APP_ENV=production` (or `staging`) and provide:

- `JWT_SECRET`: a randomly generated secret with at least 32 characters
- `LICENSE_HASH_KEY`: an independent, stable secret of at least 32 characters; changing it prevents matching existing licence numbers
- `CORS_ORIGINS`: comma-separated, exact HTTPS origins for the deployed frontend
- A PostgreSQL `DATABASE_URL` and durable private storage for driving-licence files
- `ADMIN_BOOTSTRAP_EMAIL` and a unique password of at least 16 characters for the first administrator; remove the bootstrap password from the deployment environment after initial setup
- A real SMS OTP provider before enabling public phone signup; in-app OTP is intentionally unavailable outside development/test
- SMTP settings only if optional email verification is enabled
- Optional tuning: `LOGIN_MAX_ATTEMPTS` (default 5), `LOGIN_LOCKOUT_SECONDS` (default 900), `SESSION_MAX_AGE_HOURS` (default 12), `LOG_LEVEL` (default `INFO`), `WEB_PORT` (Compose frontend port, default 8080), `API_RATE_LIMIT_PER_MINUTE` (default 300), `AUTH_RATE_LIMIT_PER_MINUTE` (default 60), `CANCEL_FREE_WINDOW_MINUTES` (default 60)

For Compose, copy `.env.example` to `.env`, replace all example values, and use a URL-safe random `POSTGRES_PASSWORD`. `docker compose up --build` starts three services: `db` (PostgreSQL, not published to the host), `api` (FastAPI, runs as a non-root user, waits for database health), and `web` (Nginx serving the built frontend on `WEB_PORT`, default 8080, and forwarding `/api/` to the API). Uploaded licences are stored in a private named volume. Compose is a deployment starting point, not a substitute for an HTTPS reverse proxy, TLS certificates, centralized logs, database backups, edge rate limiting, and operational monitoring. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for deployment, backup, restore, and monitoring steps.

Browser sessions use an HttpOnly, SameSite=Strict cookie; production cookies require HTTPS. Unsafe cookie-authenticated requests are restricted to configured origins. API documentation is disabled in production/staging, and API responses include security/cache headers. Bearer authentication remains available for non-browser API clients. Phone numbers, vehicle registration plates, and hashed driving-licence numbers are protected by database uniqueness constraints; licence numbers are HMAC-hashed and never returned by the API.

The database applies additive schema updates at startup. Back up the database before upgrades and test migrations against a copy first. Existing duplicate phone numbers, vehicle registrations, licence hashes, or active ride bookings must be reviewed before unique indexes can be created; the app fails rather than silently deleting or merging accounts.

## Tests and checks

```powershell
py -m pytest backend/tests -q
npm run lint
npm test
npm run build
```

GitHub Actions runs the same checks on every push and pull request (`.github/workflows/ci.yml`).

The backend tests cover OTP signup/login, password hashing and legacy hash upgrade, login lockout, session logout revocation, CSRF checks, upload signature validation, seat overbooking and concurrent seat updates, chat and phone sharing, admin decisions, audit logs, admin search, pagination for rides, chat, notifications and the dashboard, ride search filters, reviews and rating totals, saved searches and favourite routes, SOS alerts and admin analytics, the cancellation policy and late flag, and API rate limiting. The frontend tests cover the accessible confirmation dialog, chat date helpers, map coordinates, the interactive ride map, and the safety dialog.

## Photo credits

The locally hosted commute photos are from [Unsplash](https://unsplash.com/license): auto-rickshaws near Rashtrapati Bhavan in New Delhi by Laurentiu Morariu, highway sedan and motorcycle photos from Unsplash, and evening drive photo from Unsplash. Images are stored locally in `public/images` so the app does not depend on external image hosts.

## Before a public launch

This repository is still an MVP. Configure and verify a production SMS provider, complete privacy/terms and data-retention policies for identity documents, arrange independent security testing, set up a tested backup/restore process, and deploy behind a rate-limiting HTTPS gateway. Do not collect real driving licences until those operational and legal controls are in place.
