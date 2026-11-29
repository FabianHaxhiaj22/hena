import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { makeQueryClient } from "../routes";
import { ExplainCard } from "./ExplainCard";

function mockApi(handlers: Record<string, unknown>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const body = handlers[url];
      return new Response(
        JSON.stringify(body ?? { detail: "Tenderi nuk u gjet." }),
        {
          status: body ? 200 : 404,
          headers: { "Content-Type": "application/json" },
        },
      );
    }),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("Ma shpjego", () => {
  it("looks up a tender and shows its explanation and document analysis", async () => {
    mockApi({
      "/api/tenders/lookup?key=SIN-T-000007": {
        id: 7,
        key: "SIN-T-000007",
        title: "Blerje antibiotikësh",
        has_document: true,
      },
      "/api/tenders/7/explanation": {
        tender: { id: 7, key: "SIN-T-000007" },
        mode: "template",
        paragraphs: [
          "Ofertoi vetëm një kompani.",
          "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
        ],
        fallback_reason: "no API key",
        cached: false,
        disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
      },
      "/api/tenders/7/document": {
        tender: { id: 7, key: "SIN-T-000007", title: "Blerje antibiotikësh" },
        document: { key: "SIN-D-00001", kind: "kriteret", text: "…" },
        analyses: [
          {
            mode: "rules",
            provider: null,
            llm_model: null,
            item: "Amoksicilinë",
            quantity: 1200,
            unit: "kuti",
            quantity_evidence: "Sasia: 1200 kuti",
            unit_price: 250,
            tailored: false,
            tailored_requirements: [],
            fallback_reason: null,
          },
        ],
        note: "",
      },
    });
    render(
      <QueryClientProvider client={makeQueryClient()}>
        <ExplainCard />
      </QueryClientProvider>,
    );
    await userEvent.type(
      screen.getByLabelText("Kodi i tenderit"),
      "SIN-T-000007",
    );
    await userEvent.click(screen.getByRole("button", { name: /Ma shpjego/ }));
    expect(
      await screen.findByText("Ofertoi vetëm një kompani."),
    ).toBeInTheDocument();
    expect(screen.getByText(/jo provë korrupsioni/)).toBeInTheDocument();
    expect(await screen.findByText(/Sasia: 1.200 kuti/)).toBeInTheDocument();
  });

  it("shows an error for an unknown tender", async () => {
    mockApi({});
    render(
      <QueryClientProvider client={makeQueryClient()}>
        <ExplainCard />
      </QueryClientProvider>,
    );
    await userEvent.type(
      screen.getByLabelText("Kodi i tenderit"),
      "SIN-T-999999",
    );
    await userEvent.click(screen.getByRole("button", { name: /Ma shpjego/ }));
    expect(await screen.findByText("Tenderi nuk u gjet.")).toBeInTheDocument();
  });
});
