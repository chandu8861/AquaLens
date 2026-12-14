import { useEffect, useState } from "react";
import { PageHeader, SegmentedControl } from "../../components/ui/primitives";
import type { Page } from "../../types";
import { AiControlPage } from "./AiControlPage";
import { AuditLedgerPage } from "./AuditLedgerPage";
import { ModelArenaPage } from "./ModelArenaPage";

export type AdminConsoleTab = "vault" | "router" | "arena" | "audit";

const TABS: { value: AdminConsoleTab; label: string }[] = [
  { value: "vault", label: "API Key Vault" },
  { value: "router", label: "Model Router" },
  { value: "arena", label: "Model Arena" },
  { value: "audit", label: "Audit Logs & Ledger" },
];

export function AdminConsolePage({
  go,
  initialTab = "vault",
}: {
  go: (p: Page) => void;
  initialTab?: AdminConsoleTab;
}) {
  const [tab, setTab] = useState<AdminConsoleTab>(initialTab);

  useEffect(() => {
    if (tab !== "vault" && tab !== "router") return;
    const anchor = tab === "vault" ? "admin-vault-section" : "admin-router-section";
    const t = window.setTimeout(() => {
      document.getElementById(anchor)?.scrollIntoView({ block: "start", behavior: "smooth" });
    }, 60);
    return () => window.clearTimeout(t);
  }, [tab]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Admin Control Console"
        subtitle="Encrypted provider keys, dual-stage model routing, benchmark arena, and the hash-chained audit ledger."
      />
      <SegmentedControl
        options={TABS}
        value={tab}
        onChange={setTab}
        ariaLabel="Admin console sections"
        className="w-full sm:w-auto [&>*]:flex-1 sm:[&>*]:flex-none"
      />
      {(tab === "vault" || tab === "router") && <AiControlPage />}
      {tab === "arena" && <ModelArenaPage go={go} />}
      {tab === "audit" && <AuditLedgerPage />}
    </div>
  );
}
