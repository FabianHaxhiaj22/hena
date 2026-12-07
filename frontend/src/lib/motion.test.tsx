import { render, screen } from "@testing-library/react";
import { useRef } from "react";
import { describe, expect, it } from "vitest";
import { Logo } from "../components/Brand";
import { LevelMeter } from "../components/RiskLevel";
import { PageLoader, Spinner } from "../components/ui/Spinner";
import { reducedMotion, useScrollReveal } from "./motion";

function Page() {
  const ref = useRef<HTMLDivElement>(null);
  useScrollReveal(ref, "/");
  return (
    <div ref={ref}>
      <section>Një seksion</section>
    </div>
  );
}

describe("motion", () => {
  it("counts as reduced motion where the browser cannot say (tests, old browsers)", () => {
    expect(reducedMotion()).toBe(true);
  });

  it("never hides content when motion is off", () => {
    render(<Page />);
    expect(screen.getByText("Një seksion")).not.toHaveClass("rv-wait");
  });

  it("marks the verdict's filled squares so they can fill one by one", () => {
    const { container } = render(<LevelMeter level="mesem" animate />);
    const squares = container.querySelectorAll(".meter-anim > span");
    expect(squares).toHaveLength(3);
    expect(Array.from(squares).map((s) => s.hasAttribute("data-on"))).toEqual([true, true, false]);
  });

  it("draws the logo at its phase, without the animation, when motion is off", () => {
    const { container } = render(<Logo />);
    expect(container.querySelector("animate")).toBeNull();
    expect(container.querySelector("path")).toHaveAttribute("d", "M16 2a14 14 0 0 1 0 28a7.5 14 0 0 0 0-28z");
  });

  it("loads with skeletons and a label for screen readers, and nothing spins", () => {
    const { container } = render(
      <>
        <PageLoader />
        <Spinner />
      </>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Duke u ngarkuar…");
    expect(container.querySelectorAll(".skeleton").length).toBeGreaterThan(3);
    expect(container.querySelector(".animate-spin")).toBeNull();
  });
});
