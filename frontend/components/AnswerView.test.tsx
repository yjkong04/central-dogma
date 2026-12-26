import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AnswerView } from "./AnswerView";
import type { Citation } from "@/lib/types";

const text = (id: string): Citation => ({
  modality: "text", paper_id: "P", source_id: id, section: "Results", figure_label: null, image_uri: null, snippet: id, score: 0.9,
});
const cites = [text("c1"), text("c2")];

describe("AnswerView", () => {
  it("opens the source a marker names", () => {
    const onOpen = vi.fn();
    render(<AnswerView answer="It plateaus [1][2]." citations={cites} activeSourceId="c1" onOpenSource={onOpen} />);
    expect(screen.getByRole("button", { name: "Open source 1, Results" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Open source 2, Results" }));
    expect(onOpen).toHaveBeenCalledWith("c2");
  });
  it("says so when the answer cites no sources", () => {
    render(<AnswerView answer="Plain prose." citations={[]} activeSourceId={null} onOpenSource={() => {}} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("This answer cites no sources");
    expect(screen.queryByText(/Based on/)).not.toBeInTheDocument();
  });
});
