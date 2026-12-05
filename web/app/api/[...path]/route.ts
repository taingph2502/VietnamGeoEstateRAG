// Cầu nối từ trình duyệt tới API. Chỉ chuyển các đường dẫn trình duyệt cần và không ghi log khóa.
import { API_URL } from "@/lib/api";

const ALLOWED: Record<string, RegExp> = {
  GET: /^listings\/\d{1,18}$/,
  POST: /^(chat|llm\/check)$/,
};
const FORWARDED = ["content-type", "x-llm-provider", "x-llm-key", "x-llm-model"];

async function forward(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const path = (await params).path.join("/");
  if (!ALLOWED[request.method].test(path)) {
    return Response.json(
      { code: "not_found", message: "Không có đường dẫn này." },
      { status: 404 },
    );
  }
  const headers = new Headers();
  for (const name of FORWARDED) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const upstream = await fetch(`${API_URL}/${path}`, {
      method: request.method,
      headers,
      body: request.method === "POST" ? await request.text() : undefined,
      signal: request.signal,
      cache: "no-store",
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/json",
        // no-transform: nén sẽ giữ chữ lại thay vì đẩy ra từng đoạn.
        "cache-control": "no-store, no-transform",
      },
    });
  } catch {
    return Response.json(
      { code: "api_unavailable", message: "Máy chủ tìm kiếm đang tắt, hãy thử lại sau." },
      { status: 503 },
    );
  }
}

export { forward as GET, forward as POST };
