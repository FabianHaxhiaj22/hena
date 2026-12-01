import { LockKeyhole } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router";
import { Disclaimer, Wordmark } from "../components/Brand";
import { Alert } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";

import { Field, Input } from "../components/ui/Field";
import { PageLoader } from "../components/ui/Spinner";
import { useLogin, useMe } from "../lib/auth";

/** Login and first-password pages: an ink panel with the name, the form on paper. */
export function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <div className="flex flex-col justify-between gap-10 bg-mast px-6 py-8 text-mast-fg sm:px-10 lg:px-16 lg:py-14">
        <Wordmark />
        <div className="max-w-xl">
          <h1 className="text-4xl font-extrabold tracking-[-0.04em] sm:text-5xl">
            Sinjale rreziku në prokurimet e shëndetësisë.
          </h1>
          <p className="mt-4 font-serif text-xl text-mast-muted">
            Hëna lexon tenderët dhe nxjerr në pah ata që duhen parë më nga afër.
          </p>
        </div>
        <p className="hidden text-sm text-mast-muted lg:block">Projekt studentor · Universiteti Polis</p>
      </div>
      <div className="flex flex-col justify-center gap-6 px-6 py-10 sm:px-10">
        <div className="w-full max-w-sm border-t-[3px] border-rule pt-6 lg:mx-auto">{children}</div>
        <Disclaimer className="max-w-sm lg:mx-auto lg:w-full" />
      </div>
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
          <h2 className="text-2xl font-extrabold tracking-tight text-text">Hyr në llogari</h2>
          <p className="mt-1 font-serif text-base text-muted">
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
