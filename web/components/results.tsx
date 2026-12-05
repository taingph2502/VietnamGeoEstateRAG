import Link from "next/link";
import { Fragment } from "react";

import { ApiError, getFilters, search, settle } from "@/lib/api";
import { dataNotice, facts, placeText } from "@/lib/format";
import { dropCondition, searchHref, type SearchState } from "@/lib/query";
import type { Condition, FilterOptions, Result, SearchResponse } from "@/lib/types";

import { FilterDialog } from "./filter-dialog";
import { Photo } from "./photo";
import { Price } from "./price";
import { Problem } from "./problem";
import { RememberListings } from "./remember-listings";
import { SaveButton } from "./save-button";

export async function Results({ state }: { state: SearchState }) {
  const [response, options] = await Promise.all([settle(search(state)), settle(getFilters())]);
  if (response instanceof ApiError) {
    return (
      <Problem title="Chưa tìm được lúc này">
        <p>{response.message} Câu hỏi của bạn vẫn được giữ.</p>
        <div className="row">
          {/* Thẻ a thường: tải lại trang để thử lại. */}
          <a className="btn main" href={searchHref(state)}>
            Thử lại
          </a>
          {response.status === 422 && (
            <Link className="btn" href={searchHref({ ...state, filters: {} })}>
              Xóa bộ lọc
            </Link>
          )}
        </div>
      </Problem>
    );
  }
  return (
    <>
      <Reading
        state={state}
        conditions={response.conditions}
        options={options instanceof ApiError ? null : options}
      />
      <div className="wrap">
        {response.results.length > 0 ? (
          <Found response={response} />
        ) : (
          <Nothing state={state} response={response} />
        )}
      </div>
    </>
  );
}

const GROUPS: [string, string, (c: Condition) => boolean][] = [
  ["Bắt buộc", "", (c) => !c.is_filter && c.strength === "required"],
  ["Ưu tiên", "pre", (c) => !c.is_filter && c.strength === "preferred"],
  ["Loại trừ", "no", (c) => !c.is_filter && c.strength === "excluded"],
  ["Từ bộ lọc", "", (c) => c.is_filter],
];

interface ReadingProps {
  state: SearchState;
  conditions: Condition[];
  options: FilterOptions | null;
}

function Reading({ state, conditions, options }: ReadingProps) {
  return (
    <section className="read wrap" aria-label="Cách hiểu câu hỏi">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 style={{ fontSize: 18 }}>
          {conditions.length > 0
            ? "Hệ thống hiểu câu hỏi là"
            : "Chưa đọc được điều kiện cụ thể, kết quả dựa vào chữ trong câu hỏi"}
        </h2>
        {options && <FilterDialog state={state} options={options} />}
      </div>
      <dl>
        {GROUPS.map(([title, style, belongs]) => {
          const members = conditions.filter(belongs);
          return (
            members.length > 0 && (
              <Fragment key={title}>
                <dt>{title}</dt>
                <dd className="row">
                  {members.map((condition) => (
                    <span key={condition.key} className={`chip ${style}`}>
                      {condition.label}
                      <Link
                        href={searchHref(dropCondition(state, condition))}
                        scroll={false}
                        prefetch={false}
                        aria-label={`Bỏ điều kiện ${condition.label}`}
                      >
                        ×
                      </Link>
                    </span>
                  ))}
                </dd>
              </Fragment>
            )
          );
        })}
      </dl>
      {state.removed.length > 0 && (
        <p style={{ marginTop: 10 }}>
          <Link href={searchHref({ ...state, removed: [] })} scroll={false} prefetch={false}>
            Khôi phục {state.removed.length} điều kiện đã bỏ
          </Link>
        </p>
      )}
    </section>
  );
}

const DEGRADED: Record<string, string> = {
  graph:
    "Đồ thị quan hệ đang tắt. Kết quả vẫn dùng được, nhưng câu hỏi theo dự án hoặc địa điểm có tên sẽ kém chính xác hơn.",
  embedding:
    "Tìm theo ý nghĩa đang tắt. Kết quả chỉ dựa vào điều kiện và chữ trong tin, nên có thể thiếu tin diễn đạt khác.",
};

function Notes({ response }: { response: SearchResponse }) {
  const notes = [...response.degraded.map((name) => DEGRADED[name] ?? name), ...response.notes];
  return notes.map((note) => (
    <p key={note} className="note">
      {note}
    </p>
  ));
}

function heading(exact: number, response: SearchResponse) {
  const total = response.results.length;
  if (exact === 0) return `${total} tin gần đạt điều kiện`;
  const hasRequired = response.conditions.some((c) => c.strength !== "preferred");
  return hasRequired ? `${exact} tin đạt mọi điều kiện bắt buộc` : `${exact} tin phù hợp nhất`;
}

