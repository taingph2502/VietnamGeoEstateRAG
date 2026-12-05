"use client";

import { type FormEvent, useEffect, useRef, useState } from "react";

import { type LlmSettings, llmHeaders, readProblem } from "@/lib/chat";
import { llmStore } from "@/lib/stores";
import type { Provider } from "@/lib/types";

// Header HTTP chỉ nhận ký tự ASCII in được.
const isHeaderSafe = (text: string) => /^[\x21-\x7e]*$/.test(text);

async function check(settings: LlmSettings): Promise<{ isUsable: boolean; message: string }> {
  try {
    const response = await fetch("/api/llm/check", {
      method: "POST",
      headers: llmHeaders(settings),
    });
    if (response.ok) {
      const { model } = await response.json();
      return { isUsable: true, message: `Đã lưu. Khóa dùng được với model ${model}.` };
    }
    const problem = await readProblem(response);
    // Hết hạn mức vẫn là khóa đúng, nên vẫn lưu.
    const isUsable = problem.code === "llm_quota";
    return { isUsable, message: (isUsable ? "Đã lưu khóa. " : "") + problem.message };
  } catch {
    return { isUsable: false, message: "Mất kết nối với máy chủ, hãy thử lại." };
  }
}

export function KeyDialog({ providers, onClose }: { providers: Provider[]; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const saved = llmStore.use();
  const [id, setId] = useState(saved?.provider ?? providers[0].id);
  const [result, setResult] = useState<{ isUsable: boolean; message: string }>();
  const [isChecking, setChecking] = useState(false);
  const provider = providers.find((p) => p.id === id) ?? providers[0];
  const hasKey = saved?.provider === provider.id;

  useEffect(() => dialog.current?.showModal(), []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const key = String(data.get("key")).trim() || (hasKey ? saved.key : "");
    const settings = { provider: provider.id, key, model: String(data.get("model")).trim() };
    if (!key) return setResult({ isUsable: false, message: "Hãy dán khóa AI." });
    if (!isHeaderSafe(key) || !isHeaderSafe(settings.model)) {
      return setResult({
        isUsable: false,
        message: "Khóa hoặc tên model có ký tự lạ, hãy chép lại.",
      });
    }
    setChecking(true);
    setResult(undefined);
    const outcome = await check(settings);
    if (outcome.isUsable) llmStore.set(settings);
    setResult(outcome);
    setChecking(false);
  }
  function forget() {
    llmStore.set(null);
    dialog.current?.close();
  }
  return (
    <dialog ref={dialog} aria-labelledby="key-title" onClose={onClose}>
      <form onSubmit={submit} autoComplete="off">
        <h2 id="key-title">Khóa AI</h2>
        <p style={{ marginTop: 8 }}>
          Khóa lưu trong trình duyệt này, gửi kèm từng câu hỏi qua máy chủ tới nhà cung cấp bạn
          chọn. Máy chủ không lưu và không ghi log. Phí gọi AI tính vào tài khoản của bạn.
        </p>
        <label className="fs lab">
          Nhà cung cấp
          <select className="field" value={id} onChange={(event) => setId(event.target.value)}>
            {providers.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
        <label className="fs lab">
          Khóa
          <input
            className="field"
            name="key"
            type="password"
            autoComplete="off"
            maxLength={512}
            placeholder={hasKey ? "Đã lưu; dán khóa mới nếu muốn thay" : "Dán khóa vào đây"}
          />
        </label>
        <p className="small">
          <a href={provider.key_url} target="_blank" rel="noopener noreferrer">
            Lấy khóa của {provider.label}
          </a>
        </p>
        <label className="fs lab">
          Model (để trống sẽ dùng {provider.default_model})
          <input
            key={provider.id}
            className="field"
            name="model"
            maxLength={128}
            defaultValue={hasKey ? saved.model : ""}
            placeholder={provider.default_model}
          />
        </label>
        <p
          role="status"
          className={result?.isUsable === false ? "err" : ""}
          style={{ marginTop: 14 }}
        >
          {isChecking ? "Đang kiểm tra…" : result?.message}
        </p>
        <div className="foot row">
          {saved && (
            <button type="button" className="btn" onClick={forget} style={{ marginRight: "auto" }}>
              Xóa khóa
            </button>
          )}
          <button type="button" className="btn" onClick={() => dialog.current?.close()}>
            Đóng
          </button>
          <button className="btn main" disabled={isChecking}>
            Kiểm tra và lưu
          </button>
        </div>
      </form>
    </dialog>
  );
}
