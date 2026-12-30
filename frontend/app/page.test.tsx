import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor, within, act } from "@testing-library/react";
import Page from "./page";
import * as api from "@/lib/api";
import answeredMarkers from "@/fixtures/answered_markers.json";
import refused from "@/fixtures/refused.json";
import type { AskResponse } from "@/lib/types";

beforeEach(() => vi.restoreAllMocks());

const Q = "what does the figure show about dose";

function ask(q: string) {
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: q } });
  fireEvent.click(screen.getByRole("button", { name: "Ask" }));
}
const reader = () => screen.findByRole("complementary", { name: "Sources" });
const questions = () => within(screen.getByRole("navigation", { name: "Your questions" }));

describe("Page", () => {
  it("shows seeded example questions before any ask", () => {
    render(<Page />);
    expect(screen.getByText(/PD-1\/PD-L1 immunotherapy/i)).toBeInTheDocument();
  });
  it("opens the first source beside the answer", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(answeredMarkers as AskResponse);
    render(<Page />);
    ask(Q);
    expect(within(await reader()).getByText("Source 1 of 2")).toBeInTheDocument();
  });
  it("opens a source in the reader when its citation is clicked", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(answeredMarkers as AskResponse);
    render(<Page />);
    ask(Q);
    fireEvent.click(await screen.findByRole("button", { name: "Open source 2, Figure 3" }));
    expect(within(await reader()).getByText("Source 2 of 2")).toBeInTheDocument();
  });
  it("explains a refusal and shows no reader", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(refused as AskResponse);
    render(<Page />);
    ask("what is the airspeed of a swallow");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent(/don't support an answer/i));
    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
  });
  it("retries a failed question in place", async () => {
    vi.spyOn(api, "ask")
      .mockRejectedValueOnce(new Error("couldn't reach the API"))
      .mockResolvedValueOnce(answeredMarkers as AskResponse);
    render(<Page />);
    ask(Q);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("couldn't reach the API"));
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await reader();
    expect(questions().getAllByRole("button")).toHaveLength(1);
  });
  it("keeps earlier questions and returns to them without asking again", async () => {
    const spy = vi.spyOn(api, "ask")
      .mockResolvedValueOnce(answeredMarkers as AskResponse)
      .mockResolvedValueOnce(refused as AskResponse);
    render(<Page />);
    ask(Q);
    await reader();
    ask("what is the airspeed of a swallow");
    await screen.findByText(/don't support an answer/i);
    fireEvent.click(questions().getByRole("button", { name: Q }));
    await reader();
    expect(spy).toHaveBeenCalledTimes(2);
  });
  it("files a late answer under its own question", async () => {
    let finish: (r: AskResponse) => void = () => {};
    vi.spyOn(api, "ask").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    render(<Page />);
    ask(Q);
    fireEvent.click(screen.getByRole("button", { name: "New question" }));
    await act(async () => finish(answeredMarkers as AskResponse));
    expect(screen.getByText("Example questions")).toBeInTheDocument();
    expect(screen.queryByRole("complementary")).not.toBeInTheDocument();
    fireEvent.click(questions().getByRole("button", { name: Q }));
    await reader();
  });
  it("lets a new question start while an earlier one is still running", () => {
    const spy = vi.spyOn(api, "ask").mockReturnValue(new Promise(() => {}));
    render(<Page />);
    ask(Q);
    fireEvent.click(screen.getByRole("button", { name: "New question" }));
    ask("a second question");
    expect(spy).toHaveBeenCalledTimes(2);
    expect(questions().getAllByRole("button")).toHaveLength(2);
  });
  it("opens each source from its top", async () => {
    vi.spyOn(api, "ask").mockResolvedValue(answeredMarkers as AskResponse);
    render(<Page />);
    ask(Q);
    const pane = await reader();
    pane.scrollTop = 200;
    fireEvent.click(screen.getByRole("button", { name: "Open source 2, Figure 3" }));
    expect(pane.scrollTop).toBe(0);
  });
  it("sends the question before with a follow-up, and shows how it was understood", async () => {
    const spy = vi.spyOn(api, "ask")
      .mockResolvedValueOnce({ ...answeredMarkers, question: Q, papers_searched: 18 } as AskResponse)
      .mockResolvedValueOnce({ ...answeredMarkers, question: "Does dose matter in mice?" } as AskResponse);
    render(<Page />);
    ask(Q);
    expect(await screen.findByText("Searched 18 papers, used 1 (1 passage and 1 figure)")).toBeInTheDocument();
    expect(screen.queryByText(/Understood as/)).not.toBeInTheDocument();
    expect(screen.getByLabelText("Your question")).toHaveAttribute("placeholder", "Ask a follow-up or a new question");
    ask("and in mice?");
    expect(await screen.findByText("Understood as: Does dose matter in mice?")).toBeInTheDocument();
    expect(spy.mock.calls[0][0]).toEqual({ question: Q });
    expect(spy.mock.calls[1][0]).toEqual({
      question: "and in mice?",
      previous: { question: Q, answer: answeredMarkers.answer, paper_ids: ["DEMO-0001"] },
    });
  });
  it("keeps the earlier answer in reach when a follow-up fails", async () => {
    const spy = vi.spyOn(api, "ask")
      .mockResolvedValueOnce({ ...answeredMarkers, question: Q } as AskResponse)
      .mockRejectedValueOnce(new Error("Not ready"))
      .mockResolvedValue({ ...answeredMarkers, question: Q } as AskResponse);
    render(<Page />);
    ask(Q);
    await reader();
    ask("and in mice?");
    await screen.findByText("Not ready");
    expect(screen.getByPlaceholderText("Ask a follow-up or a new question")).toBeInTheDocument();
    ask("and in rats?");
    await reader();
    expect(spy.mock.calls[2][0].previous).toEqual(spy.mock.calls[1][0].previous);
    expect(spy.mock.calls[2][0].previous?.question).toBe(Q);
  });
  it("starts afresh from the first screen, or where the server can't read follow-ups", async () => {
    const spy = vi.spyOn(api, "ask")
      .mockResolvedValueOnce(answeredMarkers as AskResponse)
      .mockResolvedValue({ ...answeredMarkers, question: Q } as AskResponse);
    render(<Page />);
    ask(Q);
    await reader();
    ask("a second question");
    await reader();
    fireEvent.click(screen.getByRole("button", { name: "New question" }));
    ask("a third question");
    expect(spy.mock.calls.map(([req]) => req.previous)).toEqual([undefined, undefined, undefined]);
  });
});
