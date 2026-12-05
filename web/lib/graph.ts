// Xếp đồ thị quanh một tin thành bốn cột: tiện ích, tin đang xem, nơi chốn, tin khác.
import type { Graph } from "./types";

type Node = Graph["nodes"][number];

export interface GraphLayout {
  amenities: { node: Node; km: number; byRoad: boolean }[];
  places: Node[];
  others: { node: Node; placeIds: string[]; sharedAmenities: number }[];
}

const PLACE_ORDER = ["project", "street", "ward", "former_area"];

export function layoutGraph({ nodes, edges }: Graph, listingId: number): GraphLayout {
  const center = `listing:${listingId}`;
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const mine = edges.filter((edge) => edge.source === center && byId.has(edge.target));
  const near = mine.filter((edge) => edge.kind === "NEAR");
  const nearIds = new Set(near.map((edge) => edge.target));
  const places = mine
    .filter((edge) => edge.kind !== "NEAR")
    .map((edge) => byId.get(edge.target)!)
    .sort((a, b) => PLACE_ORDER.indexOf(a.kind) - PLACE_ORDER.indexOf(b.kind));
  const placeIds = new Set(places.map((place) => place.id));
  return {
    amenities: near
      .map((edge) => ({
        node: byId.get(edge.target)!,
        km: edge.km ?? 0,
        byRoad: edge.by_road ?? false,
      }))
      .sort((a, b) => a.km - b.km),
    places,
    others: nodes
      .filter((node) => node.kind === "listing" && node.id !== center)
      .map((node) => {
        const targets = edges.filter((e) => e.source === node.id).map((e) => e.target);
        return {
          node,
          placeIds: targets.filter((id) => placeIds.has(id)),
          sharedAmenities: targets.filter((id) => nearIds.has(id)).length,
        };
      }),
  };
}
