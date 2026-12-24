import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import Page from "./page";
import * as api from "@/lib/api";
import answeredMarkers from "@/fixtures/answered_markers.json";
import refused from "@/fixtures/refused.json";
import type { AskResponse } from "@/lib/types";

beforeEach(() => vi.restoreAllMocks());

function ask(q: string) {
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: q } });
  fireEvent.click(screen.getByRole("button", { name: /ask/i }));
}

describe("Page", () => {
  it("shows seeded example questions before any ask", () => {
    render(<Page />);
    expect(screen.getByText(/PD-1\/PD-L1 immunotherapy/i)).toBeInTheDocument();
  });
  it("renders the answer and evidence panel on success", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(answeredMarkers as AskResponse);
    render(<Page />);
    ask("what does the figure show about dose");
    await waitFor(() => expect(screen.getByRole("button", { name: "Source 1: Results" })).toBeInTheDocument());
    expect(screen.getByRole("heading", { name: "Sources" })).toBeInTheDocument();
  });
  it("shows the refusal banner when refused", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(refused as AskResponse);
    render(<Page />);
    ask("what is the airspeed of a swallow");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/don't support an answer/i));
  });
  it("shows an error banner when the client throws", async () => {
    vi.spyOn(api, "ask").mockRejectedValue(new Error("couldn't reach the API"));
    render(<Page />);
    ask("what does the figure show about dose");
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("couldn't reach the API"));
  });
  it("highlights the source card when its inline marker is clicked", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(answeredMarkers as AskResponse);
    const { container } = render(<Page />);
    ask("what does the figure show about dose");
    const marker = await screen.findByRole("button", { name: "Source 1: Results" });
    fireEvent.click(marker);
    await waitFor(() =>
      expect(
        container.querySelector('[data-source-id="DEMO-0001:c2"]')
      ).toHaveAttribute("data-active", "true")
    );
  });
  it("returns to the start page and drops a late reply", async () => {
    let finish: (r: AskResponse) => void = () => {};
    vi.spyOn(api, "ask").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    render(<Page />);
    ask("what does the figure show about dose");
    fireEvent.click(screen.getByRole("button", { name: "Central Dogma" }));
    await act(async () => finish(answeredMarkers as AskResponse));
    expect(screen.getByText("Example questions")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Sources" })).not.toBeInTheDocument();
  });
});
