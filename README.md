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
- Admin dashboard with pending approval counts, verification and licence review queues, and recent users
- One-off and recurring rides, seat reservation, and approximate pickup privacy until a booking is accepted
- Suggested pickup and destination locations across Delhi, Noida, Greater Noida, Gurugram, Faridabad, Ghaziabad, and nearby NCR towns

## Local development

```powershell
Copy-Item .env.example .env
py -m pip install -r backend/requirements.txt
npm install
npm run dev:full
```

The app is available at `http://localhost:5173`. Development OTPs are shown in the signup flow and printed to the local API console. No SMS is sent. The known demo administrator (`admin@commutecircle.local` / `Admin123!`) is created only when `APP_ENV=development` or `APP_ENV=test`; never use demo credentials outside a local environment.

## Production and staging configuration

Set `APP_ENV=production` (or `staging`) and provide:

- `JWT_SECRET`: a randomly generated secret with at least 32 characters
- `LICENSE_HASH_KEY`: an independent, stable secret of at least 32 characters; changing it prevents matching existing licence numbers
- `CORS_ORIGINS`: comma-separated, exact HTTPS origins for the deployed frontend
- A PostgreSQL `DATABASE_URL` and durable private storage for driving-licence files
- `ADMIN_BOOTSTRAP_EMAIL` and a unique password of at least 16 characters for the first administrator; remove the bootstrap password from the deployment environment after initial setup
- A real SMS OTP provider before enabling public phone signup; in-app OTP is intentionally unavailable outside development/test
- SMTP settings only if optional email verification is enabled

For Compose, copy `.env.example` to `.env`, replace all example values, and use a URL-safe random `POSTGRES_PASSWORD`. `docker compose up --build` runs the API as a non-root user, keeps PostgreSQL off the host network, waits for database health, and stores uploaded licences in a private named volume. Compose is a deployment starting point, not a substitute for an HTTPS reverse proxy, TLS certificates, centralized logs, database backups, edge rate limiting, and operational monitoring.

Browser sessions use an HttpOnly, SameSite=Strict cookie; production cookies require HTTPS. Unsafe cookie-authenticated requests are restricted to configured origins. API documentation is disabled in production/staging, and API responses include security/cache headers. Bearer authentication remains available for non-browser API clients. Phone numbers, vehicle registration plates, and hashed driving-licence numbers are protected by database uniqueness constraints; licence numbers are HMAC-hashed and never returned by the API.

The database applies additive schema updates at startup. Back up the database before upgrades and test migrations against a copy first. Existing duplicate phone numbers, vehicle registrations, licence hashes, or active ride bookings must be reviewed before unique indexes can be created; the app fails rather than silently deleting or merging accounts.

## Tests and checks

```powershell
py -m pytest backend/tests -q
npm run lint
npm run build
```

## Photo credits

The locally hosted commute photos are from [Unsplash](https://unsplash.com/license): auto-rickshaws near Rashtrapati Bhavan in New Delhi by Laurentiu Morariu, highway sedan and motorcycle photos from Unsplash, and evening drive photo from Unsplash. Images are stored locally in `public/images` so the app does not depend on external image hosts.

## Before a public launch

This repository is still an MVP. Configure and verify a production SMS provider, complete privacy/terms and data-retention policies for identity documents, arrange independent security testing, set up a tested backup/restore process, and deploy behind a rate-limiting HTTPS gateway. Do not collect real driving licences until those operational and legal controls are in place.
