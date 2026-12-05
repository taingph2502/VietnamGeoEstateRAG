// Hình vẽ dùng khi tin không tải được ảnh, và dãy nhà ở trang đầu.
const range = (n: number) => [...Array(n).keys()];
const round = (value: number) => Math.round(value * 10) / 10;

interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
  fill: string;
  r?: number;
}
const Rect = ({ x, y, w, h, fill, r }: Box) => (
  <rect x={round(x)} y={round(y)} width={round(w)} height={round(h)} fill={fill} rx={r} />
);

function Flowers({ x, y, size }: { x: number; y: number; size: number }) {
  return range(16).map((i) => {
    const reach = size * (0.3 + i / 16);
    return (
      <circle
        key={i}
        cx={round(x + Math.sin(i * 2.4) * reach)}
        cy={round(y + Math.cos(i * 2.4) * reach * 0.55)}
        r={round(size * 0.24)}
        fill={["#e2336c", "#c9184f", "#ff7fa6"][i % 3]}
      />
    );
  });
}

function Palm({ x, base, h }: { x: number; base: number; h: number }) {
  const top = base - h;
  return (
    <>
      <path d={`M${x} ${base}q5 ${-h / 2} 0 ${-h}`} stroke="#6d5a48" strokeWidth="5" fill="none" />
      {[-1, 1].flatMap((side) =>
        [8, 26, 42].map((drop) => (
          <path
            key={`${side}${drop}`}
            fill="#2f8f5b"
            d={`M${x} ${top}q${side * 20} ${round(-22 + drop * 0.3)} ${side * 42} ${drop - 10}q${-side * 20} -10 ${-side * 42} ${10 - drop}`}
          />
        )),
      )}
    </>
  );
}

interface TubeHouseProps {
  x: number;
  base: number;
  w: number;
  h: number;
  wall: string;
  variant: number;
}
function TubeHouse({ x, base, w, h, wall, variant }: TubeHouseProps) {
  const top = base - h;
  return (
    <>
      <Rect x={x} y={top} w={w} h={h} fill={wall} />
      <Rect x={x + w * 0.84} y={top} w={w * 0.16} h={h} fill="#0b2f8022" />
      <Rect x={x - 3} y={top - 6} w={w + 6} h={7} fill="#fff" />
      {range(Math.floor(h / 46) - 1).map((floor) => {
        const y = top + 12 + floor * 46;
        const glass = variant % 2 ? "#2a5fcf" : "#24407f";
        return (
          <g key={floor}>
            <Rect x={x + w * 0.16} y={y} w={w * 0.5} h={26} fill={glass} r={1} />
            <Rect x={x + w * 0.16} y={y} w={w * 0.5} h={8} fill="#8fb4ff" />
            <Rect x={x + w * 0.4} y={y} w={2} h={26} fill="#fff" />
            <Rect x={x - 2} y={y + 28} w={w + 4} h={4} fill="#fff" />
            {range(6).map((bar) => (
              <Rect
                key={bar}
                x={x + 4 + (bar * (w - 10)) / 5}
                y={y + 17}
                w={1.6}
                h={12}
                fill="#fff"
              />
            ))}
          </g>
        );
      })}
      <Rect
        x={x + w * 0.12}
        y={base - 34}
        w={w * 0.56}
        h={34}
        fill={variant % 3 ? "#7b8fb8" : "#c9184f"}
      />
      {range(4).map((i) => (
        <Rect
          key={i}
          x={x + w * 0.12}
          y={base - 28 + i * 8}
          w={w * 0.56}
          h={1.5}
          fill="#ffffff88"
        />
      ))}
      <Rect x={x + w * 0.72} y={base - 32} w={w * 0.25} h={11} fill="#1247b8" r={2} />
    </>
  );
}

const WIDTHS = [70, 54, 84, 60, 74, 50, 66, 88, 58, 72, 62, 80, 52, 68, 76, 56, 82, 64, 70, 60];
const HEIGHTS = [
  186, 232, 150, 210, 170, 246, 196, 138, 220, 178, 240, 160, 204, 150, 226, 190, 142, 214, 176,
  200,
];
const WALLS = ["#fff", "#cfe0ff", "#ffd9b0", "#f3f6ff", "#a9c6ff", "#ffc4d4"];

