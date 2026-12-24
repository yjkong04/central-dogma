import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { StatusBanner } from "./StatusBanner";
import type { AskResponse } from "@/lib/types";

const answered: AskResponse = { answer: "a", citations: [], status: "answered", backend: "pgvector", confidence: 0.82, sections_covered: 2 };
const refused: AskResponse = { answer: "no", citations: [], status: "refused", backend: "demo", confidence: null, sections_covered: 0 };

describe("StatusBanner", () => {
  it("shows an error alert with a retry", () => {
    const onRetry = vi.fn();
    render(<StatusBanner response={null} error="couldn't reach the API" onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("couldn't reach the API");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalled();
  });
  it("explains a refusal as a status", () => {
    render(<StatusBanner response={refused} error={null} onRetry={() => {}} />);
    expect(screen.getByRole("status")).toHaveTextContent(/don't support an answer/i);
  });
  it("says so when the answer comes from synthetic demo data", () => {
    render(<StatusBanner response={{ ...answered, backend: "demo" }} error={null} onRetry={() => {}} />);
    expect(screen.getByRole("note")).toHaveTextContent(/synthetic/i);
  });
  it("stays out of the way for a real answer", () => {
    const { container } = render(<StatusBanner response={answered} error={null} onRetry={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
});
