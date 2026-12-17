# React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```

You can also install [eslint-plugin-react-x](https://npmx.dev/package/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://npmx.dev/package/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])

```
# CommuteCircle

CommuteCircle is a verified workplace ride-sharing MVP implemented as a React/TypeScript frontend and a modular FastAPI backend.

## Features

- User registration and JWT login
- Phone-first signup with India +91 mobile number and SMS OTP; email is optional
- Commuter profiles and workplace selection
- Workplace verification submission and administrator review
- Vehicle management
- Two-wheeler (2 seats) and four-wheeler (4, 6, or 7 seats) driver registration
- Private driving licence uploads with administrator approval
- Individual and weekday recurring ride offers
- Route and ±30-minute departure-time ride matching
- Selectable pickup and destination suggestions for Delhi, Noida, Gurugram, Faridabad, and Ghaziabad
- Atomic booking requests and confirmed-seat reservation
- Booking accept/reject/cancel and ride cancellation workflows
- Upcoming rides and booking dashboard
- Approximate pickup location privacy until confirmation

## Architecture

The backend is a modular FastAPI monolith. SQLAlchemy models implement the core User, Workplace, Verification, Vehicle, Ride, RecurrenceRule, and Booking domain classes. SQLite is used by default for local development; PostgreSQL is configured through `docker-compose.yml` and `DATABASE_URL`.

## Local development

Frontend:

```powershell
npm install
npm run dev
```

Backend:

```powershell
py -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
py -m uvicorn backend.app.main:app --reload --port 8000
```

Run both with:

```powershell
npm run dev:full
```

The development app is available at `http://localhost:5173`.

Signup uses a 10-digit Indian mobile number with the +91 country code and requires SMS OTP verification before account creation. Passwords must be at least 8 characters and include an uppercase letter, a lowercase letter, and a special character. Email is optional; email OTP verification is also optional when an email is provided. In local development, the API returns the OTP on-screen for easy testing. Configure Twilio to send SMS codes outside development and SMTP to send email codes.

The backend loads `.env` automatically from the repository root. To send real signup SMS, set `SMS_PROVIDER=twilio`, `TWILIO_ACCOUNT_SID`, and `TWILIO_FROM_NUMBER` in your local `.env`. For authentication, provide either `TWILIO_AUTH_TOKEN` or both `TWILIO_API_KEY_SID` and `TWILIO_API_KEY_SECRET`; API-key authentication still requires the Account SID. For a Twilio trial account, the destination phone may need to be verified in Twilio first. Restart the API after changing `.env`. Keep `.env` private and never commit or share credentials. Set the SMTP variables to enable optional email OTP. Never use the example JWT secret in production.

Driver onboarding: register the vehicle, upload a driving licence (PDF/JPG/PNG, maximum 5 MB), and wait for an administrator to approve it. Licence files are stored privately and are only served to authenticated administrators.

## Docker

```powershell
docker compose up --build
```

The API is available at `http://localhost:8000/docs` and PostgreSQL at port `5432`.

## Seed administrator

The backend seeds one administrator account:

- Email: `admin@commutecircle.local`
- Password: `Admin123!`

Change or remove this account before production use.

## Testing

```powershell
py -m pytest backend/tests
npm run build
npm run lint
```

## MVP business defaults

- Only workplace-verified users can offer or request rides.
- Drivers accept or reject booking requests.
- A ride match uses text route matching and a configurable 30-minute departure tolerance.
- Pickup locations are approximate until a booking is accepted.
- Accepted bookings reserve seats; cancellation releases the seat.
- Recurring weekday schedules create separate ride occurrences.
