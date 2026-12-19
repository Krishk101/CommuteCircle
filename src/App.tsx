import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

type Page = "home" | "find" | "offer" | "dashboard" | "profile" | "admin";
type User = {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  phone_verified: boolean;
  email_verified: boolean;
  is_verified: boolean;
  driver_license_status?: string;
  role: string;
};
type Ride = {
  id: number;
  driver_name: string;
  origin: string;
  destination: string;
  departure_time: string;
  available_seats: number;
  pickup_location: string;
  status: string;
};
type NoticeTone = "success" | "error" | "info";
type MessageHandler = (value: string, tone?: NoticeTone) => void;

const tokenKey = "commutecircle_token";
const localDateTimeMin = () => {
  const date = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000);
  return date.toISOString().slice(0, 16);
};
const locationGroups = [
  { city: "Delhi", places: ["Delhi", "Connaught Place (CP)", "Karol Bagh", "Dwarka", "Rohini", "Saket", "Nehru Place", "Kashmere Gate", "New Delhi Railway Station", "IGI Airport"] },
  { city: "Noida", places: ["Noida", "Sector 18", "Sector 62", "Sector 63", "Sector 125", "Sector 132", "Sector 137", "Botanical Garden Metro", "Noida City Centre"] },
  { city: "Gurugram", places: ["Gurugram", "Cyber City", "Udyog Vihar", "Golf Course Road", "Sohna Road", "MG Road", "Sector 29", "Millennium City Centre", "IFFCO Chowk"] },
  { city: "Faridabad", places: ["Faridabad", "Neelam Chowk Ajronda", "Badarpur Border", "Sector 15", "Sector 16", "Sector 37", "Ballabgarh", "Old Faridabad"] },
  { city: "Ghaziabad", places: ["Ghaziabad", "Indirapuram", "Vaishali", "Kaushambi", "Raj Nagar Extension", "Ghaziabad Junction", "Mohan Nagar", "Sahibabad"] },
];

async function api(path: string, options: RequestInit = {}) {
  const token = localStorage.getItem(tokenKey);
  const isFormData = options.body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: {
        ...(!isFormData ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    });
  } catch (error) {
    throw new Error("Cannot reach the CommuteCircle server. Check your connection and try again.", { cause: error });
  }
  const body = await response.json().catch(() => {
    if (response.ok) throw new Error("The server returned an unreadable response. Please try again.");
    return {};
  });
  if (!response.ok) {
    const detail = Array.isArray(body.detail)
      ? body.detail.map((item: { msg?: string }) => item.msg).filter(Boolean).join("; ")
      : body.detail;
    const message = typeof detail === "string"
      ? detail
      : response.status >= 500
        ? "The CommuteCircle API is unavailable. Start the backend with `npm run dev:api` and try again."
        : "We could not complete that request. Check the details and try again.";
    throw new Error(message);
  }
  return body;
}

