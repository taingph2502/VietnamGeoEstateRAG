import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { cache, Suspense } from "react";

import { Gallery } from "@/components/gallery";
import { AskAbout, BackButton } from "@/components/listing-actions";
import { Price } from "@/components/price";
import { Problem } from "@/components/problem";
import { Relations } from "@/components/relations";
import { SaveButton } from "@/components/save-button";
import { Surroundings } from "@/components/surroundings";
import { ApiError, getDetail, getFilters, settle } from "@/lib/api";
import { areaText, dataNotice, date, number, safeUrl } from "@/lib/format";
import type { Detail } from "@/lib/types";

type Props = { params: Promise<{ id: string }> };

const load = cache(async (id: string) => {
  if (!/^\d{1,18}$/.test(id)) notFound();
  const detail = await settle(getDetail(Number(id)));
  if (detail instanceof ApiError && detail.status === 404) notFound();
  return detail;
});

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const detail = await load((await params).id);
  return { title: detail instanceof ApiError ? "Chi tiết tin" : detail.listing.title };
}

const FLAGS: Record<string, string> = {
  location_imputed: "Vị trí của tin là ước lượng, nên các khoảng cách chỉ để tham khảo.",
  location_conflict: "Địa chỉ và vị trí ghim trên tin không khớp nhau, hãy hỏi lại người đăng.",
  location_missing: "Tin không có vị trí trên bản đồ.",
};

export default async function ListingPage({ params }: Props) {
  const { id } = await params;
  const [detail, options] = await Promise.all([load(id), settle(getFilters())]);
  if (detail instanceof ApiError) {
    return (
      <Problem title="Chưa mở được tin">
        <p>{detail.message}</p>
        <a className="btn main" href={`/tin/${id}`}>
          Thử lại
        </a>
      </Problem>
    );
  }
  const { listing } = detail;
  const near = options instanceof ApiError ? [] : options.near;
  const source = safeUrl(listing.source_url);
  return (
    <>
      <div className="wrap" style={{ paddingTop: 18 }}>
        <div style={{ marginBottom: 14 }}>
          <BackButton />
        </div>
        <Gallery listing={listing} />
      </div>
      <div className="wrap sec two">
        <div>
          <h1 style={{ fontSize: "clamp(26px, 3.4vw, 38px)" }}>{listing.title}</h1>
          <p className="soft" style={{ marginTop: 10 }}>
            {listing.address}
            {listing.former_area && ` (${listing.former_area} cũ)`}
          </p>
          {listing.quality_flags.map(
            (flag) =>
              FLAGS[flag] && (
                <p key={flag} className="note">
                  {FLAGS[flag]}
                </p>
              ),
          )}
          <Facts detail={detail} />
          <h2 style={{ marginTop: 34 }}>Mô tả của người đăng</h2>
          <p className="description">{detail.description}</p>
          {listing.features.length > 0 && (
            <p style={{ marginTop: 14 }}>
              <b>Tiện nghi được nhắc trong tin:</b>{" "}
              {listing.features.map((f) => f.label).join(", ")}
            </p>
          )}
        </div>
        <aside className="buy">
          <Price listing={listing} />
          <p>{dataNotice(detail.data_date)}</p>
          <p className="soft small">
            Mã tin {listing.id}, đăng ngày {date(listing.posted_on)}
            {detail.expires_on && `, hết hạn ngày ${date(detail.expires_on)}`}
          </p>
          <SaveButton id={listing.id} />
          <AskAbout listing={listing} />
          {source && (
            <a className="btn" href={source} target="_blank" rel="noopener noreferrer">
              Mở tin gốc
            </a>
          )}
        </aside>
      </div>
      <Surroundings detail={detail} near={near} />
      <Suspense
        fallback={
          <p className="wrap sec" role="status">
            Đang tìm tin liên quan…
          </p>
        }
      >
        <Relations listing={listing} categories={near} />
      </Suspense>
    </>
  );
}

function Facts({ detail }: { detail: Detail }) {
  const { listing } = detail;
  const metres = (value: number | null) => value && `${number(value)} m`;
  const rows = [
    ["Loại nhà", listing.property_type.label],
    ["Diện tích", areaText(listing)],
    ["Phòng ngủ", listing.bedrooms],
    ["Phòng tắm", listing.bathrooms],
    ["Số tầng", listing.floors],
    ["Pháp lý", listing.legal_status?.label],
    ["Nội thất", listing.furnishing?.label],
    ["Hướng nhà", listing.house_direction?.label],
    ["Hướng ban công", detail.balcony_direction?.label],
    ["Mặt tiền", metres(detail.frontage_m)],
    ["Đường vào", metres(detail.road_width_m)],
    ["Dự án", listing.project],
  ];
  return (
    <dl className="facts">
      {rows.map(
        ([name, value]) =>
          value && (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ),
      )}
    </dl>
  );
}
