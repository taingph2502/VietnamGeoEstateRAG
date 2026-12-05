import type { ReactNode } from "react";

export function Problem({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="empty wrap">
      <h1 style={{ fontSize: 28 }}>{title}</h1>
      {children}
    </div>
  );
}
