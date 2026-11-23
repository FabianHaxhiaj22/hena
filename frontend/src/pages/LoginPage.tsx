import { LockKeyhole } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router";
import { Disclaimer, Logo } from "../components/Brand";
import { Alert } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Field, Input } from "../components/ui/Field";
import { PageLoader } from "../components/ui/Spinner";
import { useLogin, useMe } from "../lib/auth";

export function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-6 px-4 py-10">
      <div className="flex flex-col items-center gap-3 text-center">
        <Logo className="size-12" />
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-text">Hëna</h1>
          <p className="text-sm text-muted">
            Tregues rreziku në prokurimet publike të shëndetësisë
          </p>
        </div>
      </div>
      <Card className="w-full max-w-sm p-6">{children}</Card>
      <Disclaimer className="max-w-sm text-center" />
    </div>
  );
}

export function LoginPage() {
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  if (me.isPending) return <PageLoader />;
  if (me.data) return <Navigate to="/" replace />;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate(
      { username: username.trim(), password },
      {
        onSuccess: (user) =>
          navigate(user.must_change_password ? "/ndrysho-fjalekalimin" : "/", { replace: true }),
      },
    );
  };

  return (
    <AuthLayout>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div>
          <h2 className="text-lg font-semibold text-text">Hyr në llogari</h2>
          <p className="text-sm text-muted">
            Platforma është me ftesë. Llogaritë krijohen nga administratori.
          </p>
        </div>
        {login.isError && <Alert tone="danger">{login.error.message}</Alert>}
        <Field label="Emri i përdoruesit">
          {(id) => (
            <Input
              id={id}
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          )}
        </Field>
        <Field label="Fjalëkalimi">
          {(id) => (
            <Input
              id={id}
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
        </Field>
        <Button
          type="submit"
          className="w-full"
          loading={login.isPending}
          disabled={!username || !password}
        >
          <LockKeyhole className="size-4" aria-hidden="true" />
          Hyr
        </Button>
      </form>
    </AuthLayout>
  );
}
