import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { RideMap } from "./RideMap";

afterEach(cleanup);

const rides = [
  { id: 1, origin: "Dwarka Sector 21", destination: "Cyber City", label: "Dwarka Sector 21 → Cyber City" },
  { id: 2, origin: "Noida Sector 62", destination: "Connaught Place (CP)", label: "Noida Sector 62 → Connaught Place (CP)" },
];

describe("RideMap", () => {
  it("draws a labelled map and the selected route", () => {
    render(<RideMap rides={rides} selectedId={1} onSelect={() => undefined} />);
    expect(screen.getByRole("img", { name: /approximate map of 2 ride routes/i })).toBeTruthy();
    expect(screen.getByText("Dwarka Sector 21")).toBeTruthy();
    expect(screen.getByText("Cyber City")).toBeTruthy();
  });

  it("calls onSelect when a pin is clicked", () => {
    const onSelect = vi.fn();
    render(<RideMap rides={rides} selectedId={1} onSelect={onSelect} />);
    const pin = screen.getByRole("button", { name: "Show route: Noida Sector 62 → Connaught Place (CP)" });
    expect(pin.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(pin);
    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it("shows the empty map without rides", () => {
    render(<RideMap rides={[]} />);
    expect(screen.getByRole("img", { name: /approximate map of delhi ncr/i })).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
