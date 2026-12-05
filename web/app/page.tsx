import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { FilterDialog } from "@/components/filter-dialog";
import { Street } from "@/components/illustration";
import { Results, ResultsLoading } from "@/components/results";
import { SearchBox } from "@/components/search-box";
import { ApiError, getFilters, settle } from "@/lib/api";
import { dataNotice } from "@/lib/format";
import { isEmpty, readSearch, searchHref, type SearchState } from "@/lib/query";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

async function readState(searchParams: Props["searchParams"]): Promise<SearchState> {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(await searchParams)) {
    for (const item of [value ?? []].flat()) params.append(name, item);
  }
  return readSearch(params);
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const { query } = await readState(searchParams);
  return query ? { title: query } : {};
}

const EXAMPLES = [
  "Căn hộ 2 phòng ngủ khoảng 4 tỷ ở Quận 7, gần trường học, không gần chợ",
  "Nhà riêng dưới 10 tỷ ở Bình Thạnh gần metro",
  "Nhà gần công viên Tao Đàn",
];

export default async function SearchPage({ searchParams }: Props) {
  const state = await readState(searchParams);
  if (isEmpty(state)) return <Welcome state={state} />;
  return (
    <>
      <div className="top">
        <div className="wrap compact">
          <SearchBox {...state} />
        </div>
      </div>
      <Suspense key={searchHref(state)} fallback={<ResultsLoading />}>
        <Results state={state} />
      </Suspense>
    </>
  );
}

async function Welcome({ state }: { state: SearchState }) {
  const options = await settle(getFilters());
  return (
    <>
      <div className="top">
        <div className="hero wrap">
          <h1>
            Tả căn nhà bạn cần,
            <br />
            bằng tiếng Việt
          </h1>
          <p>
            Tìm trong tin rao bán tại TP.HCM. Mỗi kết quả nói rõ đạt điều kiện nào và dựa vào đâu.
          </p>
          <SearchBox {...state} />
          <div className="row eg">
            {EXAMPLES.map((query) => (
              <Link key={query} href={searchHref({ ...state, query })} prefetch={false}>
                {query}
              </Link>
            ))}
            {!(options instanceof ApiError) && <FilterDialog state={state} options={options} />}
          </div>
        </div>
        <Street />
      </div>
      <p className="wrap sec soft" style={{ textAlign: "center" }}>
        {options instanceof ApiError ? options.message : dataNotice(options.data_date)}
      </p>
    </>
  );
}
