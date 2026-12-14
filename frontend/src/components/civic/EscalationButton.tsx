import { useState } from "react";
import { Loader2, Megaphone } from "lucide-react";
import { apiPost, downloadPdf } from "../../api/client";

/** One-click civic escalation: creates the ticket, then downloads the QR-verifiable PDF pack. */
export function EscalationButton({ recordId, severity, label }: { recordId: string; severity?: string; label?: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function run() {
    setBusy(true);
    setError("");
    try {
      await apiPost("/api/civic", { inspection_id: recordId });
      await downloadPdf(recordId);
      setDone(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Escalation failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="inline-flex flex-col gap-1">
      <button
        className="btn-primary"
        disabled={busy}
        onClick={() => void run()}
      >
        {busy ? <Loader2 className="animate-spin" size={16} /> : <Megaphone size={16} />}
        {busy ? "Generating pack…" : done ? "Escalation pack downloaded ✓" : label || "Civic Escalation Pack (PDF + Ticket)"}
      </button>
      {error && <span className="text-xs text-rose-500">{error}</span>}
    </span>
  );
}