function App() {
  const [page, setPage] = useState<Page>("home");
  const [user, setUser] = useState<User | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [otpChallenge, setOtpChallenge] = useState<{ challenge_id: number; dev_code?: string } | null>(null);
  const [signupName, setSignupName] = useState("");
  const [signupPhone, setSignupPhone] = useState("");
  const [signupEmail, setSignupEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [signupCode, setSignupCode] = useState("");
  const [verifiedSignupPhone, setVerifiedSignupPhone] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [notice, setNotice] = useState<{ text: string; tone: NoticeTone } | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const setMessage = useCallback((text: string, tone: NoticeTone = "success") => {
    setNotice({ text, tone });
  }, []);
  const validSignupPhone = /^[6-9]\d{9}$/.test(signupPhone);
  const validSignupPassword = /^(?=.*[a-z])(?=.*[A-Z])(?=.*[^A-Za-z0-9]).{8,128}$/.test(authPassword);
  const validSignupEmail = !signupEmail || /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(signupEmail);
  const signupReady = signupName.trim().length >= 2 && validSignupPhone && validSignupPassword
    && validSignupEmail && verifiedSignupPhone === signupPhone;

  useEffect(() => {
    if (localStorage.getItem(tokenKey)) {
      api("/auth/me").then(setUser).catch(() => {
        localStorage.removeItem(tokenKey);
        setMessage("Your session expired. Please sign in again.", "info");
      });
    }
  }, [setMessage]);

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setAuthError("");
    setAuthLoading(true);
    try {
      const body = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          identifier: form.get("identifier"),
          password: form.get("password"),
        }),
      });
      localStorage.setItem(tokenKey, body.access_token);
      setUser(body.user);
      setAuthOpen(false);
      setMessage("Signed in.");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Authentication failed");
    } finally {
      setAuthLoading(false);
    }
  }

  async function sendSignupCode() {
    if (!validSignupPhone) return;
    setAuthError("");
    setAuthLoading(true);
    try {
      const body = await api("/auth/signup-otp", {
        method: "POST",
        body: JSON.stringify({ phone: signupPhone }),
      });
      setOtpChallenge(body);
      setSignupCode("");
      setVerifiedSignupPhone("");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not send verification code");
    } finally {
      setAuthLoading(false);
    }
  }

  async function verifySignup() {
    if (!otpChallenge) return;
    setAuthError("");
    setAuthLoading(true);
    try {
      await api("/auth/verify-phone", {
        method: "POST",
        body: JSON.stringify({ challenge_id: otpChallenge.challenge_id, code: signupCode }),
      });
      setVerifiedSignupPhone(signupPhone);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Phone verification failed");
    } finally {
      setAuthLoading(false);
    }
  }

  async function resendSignupCode() {
    if (!otpChallenge) return;
    setAuthError("");
    setAuthLoading(true);
    try {
      setOtpChallenge(await api("/auth/resend-phone", {
        method: "POST",
        body: JSON.stringify({ challenge_id: otpChallenge.challenge_id }),
      }));
      setSignupCode("");
      setVerifiedSignupPhone("");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not resend code");
    } finally {
      setAuthLoading(false);
    }
  }

  async function createAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!otpChallenge || !signupReady) return;
    setAuthError("");
    setAuthLoading(true);
    try {
      const body = await api("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          challenge_id: otpChallenge.challenge_id,
          name: signupName,
          email: signupEmail || null,
          phone: signupPhone,
          password: authPassword,
        }),
      });
      localStorage.setItem(tokenKey, body.access_token);
      setUser(body.user);
      setAuthOpen(false);
      setOtpChallenge(null);
      setSignupName("");
      setSignupPhone("");
      setSignupEmail("");
      setAuthPassword("");
      setSignupCode("");
      setVerifiedSignupPhone("");
      setMessage("Account created. Welcome to CommuteCircle.");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not create account");
    } finally {
      setAuthLoading(false);
    }
  }

  function resetSignup() {
    setOtpChallenge(null);
    setSignupName("");
    setSignupPhone("");
    setSignupEmail("");
    setAuthPassword("");
    setSignupCode("");
    setVerifiedSignupPhone("");
  }

  function openAuth(mode: "login" | "register") {
    resetSignup();
    setAuthMode(mode);
    setAuthError("");
    setAuthOpen(true);
  }

  function logout() {
    localStorage.removeItem(tokenKey);
    setUser(null);
    setPage("home");
    setMobileMenuOpen(false);
    setNotice(null);
  }

  function navigate(next: Page) {
    setMobileMenuOpen(false);
    if (!user && ["offer", "dashboard", "profile", "admin"].includes(next)) {
      setAuthMode("login");
      setAuthOpen(true);
      return;
    }
    setPage(next);
  }

  return (
    <div className="min-h-screen bg-[#f5f8f6] text-[#17241f]">
      <header className="sticky top-0 z-20 border-b border-[#e4ebe6] bg-white/95 backdrop-blur">
        <nav className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <button onClick={() => { setPage("home"); setMobileMenuOpen(false); }} className="brand-type flex items-center gap-2.5 text-xl font-extrabold tracking-tight">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-[#e6f5eb] text-sm font-black text-[#14764e]">C</span>
            <span>Commute<span className="text-[#16865d]">Circle</span></span>
          </button>
          <button type="button" aria-label={mobileMenuOpen ? "Close navigation" : "Open navigation"} aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen(!mobileMenuOpen)} className="grid h-10 w-10 place-items-center rounded-xl border border-[#dce6df] text-lg text-[#31443a] md:hidden">
            {mobileMenuOpen ? "×" : "☰"}
          </button>
          <div className={`${mobileMenuOpen ? "flex" : "hidden"} w-full flex-col items-stretch gap-1 border-t border-[#edf1ee] pt-3 text-sm font-semibold text-slate-600 md:flex md:w-auto md:flex-row md:items-center md:gap-1 md:border-0 md:pt-0`}>
            <button onClick={() => { setPage("home"); setMobileMenuOpen(false); }} className={`rounded-lg px-3 py-2 text-left hover:bg-[#f1f6f2] hover:text-[#14764e] md:text-center ${page === "home" ? "text-[#14764e]" : ""}`}>Home</button>
            <button onClick={() => navigate("find")} className={`rounded-lg px-3 py-2 text-left hover:bg-[#f1f6f2] hover:text-[#14764e] md:text-center ${page === "find" ? "text-[#14764e]" : ""}`}>Find a ride</button>
            <button onClick={() => navigate("offer")} className={`rounded-lg px-3 py-2 text-left hover:bg-[#f1f6f2] hover:text-[#14764e] md:text-center ${page === "offer" ? "text-[#14764e]" : ""}`}>Offer a ride</button>
            {user && <>
              <button onClick={() => navigate("dashboard")} className="rounded-lg px-3 py-2 text-left hover:bg-[#f1f6f2] hover:text-[#14764e] md:text-center">My rides</button>
              <button onClick={() => navigate("profile")} className="rounded-lg px-3 py-2 text-left hover:bg-[#f1f6f2] hover:text-[#14764e] md:text-center">Profile</button>
              {user.role === "admin" && <button onClick={() => navigate("admin")} className="rounded-lg px-3 py-2 text-left hover:bg-[#f1f6f2] hover:text-[#14764e] md:text-center">Admin</button>}
              <button onClick={logout} className="mt-1 rounded-xl border border-[#dce6df] px-4 py-2 text-left text-[#31443a] hover:bg-[#f1f6f2] md:ml-1 md:mt-0 md:text-center">Log out</button>
            </>}
            {!user && <button onClick={() => { openAuth("login"); setMobileMenuOpen(false); }} className="mt-1 rounded-xl bg-[#173b2b] px-5 py-2.5 text-white shadow-sm hover:bg-[#20513a] md:ml-2 md:mt-0">Sign in</button>}
          </div>
        </nav>
      </header>

      {notice && <div className="mx-auto mt-4 max-w-7xl px-4 sm:px-6">
        <div role={notice.tone === "error" ? "alert" : "status"} className={`flex items-start justify-between gap-4 rounded-xl border px-4 py-3 text-sm ${notice.tone === "error" ? "border-rose-200 bg-rose-50 text-rose-900" : notice.tone === "info" ? "border-sky-200 bg-sky-50 text-sky-900" : "border-[#cce8d6] bg-[#edfaf1] text-[#145b3b]"}`}>
          <span>{notice.text}</span><button aria-label="Dismiss message" onClick={() => setNotice(null)} className="shrink-0 rounded px-2 font-bold opacity-70 hover:opacity-100">×</button>
        </div>
      </div>}

      {page === "home" && <Home navigate={navigate} />}
      {page === "find" && <FindRide user={user} setMessage={setMessage} />}
      {page === "offer" && <OfferRide user={user} setMessage={setMessage} />}
      {page === "dashboard" && <Dashboard setMessage={setMessage} />}
      {page === "profile" && <Profile user={user} setUser={setUser} setMessage={setMessage} />}
      {page === "admin" && <Admin setMessage={setMessage} />}

      {authOpen && (
        <div className="fixed inset-0 z-50 grid items-start overflow-y-auto bg-slate-950/60 px-4 py-4 sm:place-items-center sm:py-8">
          <form onSubmit={authMode === "register" ? createAccount : authenticate} className="my-auto max-h-[calc(100dvh-2rem)] w-full max-w-md overflow-y-auto rounded-3xl bg-white p-6 shadow-2xl sm:p-8">
            <div className="mb-6 flex items-center justify-between">
              <div><p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-700">CommuteCircle</p><h2 className="mt-2 text-2xl font-bold">{authMode === "login" ? "Welcome back" : "Create your account"}</h2></div>
              <button type="button" onClick={() => { setAuthOpen(false); resetSignup(); }} className="text-slate-400">Close</button>
            </div>
            {authError && <p role="alert" className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{authError}</p>}
            {authMode === "register" && <>
              <label className="block text-sm font-semibold">Full name
                <input name="name" autoComplete="name" required minLength={2} value={signupName} onChange={(event) => setSignupName(event.target.value)} className="input mt-2" />
              </label>
              <label className="mt-4 block text-sm font-semibold">Mobile number
                <div className="input mt-2 flex items-center gap-3">
                  <span className="border-r border-slate-200 pr-3 text-slate-600">+91</span>
                  <input name="phone" type="tel" inputMode="numeric" autoComplete="tel-national" placeholder="10-digit mobile number" pattern="[6-9][0-9]{9}" maxLength={10} required value={signupPhone} onChange={(event) => {
                    const phone = event.target.value.replace(/\D/g, "").slice(0, 10);
                    setSignupPhone(phone);
                    if (phone !== signupPhone) {
                      setOtpChallenge(null);
                      setSignupCode("");
                      setVerifiedSignupPhone("");
                    }
                  }} className="min-w-0 flex-1 border-0 bg-transparent p-0 outline-none focus:ring-0" />
                </div>
                <span className="mt-1 block text-xs font-normal text-slate-500">Enter your 10-digit Indian mobile number. We’ll send a verification code by SMS.</span>
              </label>
              <button type="button" disabled={!validSignupPhone || authLoading || !!otpChallenge} onClick={sendSignupCode} className="mt-3 rounded-lg border border-emerald-700 px-4 py-2 text-sm font-semibold text-emerald-800 disabled:cursor-not-allowed disabled:opacity-50">
                {authLoading ? "Please wait..." : otpChallenge ? "OTP sent" : "Send OTP"}
              </button>
              {otpChallenge && <>
                {verifiedSignupPhone === signupPhone ? <p role="status" className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800">Mobile number verified</p> : <>
                  <p className="mt-3 text-sm text-slate-600">Enter the 6-digit code sent to +91 {signupPhone}. It expires in 5 minutes.</p>
                  {otpChallenge.dev_code && <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Local development code: <strong>{otpChallenge.dev_code}</strong></p>}
                  <div className="mt-3 flex gap-2">
                    <input name="signup-code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={signupCode} onChange={(event) => setSignupCode(event.target.value.replace(/\D/g, "").slice(0, 6))} placeholder="6-digit code" aria-label="SMS verification code" className="input min-w-0 text-center tracking-[0.3em]" />
                    <button type="button" disabled={signupCode.length !== 6 || authLoading} onClick={verifySignup} className="shrink-0 rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">
                      {authLoading ? "Verifying..." : "Verify OTP"}
                    </button>
                  </div>
                  <button type="button" disabled={authLoading} onClick={resendSignupCode} className="mt-3 text-sm font-semibold text-emerald-700 disabled:opacity-50">Resend OTP</button>
                </>}
              </>}
              <label className="mt-4 block text-sm font-semibold">Email address <span className="font-normal text-slate-500">(optional)</span>
                <input name="email" type="email" autoComplete="email" value={signupEmail} onChange={(event) => setSignupEmail(event.target.value)} className="input mt-2" />
                <span className="mt-1 block text-xs font-normal text-slate-500">You can add an email later. Email verification is optional.</span>
              </label>
            </>}
            {authMode === "login" && <label className="block text-sm font-semibold">Phone number or email<input name="identifier" autoComplete="username" required className="input mt-2" /></label>}
            <label className="mt-4 block text-sm font-semibold">Password
              <input name="password" type="password" autoComplete={authMode === "login" ? "current-password" : "new-password"} minLength={authMode === "login" ? 1 : 8} required value={authPassword} onChange={(event) => setAuthPassword(event.target.value)} className="input mt-2" />
              {authMode === "register" && <span className="mt-1 block text-xs font-normal text-slate-500">At least 8 characters, including uppercase, lowercase, and a special character.</span>}
            </label>
            <button disabled={authLoading || (authMode === "register" && !signupReady)} className="mt-6 w-full rounded-xl bg-emerald-600 px-4 py-3 font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">{authLoading ? "Please wait..." : authMode === "login" ? "Sign in" : "Create account"}</button>
            <button type="button" onClick={() => openAuth(authMode === "login" ? "register" : "login")} className="mt-4 w-full text-sm text-emerald-700">
              {authMode === "login" ? "New to CommuteCircle? Create an account" : "Already have an account? Sign in"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}

function Home({ navigate }: { navigate: (page: Page) => void }) {
  return (
    <main>
      <section className="hero-shell text-white">
        <div className="relative z-10 mx-auto grid max-w-7xl items-center gap-14 px-6 py-16 md:grid-cols-[1.05fr_0.95fr] md:py-24">
          <div className="max-w-2xl">
            <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.06] px-3.5 py-2 text-xs font-bold uppercase tracking-[0.16em] text-[#a6e5bb]"><span className="h-2 w-2 rounded-full bg-[#63d28f]" /> Commutes, made more human</p>
            <h1 className="mt-7 text-5xl font-extrabold leading-[1.08] tracking-[-0.045em] md:text-[4.3rem]">Your way to work,<br /><span className="text-[#8fe2ae]">together.</span></h1>
            <p className="mt-6 max-w-xl text-lg leading-8 text-[#d0ddd5]">Find trusted coworkers heading your way. Share the ride, split the journey, and make the daily commute feel a little lighter.</p>
            <div className="mt-9 flex flex-wrap gap-3">
              <button onClick={() => navigate("find")} className="rounded-xl bg-[#a4edbd] px-6 py-3.5 font-bold text-[#103b28] shadow-lg shadow-black/10 hover:bg-[#bcf4cd]">Find your ride <span aria-hidden="true">→</span></button>
              <button onClick={() => navigate("offer")} className="rounded-xl border border-white/25 bg-white/[0.04] px-6 py-3.5 font-bold text-white hover:bg-white/10">Offer a seat</button>
            </div>
            <div className="mt-10 flex flex-wrap items-center gap-x-6 gap-y-3 text-sm text-[#d0ddd5]">
              <span className="flex items-center gap-2"><span className="text-[#8fe2ae]">✓</span> Workplace verified</span>
              <span className="flex items-center gap-2"><span className="text-[#8fe2ae]">✓</span> Driver approved</span>
              <span className="flex items-center gap-2"><span className="text-[#8fe2ae]">✓</span> You choose your ride</span>
            </div>
          </div>
          <div className="route-card relative mx-auto w-full max-w-[440px] rounded-[1.75rem] bg-white p-5 text-[#17241f] md:mr-2">
            <div className="flex items-start justify-between gap-4">
              <div><p className="text-xs font-bold uppercase tracking-[0.14em] text-[#688075]">A better morning starts here</p><h2 className="mt-2 text-2xl font-extrabold">Your commute, connected.</h2></div>
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-[#e8f6ed] text-lg text-[#16865d]">↗</span>
            </div>
            <div className="mt-6 rounded-2xl bg-[#f4f8f5] p-4">
              <div className="flex items-center justify-between"><span className="text-sm font-bold">Morning commute</span><span className="rounded-full bg-[#e4f5ea] px-2.5 py-1 text-[11px] font-bold text-[#176943]">VERIFIED RIDERS</span></div>
              <div className="mt-5 grid grid-cols-[24px_1fr_auto] items-center gap-x-3 gap-y-4">
                <span className="z-10 mx-auto h-3 w-3 rounded-full border-[3px] border-[#178254] bg-white" />
                <div><p className="text-xs text-[#688075]">PICKUP</p><p className="mt-0.5 font-bold">North Park</p></div><span className="text-xs font-semibold text-[#688075]">8:10 AM</span>
                <span className="relative mx-auto h-8 w-px bg-[#a8c9b5]" />
                <div className="col-span-2 text-xs text-[#688075]">A few familiar faces, one shared route</div>
                <span className="z-10 mx-auto h-3 w-3 rounded-full bg-[#178254]" />
                <div><p className="text-xs text-[#688075]">DESTINATION</p><p className="mt-0.5 font-bold">Central Office</p></div><span className="text-xs font-semibold text-[#688075]">8:35 AM</span>
              </div>
            </div>
            <div className="mt-4 flex items-center justify-between rounded-2xl border border-[#e4ebe6] px-4 py-3.5">
              <div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-full bg-[#e9f2eb] text-sm font-bold text-[#286344]">AM</span><div><p className="text-sm font-bold">Alex M.</p><p className="text-xs text-[#688075]">Verified commuter · 4 seats</p></div></div>
              <span className="rounded-lg bg-[#edf7ef] px-3 py-2 text-xs font-bold text-[#176943]">View rides</span>
            </div>
            <p className="mt-4 text-center text-xs text-[#7b8c83]">Your workplace circle. Your everyday route.</p>
          </div>
        </div>
      </section>
      <section className="mx-auto max-w-7xl px-6 py-16 md:py-20">
        <div className="mx-auto max-w-xl text-center"><p className="text-xs font-bold uppercase tracking-[0.18em] text-[#16865d]">Why CommuteCircle</p><h2 className="mt-3 text-3xl font-extrabold tracking-tight md:text-4xl">A commute that works for you.</h2><p className="mt-3 leading-7 text-[#64766c]">Built around your workplace community, with trust and comfort at the centre.</p></div>
        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {[
            ["01", "People you can trust", "Workplace and driver verification help you ride with confidence."],
            ["02", "Routes that fit", "Find journeys going your way with flexible departure-time matching."],
            ["03", "Your ride, your call", "See the details, request a seat, and wait for driver approval."],
          ].map(([number, title, text]) =>
            <article key={title} className="soft-card rounded-2xl p-7"><span className="grid h-10 w-10 place-items-center rounded-xl bg-[#e9f6ee] text-xs font-extrabold text-[#16865d]">{number}</span><h3 className="mt-5 text-lg font-extrabold">{title}</h3><p className="mt-2 leading-6 text-[#64766c]">{text}</p></article>
          )}
        </div>
      </section>
      <footer className="border-t border-[#e4ebe6] bg-white"><div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 py-6 text-center text-sm text-[#64766c] sm:flex-row sm:px-6 sm:text-left"><span className="font-bold text-[#31443a]">CommuteCircle</span><span>Same route. Shared ride. Smarter commute.</span></div></footer>
    </main>
  );
}

function LocationInput({
  name,
  label,
  value,
  onChange,
  required = false,
}: {
  name: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const listId = `${name}-locations`;
  const matches = locationGroups.map((group) => ({
    ...group,
    places: group.places.filter((place) => !value || place.toLowerCase().includes(value.toLowerCase())),
  })).filter((group) => group.places.length > 0);

  return (
    <div className="relative">
      <label htmlFor={`${name}-input`} className="mb-2 block text-sm font-semibold text-[#31443a]">{label}</label>
      <input
        id={`${name}-input`}
        name={name}
        value={value}
        required={required}
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={listId}
        onFocus={() => setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
        }}
        onChange={(event) => onChange(event.target.value)}
        placeholder="Choose or type a place"
        className="input"
      />
      {open && <div id={listId} role="listbox" aria-label={`${label} places`} className="absolute inset-x-0 top-full z-30 mt-2 max-h-72 overflow-y-auto rounded-xl border border-[#dce6df] bg-white p-2 shadow-xl">
        {matches.length ? matches.map((group) => <div key={group.city}>
          <p className="px-3 pb-1 pt-2 text-[11px] font-bold uppercase tracking-wider text-[#819087]">{group.city}</p>
          {group.places.map((place) => <button
            key={place}
            type="button"
            role="option"
            aria-selected={value === place}
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => { onChange(place); setOpen(false); }}
            className="block w-full rounded-lg px-3 py-2 text-left text-sm text-[#31443a] hover:bg-[#eff7f1] hover:text-[#14764e]"
          >{place}</button>)}
        </div>) : <p className="px-3 py-3 text-sm text-[#64766c]">No suggested place found. Your typed location will be used.</p>}
      </div>}
    </div>
  );
}

function FindRide({ user, setMessage }: { user: User | null; setMessage: MessageHandler }) {
  const [rides, setRides] = useState<Ride[]>([]);
  const [requestedRideIds, setRequestedRideIds] = useState<number[]>([]);
  const [filters, setFilters] = useState({ origin: "", destination: "", departure_time: "" });
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    api("/rides").then(setRides).catch((error) => setMessage(error.message, "error")).finally(() => setLoading(false));
  }, [setMessage]);
  async function search(event: FormEvent) {
    event.preventDefault();
    if (filters.origin.trim().toLowerCase() === filters.destination.trim().toLowerCase()) {
      setMessage("Choose different pickup and destination places.", "error");
      return;
    }
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value) params.set(key, value); });
    setLoading(true);
    try {
      setRides(await api(`/rides?${params}`));
      setRequestedRideIds([]);
    } catch (error) { setMessage(error instanceof Error ? error.message : "Search failed", "error"); }
    finally { setLoading(false); }
  }
  async function book(id: number) {
    if (!user) { setMessage("Sign in and complete workplace verification before requesting a ride.", "info"); return; }
    try {
      await api(`/rides/${id}/book`, { method: "POST" });
      setRequestedRideIds((ids) => [...ids, id]);
      setMessage("Booking request submitted. The driver will review your request.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Booking failed", "error"); }
  }
  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 sm:py-12">
      <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#16865d]">Delhi NCR rides</p>
      <h1 className="mt-2 text-3xl font-extrabold tracking-tight sm:text-4xl">Find your ride</h1>
      <p className="mt-2 text-[#64766c]">Choose a popular Delhi NCR pickup and destination, or type another place.</p>
      <form onSubmit={search} className="mt-7 grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 md:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_auto]">
        <LocationInput name="origin" label="From" value={filters.origin} onChange={(origin) => setFilters({ ...filters, origin })} required />
        <LocationInput name="destination" label="To" value={filters.destination} onChange={(destination) => setFilters({ ...filters, destination })} required />
        <label className="text-sm font-semibold text-[#31443a]">Departure time<input className="input mt-2" type="datetime-local" min={localDateTimeMin()} value={filters.departure_time} onChange={(event) => setFilters({ ...filters, departure_time: event.target.value })} /></label>
        <button disabled={loading} className="self-end rounded-xl bg-[#173b2b] px-5 py-3 font-bold text-white hover:bg-[#20513a] disabled:opacity-60">{loading ? "Searching..." : "Search rides"}</button>
      </form>
      <div className="mt-7 grid gap-4 md:grid-cols-2">
        {rides.map((ride) => <article key={ride.id} className="rounded-2xl border border-slate-200 bg-white p-6">
          <div className="flex justify-between gap-4"><div><p className="text-lg font-bold">{ride.origin} → {ride.destination}</p><p className="mt-1 text-sm text-slate-500">With {ride.driver_name}</p></div><span className="rounded-full bg-emerald-50 px-3 py-1 text-sm font-bold text-emerald-700">{ride.available_seats} seats</span></div>
          <p className="mt-5 text-sm text-slate-600">{new Date(ride.departure_time).toLocaleString()}</p><p className="mt-1 text-sm text-slate-500">{ride.pickup_location}</p>
          <button disabled={requestedRideIds.includes(ride.id)} onClick={() => book(ride.id)} className="mt-5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">{requestedRideIds.includes(ride.id) ? "Request sent" : "Request booking"}</button>
        </article>)}
        {!loading && !rides.length && <p className="rounded-2xl border border-dashed border-[#cddbd1] bg-white/70 p-8 text-center text-[#64766c] md:col-span-2">No rides found for those places yet. Try a nearby sector or a different departure time.</p>}
      </div>
    </main>
  );
}

