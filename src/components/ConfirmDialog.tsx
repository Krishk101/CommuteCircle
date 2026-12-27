import { useEffect, useRef } from "react";

type ConfirmDialogProps = {
  title: string;
  message: string;
  confirmLabel?: string;
  tone?: "danger" | "primary";
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
};

export function ConfirmDialog({ title, message, confirmLabel = "Confirm", tone = "danger", busy = false, onConfirm, onCancel }: ConfirmDialogProps) {
  const cancelRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === "Escape") onCancel(); };
    window.addEventListener("keydown", onKey);
    cancelRef.current?.focus();
    return () => window.removeEventListener("keydown", onKey);
  }, [onCancel]);

  return (
    <div className="dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onCancel(); }}>
      <div role="alertdialog" aria-modal="true" aria-label={title} className="dialog-card">
        <span className={`grid h-11 w-11 place-items-center rounded-2xl ${tone === "danger" ? "bg-rose-50 text-rose-700" : "bg-[#e8f4eb] text-[#16845c]"}`}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5" aria-hidden="true">
            {tone === "danger"
              ? <><path d="M12 9v4" strokeLinecap="round" /><path d="M12 17h.01" strokeLinecap="round" /><path d="M10.3 3.9 2.6 17.2A2 2 0 0 0 4.3 20h15.4a2 2 0 0 0 1.7-2.8L13.7 3.9a2 2 0 0 0-3.4 0Z" strokeLinejoin="round" /></>
              : <><path d="M12 22s8-3.5 8-10V5l-8-3-8 3v7c0 6.5 8 10 8 10Z" strokeLinejoin="round" /><path d="m9 12 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" /></>}
          </svg>
        </span>
        <h2 className="mt-4 text-lg font-extrabold text-[#172b23]">{title}</h2>
        <p className="mt-2 text-sm leading-6 text-[#5d7067]">{message}</p>
        <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button ref={cancelRef} type="button" onClick={onCancel} disabled={busy} className="btn btn-outline">Cancel</button>
          <button type="button" onClick={onConfirm} disabled={busy} className={`btn ${tone === "danger" ? "btn-danger" : "btn-emerald"}`}>{busy ? "Please wait..." : confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}
