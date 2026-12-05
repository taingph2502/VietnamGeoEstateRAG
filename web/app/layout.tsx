import type { Metadata } from "next";
import { Archivo } from "next/font/google";

import { Header } from "@/components/header";

import "./globals.css";

const archivo = Archivo({
  subsets: ["latin", "vietnamese"],
  axes: ["wdth"],
  variable: "--font",
});

export const metadata: Metadata = {
  title: { default: "GeoEstate: tìm nhà bán tại TP.HCM", template: "%s | GeoEstate" },
  description: "Tả căn nhà bạn cần bằng tiếng Việt, xem tin nào phù hợp và vì sao.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className={archivo.variable} data-scroll-behavior="smooth">
      <body>
        <a className="skip" href="#noi-dung">
          Tới nội dung chính
        </a>
        <Header />
        <main id="noi-dung">{children}</main>
      </body>
    </html>
  );
}
