import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router";
import { Alert } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";
import { Card, CardHeader, PageHeader } from "../components/ui/Card";
import { Field, Input } from "../components/ui/Field";
import { PageLoader } from "../components/ui/Spinner";
import { ROLE_DESCRIPTIONS, ROLE_LABELS } from "../lib/api";
import { useChangePassword, useLogout, useMe } from "../lib/auth";
import { formatDate } from "../lib/format";
import { AuthLayout } from "./LoginPage";

const MIN = 12;

export function PasswordChangeForm({ onDone }: { onDone?: () => void }) {
  const change = useChangePassword();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);

  const mismatch = confirm.length > 0 && next !== confirm;
  const tooShort = next.length > 0 && next.length < MIN;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (mismatch || tooShort) return;
    change.mutate(
      { current_password: current, new_password: next },
      {
        onSuccess: () => {
          setCurrent("");
          setNext("");
          setConfirm("");
          setDone(true);
          onDone?.();
        },
      },
    );
  };

  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      {change.isError && <Alert tone="danger">{change.error.message}</Alert>}
      {done && !onDone && <Alert tone="success">Fjalëkalimi u ndryshua.</Alert>}
      <Field label="Fjalëkalimi aktual">
        {(id) => (
          <Input
            id={id}
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
          />
        )}
      </Field>
      <Field
        label="Fjalëkalimi i ri"
        hint={`Të paktën ${MIN} karaktere; jo emri i përdoruesit.`}
        error={tooShort ? `Duhen të paktën ${MIN} karaktere.` : null}
      >
        {(id, d) => (
          <Input
            id={id}
            aria-describedby={d}
            type="password"
            autoComplete="new-password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
          />
        )}
      </Field>
      <Field label="Përsërit fjalëkalimin e ri" error={mismatch ? "Fjalëkalimet nuk përputhen." : null}>
        {(id, d) => (
          <Input
            id={id}
            aria-describedby={d}
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        )}
      </Field>
      <Button
        type="submit"
        loading={change.isPending}
        disabled={!current || !next || !confirm || mismatch || tooShort}
      >
        Ruaj fjalëkalimin
      </Button>
    </form>
  );
}

/** Forced on first login (and after an admin reset). */
export function ChangePasswordPage() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  if (me.isPending) return <PageLoader />;
  if (!me.data) return <Navigate to="/hyr" replace />;
  if (!me.data.must_change_password) return <Navigate to="/" replace />;

  return (
    <AuthLayout>
      <div className="mb-4 space-y-1">
        <h2 className="text-2xl font-extrabold tracking-tight text-text">Vendosni fjalëkalimin tuaj</h2>
        <p className="font-serif text-base text-muted">
          Fjalëkalimi që morët nga administratori është i përkohshëm. Zgjidhni një të ri për të
          vazhduar.
        </p>
      </div>
      <PasswordChangeForm onDone={() => navigate("/", { replace: true })} />
      <button
        type="button"
        className="link mt-4 text-base text-muted"
        onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/hyr") })}
      >
        Dil
      </button>
    </AuthLayout>
  );
}

export function AccountPage() {
  const me = useMe();
  return (
    <div className="space-y-8">
      <PageHeader title="Llogaria ime" kicker={`@${me.data?.username ?? ""}`} />
      {/* The form keeps a form's width; the account's details fill the rest of the row. */}
      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,32rem)_minmax(0,1fr)]">
        <Card>
          <CardHeader
            title="Ndrysho fjalëkalimin"
            description="Pas ndryshimit, seancat e tjera mbyllen automatikisht."
          />
          <div className="p-5">
            <PasswordChangeForm />
          </div>
        </Card>
        {me.data && (
          <Card>
            <CardHeader title="Llogaria" description="Rolin dhe emrin i ndryshon një administrator." />
            <dl className="grid gap-x-10 gap-y-5 p-5 sm:grid-cols-2 2xl:grid-cols-4">
              <div className="border-t border-border pt-2">
                <dt className="text-sm text-muted">Emri</dt>
                <dd className="text-lg font-semibold">{me.data.display_name || "—"}</dd>
              </div>
              <div className="border-t border-border pt-2">
                <dt className="text-sm text-muted">Përdoruesi</dt>
                <dd className="font-mono text-base">{me.data.username}</dd>
              </div>
              <div className="border-t border-border pt-2">
                <dt className="text-sm text-muted">Roli</dt>
                <dd>
                  <span className="text-lg font-semibold">{ROLE_LABELS[me.data.role]}</span>
                  <span className="block text-sm text-muted">{ROLE_DESCRIPTIONS[me.data.role]}</span>
                </dd>
              </div>
              <div className="border-t border-border pt-2">
                <dt className="text-sm text-muted">Llogaria u krijua</dt>
                <dd className="text-base">{formatDate(me.data.created_at)}</dd>
              </div>
            </dl>
          </Card>
        )}
      </div>
    </div>
  );
}
