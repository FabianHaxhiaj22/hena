import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, ShieldAlert, UserPlus, Users } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Alert, EmptyState } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";
import { Card, CardHeader } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { Field, Input, Select } from "../components/ui/Field";
import { Modal } from "../components/ui/Modal";
import { PageLoader } from "../components/ui/Spinner";
import {
  ROLE_DESCRIPTIONS,
  ROLE_LABELS,
  api,
  patch,
  post,
  type OneTimeCredentials,
  type Role,
  type User,
} from "../lib/api";
import { RequireRole } from "../layout/guards";
import { useMe } from "../lib/auth";
import { formatDateTime } from "../lib/format";

const USERS_KEY = ["users"] as const;
const ROLES: Role[] = ["viewer", "analyst", "admin"];

function CopyButton({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="secondary"
      size="sm"
      aria-label={`Kopjo ${label}`}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          /* clipboard blocked: the value is still visible to copy by hand */
        }
      }}
    >
      {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
      {copied ? "U kopjua" : "Kopjo"}
    </Button>
  );
}

/**
 * Shows a generated password exactly once. It lives only in this component's
 * state; closing the dialog discards it and the server never returns it again.
 */
function CredentialsModal({
  creds,
  onClose,
}: {
  creds: (OneTimeCredentials & { reason: "created" | "reset" }) | null;
  onClose: () => void;
}) {
  const [ack, setAck] = useState(false);
  if (!creds) return null;
  const close = () => {
    setAck(false);
    onClose();
  };
  return (
    <Modal
      open
      dismissible={false}
      onClose={close}
      title={creds.reason === "created" ? "Llogaria u krijua" : "Fjalëkalimi u rivendos"}
    >
      <div className="space-y-4">
        <Alert tone="warning" title="Këto kredenciale shfaqen vetëm një herë">
          Kopjojini dhe dërgojini personit nëpërmjet një kanali të sigurt. Fjalëkalimi nuk ruhet në
          formë të lexueshme dhe nuk mund të shfaqet përsëri. Në hyrjen e parë do t'i kërkohet ta
          ndryshojë.
        </Alert>
        <dl className="space-y-3">
          {[
            { k: "Emri i përdoruesit", v: creds.username },
            { k: "Fjalëkalimi i përkohshëm", v: creds.password },
          ].map(({ k, v }) => (
            <div key={k} className="space-y-1">
              <dt className="text-xs font-medium text-muted">{k}</dt>
              <dd className="flex items-center gap-2">
                <code
                  data-testid={k === "Emri i përdoruesit" ? "cred-username" : "cred-password"}
                  className="min-w-0 flex-1 truncate rounded-lg border border-border bg-surface-2 px-3 py-2 font-mono text-sm select-all"
                >
                  {v}
                </code>
                <CopyButton value={v} label={k.toLowerCase()} />
              </dd>
            </div>
          ))}
        </dl>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-[var(--c-primary)]"
            checked={ack}
            onChange={(e) => setAck(e.target.checked)}
          />
          I kam ruajtur kredencialet.
        </label>
        <div className="flex justify-end">
          <Button onClick={close} disabled={!ack}>
            Mbyll
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function CreateUserCard({ onCreated }: { onCreated: (c: OneTimeCredentials) => void }) {
  const qc = useQueryClient();
  const [username, setUsername] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const create = useMutation({
    mutationFn: (body: { username: string; display_name: string | null; role: Role }) =>
      post<OneTimeCredentials>("/api/users", body),
    gcTime: 0,
  });
  const looksLikeEmail = username.includes("@");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (looksLikeEmail) return;
    create.mutate(
      { username: username.trim().toLowerCase(), display_name: displayName.trim() || null, role },
      {
        onSuccess: (creds) => {
          onCreated(creds);
          create.reset(); // drop the password from the mutation cache
          setUsername("");
          setDisplayName("");
          setRole("viewer");
          qc.invalidateQueries({ queryKey: USERS_KEY });
        },
      },
    );
  };

  return (
    <Card>
      <CardHeader
        title="Krijo përdorues"
        description="Platforma është me ftesë. Fjalëkalimi gjenerohet automatikisht."
      />
      <form onSubmit={submit} className="space-y-4 p-5" noValidate>
        {create.isError && <Alert tone="danger">{create.error.message}</Alert>}
        <Field
          label="Emri i përdoruesit"
          hint="3–32 karaktere: shkronja të vogla, shifra, . _ -"
          error={looksLikeEmail ? "Mos përdorni adresë emaili si emër përdoruesi." : null}
        >
          {(id, d) => (
            <Input
              id={id}
              aria-describedby={d}
              autoCapitalize="none"
              autoComplete="off"
              spellCheck={false}
              placeholder="p.sh. analist.ana"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          )}
        </Field>
        <Field label="Emri që shfaqet (opsional)">
          {(id) => (
            <Input id={id} value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          )}
        </Field>
        <Field label="Roli" hint={ROLE_DESCRIPTIONS[role]}>
          {(id, d) => (
            <Select
              id={id}
              aria-describedby={d}
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Button
          type="submit"
          loading={create.isPending}
          disabled={username.trim().length < 3 || looksLikeEmail}
        >
          <UserPlus className="size-4" aria-hidden="true" />
          Krijo llogarinë
        </Button>
      </form>
    </Card>
  );
}

function RoleBadge({ role }: { role: Role }) {
  return (
    <span
      className={cx(
        "rounded-full px-2 py-0.5 text-xs font-medium",
        role === "admin" ? "bg-primary/10 text-primary" : "bg-surface-2 text-muted",
      )}
    >
      {ROLE_LABELS[role]}
    </span>
  );
}

function UserRow({
  user,
  isSelf,
  onReset,
}: {
  user: User;
  isSelf: boolean;
  onReset: (u: User) => void;
}) {
  const qc = useQueryClient();
  const update = useMutation({
    mutationFn: (body: Partial<Pick<User, "role" | "is_active">>) =>
      patch<User>(`/api/users/${user.id}`, body),
    onSettled: () => qc.invalidateQueries({ queryKey: USERS_KEY }),
  });

  return (
    <li className={cx("space-y-2 px-5 py-4", !user.is_active && "opacity-60")}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="min-w-[12rem] flex-1">
          <p className="flex flex-wrap items-center gap-2 font-medium">
            {user.display_name || user.username}
            <RoleBadge role={user.role} />
            {!user.is_active && (
              <span className="rounded-full bg-danger-bg px-2 py-0.5 text-xs text-danger">
                Joaktiv
              </span>
            )}
            {user.must_change_password && user.is_active && (
              <span className="rounded-full bg-warning-bg px-2 py-0.5 text-xs text-warning">
                Pret hyrjen e parë
              </span>
            )}
            {isSelf && <span className="text-xs text-muted">(ju)</span>}
          </p>
          <p className="text-xs text-muted">
            @{user.username} · Hyrja e fundit: {formatDateTime(user.last_login_at)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label={`Roli i ${user.username}`}
            className="h-8 w-auto py-1"
            value={user.role}
            disabled={isSelf || update.isPending}
            onChange={(e) => update.mutate({ role: e.target.value as Role })}
          >
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </Select>
          <Button variant="secondary" size="sm" onClick={() => onReset(user)}>
            <KeyRound className="size-4" aria-hidden="true" />
            Rivendos fjalëkalimin
          </Button>
          {!isSelf && (
            <Button
              variant={user.is_active ? "danger" : "secondary"}
              size="sm"
              loading={update.isPending}
              onClick={() => update.mutate({ is_active: !user.is_active })}
            >
              {user.is_active ? "Çaktivizo" : "Aktivizo"}
            </Button>
          )}
        </div>
      </div>
      {update.isError && <Alert tone="danger">{update.error.message}</Alert>}
    </li>
  );
}

export function UsersPage() {
  const me = useMe();
  const users = useQuery({ queryKey: USERS_KEY, queryFn: () => api<User[]>("/api/users") });
  const [creds, setCreds] = useState<(OneTimeCredentials & { reason: "created" | "reset" }) | null>(
    null,
  );
  const [confirmReset, setConfirmReset] = useState<User | null>(null);
  const qc = useQueryClient();
  const reset = useMutation({
    mutationFn: (u: User) => post<OneTimeCredentials>(`/api/users/${u.id}/reset-password`),
    gcTime: 0,
  });

  const doReset = () => {
    if (!confirmReset) return;
    reset.mutate(confirmReset, {
      onSuccess: (c) => {
        setConfirmReset(null);
        setCreds({ ...c, reason: "reset" });
        reset.reset();
        qc.invalidateQueries({ queryKey: USERS_KEY });
      },
    });
  };

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Përdoruesit</h1>
        <p className="text-sm text-muted">
          Krijoni llogari, ndryshoni rolet dhe rivendosni fjalëkalimet.
        </p>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[22rem_1fr]">
        <CreateUserCard onCreated={(c) => setCreds({ ...c, reason: "created" })} />

        <Card>
          <CardHeader
            title="Llogaritë"
            description={users.data ? `${users.data.length} gjithsej` : undefined}
          />
          {users.isPending && <PageLoader />}
          {users.isError && (
            <div className="p-5">
              <Alert tone="danger" title="Lista nuk u ngarkua">
                {users.error.message}
              </Alert>
            </div>
          )}
          {users.data?.length === 0 && (
            <EmptyState icon={<Users className="size-6" />} title="Ende pa përdorues" />
          )}
          {users.data && users.data.length > 0 && (
            <ul className="divide-y divide-border">
              {users.data.map((u) => (
                <UserRow
                  key={u.id}
                  user={u}
                  isSelf={u.id === me.data?.id}
                  onReset={setConfirmReset}
                />
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Modal
        open={confirmReset !== null}
        title="Rivendos fjalëkalimin?"
        onClose={() => setConfirmReset(null)}
      >
        <div className="space-y-4">
          <p className="flex gap-2 text-sm">
            <ShieldAlert className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden="true" />
            <span>
              Do të gjenerohet një fjalëkalim i ri i përkohshëm për{" "}
              <strong>@{confirmReset?.username}</strong>. Fjalëkalimi i vjetër dhe seancat aktive
              do të pavlefshmërohen.
            </span>
          </p>
          {reset.isError && <Alert tone="danger">{reset.error.message}</Alert>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirmReset(null)}>
              Anulo
            </Button>
            <Button onClick={doReset} loading={reset.isPending}>
              Rivendos
            </Button>
          </div>
        </div>
      </Modal>

      <CredentialsModal creds={creds} onClose={() => setCreds(null)} />
    </div>
  );
}

export function AdminUsersPage() {
  const me = useMe();
  return (
    <RequireRole roles={["admin"]} user={me.data}>
      <UsersPage />
    </RequireRole>
  );
}
