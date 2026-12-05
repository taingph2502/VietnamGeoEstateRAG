import "server-only";

import type { SearchState } from "./query";
import type { ApiProblem, Detail, FilterOptions, Graph, Related, SearchResponse } from "./types";

export const API_URL = process.env.API_URL ?? "http://127.0.0.1:58000";

/** Lỗi báo được cho người dùng; `message` do API viết sẵn bằng tiếng Việt. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_URL + path, {
      cache: "no-store",
      signal: AbortSignal.timeout(60_000),
      ...(body !== undefined && {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      }),
    });
  } catch {
    throw new ApiError(503, "Máy chủ tìm kiếm đang tắt hoặc phản hồi quá lâu.");
  }
  if (!response.ok) {
    const problem: Partial<ApiProblem> = await response.json().catch(() => ({}));
    throw new ApiError(response.status, problem.message ?? "Máy chủ tìm kiếm gặp lỗi.");
  }
  return response.json();
}

export const getFilters = () => call<FilterOptions>("/filters");
export const getDetail = (id: number) => call<Detail>(`/listings/${id}`);
export const getRelated = (id: number) => call<Related>(`/listings/${id}/related`);
export const getGraph = (id: number) => call<Graph>(`/listings/${id}/graph`);
export const search = ({ query, filters, removed }: SearchState) =>
  call<SearchResponse>("/search", { query, filters, removed });

/** Trả `ApiError` như một giá trị, để trang tự quyết định phần nào báo lỗi. */
export async function settle<T>(promise: Promise<T>): Promise<T | ApiError> {
  try {
    return await promise;
  } catch (error) {
    if (error instanceof ApiError) return error;
    throw error;
  }
}
