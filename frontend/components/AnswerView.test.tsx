import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AnswerView } from "./AnswerView";
import type { Citation } from "@/lib/types";

const text = (id: string): Citation => ({
  modality: "text", paper_id: "P", source_id: id, section: "Results", figure_label: null, image_uri: null, snippet: id, score: 0.9,
});
const cites = [text("c1"), text("c2")];

describe("AnswerView", () => {
  it("gives each source behind a marker its own numbered button", () => {
    const onOpen = vi.fn();
    render(<AnswerView answer="It plateaus [Results]." citations={cites} activeSourceId="c1" onOpenSource={onOpen} />);
    expect(screen.getByRole("button", { name: "Open source 1, Results" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Open source 2, Results" }));
    expect(onOpen).toHaveBeenCalledWith("c2");
  });
  it("says so when the answer marks no sources", () => {
    render(<AnswerView answer="Plain prose." citations={cites} activeSourceId={null} onOpenSource={() => {}} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText(/doesn't mark which source/i)).toBeInTheDocument();
  });
});
