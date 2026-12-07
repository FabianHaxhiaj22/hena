import { Link } from "react-router";
import { DISCLAIMER } from "../components/Brand";
import { PageHeader, SectionHead } from "../components/ui/Card";

/** The team. Names and roles only: no emails, phones or other contact details. */
const TEAM: { name: string; initials: string; role: string; work: string }[] = [
  {
    name: "Fabian Haxhiaj",
    initials: "FH",
    role: "Të dhënat, cloud dhe analiza e rrjetit",
    work: "Të dhënat sintetike, infrastruktura dhe rrjeti i kompanive (grupet, rotacioni, përqendrimi).",
  },
  {
    name: "Avni Zeneli",
    initials: "AZ",
    role: "Modeli i rrezikut dhe vlerësimi",
    work: "Treguesit e rrezikut, modeli dhe matjet e verbëra që tregojnë sa mirë funksionon.",
  },
  {
    name: "Arbi Varvarica",
    initials: "AV",
    role: "Modeli gjuhësor dhe platforma",
    work: "Leximi i dokumenteve me Gemini, «Ma shpjego» dhe faqet që po lexoni.",
  },
];

export function AboutPage() {
  return (
    <div className="space-y-16">
      <PageHeader title="Rreth nesh" kicker="Projekti">
        Hëna tregon si mund të ndihmojë inteligjenca artificiale në leximin e prokurimeve publike të shëndetësisë: ku
        të shikosh më parë, dhe pse.
      </PageHeader>

      <section className="grid gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
          <SectionHead title="Pse Hëna" as="h3" thin />
          <div className="max-w-measure space-y-4 font-serif text-lg leading-relaxed">
            <p>
              Çdo vit shpallen qindra tenderë për spitale dhe qendra shëndetësore. Askush nuk mund t’i lexojë të
              gjithë. Hëna i rendit sipas sinjaleve të rrezikut, që një gazetar, studiues ose auditues të fillojë nga
              ata që meritojnë më shumë vëmendje.
            </p>
            <p>
              Emri vjen nga hëna: drita e saj nuk e ndriçon gjithçka, por mjaftueshëm për të parë ku të shkelësh. {DISCLAIMER} Të
              dhënat janë sintetike; si u ndërtuan dhe sa mirë funksionon modeli, e shpjegojmë te{" "}
              <Link to="/metodologjia" className="link font-sans font-semibold">
                Metodologjia
              </Link>
              .
            </p>
          </div>
        </div>
        <div>
          <SectionHead title="Universiteti Polis" as="h3" thin />
          <div className="max-w-measure space-y-4 font-serif text-lg leading-relaxed">
            <p>
              Hëna është projekti ynë për lëndën e Inteligjencës Artificiale në Universitetin Polis në Tiranë. E
              ndërtuam në faza, me një rishikim pas secilës: të dhënat, modeli i rrezikut, rrjeti, modeli gjuhësor
              dhe në fund platforma.
            </p>
          </div>
        </div>
      </section>

      <section>
        <SectionHead title="Ekipi" />
        <ul className="grid gap-8 md:grid-cols-3">
          {TEAM.map((m) => (
            <li key={m.name} className="flex gap-5 border-t-2 border-rule pt-5">
              <span
                className="grid size-16 shrink-0 place-items-center rounded-full bg-text text-xl font-extrabold tracking-tight text-bg"
                aria-hidden="true"
              >
                {m.initials}
              </span>
              <div>
                <h3 className="text-xl font-bold tracking-tight">{m.name}</h3>
                <p className="font-semibold text-muted">{m.role}</p>
                <p className="mt-2 font-serif text-base">{m.work}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="max-w-measure">
        <SectionHead title="Si e ndërtuam" as="h3" thin />
        <p className="font-serif text-lg leading-relaxed">
          Platformën e ndërtuam me ndihmën e mjeteve të inteligjencës artificiale për programim dhe shkrim. Ato
          shkruan pjesë të kodit, të testeve dhe të teksteve; ne i drejtuam, i rishikuam në çdo fazë dhe mbajmë
          përgjegjësi për rezultatin. Gabimet që mund të kenë mbetur janë tonat.
        </p>
      </section>
    </div>
  );
}
