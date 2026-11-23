import { render, screen } from "@testing-library/react";
import { ProvenanceBadge } from "./ProvenanceBadge";

describe("ProvenanceBadge", () => {
  it.each([
    ["real", "Real"],
    ["derived", "E nxjerrë nga dokumenti"],
    ["simulated", "I simuluar"],
  ] as const)("renders the %s label", (origin, label) => {
    render(<ProvenanceBadge origin={origin} />);
    const badge = screen.getByText(label);
    expect(badge.closest("[data-origin]")).toHaveAttribute("data-origin", origin);
  });
});
