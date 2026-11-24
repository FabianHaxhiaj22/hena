import { Card } from "../components/ui/Card";

const MENDELEY_CITATION = {
  authors: "Veljanov, Z. & Fazekas, M.",
  year: "2026",
  title:
    "Public Procurement, Companies, and Contracting Networks: Sources, Structure and Documentation",
  version: "Version 2",
  publisher: "Mendeley Data",
  doi: "10.17632/nfhtfwn5nk.2",
  license: "CC BY-NC-SA 4.0",
  licenseUrl: "https://creativecommons.org/licenses/by-nc-sa/4.0/",
};

export function MethodologyPage() {
  const c = MENDELEY_CITATION;
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Metodologjia</h1>
      </header>

      <Card className="max-w-3xl space-y-4 p-6">
        <h2 className="text-base font-semibold">Të dhënat</h2>
        <p className="text-sm leading-relaxed text-text/90">
          Të gjitha të dhënat në Hëna janë sintetike: spitalet, institucionet, kompanitë, NIPT-et
          dhe tenderët janë krijuar artificialisht dhe nuk përkojnë me asnjë subjekt real. Ato
          janë gjeneruar nga një model i kalibruar vetëm me statistika përmbledhëse (jo me
          regjistra individualë) të prokurimeve publike shqiptare në sektorin e shëndetësisë
          2013–2025: përqindja e tenderëve me një ofertues, pesha e prokurimeve me vlerë të
          vogël, përzierja e procedurave, shpërndarja e vlerave dhe e afateve, si dhe shkalla e
          ankesave në KPP. Për të testuar modelin e rrezikut, në të dhëna janë futur edhe
          anomali të planifikuara, çelësi i të cilave ruhet veçmas dhe nuk përdoret nga
          llogaritja e rezultateve.
        </p>
        <div className="space-y-2 border-t border-border pt-4 text-xs text-muted">
          <p className="font-medium text-text">Burimet e statistikave</p>
          <p>
            {c.authors} ({c.year}). <em>{c.title}</em>. {c.publisher}, {c.version}.{" "}
            <a
              className="text-primary underline-offset-2 hover:underline"
              href={`https://doi.org/${c.doi}`}
              target="_blank"
              rel="noreferrer"
            >
              doi:{c.doi}
            </a>
            . Licenca{" "}
            <a
              className="text-primary underline-offset-2 hover:underline"
              href={c.licenseUrl}
              target="_blank"
              rel="noreferrer"
            >
              {c.license}
            </a>
            . Të dhënat për Shqipërinë burojnë nga Agjencia e Prokurimit Publik (app.gov.al).
            Hëna përdor vetëm statistika të agreguara prej tyre; të dhënat sintetike shpërndahen
            me të njëjtën licencë.
          </p>
          <p>
            Komisioni i Prokurimit Publik: ankesat në formatin OCDS, Open Contracting Data
            Registry,{" "}
            <a
              className="text-primary underline-offset-2 hover:underline"
              href="https://data.open-contracting.org/en/publication/134"
              target="_blank"
              rel="noreferrer"
            >
              publikimi 134
            </a>
            , licenca CC BY 4.0 (vetëm statistika të agreguara).
          </p>
        </div>
      </Card>
    </div>
  );
}
