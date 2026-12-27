import { describe, expect, it } from "vitest";
import { CITY_CENTERS, MAP_HEIGHT, MAP_WIDTH, placeCoords } from "./ncrMap";

describe("placeCoords", () => {
  it("returns known positions for popular places", () => {
    expect(placeCoords("Dwarka Sector 21")).toEqual({ x: 15, y: 40 });
    expect(placeCoords("Cyber City")).toEqual({ x: 12, y: 48 });
    expect(placeCoords("Sector 62")).toEqual({ x: 68, y: 40 });
    expect(placeCoords("Greater Noida West")).toEqual({ x: 62, y: 56 });
  });

  it("uses the city in a prefixed place name", () => {
    expect(placeCoords("Faridabad Sector 15")).toEqual({ x: 51, y: 70 });
    expect(placeCoords("Noida Sector 62")).toEqual({ x: 68, y: 40 });
    expect(placeCoords("Ghaziabad")).toEqual(CITY_CENTERS.ghaziabad);
  });

  it("keeps unknown places inside the map and is deterministic", () => {
    const first = placeCoords("Some New Landmark");
    const second = placeCoords("Some New Landmark");
    expect(first).toEqual(second);
    expect(first.x).toBeGreaterThanOrEqual(2);
    expect(first.x).toBeLessThanOrEqual(MAP_WIDTH - 2);
    expect(first.y).toBeGreaterThanOrEqual(2);
    expect(first.y).toBeLessThanOrEqual(MAP_HEIGHT - 2);
  });

  it("handles blank names", () => {
    expect(placeCoords("   ")).toEqual(CITY_CENTERS.delhi);
  });
});
