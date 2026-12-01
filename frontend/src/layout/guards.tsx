import { Navigate, useLocation } from "react-router";
import { Alert } from "../components/ui/Alert";
import { PageLoader } from "../components/ui/Spinner";
import type { Role, User } from "../lib/api";
import { useMe } from "../lib/auth";
import { AppShell } from "./AppShell";

/** The whole app sits behind this: no data is reachable without a session. */
export function ProtectedApp() {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) return <PageLoader />;
  if (me.isError)
    return (
      <div className="mx-auto max-w-md p-6">
        <Alert tone="danger" title="Nuk mund të lidhemi me serverin">
          {me.error.message}
        </Alert>
      </div>
    );
  if (!me.data) return <Navigate to="/hyr" replace state={{ from: location.pathname }} />;
  if (me.data.must_change_password) return <Navigate to="/ndrysho-fjalekalimin" replace />;
  return <AppShell user={me.data} />;
}

export function RequireRole({
  roles,
  user,
  children,
  message = "Kjo faqe është vetëm për administratorët.",
}: {
  roles: Role[];
  user: User | null | undefined;
  children: React.ReactNode;
  message?: string;
}) {
  if (!user || !roles.includes(user.role)) {
    return (
      <Alert tone="warning" title="Nuk keni leje">
        {message}
      </Alert>
    );
  }
  return <>{children}</>;
}
