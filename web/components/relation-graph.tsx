import Link from "next/link";

import { areaText, clip, distance, priceText } from "@/lib/format";
import { layoutGraph } from "@/lib/graph";
import type { FilterOptions, Graph, Listing } from "@/lib/types";

const WIDTH = 1100;
const CENTER = 420;
const PLACE_PREFIX: Record<string, string> = { project: "Dự án ", street: "Đường " };

interface RelationGraphProps {
  graph: Graph;
  listing: Listing;
  related: Listing[];
  categories: FilterOptions["near"];
}

export function RelationGraph({ graph, listing, related, categories }: RelationGraphProps) {
  const { amenities, places, others } = layoutGraph(graph, listing.id);
  const labels = new Map(categories.map((c) => [c.code, c.label]));
  const known = new Map(related.map((r) => [r.id, r]));
  const height = Math.max(amenities.length * 54, others.length * 66, places.length * 60, 240) + 30;
  const middle = height / 2;
  const spread = (count: number, index: number) => (height / (count + 1)) * (index + 1);
  const placeY = new Map(places.map((place, i) => [place.id, spread(places.length, i)]));
  const curve = (x1: number, y1: number, x2: number, y2: number) => {
    const half = (x1 + x2) / 2;
    return `M${x1} ${y1}C${half} ${y1} ${half} ${y2} ${x2} ${y2}`;
  };
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Hình đồ thị, cuộn ngang được">
      <svg
        className="net"
        viewBox={`0 0 ${WIDTH} ${height}`}
        role="group"
        aria-label="Đồ thị quan hệ của tin"
      >
        {amenities.map(({ node, km, byRoad }, i) => {
          const y = spread(amenities.length, i);
          return (
            <g key={node.id}>
              <title>{node.label}</title>
              <path
                d={curve(232, y, CENTER - 60, middle)}
                fill="none"
                stroke="#8fb4ff"
                strokeWidth="2"
              />
              <circle cx="224" cy={y} r="8" fill="#8fb4ff" />
              <text x="206" y={y - 1} textAnchor="end">
                {clip(node.label, 26)}
              </text>
              <text className="km" x="206" y={y + 16} textAnchor="end">
                {labels.get(node.category ?? "")}, {distance(km, byRoad)}
              </text>
            </g>
          );
        })}
        {others.flatMap(({ node, placeIds }, i) =>
          placeIds.map((id) => (
            <path
              key={node.id + id}
              d={curve(800, placeY.get(id)!, 860, spread(others.length, i))}
              fill="none"
              stroke="#b9c4d8"
              strokeWidth="2"
            />
          )),
        )}
        {places.map((place) => {
          const y = placeY.get(place.id)!;
          const label = (PLACE_PREFIX[place.kind] ?? "") + place.label;
          return (
            <g key={place.id}>
              <title>{label}</title>
              <path
                d={curve(CENTER + 60, middle, 560, y)}
                fill="none"
                stroke="var(--blue)"
                strokeWidth="2.5"
              />
              <rect x="560" y={y - 19} width="240" height="38" rx="19" fill="var(--sky)" />
              <text x="680" y={y + 5} textAnchor="middle">
                {clip(label, 28) + (place.kind === "former_area" ? " (cũ)" : "")}
              </text>
            </g>
          );
        })}
        {others.map(({ node, sharedAmenities }, i) => {
          const y = spread(others.length, i);
          const other = known.get(node.listing_id ?? 0);
          const title = other
            ? [priceText(other), areaText(other)].filter(Boolean).join(", ")
            : clip(node.label, 26);
          return (
            <Link
              key={node.id}
              href={`/tin/${node.listing_id}`}
              prefetch={false}
              aria-label={`Mở tin ${node.label}`}
            >
              <title>{node.label}</title>
              <rect x="860" y={y - 24} width="232" height="48" rx="6" fill="var(--blue)" />
              <text x="874" y={y - 3} style={{ fill: "#fff" }}>
                {title}
              </text>
              <text className="km" x="874" y={y + 15} style={{ fill: "var(--sky)" }}>
                Chung {sharedAmenities} tiện ích gần nhất
              </text>
            </Link>
          );
        })}
        <rect x={CENTER - 62} y={middle - 32} width="124" height="64" rx="8" fill="var(--pink)" />
        <text x={CENTER} y={middle - 4} textAnchor="middle" style={{ fill: "#fff" }}>
          Tin đang xem
        </text>
        <text x={CENTER} y={middle + 17} textAnchor="middle" style={{ fill: "#fff" }}>
          {priceText(listing)}
        </text>
      </svg>
    </div>
  );
}
