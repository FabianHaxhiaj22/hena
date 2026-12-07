import { QueryClient } from "@tanstack/react-query";
import type { RouteObject } from "react-router";
import { ProtectedApp } from "./layout/guards";
import { AboutPage } from "./pages/AboutPage";
import { CompanyPage } from "./pages/CompanyPage";
import { FeedbackPage } from "./pages/FeedbackPage";
import { AccountPage, ChangePasswordPage } from "./pages/ChangePasswordPage";
import { HomePage } from "./pages/HomePage";
import { InstitutionDetailPage, InstitutionsPage } from "./pages/InstitutionsPage";
import { LoginPage } from "./pages/LoginPage";
import { MethodologyPage } from "./pages/MethodologyPage";
import { NetworkPage } from "./pages/NetworkPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { TenderDetailPage } from "./pages/TenderDetailPage";
import { TendersPage } from "./pages/TendersPage";
import { AdminUsersPage } from "./pages/UsersPage";
import { WhatIfPage } from "./pages/WhatIfPage";

export const routes: RouteObject[] = [
  { path: "/hyr", element: <LoginPage /> },
  { path: "/ndrysho-fjalekalimin", element: <ChangePasswordPage /> },
  {
    path: "/",
    element: <ProtectedApp />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "tenderet", element: <TendersPage /> },
      { path: "tenderet/:id", element: <TenderDetailPage /> },
      { path: "kompanite/:id", element: <CompanyPage /> },
      { path: "institucionet", element: <InstitutionsPage /> },
      { path: "institucionet/:id", element: <InstitutionDetailPage /> },
      { path: "rrjeti", element: <NetworkPage /> },
      { path: "vleresimet", element: <FeedbackPage /> },
      { path: "admin/perdoruesit", element: <AdminUsersPage /> },
      { path: "eksploro", element: <WhatIfPage /> },
      { path: "metodologjia", element: <MethodologyPage /> },
      { path: "rreth-nesh", element: <AboutPage /> },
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
