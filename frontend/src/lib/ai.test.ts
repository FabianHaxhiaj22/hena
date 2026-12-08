import { describe, expect, it } from "vitest";
import { FALLBACK_REASONS, fallbackReasonText } from "./ai";

describe("fallbackReasonText", () => {
  it("has Albanian text for every code the API sends", () => {
    // The same list as app.llm.client.REASONS in the backend.
    const codes = [
      "disabled",
      "no_key",
      "unknown_provider",
      "key_rejected",
      "rate_limited",
      "provider_error",
      "unreachable",
      "declined",
      "truncated",
      "empty_answer",
      "invalid_answer",
      "guard_rejected",
    ];
    expect(Object.keys(FALLBACK_REASONS).sort()).toEqual([...codes].sort());
    for (const code of codes) expect(fallbackReasonText(code)).not.toContain("_");
  });

  it("never shows an unknown code or text raw", () => {
    for (const odd of ["provider error 503", "toString", "__proto__", ""])
      expect(fallbackReasonText(odd)).toBe("modeli gjuhësor nuk u përdor");
  });
});
