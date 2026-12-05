// API giả cho test giao diện. Dữ liệu tự viết, kiểu lấy từ openapi.json nên lệch hợp đồng là lỗi biên dịch.
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";

import type {
  Condition,
  Detail,
  FilterOptions,
  Graph,
  Listing,
  Related,
  SearchResponse,
} from "../lib/types.ts";

const DATE = "2026-10-04";
const option = (code: string, label: string) => ({ code, label });

function listing(id: number, title: string, price: number | null, area: number): Listing {
  return {
    id,
    title,
    source_url: `https://example.com/tin/${id}`,
    property_type: option("apartment", "Căn hộ chung cư"),
    price_billion: price,
    area_m2: area,
    bedrooms: 2,
    bathrooms: 2,
    floors: null,
    legal_status: option("deed", "Sổ đỏ/sổ hồng"),
    furnishing: null,
    house_direction: null,
    features: [option("pool", "Hồ bơi")],
    address: "Vườn Xanh Mẫu, Phường Tân Mỹ, Hồ Chí Minh",
    ward: "Phường Tân Mỹ",
    former_area: "Quận 7",
    project: "Vườn Xanh Mẫu",
    latitude: 10.7295,
    longitude: 106.7215,
    image_urls: [1, 2, 3, 4].map((n) => `http://127.0.0.1:58900/anh/${id}-${n}.jpg`),
    posted_on: "2026-10-01",
    quality_flags: [],
    nearest: [
      { category: option("school", "Trường học"), name: "Tiểu học Mẫu", km: 0.9, by_road: true },
      { category: option("market", "Chợ"), name: null, km: 2.2, by_road: false },
    ],
  };
}

const LISTINGS = [
  listing(90000001, "Căn hộ view sông", 5.2, 75),
  listing(90000002, "Căn góc tầng cao", 4.8, 71),
  listing(90000003, "Căn hộ rộng cho gia đình", 7.1, 92),
  listing(90000004, "Căn hộ giá thỏa thuận", null, 60),
  listing(90000005, "Căn hộ gần công viên", 4.1, 58),
];
const [first, second, third] = LISTINGS;

const FILTERS: FilterOptions = {
  property_types: [option("apartment", "Căn hộ chung cư"), option("house", "Nhà riêng")],
  legal_statuses: [option("deed", "Sổ đỏ/sổ hồng")],
  furnishings: [option("full", "Đầy đủ nội thất")],
  house_directions: [option("east", "Đông")],
  features: [option("pool", "Hồ bơi")],
  near: [
    { ...option("school", "Trường học"), near_km: 2 },
    { ...option("market", "Chợ"), near_km: 1.5 },
  ],
  wards: [
    { id: "ward:1", label: "Phường Tân Mỹ" },
    { id: "ward:2", label: "Phường Thảo Điền" },
  ],
  former_areas: [{ id: "former_area:Quận 7", label: "Quận 7" }],
  llm_providers: [
    {
      id: "gemini",
      label: "Google Gemini",
      default_model: "mau-1",
      key_url: "https://example.com",
    },
    { id: "openai", label: "OpenAI", default_model: "mau-2", key_url: "https://example.com" },
  ],
  data_date: DATE,
};

interface SearchBody {
  query: string;
  removed: string[];
  filters: Record<string, unknown>;
}

const UNDERSTOOD: Condition[] = [
  { key: "price_billion", label: "Giá khoảng 5 tỷ", strength: "required", is_filter: false },
  {
    key: "near:school",
    label: "Cách trường học không quá 2 km",
    strength: "preferred",
    is_filter: false,
  },
  { key: "not:near:market", label: "Cách chợ trên 1,5 km", strength: "excluded", is_filter: false },
];

function search({ query, removed, filters }: SearchBody): SearchResponse {
  const conditions = query ? UNDERSTOOD.filter((c) => !removed.includes(c.key)) : [];
  if (filters.price_max) {
    const label = `Giá tối đa ${filters.price_max} tỷ`;
    conditions.push({ key: "price_billion", label, strength: "required", is_filter: true });
  }
  const isEmpty = query.includes("không có gì");
  const met = conditions
    .filter((c) => c.key !== "price_billion")
    .map((c) => ({ condition: c.label, evidence: "Theo dữ liệu mẫu" }));
  const hasPrice = conditions.some((c) => c.key === "price_billion" && !c.is_filter);
  const price = (evidence: string) =>
    hasPrice ? [{ condition: "Giá khoảng 5 tỷ", evidence }] : [];
  const found = [
    { listing: first, is_exact: true, met: [...price("Giá 5,2 tỷ"), ...met], relaxed: [] },
    { listing: second, is_exact: true, met: [...price("Giá 4,8 tỷ"), ...met], relaxed: [] },
    { listing: third, is_exact: !hasPrice, met, relaxed: price("Giá 7,1 tỷ") },
  ];
  return {
    conditions,
    results: isEmpty ? [] : found.map((r) => ({ ...r, explanation: "", missed: [] })),
    relaxations: hasPrice && !isEmpty ? ["Giá khoảng 5 tỷ → Giá từ 3 đến 7,5 tỷ"] : [],
    notes: [],
    data_date: DATE,
    degraded: query.includes("đồ thị tắt") ? ["graph"] : [],
  };
}

