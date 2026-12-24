import { useState } from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AskBar } from "./AskBar";

function Harness({ onAsk, disabled = false }: { onAsk: (q: string) => void; disabled?: boolean }) {
  const [value, setValue] = useState("");
  return <AskBar value={value} onChange={setValue} onAsk={onAsk} disabled={disabled} placeholder="Ask" />;
}

function type(value: string) {
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value } });
}

describe("AskBar", () => {
  it("submits the trimmed question", () => {
    const onAsk = vi.fn();
    render(<Harness onAsk={onAsk} />);
    type("  hello world  ");
    fireEvent.click(screen.getByRole("button", { name: /ask/i }));
    expect(onAsk).toHaveBeenCalledWith("hello world");
  });
  it("does not submit a too-short question", () => {
    const onAsk = vi.fn();
    render(<Harness onAsk={onAsk} />);
    type("hi");
    fireEvent.submit(screen.getByRole("search"));
    expect(onAsk).not.toHaveBeenCalled();
  });
  it("does not submit with Enter while a question is running", () => {
    const onAsk = vi.fn();
    render(<Harness onAsk={onAsk} disabled />);
    type("hello world");
    fireEvent.submit(screen.getByRole("search"));
    expect(onAsk).not.toHaveBeenCalled();
  });
});
