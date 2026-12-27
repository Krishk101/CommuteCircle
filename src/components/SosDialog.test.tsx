import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SosDialog } from "./SosDialog";
import { api } from "../lib/api";

vi.mock("../lib/api", () => ({ api: vi.fn() }));

afterEach(cleanup);

const mockedApi = vi.mocked(api);

describe("SosDialog", () => {
  beforeEach(() => {
    mockedApi.mockReset();
    document.body.style.overflow = "";
  });

  it("shows emergency guidance and a call link first", () => {
    render(<SosDialog bookingId={7} onClose={() => undefined} />);
    expect(screen.getByRole("dialog", { name: /emergency safety alert/i })).toBeTruthy();
    const call = screen.getByRole("link", { name: /call 112 now/i });
    expect(call.getAttribute("href")).toBe("tel:112");
    expect(screen.getAllByText(/If you are in immediate danger/i).length).toBeGreaterThan(0);
  });

  it("sends the alert for the booking and shows confirmation", async () => {
    mockedApi.mockResolvedValue({
      id: 1,
      status: "recorded",
      helplines: [{ name: "Emergency (all services)", number: "112" }],
      guidance: ["Call 112 if you are in danger."],
    });
    const onAlerted = vi.fn();
    render(<SosDialog bookingId={7} onClose={() => undefined} onAlerted={onAlerted} />);
    fireEvent.change(screen.getByLabelText(/note for your ride partner/i), { target: { value: "  Please check on me  " } });
    fireEvent.click(screen.getByRole("button", { name: /send safety alert/i }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toMatch(/alert sent/i));
    expect(mockedApi).toHaveBeenCalledWith("/sos", {
      method: "POST",
      body: JSON.stringify({
        booking_id: 7,
        ride_id: null,
        message: "Please check on me",
        latitude: null,
        longitude: null,
      }),
    });
    expect(onAlerted).toHaveBeenCalledOnce();
  });

  it("shows the server error when the alert fails", async () => {
    mockedApi.mockRejectedValue(new Error("Too many requests. Please wait a moment and try again."));
    render(<SosDialog rideId={3} onClose={() => undefined} />);
    fireEvent.click(screen.getByRole("button", { name: /send safety alert/i }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/too many requests/i));
    expect(screen.getByRole("button", { name: /send safety alert/i })).toBeTruthy();
  });
});