const detail = (found: Listing): Detail => ({
  listing: found,
  description: "Dòng một.\nDòng hai <b>không phải HTML</b>.",
  frontage_m: null,
  road_width_m: null,
  balcony_direction: null,
  expires_on: "2026-10-18",
  amenities: [
    {
      category: option("school", "Trường học"),
      items: [
        {
          name: "Tiểu học Mẫu",
          straight_km: 0.7,
          driving_km: 0.9,
          driving_minutes: 3,
          latitude: 10.7,
          longitude: 106.7,
        },
      ],
    },
  ],
  data_date: DATE,
});

// Tin 90000005 mô phỏng lúc Neo4j tắt.
const isGraphDown = (id: number) => id === 90000005;

const related = (id: number): Related => ({
  items: isGraphDown(id)
    ? []
    : LISTINGS.filter((l) => l.id !== id)
        .slice(0, 2)
        .map((l) => ({ listing: l, reasons: ["Cùng dự án Vườn Xanh Mẫu"] })),
  data_date: DATE,
  degraded: isGraphDown(id) ? ["graph"] : [],
});

function graph(id: number): Graph {
  if (isGraphDown(id)) return { nodes: [], edges: [], degraded: ["graph"] };
  const others = related(id).items.map((item) => item.listing);
  const node = (nodeId: string, kind: string, label: string, extra = {}) => ({
    id: nodeId,
    kind,
    label,
    listing_id: null,
    category: null,
    ...extra,
  });
  const all = [LISTINGS.find((l) => l.id === id)!, ...others];
  return {
    nodes: [
      ...all.map((l) => node(`listing:${l.id}`, "listing", l.title, { listing_id: l.id })),
      node("project:1", "project", "Vườn Xanh Mẫu"),
      node("amenity:1", "amenity", "Tiểu học Mẫu", { category: "school" }),
    ],
    edges: all.flatMap((l) => [
      { source: `listing:${l.id}`, target: "project:1", kind: "PART_OF", km: null, by_road: null },
      { source: `listing:${l.id}`, target: "amenity:1", kind: "NEAR", km: 0.9, by_road: true },
    ]),
    degraded: [],
  };
}

function send(response: ServerResponse, status: number, body: unknown) {
  response.writeHead(status, { "content-type": "application/json" }).end(JSON.stringify(body));
}

async function chat(request: IncomingMessage, response: ServerResponse) {
  const body = JSON.parse(await read(request));
  const question: string = body.messages.at(-1).content;
  if (
    question.includes("hết hạn mức") &&
    !body.messages.some((m: { role: string }) => m.role === "assistant")
  ) {
    response.writeHead(200, { "content-type": "text/event-stream" });
    const problem = { code: "llm_quota", message: "Khóa AI đã hết hạn mức." };
    return response.end(`event: error\ndata: ${JSON.stringify(problem)}\n\n`);
  }
  response.writeHead(200, { "content-type": "text/event-stream" });
  const emit = (name: string, data: unknown) =>
    response.write(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`);
  const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
  if (question.includes("Tìm")) {
    emit("status", { query: "căn hộ mẫu" });
    emit("search", search({ query: "căn hộ mẫu", removed: [], filters: {} }));
  }
  const parts = [
    `Bạn gửi ${body.messages.length} tin nhắn, đang xem ${body.listing_ids.length} tin. `,
    "**Nên xem** [tin:90000002], ",
    "không phải [chỗ này](https://example.com/la) hay <img src=x>.",
  ];
  for (const text of parts) {
    emit("text", { text });
    await pause(question.includes("chậm") ? 1500 : 40);
    if (response.destroyed) return;
  }
  emit("done", { cited: [90000002] });
  response.end();
}

async function read(request: IncomingMessage) {
  let body = "";
  for await (const chunk of request) body += chunk;
  return body;
}

createServer(async (request, response) => {
  const path = request.url ?? "";
  const [, id, part] = path.match(/^\/listings\/(\d+)(?:\/(\w+))?$/) ?? [];
  if (path === "/health") return send(response, 200, { status: "ok" });
  if (path === "/filters") return send(response, 200, FILTERS);
  if (path === "/search") {
    const body: SearchBody = JSON.parse(await read(request));
    if (body.query.includes("máy chủ hỏng")) {
      return send(response, 503, {
        code: "search_unavailable",
        message: "Cơ sở dữ liệu đang tắt.",
      });
    }
    return send(response, 200, search(body));
  }
  if (path === "/chat") return chat(request, response);
  if (path === "/llm/check") {
    const isValid = request.headers["x-llm-key"] === "khoa-dung";
    return isValid
      ? send(response, 200, { provider: "gemini", model: "mau-1" })
      : send(response, 400, { code: "llm_key_invalid", message: "Khóa AI không đúng." });
  }
  const found = LISTINGS.find((l) => l.id === Number(id));
  if (!found) return send(response, 404, { code: "not_found", message: "Không tìm thấy tin này." });
  if (part === "related") return send(response, 200, related(found.id));
  if (part === "graph") return send(response, 200, graph(found.id));
  send(response, 200, detail(found));
}).listen(58900, "127.0.0.1");
