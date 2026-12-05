import Link from "next/link";

import { ApiError, getGraph, getRelated, settle } from "@/lib/api";
import { priceText } from "@/lib/format";
import type { FilterOptions, Listing } from "@/lib/types";

import { Photo } from "./photo";
import { RelationGraph } from "./relation-graph";

interface RelationsProps {
  listing: Listing;
  categories: FilterOptions["near"];
}

/** Phần dựa vào Neo4j, tách riêng để trang chi tiết không phải chờ hay hỏng theo. */
export async function Relations({ listing, categories }: RelationsProps) {
  const [graph, related] = await Promise.all([
    settle(getGraph(listing.id)),
    settle(getRelated(listing.id)),
  ]);
  const isDown =
    graph instanceof ApiError ||
    related instanceof ApiError ||
    graph.degraded.length > 0 ||
    related.degraded.length > 0;
  return (
    <section className="wrap sec">
      <h2>Quan hệ của tin</h2>
      {isDown ? (
        <p className="note">
          Đồ thị quan hệ đang tắt, nên chưa vẽ được hình và chưa có tin liên quan. Các phần khác của
          trang không bị ảnh hưởng.
        </p>
      ) : (
        <>
          <p className="soft" style={{ marginTop: 6 }}>
            Tin này nối với tiện ích, dự án và khu vực nào, và qua đó nối với tin nào khác. Bấm vào
            một tin để mở.
          </p>
          <RelationGraph
            graph={graph}
            listing={listing}
            related={related.items.map((item) => item.listing)}
            categories={categories}
          />
          <h2 style={{ marginTop: 40 }}>Tin liên quan</h2>
          {related.items.length === 0 && (
            <p className="soft" style={{ marginTop: 6 }}>
              Chưa có tin nào chung dự án, khu vực hay tiện ích.
            </p>
          )}
          <ul className="rel">
            {related.items.map(({ listing: other, reasons }) => (
              <li key={other.id}>
                <Link
                  className="pic"
                  href={`/tin/${other.id}`}
                  prefetch={false}
                  tabIndex={-1}
                  aria-hidden
                >
                  <Photo listing={other} />
                </Link>
                <p className="price" style={{ fontSize: 22 }}>
                  {priceText(other)}
                </p>
                <h3>
                  <Link href={`/tin/${other.id}`} prefetch={false}>
                    {other.title}
                  </Link>
                </h3>
                <ul>
                  {reasons.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