export function Street() {
  const starts = WIDTHS.map(
    (_, i) =>
      -10 + WIDTHS.slice(0, i).reduce((sum, width, j) => sum + width + (j % 4 === 3 ? 22 : 1), 0),
  );
  return (
    <svg className="street" viewBox="0 0 1360 340" preserveAspectRatio="xMidYMax slice" aria-hidden>
      {range(16).map((i) => {
        const y = 120 - ((i * 53) % 70);
        return (
          <g key={i}>
            <Rect x={i * 92 - 20} y={y} w={64} h={240} fill="#2c62d6" />
            {range(24).map((j) => (
              <Rect
                key={j}
                x={i * 92 - 12 + (j % 4) * 14}
                y={y + 10 + Math.floor(j / 4) * 20}
                w={7}
                h={10}
                fill="#5d8bee"
              />
            ))}
          </g>
        );
      })}
      {starts.map((x, i) => (
        <g key={i}>
          <TubeHouse
            x={x}
            base={320}
            w={WIDTHS[i]}
            h={HEIGHTS[i]}
            wall={WALLS[(i * 5 + 2) % 6]}
            variant={i}
          />
          {i % 6 === 1 && <Flowers x={x + WIDTHS[i] / 2} y={350 - HEIGHTS[i]} size={24} />}
        </g>
      ))}
      <Palm x={312} base={322} h={120} />
      <Palm x={1010} base={322} h={100} />
      <Rect x={0} y={318} w={1400} h={24} fill="#0b2f80" />
      {range(20).map((i) => (
        <Rect key={i} x={i * 72} y={328} w={36} h={3} fill="#8fb4ff" />
      ))}
    </svg>
  );
}

function Tower({
  x,
  w,
  h,
  wall,
  seed,
}: {
  x: number;
  w: number;
  h: number;
  wall: string;
  seed: number;
}) {
  const top = 205 - h;
  return (
    <>
      <Rect x={x} y={top} w={w} h={h} fill={wall} />
      <Rect x={x + w - 12} y={top} w={12} h={h} fill="#0b2f8026" />
      {range(Math.floor(h / 17) - 1).flatMap((floor) =>
        range(Math.floor(w / 18)).map((column) => (
          <Rect
            key={`${floor}-${column}`}
            x={x + 5 + column * 17}
            y={top + 8 + floor * 17}
            w={11}
            h={10}
            fill={(floor * 3 + column * 5 + seed) % 7 === 0 ? "#ffd9b0" : "#3f6fd0"}
          />
        )),
      )}
      <Rect x={x + 8} y={top - 7} w={w - 24} h={8} fill="#0b2f80" />
    </>
  );
}

export function Illustration({ type, seed }: { type: string; seed: number }) {
  const n = seed % 7;
  return (
    <svg className="art" viewBox="0 0 320 220" preserveAspectRatio="xMidYMid slice" aria-hidden>
      <Rect x={0} y={0} w={320} h={220} fill={["#a9ceff", "#ffcdb8", "#93bdf7"][n % 3]} />
      {type === "apartment" ? (
        <>
          <Tower x={52 + n * 5} w={76} h={132} wall="#f3f6ff" seed={n} />
          <Tower x={142 + n * 5} w={92} h={172} wall={n % 2 ? "#ffe3d1" : "#fff"} seed={n} />
          <Rect x={0} y={204} w={320} h={16} fill="#2f8f5b" />
          <Palm x={34} base={208} h={54} />
          <Palm x={290} base={208} h={62} />
        </>
      ) : type === "villa" ? (
        <>
          <Rect x={0} y={176} w={320} h={44} fill="#4aa673" />
          <Rect x={70} y={92} w={180} h={88} fill="#fff" />
          <Rect x={150} y={62} w={100} h={40} fill="#f3f6ff" />
          <Rect x={62} y={86} w={198} h={8} fill="#0b2f80" />
          <Rect x={142} y={56} w={116} h={8} fill="#0b2f80" />
          <Rect x={84} y={106} w={64} h={66} fill="#3f6fd0" />
          <Rect x={168} y={112} w={30} h={68} fill="#8a5f3c" />
          <Rect x={210} y={108} w={30} h={34} fill="#3f6fd0" />
          <ellipse cx="150" cy="202" rx="92" ry="10" fill="#7fd0f5" />
          <Palm x={36} base={186} h={90} />
          <Flowers x={268} y={172} size={16} />
        </>
      ) : (
        <>
          <TubeHouse x={-14} base={205} w={84} h={150} wall="#a9c6ff" variant={1} />
          <TubeHouse x={214} base={205} w={120} h={122} wall="#ffd9b0" variant={2} />
          <TubeHouse x={76} base={205} w={134} h={188} wall="#fff" variant={3} />
          <Flowers x={150} y={52} size={20} />
          <Rect x={0} y={203} w={320} h={18} fill="#7b8fb8" />
        </>
      )}
    </svg>
  );
}
