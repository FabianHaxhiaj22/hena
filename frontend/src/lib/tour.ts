import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { post, type User } from "./api";
import { ME_KEY } from "./auth";

export interface Step {
  /** data-tour value of the area to light up; the first visible one is used. */
  targets: string[];
  title: string;
  body: string;
}

export const TOUR_STEPS: Step[] = [
  {
    targets: ["hero"],
    title: "Mirë se vini në Hëna",
    body: "Hëna rendit tenderët e shëndetësisë sipas sinjaleve të rrezikut, që të dini ku të shikoni më parë. Janë sinjale, jo prova.",
  },
  {
    targets: ["search"],
    title: "Kërkoni tenderë",
    body: "Shkruani një fjalë, një blerës ose një kod tenderi. Filtrat e tjerë (viti, vlera, sinjalet) janë te faqja Tenderët.",
  },
  {
    targets: ["top"],
    title: "Filloni nga këtu",
    body: "Pesë tenderët me më shumë sinjale. Në Hëna e kuqja do të thotë gjithmonë rrezik, dhe tri shtyllat tregojnë nivelin.",
  },
  {
    targets: ["stats"],
    title: "Pamja e përgjithshme",
    body: "Sa tenderë ka në secilin nivel, si ndryshojnë ndër vite dhe cilat sinjale ndizen më shpesh. Klikoni një sinjal për t’i parë.",
  },
  {
    targets: ["nav", "menu"],
    title: "Institucionet, rrjeti, metodologjia",
    body: "Nga menuja: renditja e blerësve, rrjeti i kompanive që fitojnë te ata, dhe si llogaritet çdo numër.",
  },
  {
    targets: ["help"],
    title: "Udhëzuesi mbetet këtu",
    body: "Mund ta hapni sërish kur të doni nga ky buton.",
  },
];

/**
 * A short tour of the home page: each step dims the page and lights up one area.
 * It opens by itself on a user's first login (until finished or skipped, which the
 * server remembers per user) and from the help button at any time.
 */
export function useTour(user: User) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const seen = useMutation({
    mutationFn: () => post<User>("/api/auth/tour-seen"),
    onSuccess: (u) => qc.setQueryData(ME_KEY, u),
  });

  // First login: the server says the tour was never seen (null, not just missing).
  const [auto, setAuto] = useState(user.tour_seen_at === null);
  if (auto && !open) {
    setAuto(false);
    setOpen(true);
  }

  const start = useCallback(() => {
    if (location.pathname !== "/") navigate("/");
    setOpen(true);
  }, [location.pathname, navigate]);

  const close = useCallback(() => {
    setOpen(false);
    if (!user.tour_seen_at) seen.mutate();
  }, [user.tour_seen_at, seen]);

  // The tour shows the home page; opening it elsewhere goes home first.
  useEffect(() => {
    if (open && location.pathname !== "/") navigate("/");
  }, [open, location.pathname, navigate]);

  return { open: open && location.pathname === "/", start, close };
}
