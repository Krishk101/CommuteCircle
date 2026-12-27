// Approximate positions for Delhi NCR places on a stylised local map.
// The canvas is 100 units wide and 80 units tall. Positions are illustrative,
// not survey-grade, and are only used to show ride directions at a glance.

export type MapPoint = { x: number; y: number };

export const MAP_WIDTH = 100;
export const MAP_HEIGHT = 80;

export const CITY_CENTERS: Record<string, MapPoint> = {
  delhi: { x: 38, y: 34 },
  noida: { x: 64, y: 44 },
  "greater noida": { x: 70, y: 64 },
  gurugram: { x: 16, y: 52 },
  faridabad: { x: 50, y: 71 },
  ghaziabad: { x: 76, y: 30 },
  bahadurgarh: { x: 8, y: 22 },
  sonipat: { x: 30, y: 4 },
  bhiwadi: { x: 2, y: 70 },
  hapur: { x: 92, y: 40 },
};

const CITY_PLACES: Record<string, Record<string, MapPoint>> = {
  delhi: {
    "connaught place (cp)": { x: 40, y: 33 },
    "karol bagh": { x: 34, y: 32 },
    dwarka: { x: 18, y: 38 },
    "dwarka sector 21": { x: 15, y: 40 },
    rohini: { x: 28, y: 18 },
    pitampura: { x: 31, y: 22 },
    saket: { x: 44, y: 50 },
    "nehru place": { x: 50, y: 44 },
    "lajpat nagar": { x: 46, y: 42 },
    "vasant kunj": { x: 30, y: 47 },
    janakpuri: { x: 24, y: 35 },
    "punjabi bagh": { x: 30, y: 28 },
    okhla: { x: 50, y: 48 },
    aerocity: { x: 26, y: 42 },
    "igi airport": { x: 22, y: 43 },
    "kashmere gate": { x: 42, y: 22 },
    "new delhi railway station": { x: 42, y: 32 },
    "anand vihar": { x: 56, y: 27 },
    "mayur vihar": { x: 54, y: 33 },
    "preet vihar": { x: 54, y: 28 },
    "dhaula kuan": { x: 33, y: 40 },
    "rajouri garden": { x: 26, y: 32 },
    "chandni chowk": { x: 41, y: 28 },
  },
  noida: {
    "sector 15": { x: 60, y: 38 },
    "sector 16": { x: 61, y: 39 },
    "sector 18": { x: 62, y: 40 },
    "sector 50": { x: 64, y: 40 },
    "sector 51": { x: 65, y: 41 },
    "sector 52": { x: 66, y: 42 },
    "sector 62": { x: 68, y: 40 },
    "sector 63": { x: 69, y: 42 },
    "sector 76": { x: 66, y: 46 },
    "sector 78": { x: 65, y: 47 },
    "sector 93": { x: 64, y: 49 },
    "sector 104": { x: 65, y: 50 },
    "sector 125": { x: 68, y: 46 },
    "sector 127": { x: 69, y: 47 },
    "sector 132": { x: 70, y: 48 },
    "sector 137": { x: 71, y: 49 },
    "sector 142": { x: 72, y: 50 },
    "film city": { x: 69, y: 42 },
    nsez: { x: 70, y: 44 },
    "botanical garden metro": { x: 63, y: 43 },
    "noida city centre": { x: 62, y: 41 },
  },
  "greater noida": {
    "pari chowk": { x: 68, y: 58 },
    west: { x: 62, y: 56 },
    "knowledge park": { x: 70, y: 68 },
  },
  gurugram: {
    "cyber city": { x: 12, y: 48 },
    "cyber hub": { x: 13, y: 49 },
    "udyog vihar": { x: 10, y: 48 },
    "golf course road": { x: 13, y: 53 },
    "golf course extension road": { x: 15, y: 57 },
    "sohna road": { x: 16, y: 60 },
    "mg road": { x: 14, y: 51 },
    "sector 29": { x: 11, y: 51 },
    "sector 44": { x: 15, y: 47 },
    "sector 48": { x: 17, y: 55 },
    "sector 49": { x: 17, y: 56 },
    "sector 54": { x: 14, y: 54 },
    "sector 56": { x: 13, y: 56 },
    "sector 57": { x: 13, y: 57 },
    "millennium city centre": { x: 12, y: 52 },
    "iffco chowk": { x: 14, y: 52 },
    "rajiv chowk": { x: 17, y: 57 },
    manesar: { x: 2, y: 60 },
  },
  faridabad: {
    "neelam chowk ajronda": { x: 53, y: 68 },
    "badarpur border": { x: 52, y: 58 },
    "sector 12": { x: 50, y: 68 },
    "sector 15": { x: 51, y: 70 },
    "sector 16": { x: 51, y: 69 },
    "sector 21c": { x: 51, y: 67 },
    "sector 28": { x: 53, y: 70 },
    "sector 37": { x: 54, y: 72 },
    "nit faridabad": { x: 51, y: 71 },
    surajkund: { x: 52, y: 64 },
    "bata chowk": { x: 53, y: 66 },
    ballabgarh: { x: 56, y: 78 },
    "old faridabad": { x: 52, y: 73 },
  },
  ghaziabad: {
    indirapuram: { x: 72, y: 31 },
    vaishali: { x: 70, y: 28 },
    kaushambi: { x: 69, y: 28 },
    "raj nagar extension": { x: 79, y: 25 },
    "raj nagar": { x: 76, y: 27 },
    "crossings republik": { x: 74, y: 38 },
    "ghaziabad junction": { x: 76, y: 29 },
    "mohan nagar": { x: 76, y: 32 },
    sahibabad: { x: 73, y: 29 },
    vasundhara: { x: 74, y: 30 },
    modinagar: { x: 88, y: 16 },
  },
};

