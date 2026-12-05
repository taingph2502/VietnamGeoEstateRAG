"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { savedStore } from "@/lib/stores";

export function Header() {
  const pathname = usePathname();
  const saved = savedStore.use();
  const pages = [
    ["/", "Tìm tin"],
    ["/tu-van", "Tư vấn"],
    ["/da-luu", `Đã lưu (${saved.length})`],
  ];
  return (
    <header className="top">
      <div className="bar wrap">
        <Link className="logo" href="/">
          GeoEstate
        </Link>
        <nav aria-label="Trang">
          {pages.map(([href, label]) => (
            <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}>
              {label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