function OfferRide({ user, setMessage }: { user: User | null; setMessage: MessageHandler }) {
  const [vehicle, setVehicle] = useState<{ model: string; vehicle_type: string; capacity: number; license_status: string } | null>(null);
  const [vehicleType, setVehicleType] = useState("four_wheeler");
  const [vehicleCapacity, setVehicleCapacity] = useState(4);
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [recurrenceEnabled, setRecurrenceEnabled] = useState(false);
  useEffect(() => {
    api("/profile").then((data) => {
      if (data.vehicle) {
        setVehicle(data.vehicle);
        setVehicleType(data.vehicle.vehicle_type);
        setVehicleCapacity(data.vehicle.capacity);
      }
    }).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load your driver profile", "error"));
  }, [setMessage]);
  async function saveVehicle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const saved = await api("/profile/vehicle", {
        method: "PUT",
        body: JSON.stringify({
          model: form.get("model"),
          vehicle_type: vehicleType,
          capacity: vehicleCapacity,
        }),
      });
      setVehicle(saved);
      setMessage("Vehicle registered. Upload your driving licence for review.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not register vehicle", "error");
    }
  }
  async function uploadLicense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const result = await api("/profile/vehicle/license", { method: "POST", body: form });
      setVehicle((current) => current ? { ...current, license_status: result.status } : current);
      setMessage("Driving licence submitted for admin review.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not upload driving licence", "error");
    }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const recurrence = String(form.get("recurrence") || "");
    if (origin && origin.trim().toLowerCase() === destination.trim().toLowerCase()) {
      setMessage("Choose different pickup and destination places.", "error");
      return;
    }
    if (recurrence && !form.get("recurrence_end")) {
      setMessage("Choose an end date for your recurring ride.", "error");
      return;
    }
    try {
      await api("/rides", {
        method: "POST",
        body: JSON.stringify({
          origin: form.get("origin"),
          destination: form.get("destination"),
          departure_time: form.get("departure_time"),
          seats: Number(form.get("seats")),
          pickup_location: form.get("pickup_location"),
          recurrence_days: recurrence ? ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"] : [],
          recurrence_end: recurrence ? String(form.get("recurrence_end")) : null,
        }),
      });
      setMessage("Ride offer published.");
      formElement.reset();
      setOrigin("");
      setDestination("");
      setRecurrenceEnabled(false);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not publish ride", "error");
    }
  }
  return (
    <main className="mx-auto max-w-3xl px-6 py-12">
      <h1 className="text-4xl font-bold">Offer a Ride</h1>
      <p className="mt-3 text-slate-600">First set up your vehicle and submit your licence. You can publish rides after driver and workplace verification.</p>
      <div className="mt-7 rounded-2xl border border-slate-200 bg-white p-6">
        <h2 className="text-xl font-bold">1. Register your vehicle</h2>
        <form onSubmit={saveVehicle} className="mt-4 grid gap-4 md:grid-cols-3">
          <input name="model" required defaultValue={vehicle?.model || ""} placeholder="Make and model" className="input" />
          <select name="vehicle_type" value={vehicleType} onChange={(event) => {
            const nextType = event.target.value;
            setVehicleType(nextType);
            setVehicleCapacity(nextType === "two_wheeler" ? 2 : 4);
          }} className="input">
            <option value="two_wheeler">Two-wheeler</option>
            <option value="four_wheeler">Four-wheeler</option>
          </select>
          <select name="capacity" value={vehicleCapacity} onChange={(event) => setVehicleCapacity(Number(event.target.value))} className="input">
            {(vehicleType === "two_wheeler" ? [2] : [4, 6, 7]).map((seats) => <option key={seats} value={seats}>{seats} seats</option>)}
          </select>
          <button className="rounded-xl bg-slate-900 px-4 py-3 font-bold text-white md:col-span-3">Save vehicle details</button>
        </form>
        <p className="mt-3 text-xs text-slate-500">Allowed passenger capacity: 2 for a two-wheeler; 4, 6, or 7 for a four-wheeler.</p>
      </div>
      <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl font-bold">2. Upload driving licence</h2>
          {vehicle && <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-bold uppercase text-amber-800">{vehicle.license_status.replace("_", " ")}</span>}
        </div>
        {!vehicle && <p className="mt-3 text-sm text-slate-500">Save your vehicle details before uploading a licence.</p>}
        <form onSubmit={uploadLicense} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" required disabled={!vehicle} className="input" />
          <button disabled={!vehicle} className="shrink-0 rounded-xl bg-emerald-600 px-5 py-3 font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">Submit for review</button>
        </form>
        <p className="mt-3 text-xs text-slate-500">PDF, JPG, or PNG · up to 5 MB. Only administrators can view this document.</p>
      </div>
      {user && !user.is_verified && <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">Workplace verification is also required before you can publish rides. Complete this in your profile.</div>}
      <form onSubmit={submit} className="mt-7 space-y-5 rounded-2xl border border-slate-200 bg-white p-5 sm:p-7">
        <div className="grid gap-5 md:grid-cols-2">
          <LocationInput name="origin" label="From" value={origin} onChange={setOrigin} required />
          <LocationInput name="destination" label="To" value={destination} onChange={setDestination} required />
        </div>
        <div className="grid gap-5 md:grid-cols-2">
          <label className="text-sm font-semibold">Departure<input name="departure_time" type="datetime-local" min={localDateTimeMin()} required className="input mt-2" /></label>
          <label className="text-sm font-semibold">Available seats<input name="seats" type="number" min="1" max={vehicle?.capacity || 7} defaultValue={vehicle ? Math.min(3, vehicle.capacity) : 3} required className="input mt-2" /></label>
        </div>
        <label className="block text-sm font-semibold">Pickup location<input name="pickup_location" className="input mt-2" /></label>
        <label className="flex items-center gap-3 text-sm font-semibold"><input name="recurrence" type="checkbox" value="weekday" checked={recurrenceEnabled} onChange={(event) => setRecurrenceEnabled(event.target.checked)} /> Repeat on weekdays</label>
        <label className="block text-sm font-semibold">Recurrence end date<input name="recurrence_end" type="date" min={localDateTimeMin().slice(0, 10)} required={recurrenceEnabled} disabled={!recurrenceEnabled} className="input mt-2 disabled:bg-slate-100 disabled:text-slate-400" /></label>
        <button className="w-full rounded-xl bg-[#173b2b] px-5 py-3 font-bold text-white hover:bg-[#20513a]">Publish ride</button>
      </form>
    </main>
  );
}

type DashboardData = {
  offered_rides: Ride[];
  bookings: { id: number; status: string; ride: Ride }[];
  incoming_bookings: { id: number; status: string; passenger_name: string; ride: Ride }[];
};

function Dashboard({ setMessage }: { setMessage: MessageHandler }) {
  const [data, setData] = useState<DashboardData | null>(null);
  async function load() {
    try { setData(await api("/dashboard")); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not load dashboard", "error"); }
  }
  useEffect(() => {
    void api("/dashboard")
      .then(setData)
      .catch((error: unknown) => setMessage(error instanceof Error ? error.message : "Could not load dashboard", "error"));
  }, [setMessage]);
  async function action(path: string, success: string) {
    try { await api(path, { method: "POST" }); setMessage(success); load(); } catch (error) { setMessage(error instanceof Error ? error.message : "Action failed", "error"); }
  }
  return (
    <main className="mx-auto max-w-7xl px-6 py-12">
      <h1 className="text-4xl font-bold">My Rides</h1>
      {!data && <p role="status" className="mt-6 text-slate-500">Loading your rides...</p>}
      {data && <div className="mt-8 grid gap-8 lg:grid-cols-2">
        <section>
          <h2 className="mb-4 text-xl font-bold">Offered rides</h2>
          <div className="space-y-3">{data.offered_rides.map((ride) => <article key={ride.id} className="rounded-xl border border-slate-200 bg-white p-5">
            <p className="font-bold">{ride.origin} → {ride.destination}</p><p className="mt-2 text-sm text-slate-500">{ride.status} · {ride.available_seats} seats</p>
            {ride.status === "scheduled" && <button onClick={() => action(`/rides/${ride.id}/cancel`, "Ride cancelled")} className="mt-3 text-sm font-bold text-red-600">Cancel ride</button>}
          </article>)}
            {!data.offered_rides.length && <p className="rounded-xl border border-dashed border-[#cddbd1] p-5 text-sm text-[#64766c]">You have not offered any rides yet.</p>}
          </div>
        </section>
        <section>
          <h2 className="mb-4 text-xl font-bold">My bookings</h2>
          <div className="space-y-3">{data.bookings.map((booking) => <article key={booking.id} className="rounded-xl border border-slate-200 bg-white p-5">
            <p className="font-bold">{booking.ride.origin} → {booking.ride.destination}</p><p className="mt-2 text-sm text-slate-500">{booking.status}</p>
            {["requested", "accepted"].includes(booking.status) && <button onClick={() => action(`/bookings/${booking.id}/cancel`, "Booking cancelled")} className="mt-3 text-sm font-bold text-red-600">Cancel booking</button>}
          </article>)}
            {!data.bookings.length && <p className="rounded-xl border border-dashed border-[#cddbd1] p-5 text-sm text-[#64766c]">You have not requested a seat yet.</p>}
          </div>
        </section>
        <section className="lg:col-span-2">
          <h2 className="mb-4 text-xl font-bold">Incoming booking requests</h2>
          <div className="grid gap-3 md:grid-cols-2">{data.incoming_bookings.map((booking) => <article key={booking.id} className="rounded-xl border border-slate-200 bg-white p-5">
            <p className="font-bold">{booking.passenger_name}</p><p className="text-sm text-slate-500">{booking.ride.origin} → {booking.ride.destination} · {booking.status}</p>
            {booking.status === "requested" && <div className="mt-4 flex gap-3"><button onClick={() => action(`/bookings/${booking.id}/decision?accepted=true`, "Booking accepted")} className="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-bold text-white">Accept</button><button onClick={() => action(`/bookings/${booking.id}/decision?accepted=false`, "Booking rejected")} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-bold">Reject</button></div>}
          </article>)}
            {!data.incoming_bookings.length && <p className="rounded-xl border border-dashed border-[#cddbd1] p-5 text-sm text-[#64766c] md:col-span-2">New booking requests for your rides will show here.</p>}
          </div>
        </section>
      </div>}
    </main>
  );
}

function Profile({ user, setUser, setMessage }: { user: User | null; setUser: (user: User) => void; setMessage: MessageHandler }) {
  const [profile, setProfile] = useState<{
    profile: { preferred_time: string | null; phone: string | null; workplace_id: number | null } | null;
    vehicle: { model: string; vehicle_type: string; capacity: number; license_status: string; license_file_name: string | null } | null;
    verification_status: string;
  } | null>(null);
  const [workplaces, setWorkplaces] = useState<{ id: number; name: string }[]>([]);
  const [workplaceId, setWorkplaceId] = useState("");
  const [vehicleType, setVehicleType] = useState("four_wheeler");
  const [capacity, setCapacity] = useState(4);
  const [preferredTime, setPreferredTime] = useState("");
  const [emailChallenge, setEmailChallenge] = useState<{ challenge_id: number; dev_code?: string } | null>(null);
  useEffect(() => {
    api("/profile").then((data) => {
      setProfile(data);
      setWorkplaceId(data.profile?.workplace_id ? String(data.profile.workplace_id) : "");
      setPreferredTime(data.profile?.preferred_time || "");
      if (data.vehicle) {
        setVehicleType(data.vehicle.vehicle_type);
        setCapacity(data.vehicle.capacity);
      }
    }).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load your profile", "error"));
    api("/workplaces").then(setWorkplaces).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load workplaces", "error"));
  }, [setMessage]);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      await api("/profile", { method: "PUT", body: JSON.stringify({ workplace_id: Number(form.get("workplace_id")) || null, preferred_time: form.get("preferred_time") }) });
      setProfile((current) => current ? { ...current, profile: { ...current.profile, workplace_id: Number(form.get("workplace_id")) || null, preferred_time: String(form.get("preferred_time") || ""), phone: current.profile?.phone || null } } : current);
      setPreferredTime(String(form.get("preferred_time") || ""));
      setMessage("Profile updated.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not update profile", "error"); }
  }
  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try { await api("/verification", { method: "POST", body: JSON.stringify({ method: "workplace_email", evidence: form.get("evidence") }) }); setMessage("Verification request submitted."); } catch (error) { setMessage(error instanceof Error ? error.message : "Could not submit verification", "error"); }
  }
  async function vehicle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    try {
      const saved = await api("/profile/vehicle", { method: "PUT", body: JSON.stringify({ model: form.get("model"), vehicle_type: form.get("vehicle_type"), capacity: Number(form.get("capacity")) }) });
      setProfile((current) => ({
        profile: current?.profile || null,
        verification_status: current?.verification_status || "not_submitted",
        vehicle: { ...saved, license_file_name: current?.vehicle?.license_file_name || null },
      }));
      if (user) setUser({ ...user, role: "driver" });
      setMessage("Vehicle saved.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not save vehicle", "error"); }
  }
  async function licenseUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      const result = await api("/profile/vehicle/license", { method: "POST", body: new FormData(event.currentTarget) });
      setProfile((current) => current?.vehicle ? { ...current, vehicle: { ...current.vehicle, license_status: result.status } } : current);
      setMessage("Driving licence submitted for review.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not upload driving licence", "error"); }
  }
  async function requestEmailOtp() {
    try {
      setEmailChallenge(await api("/auth/email-otp", { method: "POST" }));
      setMessage("Email verification code sent.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not send email code", "error"); }
  }
  async function verifyEmailOtp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!emailChallenge) return;
    const form = new FormData(event.currentTarget);
    try {
      await api("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ challenge_id: emailChallenge.challenge_id, code: form.get("code") }),
      });
      if (user) setUser({ ...user, email_verified: true });
      setEmailChallenge(null);
      setMessage("Email verified.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Email verification failed", "error"); }
  }
  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <h1 className="text-4xl font-bold">Profile</h1>
      <div className="mt-7 grid gap-6 md:grid-cols-2">
        <form onSubmit={save} className="rounded-2xl border border-slate-200 bg-white p-6">
          <h2 className="text-xl font-bold">Commuter details</h2>
          <select name="workplace_id" value={workplaceId} onChange={(event) => setWorkplaceId(event.target.value)} className="input mt-5"><option value="">Select workplace</option>{workplaces.map((workplace) => <option key={workplace.id} value={workplace.id}>{workplace.name}</option>)}</select>
          <input name="preferred_time" value={preferredTime} onChange={(event) => setPreferredTime(event.target.value)} placeholder="Preferred time, e.g. 09:00" className="input mt-4" />
          <button className="mt-5 rounded-lg bg-slate-900 px-4 py-2 font-bold text-white">Save profile</button>
        </form>
        <form onSubmit={verify} className="rounded-2xl border border-slate-200 bg-white p-6">
          <h2 className="text-xl font-bold">Workplace verification</h2><p className="mt-2 text-sm text-slate-500">Status: {user?.is_verified ? "Approved" : profile?.verification_status.replace("_", " ") || "Not submitted"}</p>
          <input name="evidence" required placeholder="Workplace email or employee evidence" className="input mt-5" />
          <button className="mt-5 rounded-lg bg-emerald-600 px-4 py-2 font-bold text-white">Submit verification</button>
        </form>
        <section className="rounded-2xl border border-slate-200 bg-white p-6">
          <h2 className="text-xl font-bold">Email verification <span className="text-sm font-normal text-slate-500">(optional)</span></h2>
          <p className="mt-2 text-sm text-slate-500">{user?.email || "No email address added"}{user?.email ? ` · ${user.email_verified ? "Verified" : "Not verified"}` : ""}</p>
          {user?.email && !user.email_verified && !emailChallenge && <button type="button" onClick={requestEmailOtp} className="mt-4 rounded-lg border border-slate-300 px-4 py-2 text-sm font-bold">Send email code</button>}
          {emailChallenge && <form onSubmit={verifyEmailOtp} className="mt-4 space-y-3">
            {emailChallenge.dev_code && <p className="rounded-lg bg-amber-50 p-3 text-sm">Local development code: <strong>{emailChallenge.dev_code}</strong></p>}
            <input name="code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required placeholder="6-digit code" className="input" />
            <button className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-bold text-white">Verify email</button>
          </form>}
        </section>
        <div className="rounded-2xl border border-slate-200 bg-white p-6 md:col-span-2">
          <h2 className="text-xl font-bold">Driver setup</h2>
          <form onSubmit={vehicle} className="mt-4">
            <div className="grid gap-4 md:grid-cols-3">
              <input name="model" required defaultValue={profile?.vehicle?.model || ""} placeholder="Make and model" className="input" />
              <select name="vehicle_type" value={vehicleType} onChange={(event) => {
                const nextType = event.target.value;
                setVehicleType(nextType);
                setCapacity(nextType === "two_wheeler" ? 2 : 4);
              }} className="input"><option value="two_wheeler">Two-wheeler</option><option value="four_wheeler">Four-wheeler</option></select>
              <select name="capacity" value={capacity} onChange={(event) => setCapacity(Number(event.target.value))} className="input">
                {(vehicleType === "two_wheeler" ? [2] : [4, 6, 7]).map((seats) => <option key={seats} value={seats}>{seats} seats</option>)}
              </select>
            </div>
            <button className="mt-4 rounded-lg bg-slate-900 px-4 py-2 font-bold text-white">Save vehicle</button>
          </form>
          <p className="mt-4 text-sm text-slate-500">Driving licence status: <strong>{profile?.vehicle?.license_status || "Vehicle not registered"}</strong></p>
          {profile?.vehicle && <form onSubmit={licenseUpload} className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" required className="input" />
            <button className="shrink-0 rounded-lg bg-emerald-600 px-4 py-2 font-bold text-white">Upload licence</button>
          </form>}
          <p className="mt-2 text-xs text-slate-500">PDF, JPG, or PNG · up to 5 MB · visible only to administrators.</p>
        </div>
      </div>
    </main>
  );
}

