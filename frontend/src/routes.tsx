import { QueryClient } from "@tanstack/react-query";
import type { RouteObject } from "react-router";
import { ProtectedApp } from "./layout/guards";
import { AccountPage, ChangePasswordPage } from "./pages/ChangePasswordPage";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { MethodologyPage } from "./pages/MethodologyPage";
import { NetworkPage } from "./pages/NetworkPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { AdminUsersPage } from "./pages/UsersPage";

export const routes: RouteObject[] = [
  { path: "/hyr", element: <LoginPage /> },
  { path: "/ndrysho-fjalekalimin", element: <ChangePasswordPage /> },
  {
    path: "/",
    element: <ProtectedApp />,
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "rrjeti", element: <NetworkPage /> },
      { path: "admin/perdoruesit", element: <AdminUsersPage /> },
      { path: "metodologjia", element: <MethodologyPage /> },
      { path: "llogaria", element: <AccountPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } },
  });
}