const CITY_KEYS = Object.keys(CITY_CENTERS).sort((a, b) => b.length - a.length);
// "greater noida" must be checked before "noida", and both before shorter names.
const LOOKUP_ORDER = ["delhi", "noida", "greater noida", "gurugram", "faridabad", "ghaziabad"];

function jitter(seed: string, radius: number): MapPoint {
  let hash = 0;
  for (let index = 0; index < seed.length; index += 1) {
    hash = (hash * 31 + seed.charCodeAt(index)) >>> 0;
  }
  const x = ((hash % 1000) / 1000 - 0.5) * 2 * radius;
  const y = ((((hash >> 10) % 1000) / 1000) - 0.5) * 2 * radius;
  return { x, y };
}

function clampPoint(point: MapPoint): MapPoint {
  return {
    x: Math.min(MAP_WIDTH - 2, Math.max(2, point.x)),
    y: Math.min(MAP_HEIGHT - 2, Math.max(2, point.y)),
  };
}

function findCityPlace(city: string, place: string): MapPoint | undefined {
  return CITY_PLACES[city]?.[place];
}

export function placeCoords(name: string): MapPoint {
  const cleaned = name.trim().toLowerCase().replace(/\s+/g, " ");
  if (!cleaned) return { ...CITY_CENTERS.delhi };

  // "Faridabad Sector 15" → city = faridabad, place = sector 15.
  for (const city of CITY_KEYS) {
    if (cleaned === city) return CITY_CENTERS[city];
    if (cleaned.startsWith(`${city} `)) {
      const rest = cleaned.slice(city.length + 1);
      const exact = findCityPlace(city, rest);
      if (exact) return exact;
      const fallback = jitter(cleaned, 4);
      return clampPoint({ x: CITY_CENTERS[city].x + fallback.x, y: CITY_CENTERS[city].y + fallback.y });
    }
  }

  for (const city of LOOKUP_ORDER) {
    const exact = findCityPlace(city, cleaned);
    if (exact) return exact;
  }

  // A city name inside a longer place name, such as "Near Noida Metro".
  for (const city of CITY_KEYS) {
    if (cleaned.includes(city)) {
      const offset = jitter(cleaned, 4);
      return clampPoint({ x: CITY_CENTERS[city].x + offset.x, y: CITY_CENTERS[city].y + offset.y });
    }
  }

  const offset = jitter(cleaned, 6);
  return clampPoint({ x: CITY_CENTERS.delhi.x + offset.x, y: CITY_CENTERS.delhi.y + offset.y });
}
