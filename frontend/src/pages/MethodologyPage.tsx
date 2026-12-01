import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Card } from "../components/ui/Card";
import { api } from "../lib/api";
import { formatNumber } from "../lib/format";
import { FLAG_GROUP_LABELS, type RiskMeta } from "../lib/platform";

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

interface LlmStatus {
  mode: "llm" | "rules";
  provider: string | null;
  model: string | null;
  reason: string | null;
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <Card id={id} className="max-w-3xl scroll-mt-6 space-y-3 p-6">
      <h2 className="text-base font-semibold">{title}</h2>
      <div className="space-y-3 text-sm leading-relaxed text-text/90">{children}</div>
    </Card>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border">
      <table className="w-full text-left text-sm">
        <thead className="bg-surface-2 text-xs text-muted">
          <tr>
            {head.map((h, i) => (
              <th key={h} className={`px-3 py-2 font-medium ${i > 0 ? "text-right" : ""}`}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j} className={`px-3 py-1.5 ${j > 0 ? "text-right tabular-nums" : ""}`}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const TOC = [
  ["te-dhenat", "Të dhënat sintetike"],
  ["modeli", "Modeli i rrezikut v2"],
  ["nivelet", "Nivelet e rrezikut"],
  ["matjet", "Matjet (benchmark)"],
  ["rrjeti", "Rrjeti i kompanive"],
  ["llm", "Dokumentet, LLM dhe «Ma shpjego»"],
  ["burimet", "Burimet dhe licenca"],
] as const;

export function MethodologyPage() {
  const c = MENDELEY_CITATION;
  const meta = useQuery({
    queryKey: ["risk-meta"],
    queryFn: () => api<RiskMeta>("/api/risk/meta"),
    staleTime: 5 * 60_000,
  });
  const llm = useQuery({
    queryKey: ["llm-status"],
    queryFn: () => api<LlmStatus>("/api/llm/status"),
  });
  const w = meta.data?.weights;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Metodologjia</h1>
        <p className="max-w-3xl text-sm text-muted">
          Si llogaritet çdo numër në Hëna, çfarë u mat dhe ku janë kufijtë. Rezultati tregon
          sinjale rreziku, jo provë korrupsioni.
        </p>
        <nav aria-label="Përmbajtja" className="flex max-w-3xl flex-wrap gap-2 pt-1">
          {TOC.map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              className="rounded-full border border-border bg-surface px-3 py-1 text-xs hover:bg-surface-2"
            >
              {label}
            </a>
          ))}
        </nav>
      </header>

      <Section id="te-dhenat" title="Të dhënat sintetike">
        <p>
          Të gjitha të dhënat në Hëna janë sintetike: spitalet, institucionet, kompanitë, NIPT-et
          dhe tenderët janë krijuar artificialisht dhe nuk përkojnë me asnjë subjekt real. Ato janë
          gjeneruar nga një model i kalibruar vetëm me statistika përmbledhëse (jo me regjistra
          individualë) të prokurimeve publike shqiptare në sektorin e shëndetësisë 2013–2025:
          përqindja e tenderëve me një ofertues, pesha e prokurimeve me vlerë të vogël, përzierja e
          procedurave, shpërndarja e vlerave dhe e afateve, si dhe shkalla e ankesave në KPP.
        </p>
        <p>
          Kompanitë kanë pronarë anonimë (kode si «P-0047», asnjëherë emra), që lejojnë të gjenden
          kompanitë motra pa ruajtur asnjë person. Për të testuar modelet, në të dhëna janë futur
          anomali të planifikuara (p.sh. fitues i përsëritur, blerje të copëzuara, rotacion,
          konkurrencë e rreme mes kompanive motra). Pozicioni i tyre varet nga një farë e fshehtë
          dhe çelësi ruhet në një skedar të veçantë, që nuk e lexon as aplikacioni as modeli: vetëm
          skripti i vlerësimit, një herë, pasi rezultatet janë ngrirë.
        </p>
      </Section>

      <Section id="modeli" title="Modeli i rrezikut v2">
        <p>
          Çdo tender merr një rezultat 0–100 dhe arsyet e tij. Modeli v2 është i ngrirë: kodi dhe
          pragjet nuk ndryshohen pas vlerësimit
          {meta.data?.model_version && (
            <>
              {" "}
              (versioni <code className="text-xs">{meta.data.model_version}</code>)
            </>
          )}
          . Ai bashkon dy burime:
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong>Njëmbëdhjetë tregues</strong> (rregulla të shpjegueshme). Secili ka një forcë
            0–1 dhe një peshë. Bashkohen si prova të pavarura (noisy-OR): rregulli = 1 − Π(1 −
            peshë × forcë). Më shumë prova rrisin gjithmonë rezultatin, por me rritje gjithnjë e
            më të vogël.
          </li>
          <li>
            <strong>Isolation Forest</strong>, një detektor anomalish që gjen tenderë të ndryshëm
            nga të ngjashmit e tyre. Ka vetëm 10% të peshës: rendit tenderët me prova të ngjashme,
            por nuk mund të kalojë një tender pa tregues mbi një me tregues. Kontributi i tij
            shpjegohet me SHAP.
          </li>
          <li>
            <strong>Rezultati</strong> = renditja (përqindëshi) e 0,9 × rregulli + 0,1 × anomalia
            brenda nënsektorit. 95 do të thotë: më i rrezikshëm se 95% e tenderëve të të njëjtit
            nënsektor.
          </li>
        </ul>
        {meta.data && (
          <Table
            head={["Treguesi", "Grupi", "Pesha"]}
            rows={meta.data.flags.map((f) => [
              f.label,
              FLAG_GROUP_LABELS[f.group],
              w ? formatNumber(w[f.code], 2) : "—",
            ])}
          />
        )}
        <p className="text-xs text-muted">
          Pragjet vijnë nga statistikat reale të kalibrimit (p.sh. fitues i përsëritur nga 21%,
          mediana reale, deri në 64%, përqindëshi i 95-të), nga standarde të botuara (HHI &gt; 0,25
          «shumë i përqendruar», udhëzimet e OECD për marrëveshjet në oferta) ose nga arsyetimi i
          shkruar pranë çdo vlere në kod. Asnjë prag nuk u zgjodh duke parë rezultatet e matjeve.
        </p>
      </Section>

      <Section id="nivelet" title="Nivelet e rrezikut">
        <p>
          Faqet tregojnë së pari nivelin, pastaj numrin. Nivelet janë breza të renditjes:
        </p>
        <Table
          head={["Niveli", "Rezultati", "Pjesa e nënsektorit"]}
          rows={[
            ["i lartë", "≥ 90", "10% më të rrezikshmit"],
            ["i mesëm", "70 – 89,9", "20% pasardhës"],
            ["i ulët", "< 70", "70% e tjerë"],
          ]}
        />
        <p>
          Pragu 90 është pika ku maten të gjitha raportet («10% e parë»). Brezat janë zgjedhje
          paraqitjeje: nuk ndryshojnë asnjë rezultat dhe nuk u përshtatën me çelësin e përgjigjeve.
          Meqë rezultati është renditje, rreth 10% e çdo nënsektori është «i lartë» gjithmonë: niveli
          thotë «më i rrezikshëm se shumica e të ngjashmëve», jo «i korruptuar».
        </p>
      </Section>

      <Section id="matjet" title="Matjet (benchmark)">
        <p>
          Çdo model u ngri në git para se të krijohej grupi i testit (v3, me farë të re të
          fshehtë); rezultatet u ngrinë para se të lexohej çelësi, dhe çelësi u lexua një herë.
          4 388 tenderë, nga të cilët 214 me anomali të planifikuara (4,9%).
        </p>
        <Table
          head={["Modeli i rrezikut (v3)", "v1", "v2"]}
          rows={[
            ["Saktësia në 50 të parët", "68%", "58%"],
            ["Saktësia në 214 të parët", "35%", "40%"],
            ["Anomali të gjetura në 10% e parë", "44%", "53%"],
            ["AUC", "0,82", "0,89"],
          ]}
        />
        <ul className="list-disc space-y-1 pl-5">
          <li>
            v2 është më i mirë në tërësi, por më i dobët në majë të listës (50 të parët).
          </li>
          <li>
            Rotacioni i planifikuar <strong>nuk u gjet</strong>: treguesi nuk u ndez në asnjë nga
            16 tenderët me rotacion (AUC 0,60). E raportojmë si dobësi.
          </li>
          <li>
            Vetëm pjesa e rregullave ka AUC 0,94: renditja brenda nënsektorit humbet një pjesë të
            sinjalit.
          </li>
          <li>Konkurrenca e rreme mes kompanive motra: treguesi u ndez në të 28 rastet.</li>
        </ul>
        <Table
          head={["Klasifikuesi i nënsektorit (shabllone të paparë)", "Rregullat", "Klasifikuesi"]}
          rows={[
            ["Tituj jo të përgjithshëm (1 160)", "67,0%", "50,8%"],
            ["Testi rrethor (shabllone të njohur)", "59,4%", "99,9%"],
          ]}
        />
        <p className="text-xs text-muted">
          Rregullat me fjalë kyçe fitojnë: klasifikuesi mëson shabllonet që ka parë, jo nënsektorin.
          Prandaj modeli i rrezikut përdor rregullat, dhe klasifikuesi shfaqet vetëm si mendim i
          dytë në faqen e tenderit.
        </p>
        <Table
          head={["Analiza e 300 dokumenteve", "Rregullat", "Gemini"]}
          rows={[
            ["Sasia (dhe çmimi për njësi)", "82,7%", "99,3%"],
            ["… formulime të reja (154)", "66,2%", "98,7%"],
            ["Kërkesa të përshtatura: saktësia", "63,5%", "100%"],
            ["Kërkesa të përshtatura: gjetja (recall)", "58,1%", "98,9%"],
          ]}
        />
      </Section>

      <Section id="rrjeti" title="Rrjeti i kompanive">
        <p>
          Institucionet dhe kompanitë janë nyje; një vijë lidh një institucion me një kompani që
          ka fituar te ai. Grupet (komunitetet) gjenden me metodën Louvain. Prej rrjetit vijnë tre
          tregues të modelit v2:
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong>Rotacioni i ofertave</strong>: dy kompani fitojnë me radhë te i njëjti
            institucion dhe atje nuk konkurrojnë vërtet (ose nuk ofertojnë bashkë, ose njëra humbet
            gjithmonë: ofertë mbuluese). Probabiliteti që kjo të ndodhë rastësisht duhet të jetë ≤
            0,25.
          </li>
          <li>
            <strong>Pronari i përbashkët</strong>: dy ofertues të të njëjtit tender kanë një pronar
            të përbashkët (kompani motra). Kodet e pronarëve nuk shfaqen kurrë.
          </li>
          <li>
            <strong>Përqendrimi</strong>: indeksi Herfindahl–Hirschman (HHI) i shpenzimeve të
            institucionit, i normalizuar për numrin e tenderëve, vetëm për fitoret e 3 furnitorëve
            kryesorë dhe për institucione me ≥ 10 tenderë.
          </li>
        </ul>
        {meta.data?.graph_version && (
          <p className="text-xs text-muted">
            Versioni i grafit: <code>{meta.data.graph_version}</code>
          </p>
        )}
      </Section>

      <Section id="llm" title="Dokumentet, LLM dhe «Ma shpjego»">
        <p>
          Për 300 tenderë furnizimi ka dokumente sintetike kriteresh. Prej tyre nxirret sasia (dhe
          çmimi për njësi = oferta fituese / sasia) dhe kërkesat që duken të përshtatura për një
          markë (markë pa «ose ekuivalent», «kompatibël vetëm me…», përmasa pa tolerancë).
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong>Modeli gjuhësor</strong>: Gemini (<code>gemini-3.1-flash-lite</code>) përgjigjet
            në një skemë JSON dhe kopjon provën nga dokumenti. Kodi mban vetëm atë që gjendet
            fjalë për fjalë në dokument: LLM mund të harrojë diçka, por nuk mund të shtojë një sasi
            ose kërkesë që nuk është në tekst.
          </li>
          <li>
            <strong>Rezerva</strong>: pa çelës API, ose kur thirrja dështon (429, 503, kohë e
            mbaruar, JSON i pavlefshëm), përdoren rregullat. Arsyeja ruhet dhe shfaqet.
          </li>
          <li>
            <strong>«Ma shpjego»</strong> shkruhet vetëm nga faktet e tenderit. Modeli i rishkruan
            ato në gjuhë të thjeshtë; përgjigja refuzohet nëse përmban një numër ose emër që nuk
            është te faktet, dhe atëherë shfaqet shablloni. Shënimi «jo provë korrupsioni» shtohet
            nga kodi, jo nga modeli.
          </li>
        </ul>
        {llm.data && (
          <p className="rounded-lg bg-surface-2 px-3 py-2 text-xs">
            Tani:{" "}
            {llm.data.mode === "llm"
              ? `modeli gjuhësor është aktiv (${llm.data.provider}, ${llm.data.model}).`
              : `përdoren rregullat dhe shabllonet${llm.data.reason ? ` (${llm.data.reason})` : ""}.`}{" "}
            Vetëm dokumente sintetike i dërgohen ofruesit.
          </p>
        )}
      </Section>

      <Section id="burimet" title="Burimet dhe licenca">
        <div className="space-y-2 text-xs text-muted">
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
            Hëna përdor vetëm statistika të agreguara prej tyre; të dhënat sintetike dhe eksportet
            CSV shpërndahen me të njëjtën licencë.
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
      </Section>
    </div>
  );
}
