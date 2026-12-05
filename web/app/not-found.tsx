import Link from "next/link";

import { Problem } from "@/components/problem";

export default function NotFound() {
  return (
    <Problem title="Không tìm thấy trang hoặc tin này">
      <p>Tin có thể không nằm trong bộ dữ liệu, hoặc đường dẫn bị sai.</p>
      <Link className="btn main" href="/">
        Về trang tìm tin
      </Link>
    </Problem>
  );
}
