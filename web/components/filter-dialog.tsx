"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useRef, useState } from "react";

import { fold, number } from "@/lib/format";
import {
  AMOUNT_FILTERS,
  COUNT_FILTERS,
  LIST_FILTERS,
  type SearchState,
  filterEntries,
  parseAmount,
  searchHref,
} from "@/lib/query";
import type { FilterOptions } from "@/lib/types";

const NUMBERS = {
  price_min: "Giá từ (tỷ)",
  price_max: "Giá đến (tỷ)",
  area_min: "Diện tích từ (m²)",
  area_max: "Diện tích đến (m²)",
  bedrooms_min: "Phòng ngủ từ",
  bathrooms_min: "Phòng tắm từ",
};

export function FilterDialog({ state, options }: { state: SearchState; options: FilterOptions }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  // Mỗi lần mở là một biểu mẫu mới, bắt đầu từ bộ lọc đang áp dụng.
  const [round, setRound] = useState(0);
  const count = filterEntries(state.filters).length;

  function open() {
    setRound(round + 1);
    dialog.current?.showModal();
  }
  function apply(filters: SearchState["filters"]) {
    dialog.current?.close();
    router.push(searchHref({ ...state, filters }));
  }
  return (
    <>
      <button type="button" className="btn" onClick={open}>
        Bộ lọc{count > 0 && ` (${count})`}
      </button>
      <dialog ref={dialog} aria-labelledby="filter-title">
        <FilterForm
          key={round}
          filters={state.filters}
          options={options}
          onApply={apply}
          onClose={() => dialog.current?.close()}
        />
      </dialog>
    </>
  );
}

interface FilterFormProps {
  filters: SearchState["filters"];
  options: FilterOptions;
  onApply: (filters: SearchState["filters"]) => void;
  onClose: () => void;
}

function FilterForm({ filters, options, onApply, onClose }: FilterFormProps) {
  const [problem, setProblem] = useState<string>();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const chosen: SearchState["filters"] = {};
    const refuse = (name: string, message: string) => {
      setProblem(message);
      form.querySelector<HTMLInputElement>(`[name=${name}]`)?.focus();
    };
    for (const name of LIST_FILTERS) {
      const values = data.getAll(name).map(String);
      if (values.length) chosen[name] = values;
    }
    for (const name of [...AMOUNT_FILTERS, ...COUNT_FILTERS]) {
      const text = String(data.get(name)).trim();
      if (!text) continue;
      const value = parseAmount(text);
      if (value === null) return refuse(name, "Hãy nhập số lớn hơn 0, ví dụ 4,5.");
      if (name.startsWith("b") && (!Number.isInteger(value) || value > 100)) {
        return refuse(name, "Số phòng phải là số nguyên, không quá 100.");
      }
      chosen[name] = value;
    }
    for (const field of ["price", "area"] as const) {
      const [low, high] = [chosen[`${field}_min`], chosen[`${field}_max`]];
      if (low && high && low > high) {
        return refuse(`${field}_min`, "Mức thấp nhất đang lớn hơn mức cao nhất.");
      }
    }
    onApply(chosen);
  }

  const near = options.near.map((o) => ({ ...o, label: `${o.label} (${number(o.near_km)} km)` }));
  const group = (name: (typeof LIST_FILTERS)[number], title: string, items: Choice[]) => (
    <Choices name={name} title={title} items={items} chosen={filters[name] ?? []} />
  );
  return (
    <form onSubmit={submit} noValidate>
      <h2 id="filter-title">Bộ lọc</h2>
      <p className="soft" style={{ marginTop: 6 }}>
        Bộ lọc luôn được ưu tiên khi trái với câu hỏi, và không bao giờ bị nới.
      </p>
      {group("property_types", "Loại nhà", options.property_types)}
      <fieldset className="fs">
        <legend>Giá, diện tích, số phòng</legend>
        <div className="pair">
          {Object.entries(NUMBERS).map(([name, label]) => {
            const value = filters[name as keyof typeof NUMBERS];
            return (
              <label key={name}>
                {label}
                <input
                  className="field"
                  name={name}
                  inputMode="decimal"
                  autoComplete="off"
                  defaultValue={value ? String(value).replace(".", ",") : ""}
                />
              </label>
            );
          })}
        </div>
      </fieldset>
      <Places options={options} chosen={filters.places ?? []} />
      {group("near", "Gần", near)}
      {group("legal_statuses", "Pháp lý", options.legal_statuses)}
      {group("furnishings", "Nội thất", options.furnishings)}
      {group("house_directions", "Hướng nhà", options.house_directions)}
      {group("features", "Tiện nghi", options.features)}
      <div className="foot row">
        <p className="err" role="alert" style={{ marginRight: "auto" }}>
          {problem}
        </p>
        <button type="button" className="btn" onClick={() => onApply({})}>
          Xóa bộ lọc
        </button>
        <button type="button" className="btn" onClick={onClose}>
          Đóng
        </button>
        <button className="btn main">Xem kết quả</button>
      </div>
    </form>
  );
}

interface Choice {
  code: string;
  label: string;
}

interface ChoicesProps {
  name: string;
  title: string;
  items: Choice[];
  chosen: string[];
}

function Choices({ name, title, items, chosen }: ChoicesProps) {
  return (
    <fieldset className="fs">
      <legend>{title}</legend>
      <div className="opts">
        {items.map(({ code, label }) => (
          <label key={code}>
            <input
              type="checkbox"
              name={name}
              value={code}
              defaultChecked={chosen.includes(code)}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function Places({ options, chosen }: { options: FilterOptions; chosen: string[] }) {
  const [text, setText] = useState("");
  const wanted = fold(text.trim());
  const places = [
    ...options.former_areas.map((p) => ({ id: p.id, label: `${p.label} (cũ)` })),
    ...options.wards,
  ];
  // Mục đã chọn khi mở đứng đầu, để thấy ngay mà không phải cuộn.
  places.sort((a, b) => Number(chosen.includes(b.id)) - Number(chosen.includes(a.id)));
  return (
    <fieldset className="fs">
      <legend>Khu vực</legend>
      <input
        className="field"
        type="search"
        aria-label="Lọc danh sách khu vực"
        placeholder="Gõ tên quận cũ hoặc phường mới"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => event.key === "Enter" && event.preventDefault()}
      />
      <div className="places">
        {places.map(({ id, label }) => (
          // Ẩn chứ không gỡ, để mục đã chọn vẫn được gửi đi.
          <label key={id} hidden={!fold(label).includes(wanted)}>
            <input type="checkbox" name="places" value={id} defaultChecked={chosen.includes(id)} />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
