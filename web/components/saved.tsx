"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { readProblem } from "@/lib/chat";
import { compare } from "@/lib/compare";
import { dataNotice, priceText } from "@/lib/format";
import { savedStore, useHydrated } from "@/lib/stores";
import type { Detail, Listing } from "@/lib/types";

import { Photo } from "./photo";
import { toggleSaved } from "./save-button";

const MAX_COMPARED = 4;

type Loaded = Detail | { missing: true } | { problem: string };

async function load(id: number): Promise<Loaded> {
  try {
    const response = await fetch(`/api/listings/${id}`);
    if (response.ok) return await response.json();
    if (response.status === 404) return { missing: true };
    return { problem: (await readProblem(response)).message };
  } catch {
    return { problem: "Mất kết nối với máy chủ, hãy thử lại." };
  }
}

export function Saved() {
  const isReady = useHydrated();
  const ids = savedStore.use();
  const [loaded, setLoaded] = useState<Record<number, Loaded>>({});
  const [chosen, setChosen] = useState<number[] | null>(null);

  const waiting = ids.filter((id) => !(id in loaded));
  const waitingKey = waiting.join();
  useEffect(() => {
    if (!waitingKey) return;
    let isCurrent = true;
    const wanted = waitingKey.split(",").map(Number);
    void Promise.all(wanted.map(async (id) => [id, await load(id)] as const)).then((pairs) => {
      if (isCurrent) setLoaded((old) => ({ ...old, ...Object.fromEntries(pairs) }));
    });
    return () => {
      isCurrent = false;
    };
  }, [waitingKey]);

  if (!isReady) return <p className="wrap sec">Đang mở…</p>;
  if (!ids.length) {
    return (
      <div className="empty wrap">
        <h1 style={{ fontSize: 28 }}>Chưa có tin nào được lưu</h1>
        <p>
          Bấm “Lưu tin” ở kết quả hoặc trang chi tiết. Tin lưu nằm trong trình duyệt này, không cần
          tài khoản.
        </p>
        <Link className="btn main" href="/">
          Tìm tin
        </Link>
      </div>
    );
  }

  const known = ids.map((id) => [id, loaded[id]] as const);
  const details = known.flatMap(([, item]) => (item && "listing" in item ? [item] : []));
  const missing = known.filter(([, item]) => item && "missing" in item).map(([id]) => id);
  const failed = known.flatMap(([id, item]) =>
    item && "problem" in item ? [{ id, problem: item.problem }] : [],
  );
  const listings = details.map((detail) => detail.listing);
  const available = listings.map((listing) => listing.id);
  const picked = (chosen ?? available.slice(0, MAX_COMPARED)).filter((id) =>
    available.includes(id),
  );

  function pick(id: number, isOn: boolean) {
    setChosen(isOn ? [...picked, id] : picked.filter((other) => other !== id));
  }
  function retry() {
    const failedIds = new Set(failed.map(({ id }) => id));
    setLoaded(
      Object.fromEntries(Object.entries(loaded).filter(([id]) => !failedIds.has(Number(id)))),
    );
  }
  return (
    <div className="wrap sec">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h1 style={{ fontSize: 26 }}>{ids.length} tin đã lưu</h1>
        <p className="soft">
          Lưu trong trình duyệt này. {details[0] && dataNotice(details[0].data_date)}
        </p>
      </div>
      {waiting.length > 0 && <p role="status">Đang đọc tin đã lưu…</p>}
      {failed.length > 0 && (
        <p className="note" role="alert">
          Chưa đọc được {failed.length} tin. {failed[0].problem}{" "}
          <button type="button" className="link" onClick={retry}>
            Thử lại
          </button>
        </p>
      )}
      {missing.length > 0 && (
        <p className="note">
          {missing.length} tin không còn trong dữ liệu.{" "}
          <button
            type="button"
            className="link"
            onClick={() => savedStore.set(ids.filter((id) => !missing.includes(id)))}
          >
            Bỏ khỏi danh sách
          </button>
        </p>
      )}
      <ul className="pick">
        {listings.map((listing) => {
          const isPicked = picked.includes(listing.id);
          return (
            <li key={listing.id} className={isPicked ? "on" : undefined}>
              <Link
                className="pic"
                href={`/tin/${listing.id}`}
                prefetch={false}
                tabIndex={-1}
                aria-hidden
              >
                <Photo listing={listing} />
              </Link>
              <div>
                <b>{priceText(listing)}</b>
                <p className="small">
                  <Link href={`/tin/${listing.id}`} prefetch={false}>
                    {listing.title}
                  </Link>
                </p>
                <label>
                  <input
                    type="checkbox"
                    checked={isPicked}
                    disabled={!isPicked && picked.length >= MAX_COMPARED}
                    onChange={(event) => pick(listing.id, event.target.checked)}
                  />
                  So sánh
                </label>
                <button type="button" className="link" onClick={() => toggleSaved(listing.id)}>
                  Bỏ lưu
                </button>
              </div>
            </li>
          );
        })}
      </ul>
      {listings.length > 0 && (
        <Comparison listings={listings.filter((listing) => picked.includes(listing.id))} />
      )}
    </div>
  );
}

function Comparison({ listings }: { listings: Listing[] }) {
  const [onlyDifferences, setOnlyDifferences] = useState(false);
  return (
    <>
      <div className="row" style={{ justifyContent: "space-between", marginTop: 42 }}>
        <h2>So sánh {listings.length} tin</h2>
        <label className="row">
          <input
            type="checkbox"
            checked={onlyDifferences}
            onChange={(event) => setOnlyDifferences(event.target.checked)}
          />
          Chỉ hiện điểm khác nhau
        </label>
      </div>
      {listings.length < 2 ? (
        <p className="note">Chọn từ 2 đến {MAX_COMPARED} tin để so sánh.</p>
      ) : (
        <>
          <div
            className="scroll compare"
            tabIndex={0}
            role="region"
            aria-label="Bảng so sánh, cuộn ngang được"
          >
            <table>
              <thead>
                <tr>
                  <td />
                  {listings.map((listing) => (
                    <th key={listing.id} scope="col">
                      <Link href={`/tin/${listing.id}`} prefetch={false}>
                        {listing.title}
                      </Link>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {compare(listings, onlyDifferences).map(({ name, values, best }) => (
                  <tr key={name}>
                    <th scope="row">{name}</th>
                    {values.map((value, index) => (
                      <td
                        key={listings[index].id}
                        className={best.includes(index) ? "best" : undefined}
                      >
                        {value}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="soft small" style={{ marginTop: 10 }}>
            Ô tô xanh là giá thấp nhất hoặc diện tích lớn nhất, không phải lời khuyên nên mua.
          </p>
        </>
      )}
    </>
  );
}
