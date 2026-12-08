/** Plain-Albanian meaning of every technical term the pages use. */
export const GLOSSARY: Record<string, string> = {
  HHI: "Indeksi Herfindahl–Hirschman: sa të përqendruara janë shpenzimet te pak furnitorë. 0 = shumë furnitorë, 1 = një furnitor i vetëm.",
  SHAP: "Metodë që tregon sa i shtoi rezultatit secila veçori e tenderit.",
  AUC: "Sa mirë i rendit modeli tenderët me anomali mbi të tjerët. 0,5 = hamendje, 1 = renditje e përsosur.",
  Louvain: "Metodë që gjen grupe në rrjet: nyje që lidhen më shumë me njëra-tjetrën se me pjesën tjetër.",
  "Isolation Forest": "Model që gjen tenderë të pazakontë, të ndryshëm nga të ngjashmit e tyre.",
  modulariteti: "Sa qartë ndahet rrjeti në grupe. Mbi 0,3 do të thotë grupe të dallueshme.",
  p: "Gjasat që ky model të ndodhë rastësisht. Sa më e vogël, aq më pak rastësi.",
  "noisy-OR": "Si bashkohen treguesit: secili shton rrezik, por çdo tregues i ri shton pak më pak.",
  rezultati:
    "Renditje nga 0 deri në 100. Modeli v3 e krahason tenderin gjysmë me të gjithë tenderët, gjysmë me nënsektorin e vet: 90 do të thotë ndër 10% më të rrezikshmit e gjithë listës. Te v2 renditja ishte vetëm brenda nënsektorit.",
  LLM: "Model gjuhësor (këtu Gemini) që lexon dhe shkruan tekst.",
  "TF-IDF": "Mënyrë për t’i kthyer fjalët e titullit në numra, që t’i lexojë klasifikuesi.",
  KPP: "Komisioni i Prokurimit Publik: aty ankohen ofertuesit kundër një tenderi.",
  NIPT: "Numri i identifikimit të biznesit. Këtu janë sintetikë (SIN…).",
  recall: "Sa nga rastet e vërteta u gjetën.",
  saktësia: "Sa nga rastet e gjetura ishin të vërteta.",
  rotacion:
    "Një grup i vogël kompanish (2–3) që fitojnë me radhë te i njëjti blerës, më rregullisht se rastësia, ndërsa të tjerat bëjnë oferta mbuluese.",
  "oferta mbuluese": "Ofertë që humbet, që tenderi të duket se pati konkurrencë.",
  "fondi limit": "Vlera më e lartë që institucioni lejohet të paguajë për tenderin.",
  "furnitorë efektivë": "Sa furnitorë të barabartë do të jepnin të njëjtin përqendrim (1 / HHI).",
  kappa: "Kappa e Cohen-it: sa pajtohen dy analistë përtej rastësisë. 1 = pajtim i plotë, 0 = sa do të jepte rastësia.",
  nënsektori:
    "Grupi i blerjes (p.sh. ilaçe, laborator). Gjysma e rezultatit të v3 vjen nga krahasimi me tenderët e nënsektorit të vet.",
};