function Found({ response }: { response: SearchResponse }) {
  const { results, relaxations } = response;
  const exact = results.filter((r) => r.is_exact).length;
  return (
    <>
      <RememberListings listings={results.map((r) => r.listing)} />
      <div className="head">
        <h1 style={{ fontSize: 26 }}>{heading(exact, response)}</h1>
        <p className="soft">{dataNotice(response.data_date)}</p>
      </div>
      <Notes response={response} />
      <ol style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {results.map((result, index) => (
          <Fragment key={result.listing.id}>
            {index === exact && (
              <li className="divide">
                <b>{results.length - exact} tin gần đạt.</b> Chưa đủ 5 tin đúng hoàn toàn nên hệ
                thống đã nới điều kiện: {relaxations.join("; ")}.
              </li>
            )}
            <Hit result={result} position={index + 1} />
          </Fragment>
        ))}
      </ol>
      <div className="row sec" style={{ borderTop: "1.5px solid var(--line)" }}>
        <p style={{ flex: "1 1 300px" }}>Muốn so sánh hay hỏi thêm về các tin này?</p>
        <Link className="btn main" href="/tu-van">
          Hỏi trợ lý
        </Link>
      </div>
    </>
  );
}

function Hit({ result, position }: { result: Result; position: number }) {
  const { listing } = result;
  const href = `/tin/${listing.id}`;
  return (
    <li className="hit">
      <Link className="pic" href={href} prefetch={false} tabIndex={-1} aria-hidden>
        <Photo listing={listing} />
        <span className="plate">{position}</span>
      </Link>
      <div className="mid">
        <Price listing={listing} />
        <h3>
          <Link href={href} prefetch={false}>
            {listing.title}
          </Link>
        </h3>
        <p>{facts(listing)}</p>
        <p className="soft">{[listing.project, placeText(listing)].filter(Boolean).join(", ")}</p>
        <div className="row">
          <SaveButton id={listing.id} />
          <Link className="btn" href={href} prefetch={false}>
            Xem chi tiết
          </Link>
        </div>
      </div>
      <Checks result={result} />
    </li>
  );
}

const MARKS = {
  met: { name: "Đạt", suffix: "", path: "M4 10l4 4 8-9", color: "var(--blue)" },
  relaxed: {
    name: "Đã nới",
    suffix: " (đã nới)",
    path: "M10 4v8M10 15.5v.5",
    color: "var(--pink)",
  },
  missed: { name: "Chưa đạt", suffix: " (chưa đạt)", path: "M5 10h10", color: "var(--soft)" },
} as const;

function Checks({ result }: { result: Result }) {
  const kinds = ["met", "relaxed", "missed"] as const;
  const checks = kinds.flatMap((kind) => result[kind].map((check) => ({ ...check, kind })));
  if (!checks.length) return null;
  return (
    <ul className="why" aria-label="Vì sao có tin này">
      {checks.map(({ kind, condition, evidence }) => {
        const mark = MARKS[kind];
        return (
          <li key={condition} className={kind === "relaxed" ? "gap" : undefined}>
            <svg
              width="20"
              height="20"
              viewBox="0 0 20 20"
              fill="none"
              strokeWidth="3"
              strokeLinecap="round"
              role="img"
              aria-label={mark.name}
            >
              <path d={mark.path} stroke={mark.color} />
            </svg>
            <div>
              <b>
                {condition}
                {mark.suffix}
              </b>
              {evidence !== condition && <span>{evidence}</span>}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function Nothing({ state, response }: { state: SearchState; response: SearchResponse }) {
  const blocking = response.conditions.filter((c) => c.strength !== "preferred");
  return (
    <div className="empty">
      <h1 style={{ fontSize: 28 }}>
        {blocking.length ? "Không có tin nào đạt, kể cả khi đã nới" : "Không có tin nào phù hợp"}
      </h1>
      <Notes response={response} />
      {blocking.length > 0 && (
        <>
          <p>
            Hãy bỏ bớt một điều kiện. Loại nhà, số phòng, điều kiện loại trừ và bộ lọc không được tự
            nới.
          </p>
          <div className="row">
            {blocking.map((condition) => (
              <Link
                key={condition.key}
                className="btn"
                href={searchHref(dropCondition(state, condition))}
                prefetch={false}
              >
                Bỏ “{condition.label}”
              </Link>
            ))}
          </div>
        </>
      )}
      <p className="soft">{dataNotice(response.data_date)}</p>
    </div>
  );
}

export function ResultsLoading() {
  return (
    <div className="wrap" aria-busy="true">
      <p className="head" role="status">
        Đang tìm…
      </p>
      {[1, 2, 3].map((i) => (
        <div key={i} className="hit">
          <div className="bone" style={{ height: 200 }} />
          <div className="bone" style={{ height: 120 }} />
          <div className="bone" style={{ height: 160 }} />
        </div>
      ))}
    </div>
  );
}
