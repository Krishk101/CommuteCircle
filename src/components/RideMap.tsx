import { CITY_CENTERS, MAP_HEIGHT, MAP_WIDTH, placeCoords } from "../lib/ncrMap";

export type MapRide = {
  id: number;
  origin: string;
  destination: string;
  label: string;
};

const CITY_LABELS: { name: string; x: number; y: number; anchor: "start" | "middle" | "end" }[] = [
  { name: "Sonipat", ...CITY_CENTERS.sonipat, anchor: "start" },
  { name: "Delhi", ...CITY_CENTERS.delhi, anchor: "middle" },
  { name: "Ghaziabad", ...CITY_CENTERS.ghaziabad, anchor: "middle" },
  { name: "Noida", ...CITY_CENTERS.noida, anchor: "middle" },
  { name: "Greater Noida", ...CITY_CENTERS["greater noida"], anchor: "middle" },
  { name: "Gurugram", ...CITY_CENTERS.gurugram, anchor: "middle" },
  { name: "Faridabad", ...CITY_CENTERS.faridabad, anchor: "middle" },
];

function percentLeft(x: number) {
  return `${(x / MAP_WIDTH) * 100}%`;
}

function percentTop(y: number) {
  return `${(y / MAP_HEIGHT) * 100}%`;
}

/**
 * A lightweight interactive map of Delhi NCR. It draws ride directions on a
 * stylised canvas (no external tiles, no tracking) and lets the user pick a
 * ride pin to highlight its route. All places are approximate.
 */
export function RideMap({
  rides,
  selectedId,
  onSelect,
  compact = false,
}: {
  rides: MapRide[];
  selectedId?: number | null;
  onSelect?: (id: number) => void;
  compact?: boolean;
}) {
  const selected = rides.find((ride) => ride.id === selectedId) ?? rides[0];
  const from = selected ? placeCoords(selected.origin) : null;
  const to = selected ? placeCoords(selected.destination) : null;

  return (
    <div className={`ride-map ${compact ? "ride-map-compact" : ""}`}>
      <svg
        viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
        className="ride-map-canvas"
        role="img"
        aria-label={
          rides.length
            ? `Approximate map of ${rides.length} ${rides.length === 1 ? "ride route" : "ride routes"} across Delhi NCR.`
            : "Approximate map of Delhi NCR."
        }
      >
        <defs>
          <linearGradient id="ride-map-bg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#eef5ee" />
            <stop offset="100%" stopColor="#dcebe1" />
          </linearGradient>
        </defs>
        <rect x="0" y="0" width={MAP_WIDTH} height={MAP_HEIGHT} rx="3" fill="url(#ride-map-bg)" />
        {/* Stylised river Yamuna and main road corridors. */}
        <path d="M46 0 C44 14, 52 22, 55 32 C58 42, 60 52, 66 80" fill="none" stroke="#b7d8e6" strokeWidth="2.2" strokeLinecap="round" />
        <path d="M14 44 C26 40, 36 34, 50 32 C62 30, 74 30, 88 28" fill="none" stroke="#ffffff" strokeWidth="1.1" strokeDasharray="2 1.6" opacity="0.9" />
        <path d="M38 34 C36 48, 36 60, 44 78" fill="none" stroke="#ffffff" strokeWidth="1.1" strokeDasharray="2 1.6" opacity="0.9" />
        <path d="M16 52 C30 54, 50 56, 68 62" fill="none" stroke="#ffffff" strokeWidth="1.1" strokeDasharray="2 1.6" opacity="0.9" />
        {CITY_LABELS.map((city) => (
          <text
            key={city.name}
            x={city.x}
            y={city.y}
            textAnchor={city.anchor}
            fontSize="2.6"
            fontWeight="700"
            fill="#5d7167"
            className="ride-map-city"
          >
            {city.name}
          </text>
        ))}
        {rides.map((ride) => {
          const origin = placeCoords(ride.origin);
          const destination = placeCoords(ride.destination);
          const isSelected = selected?.id === ride.id;
          return (
            <line
              key={`line-${ride.id}`}
              x1={origin.x}
              y1={origin.y}
              x2={destination.x}
              y2={destination.y}
              stroke={isSelected ? "#16845c" : "#7fa891"}
              strokeWidth={isSelected ? 1.1 : 0.55}
              strokeDasharray={isSelected ? "1.6 1.2" : undefined}
              strokeLinecap="round"
              opacity={isSelected ? 1 : 0.55}
            />
          );
        })}
        {from && to && selected && (
          <>
            <circle cx={to.x} cy={to.y} r="2.4" fill="#153f2f" stroke="#ffffff" strokeWidth="0.7" />
            <circle cx={from.x} cy={from.y} r="2.4" fill="#16845c" stroke="#ffffff" strokeWidth="0.7" />
            <text x={from.x} y={from.y + 0.8} textAnchor="middle" fontSize="2.4" fontWeight="800" fill="#ffffff">A</text>
            <text x={to.x} y={to.y + 0.8} textAnchor="middle" fontSize="2.4" fontWeight="800" fill="#ffffff">B</text>
          </>
        )}
      </svg>

      {/* Interactive pins sit over the canvas so they are reachable by keyboard and screen readers. */}
      <div className="ride-map-pins">
        {rides.map((ride) => {
          const origin = placeCoords(ride.origin);
          const isSelected = selected?.id === ride.id;
          return (
            <button
              key={ride.id}
              type="button"
              onClick={() => onSelect?.(ride.id)}
              aria-label={`Show route: ${ride.label}`}
              aria-pressed={isSelected}
              title={`${ride.origin} → ${ride.destination}`}
              className={`ride-map-pin ${isSelected ? "ride-map-pin-active" : ""}`}
              style={{ left: percentLeft(origin.x), top: percentTop(origin.y) }}
            >
              <span aria-hidden="true">{isSelected ? "A" : ""}</span>
            </button>
          );
        })}
      </div>

      {selected && (
        <div className="ride-map-legend">
          <span className="inline-flex items-center gap-1.5"><span className="ride-map-dot ride-map-dot-start" aria-hidden="true">A</span>{selected.origin}</span>
          <span aria-hidden="true" className="text-[#7a8b82]">→</span>
          <span className="inline-flex items-center gap-1.5"><span className="ride-map-dot ride-map-dot-end" aria-hidden="true">B</span>{selected.destination}</span>
          <span className="ml-auto hidden text-[11px] font-medium text-[#7a8b82] sm:inline">Approximate positions</span>
        </div>
      )}
    </div>
  );
}
