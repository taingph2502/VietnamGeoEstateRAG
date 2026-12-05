import { distance } from "@/lib/format";
import type { Detail, FilterOptions } from "@/lib/types";

const SCALE_KM = 5;
const percent = (km: number) => `${Math.min(km / SCALE_KM, 1) * 100}%`;

/** Thước khoảng cách tới tiện ích gần nhất mỗi nhóm; ngưỡng "gần" lấy từ API. */
export function Surroundings({ detail, near }: { detail: Detail; near: FilterOptions["near"] }) {
  const limits = new Map(near.map((option) => [option.code, option.near_km]));
  const nearest = [...detail.listing.nearest].sort((a, b) => a.km - b.km);
  const total = detail.amenities.reduce((sum, group) => sum + group.items.length, 0);
  return (
    <section className="blue">
      <div className="wrap sec">
        <h2>Tiện ích xung quanh</h2>
        {nearest.length === 0 ? (
          <p className="soft" style={{ marginTop: 6 }}>
            Tin không có tọa độ, nên chưa tính được khoảng cách.
          </p>
        ) : (
          <>
            <p className="soft" style={{ marginTop: 6 }}>
              Nơi gần nhất của mỗi nhóm, thang 0 đến {SCALE_KM} km. Vạch đứt là ngưỡng “gần” của
              nhóm; chấm đặc là trong ngưỡng.
            </p>
            <ul className="ruler">
              {nearest.map(({ category, name, km, by_road }) => {
                const limit = limits.get(category.code);
                return (
                  <li key={category.code}>
                    <b>{category.label}</b>
                    <div className="track" aria-hidden>
                      {limit && <i style={{ left: percent(limit) }} />}
                      <em
                        className={limit && km > limit ? "far" : undefined}
                        style={{ left: percent(km) }}
                      />
                    </div>
                    <span className="small">
                      <b>{distance(km, by_road)}</b>
                      <br />
                      {name ?? "Chưa có tên"}
                    </span>
                  </li>
                );
              })}
            </ul>
            <details>
              <summary>Xem đủ {total} nơi</summary>
              <div className="all">
                {detail.amenities.map(({ category, items }) => (
                  <div key={category.code}>
                    <h3>{category.label}</h3>
                    <ul>
                      {items.map((item, index) => (
                        <li key={index}>
                          <span>{item.name ?? "Chưa có tên"}</span>
                          <span>
                            {distance(item.driving_km ?? item.straight_km, item.driving_km != null)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </details>
          </>
        )}
      </div>
    </section>
  );
}
