import { useCallback, useEffect, useMemo, useState } from "react";
import { Loader2, Plus, Search, X } from "lucide-react";
import { apiGet, apiPatch, apiPost } from "../../api/client";
import { PageHeader, SegmentedControl, SurfaceCard } from "../../components/ui/primitives";
import { useAuthStore } from "../../store/authStore";
import type { Page, User } from "../../types";

type RoleFilter = "all" | "admin" | "researcher" | "citizen";

const ROLE_PILL: Record<string, string> = {
  admin: "bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-500/15 dark:text-rose-400 dark:border-rose-500/30",
  researcher: "bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-500/15 dark:text-sky-400 dark:border-sky-500/30",
  citizen: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400 dark:border-emerald-500/30",
};

function initials(u: User): string {
  const name = (u.full_name || u.email || "?").trim();
  const parts = name.split(/[\s@.]+/).filter(Boolean);
  return (parts[0]?.[0] || "?").toUpperCase() + (parts[1]?.[0] || "").toUpperCase();
}

export function UsersAdminPage({ go }: { go: (p: Page) => void }) {
  const currentUser = useAuthStore((s) => s.user);
  const [users, setUsers] = useState<User[]>([]);
  const [q, setQ] = useState("");
  const [roleFilter, setRoleFilter] = useState<RoleFilter>("all");
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({ email: "", password: "", full_name: "", role: "citizen" });
  const [openMenuId, setOpenMenuId] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadUsers = useCallback(() => {
    apiGet<User[]>("/api/admin/users").then(setUsers).catch((e) => setError(e instanceof Error ? e.message : "Failed to load users"));
  }, []);

  useEffect(() => { loadUsers(); }, [loadUsers]);

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return users.filter((u) =>
      (roleFilter === "all" || u.role === roleFilter) &&
      (!needle || `${u.full_name} ${u.email}`.toLowerCase().includes(needle))
    );
  }, [users, q, roleFilter]);

  async function patchUser(id: number, payload: Record<string, unknown>) {
    setError(""); setMsg("");
    try {
      const updated = await apiPatch<User>(`/api/admin/users/${id}`, payload);
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? { ...u, ...updated } : u)));
    } catch (e) { setError(e instanceof Error ? e.message : "Update failed"); }
  }

  async function createUser(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError(""); setMsg("");
    try {
      const created = await apiPost<User>("/api/admin/users", form);
      setUsers((prev) => [...prev, created].sort((a, b) => a.id - b.id));
      setForm({ email: "", password: "", full_name: "", role: "citizen" });
      setCreateOpen(false);
      setMsg(`User ${created.email} created with role ${created.role}.`);
    } catch (err) { setError(err instanceof Error ? err.message : "Create failed"); }
    finally { setBusy(false); }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Users & Roles"
        subtitle="Accounts, inline role assignment, activity status and scan history."
        actions={
          <button type="button" className="btn-primary" onClick={() => { setCreateOpen(true); setError(""); }}>
            <Plus size={16} /> Create User
          </button>
        }
      />
      {msg && <p className="text-sm text-emerald-700 dark:text-emerald-300 bg-emerald-500/10 border border-emerald-400/30 rounded-xl px-4 py-2.5">{msg}</p>}
      {error && <p className="text-sm text-rose-600 dark:text-rose-300 bg-rose-500/10 border border-rose-400/30 rounded-xl px-4 py-2.5">{error}</p>}

      <SurfaceCard>
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <div className="relative flex-1 min-w-[220px] max-w-sm">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500 dark:text-slate-400" />
            <input
              className="input !pl-9" value={q} onChange={(e) => setQ(e.target.value)}
              placeholder="Search by name or email…" aria-label="Search users"
            />
          </div>
          <SegmentedControl<RoleFilter>
            ariaLabel="Filter by role"
            value={roleFilter}
            onChange={setRoleFilter}
            options={[
              { value: "all", label: "All" },
              { value: "admin", label: "Admin" },
              { value: "researcher", label: "Researcher" },
              { value: "citizen", label: "Citizen" },
            ]}
          />
          <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">{filtered.length} of {users.length} users</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[760px]">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-white/[0.08]">
                <th className="py-2 pr-3">User</th><th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Scans</th><th className="py-2 pr-3">Status</th><th className="py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((u) => {
                const isSelf = currentUser?.email === u.email;
                return (
                  <tr key={u.id} className="border-b border-slate-100 dark:border-white/[0.06]">
                    <td className="py-2.5 pr-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <span className="grid place-items-center w-9 h-9 rounded-full bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25 text-xs font-bold shrink-0">
                          {initials(u)}
                        </span>
                        <span className="min-w-0">
                          <span className="block font-medium truncate">{u.full_name || "—"}{isSelf && <span className="text-slate-500 dark:text-slate-400 font-normal"> (you)</span>}</span>
                          <span className="block text-xs text-slate-500 dark:text-slate-400 truncate">{u.email}</span>
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <label className="sr-only" htmlFor={`role-${u.id}`}>Role for {u.email}</label>
                      <select
                        id={`role-${u.id}`}
                        disabled={isSelf}
                        value={u.role}
                        onChange={(e) => void patchUser(u.id, { role: e.target.value })}
                        className={`rounded-full border px-2.5 py-1 text-xs font-semibold capitalize disabled:opacity-60 ${ROLE_PILL[u.role] || ROLE_PILL.citizen}`}
                      >
                        <option value="citizen">Citizen</option>
                        <option value="researcher">Researcher</option>
                        <option value="admin">Admin</option>
                      </select>
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums font-semibold">{u.scans_count ?? 0}</td>
                    <td className="py-2.5 pr-3">
                      <button
                        type="button"
                        disabled={isSelf}
                        onClick={() => void patchUser(u.id, { is_active: !u.is_active })}
                        className={`chip border disabled:opacity-60 ${u.is_active ? "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400" : "bg-rose-50 text-rose-600 border-rose-200 dark:bg-rose-500/15 dark:text-rose-400"}`}
                        title={isSelf ? "You cannot suspend your own account" : u.is_active ? "Suspend account" : "Reactivate account"}
                      >
                        <span className={`w-1.5 h-1.5 rounded-full ${u.is_active ? "bg-emerald-500" : "bg-rose-500"}`} />
                        {u.is_active ? "Active" : "Suspended"}
                      </button>
                    </td>
                    <td className="py-2.5 relative text-right">
                      <button
                        type="button"
                        className="btn-ghost !px-2.5 !py-1.5 text-xs"
                        aria-haspopup="menu"
                        aria-expanded={openMenuId === u.id}
                        onClick={() => setOpenMenuId(openMenuId === u.id ? null : u.id)}
                      >
                        ⋯ Actions
                      </button>
                      {openMenuId === u.id && (
                        <div className="absolute right-0 top-full z-30 mt-1 w-48 rounded-xl border border-slate-200 dark:border-white/10 bg-white dark:bg-[#111114] shadow-lg p-1.5 text-left" role="menu">
                          <button type="button" className="w-full text-left px-2.5 py-1.5 rounded-lg text-xs hover:bg-slate-100 dark:hover:bg-white/[0.06]"
                            onClick={() => { setOpenMenuId(null); go("scanner"); }}>
                            Open scanner workspace
                          </button>
                          <button type="button" className="w-full text-left px-2.5 py-1.5 rounded-lg text-xs hover:bg-slate-100 dark:hover:bg-white/[0.06]"
                            disabled={isSelf}
                            onClick={() => { setOpenMenuId(null); void patchUser(u.id, { is_active: !u.is_active }); }}>
                            {u.is_active ? "Suspend account" : "Reactivate account"}
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
              {filtered.length === 0 && (
                <tr><td colSpan={5} className="py-5 text-slate-500 dark:text-slate-400">No users match this filter.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </SurfaceCard>

      {createOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 backdrop-blur-[2px] p-4" role="dialog" aria-modal="true" aria-label="Create user">
          <form onSubmit={(e) => void createUser(e)} className="w-full max-w-md rounded-2xl bg-white dark:bg-[#111114] border border-slate-200 dark:border-white/[0.08] shadow-2xl p-6 space-y-4">
            <div className="flex items-center gap-3">
              <h3 className="font-semibold tracking-tight text-lg text-[#0F172A] dark:text-slate-50 mr-auto">Create User</h3>
              <button type="button" className="btn-ghost !p-1.5" aria-label="Close" onClick={() => setCreateOpen(false)}><X size={16} /></button>
            </div>
            <div>
              <label className="label" htmlFor="new-user-name">Full name</label>
              <input id="new-user-name" className="input" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="e.g. Ananya Rao" />
            </div>
            <div>
              <label className="label" htmlFor="new-user-email">Email</label>
              <input id="new-user-email" type="email" required className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="name@aqualens.local" />
            </div>
            <div>
              <label className="label" htmlFor="new-user-password">Temporary password</label>
              <input id="new-user-password" type="password" required minLength={8} className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="At least 8 characters" autoComplete="new-password" />
            </div>
            <div>
              <label className="label" htmlFor="new-user-role">Role</label>
              <select id="new-user-role" className="input capitalize" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                <option value="citizen">Citizen</option>
                <option value="researcher">Researcher</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div className="flex gap-2 pt-1">
              <button type="button" className="btn-ghost flex-1 justify-center" onClick={() => setCreateOpen(false)}>Cancel</button>
              <button type="submit" className="btn-primary flex-1 justify-center" disabled={busy}>
                {busy ? <Loader2 className="animate-spin" size={16} /> : <Plus size={16} />} Create User
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
