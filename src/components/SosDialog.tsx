import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../lib/api";

type Helpline = { name: string; number: string };
type SosResult = { id: number; status: string; helplines?: Helpline[]; guidance?: string[] };

const FALLBACK_HELPLINES: Helpline[] = [
  { name: "Emergency (all services)", number: "112" },
  { name: "Police", number: "100" },
  { name: "Ambulance", number: "108" },
  { name: "Women helpline", number: "1091" },
];

const FALLBACK_GUIDANCE = [
  "If you are in immediate danger, call 112 now.",
  "Share your live location with a trusted person.",
  "Move to a public, well-lit place if you can do so safely.",
  "Tell the driver or passenger that you have shared your trip details.",
  "Keep trip details in the in-app chat so there is a written record.",
];

/**
 * Safety dialog with emergency numbers, clear guidance, optional location and
 * a "send alert" action that records the event for the safety team and tells
 * the ride partner. It does not contact the police by itself.
 */
export function SosDialog({
  bookingId = null,
  rideId = null,
  onClose,
  onAlerted,
}: {
  bookingId?: number | null;
  rideId?: number | null;
  onClose: () => void;
  onAlerted?: () => void;
}) {
  const [helplines, setHelplines] = useState<Helpline[]>(FALLBACK_HELPLINES);
  const [guidance, setGuidance] = useState<string[]>(FALLBACK_GUIDANCE);
  const [message, setMessage] = useState("");
  const [location, setLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [locationNote, setLocationNote] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, [onClose]);

  function addLocation() {
    if (!("geolocation" in navigator)) {
      setLocationNote("Location is not available on this device. Describe your landmark in the note instead.");
      return;
    }
    setLocationNote("Getting your location...");
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocation({ latitude: position.coords.latitude, longitude: position.coords.longitude });
        setLocationNote("Location added to your alert.");
      },
      () => {
        setLocationNote("We could not get your location. Allow location access, or describe your landmark in the note.");
      },
      { timeout: 8000, maximumAge: 60000 },
    );
  }

  async function sendAlert() {
    setSending(true);
    setError("");
    try {
      const result: SosResult = await api("/sos", {
        method: "POST",
        body: JSON.stringify({
          booking_id: bookingId,
          ride_id: bookingId ? null : rideId,
          message: message.trim() || null,
          latitude: location?.latitude ?? null,
          longitude: location?.longitude ?? null,
        }),
      });
      if (result.helplines?.length) setHelplines(result.helplines);
      if (result.guidance?.length) setGuidance(result.guidance);
      setSent(true);
      onAlerted?.();
    } catch (errorObject) {
      setError(errorObject instanceof Error
        ? errorObject.message
        : "Could not send your alert. Call 112 if you are in danger.");
    } finally {
      setSending(false);
    }
  }

  const mapsUrl = location ? `https://www.google.com/maps?q=${location.latitude},${location.longitude}` : null;

  return (
    <div
      className="fixed inset-0 z-[70] grid items-start justify-center overflow-y-auto bg-slate-950/65 px-4 py-4 backdrop-blur-sm sm:place-items-center sm:py-8"
      onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="sos-title"
        aria-describedby="sos-description"
        className="my-auto max-h-[calc(100dvh-2rem)] w-full max-w-lg overflow-y-auto rounded-3xl bg-white p-5 shadow-2xl sm:p-7"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-rose-100 text-rose-700"><Icon name="siren" className="h-6 w-6" /></span>
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-rose-700">Safety</p>
              <h2 id="sos-title" className="mt-1 text-xl font-extrabold text-[#172b23]">Emergency safety alert</h2>
            </div>
          </div>
          <button type="button" autoFocus aria-label="Close safety dialog" onClick={onClose} className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-slate-500 hover:bg-slate-100 hover:text-slate-800"><Icon name="close" className="h-4 w-4" /></button>
        </div>

        <p id="sos-description" className="mt-4 text-sm leading-6 text-[#5d7067]">
          If you feel unsafe or there is an emergency, call the emergency number first. Then send an alert so your ride partner and the safety team know.
        </p>

        <a href="tel:112" className="btn mt-4 w-full bg-rose-600 py-3 font-extrabold text-white hover:bg-rose-700">
          <Icon name="phone" className="h-5 w-5" />Call 112 now
        </a>

        <section className="mt-5" aria-label="Safety guidance">
          <h3 className="text-sm font-extrabold text-[#243a30]">What to do</h3>
          <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-sm leading-6 text-[#4c6056]">
            {guidance.map((item) => <li key={item}>{item}</li>)}
          </ol>
        </section>

        <section className="mt-5" aria-label="Emergency numbers">
          <h3 className="text-sm font-extrabold text-[#243a30]">Emergency numbers</h3>
          <div className="mt-2 grid grid-cols-2 gap-2">
            {helplines.map((helpline) => (
              <a key={helpline.number} href={`tel:${helpline.number}`} className="flex items-center justify-between gap-2 rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] px-3 py-2 text-sm transition hover:border-rose-300 hover:bg-rose-50">
                <span className="min-w-0 truncate font-semibold text-[#31443a]">{helpline.name}</span>
                <span className="font-extrabold text-rose-700">{helpline.number}</span>
              </a>
            ))}
          </div>
        </section>

        {sent ? (
          <p role="status" className="mt-5 flex items-start gap-2 rounded-xl border border-[#cce8d6] bg-[#edfaf1] px-4 py-3 text-sm font-semibold text-[#145b3b]">
            <Icon name="check" className="mt-0.5 h-4 w-4 shrink-0" />
            Alert sent. {bookingId ? "Your ride partner has been notified. " : ""}If you are in danger, call 112.
          </p>
        ) : (
          <section className="mt-5 rounded-2xl border border-[#e2e9e3] bg-[#fbfcfa] p-4" aria-label="Send an alert">
            <label className="block text-sm font-semibold text-[#31443a]">Note for your ride partner <span className="font-normal text-slate-500">(optional)</span>
              <textarea value={message} onChange={(event) => setMessage(event.target.value)} maxLength={300} rows={2} placeholder="For example: I do not feel safe on this route." className="input mt-2 resize-none bg-white" />
            </label>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button type="button" onClick={addLocation} className="btn btn-outline btn-sm"><Icon name="pin" className="h-4 w-4" />Add my location</button>
              {mapsUrl && <a href={mapsUrl} target="_blank" rel="noreferrer" className="text-xs font-bold text-[#16845c] underline underline-offset-2">Open my location in Maps</a>}
            </div>
            {locationNote && <p className="mt-2 text-xs text-[#5d7067]" role="status">{locationNote}</p>}
            {error && <p role="alert" className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
            <button type="button" disabled={sending} onClick={() => void sendAlert()} className="btn mt-4 w-full bg-rose-600 py-3 font-bold text-white hover:bg-rose-700">
              <Icon name="siren" className="h-5 w-5" />{sending ? "Sending alert..." : "Send safety alert"}
            </button>
            <p className="mt-2 text-xs leading-5 text-[#6b7c73]">This records an alert for the safety team{bookingId ? " and notifies your ride partner" : ""}. It does not contact the police.</p>
          </section>
        )}
      </div>
    </div>
  );
}

function Icon({ name, className = "h-5 w-5" }: { name: "phone" | "siren" | "close" | "check" | "pin"; className?: string }) {
  const paths: Record<string, ReactNode> = {
    phone: <path d="M5 4h4l2 5-2.5 1.5a12 12 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2.2 2A16 16 0 0 1 3 6.2 2 2 0 0 1 5 4Z" />,
    siren: <><path d="M6 18v-5a6 6 0 0 1 12 0v5" /><path d="M4 18h16v3H4zM12 2v2M4.9 5.9l1.4 1.4M19.1 5.9l-1.4 1.4" /></>,
    close: <path d="m6 6 12 12M18 6 6 18" />,
    check: <path d="m5 12 4.5 4.5L19 7" />,
    pin: <><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></>,
  };
  return <svg aria-hidden="true" focusable="false" className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}