function Admin({ setMessage }: { setMessage: MessageHandler }) {
  const [items, setItems] = useState<{ id: number; name: string; evidence: string; status: string }[]>([]);
  const [licenses, setLicenses] = useState<{ id: number; owner_name: string; vehicle_type: string; model: string; capacity: number; file_name: string }[]>([]);
  useEffect(() => {
    void Promise.all([api("/admin/verifications"), api("/admin/licenses")])
      .then(([verifications, pendingLicenses]) => {
        setItems(verifications);
        setLicenses(pendingLicenses);
      })
      .catch((error: unknown) => setMessage(error instanceof Error ? error.message : "Could not load admin queue", "error"));
  }, [setMessage]);
  async function reload() {
    try {
      const [verifications, pendingLicenses] = await Promise.all([api("/admin/verifications"), api("/admin/licenses")]);
      setItems(verifications);
      setLicenses(pendingLicenses);
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not refresh admin queue", "error"); }
  }
  async function decide(id: number, approved: boolean) {
    try { await api(`/admin/verifications/${id}/decision?approved=${approved}`, { method: "POST" }); setMessage(approved ? "Workplace verification approved." : "Workplace verification rejected."); reload(); } catch (error) { setMessage(error instanceof Error ? error.message : "Decision failed", "error"); }
  }
  async function decideLicense(id: number, approved: boolean) {
    try {
      await api(`/admin/licenses/${id}/decision?approved=${approved}`, { method: "POST" });
      setMessage(approved ? "Driving licence approved." : "Driving licence rejected.");
      reload();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Decision failed", "error"); }
  }
  async function openLicense(id: number) {
    const documentWindow = window.open("about:blank", "_blank");
    if (!documentWindow) {
      setMessage("Allow pop-ups to view the driving licence.", "info");
      return;
    }
    documentWindow.opener = null;
    try {
      const response = await fetch(`/api/admin/licenses/${id}/document`, {
        headers: { Authorization: `Bearer ${localStorage.getItem(tokenKey)}` },
      });
      if (!response.ok) throw new Error("Could not open driving licence");
      const url = URL.createObjectURL(await response.blob());
      documentWindow.location.replace(url);
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (error) {
      documentWindow.close();
      setMessage(error instanceof Error ? error.message : "Could not open driving licence", "error");
    }
  }
  return (
    <main className="mx-auto max-w-5xl px-6 py-12">
      <h1 className="text-4xl font-bold">Administrator</h1>
      <h2 className="mt-8 text-xl font-bold">Workplace verifications</h2>
      <div className="mt-4 grid gap-4">{items.map((item) => <article key={item.id} className="rounded-2xl border border-slate-200 bg-white p-6">
        <p className="font-bold">{item.name}</p><p className="mt-2 text-sm text-slate-600">{item.evidence}</p>
        <div className="mt-4 flex gap-3"><button onClick={() => decide(item.id, true)} className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-bold text-white">Approve</button><button onClick={() => decide(item.id, false)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-bold">Reject</button></div>
      </article>)}
        {!items.length && <p className="text-slate-500">No pending verification requests.</p>}
      </div>
      <h2 className="mt-10 text-xl font-bold">Driving licence reviews</h2>
      <div className="mt-4 grid gap-4">{licenses.map((license) => <article key={license.id} className="rounded-2xl border border-slate-200 bg-white p-6">
        <p className="font-bold">{license.owner_name} · {license.model}</p>
        <p className="mt-1 text-sm capitalize text-slate-500">{license.vehicle_type.replace("_", " ")} · {license.capacity} seats · {license.file_name}</p>
        <div className="mt-4 flex flex-wrap gap-3">
          <button onClick={() => openLicense(license.id)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-bold">View document</button>
          <button onClick={() => decideLicense(license.id, true)} className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-bold text-white">Approve</button>
          <button onClick={() => decideLicense(license.id, false)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-bold">Reject</button>
        </div>
      </article>)}
        {!licenses.length && <p className="text-slate-500">No pending driving licences.</p>}
      </div>
    </main>
  );
}

export default App;