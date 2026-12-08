/**
 * Original flat illustrations of each garment type, recoloured per variant.
 * AURA Wear uses these instead of product photography.
 */
import { useId } from "react";

const TEE = "M54 44 L80 30 Q100 44 120 30 L146 44 L184 78 L163 101 L146 88 L146 192 L54 192 L54 88 L37 101 L16 78 Z";
const LONG = "M54 44 L80 30 Q100 44 120 30 L146 44 L176 136 L155 142 L146 104 L146 192 L54 192 L54 104 L45 142 L24 136 Z";
const PANTS = "M62 32 L138 32 L148 218 L108 218 L100 98 L92 218 L52 218 Z";
const WIDE = "M62 32 L138 32 L162 218 L106 218 L100 104 L94 218 L38 218 Z";
const SHORTS = "M60 60 L140 60 L150 150 L107 150 L100 112 L93 150 L50 150 Z";
const JOGGER = "M64 32 L136 32 L142 200 L132 214 L108 214 L104 200 L100 100 L96 200 L92 214 L68 214 L58 200 Z";
const DRESS = "M78 30 L92 30 Q100 42 108 30 L122 30 L127 96 L162 222 L38 222 L73 96 Z";
const SKIRT = "M68 42 L132 42 L166 205 L34 205 Z";
const MINI = "M64 62 L136 62 L152 150 L48 150 Z";
const TOP = "M70 40 L84 40 L86 62 L114 62 L116 40 L130 40 L136 74 L131 205 L69 205 L64 74 Z";
const TANK = "M76 30 L84 30 L90 66 L110 66 L116 30 L124 30 L132 80 L130 205 L70 205 L68 80 Z";

function luminance(hex: string) {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255;
}

export default function GarmentArt({ garment, color, className, label }: {
  garment: string; color: string; className?: string; label?: string;
}) {
  const uid = useId().replace(/:/g, "");
  const light = luminance(color) > 0.72;
  const line = light ? "rgba(0,0,0,0.28)" : "rgba(255,255,255,0.32)";
  const fold = light ? "rgba(0,0,0,0.07)" : "rgba(0,0,0,0.22)";
  const accent = light ? "#2b2b2b" : "#f6f3ea";
  const common = { fill: color, stroke: light ? "rgba(0,0,0,0.35)" : "rgba(0,0,0,0.25)", strokeWidth: 1.5, strokeLinejoin: "round" as const };

  const shape = (d: string, extra?: React.ReactNode) => (
    <>
      <path d={d} {...common} />
      {extra}
    </>
  );
  const stitch = (d: string) => <path d={d} fill="none" stroke={line} strokeWidth={1.4} strokeDasharray="3 3" />;
  const seam = (d: string) => <path d={d} fill="none" stroke={line} strokeWidth={1.6} />;
  const shade = (d: string) => <path d={d} fill={fold} />;
  const buttons = (ys: number[], x = 100) => ys.map((y) => <circle key={y} cx={x} cy={y} r={2.6} fill={line} />);

  let art: React.ReactNode;
  switch (garment) {
    case "tee":
      art = shape(TEE, <>{seam("M80 30 Q100 50 120 30")}{shade("M124 88 L146 88 L146 192 L130 192 Z")}</>);
      break;
    case "tee-graphic":
      art = shape(TEE, <>{seam("M80 30 Q100 50 120 30")}
        <circle cx={100} cy={100} r={20} fill="none" stroke={accent} strokeWidth={3} />
        <path d="M84 104 Q92 94 100 104 T116 104" fill="none" stroke={accent} strokeWidth={3} />{shade("M124 88 L146 88 L146 192 L130 192 Z")}</>);
      break;
    case "tee-stripe":
      art = <>
        <defs><clipPath id={`c${uid}`}><path d={TEE} /></clipPath></defs>
        <path d={TEE} {...common} />
        <g clipPath={`url(#c${uid})`}>{Array.from({ length: 12 }, (_, i) => <rect key={i} x={0} y={44 + i * 14} width={200} height={6} fill={accent} opacity={0.85} />)}</g>
        <path d={TEE} fill="none" stroke={common.stroke} strokeWidth={1.5} />
        {seam("M80 30 Q100 50 120 30")}<rect x={110} y={78} width={18} height={20} fill={color} stroke={line} />
      </>;
      break;
    case "tee-long":
      art = shape(LONG, <>{seam("M80 30 Q100 50 120 30")}{seam("M155 142 L176 136")}{seam("M45 142 L24 136")}</>);
      break;
    case "polo":
      art = shape(TEE, <>
        <path d="M80 30 L100 52 L90 60 Z M120 30 L100 52 L110 60 Z" fill={color} stroke={line} strokeWidth={1.5} />
        {seam("M100 52 L100 84")}{buttons([64, 76])}{shade("M124 88 L146 88 L146 192 L130 192 Z")}</>);
      break;
    case "shirt":
    case "dress-shirt":
    case "shirt-check": {
      const body = garment === "dress-shirt" ? DRESS : LONG;
      art = <>
        {garment === "shirt-check" && <defs><pattern id={`p${uid}`} width={22} height={22} patternUnits="userSpaceOnUse">
          <rect width={22} height={22} fill={color} /><rect width={22} height={7} fill={accent} opacity={0.25} /><rect width={7} height={22} fill={accent} opacity={0.25} />
        </pattern></defs>}
        <path d={body} {...common} fill={garment === "shirt-check" ? `url(#p${uid})` : color} />
        <path d="M80 30 L100 50 L88 58 L78 36 Z M120 30 L100 50 L112 58 L122 36 Z" fill={color} stroke={line} strokeWidth={1.5} />
        {seam("M100 50 L100 192")}{buttons(garment === "dress-shirt" ? [66, 86, 106] : [70, 98, 126, 154, 182])}
        {garment !== "dress-shirt" && <rect x={110} y={74} width={18} height={20} fill="none" stroke={line} strokeWidth={1.4} />}
        {garment === "dress-shirt" && <rect x={74} y={96} width={52} height={7} fill={accent} opacity={0.6} />}
      </>;
      break;
    }
    case "hoodie":
    case "hoodie-zip":
      art = <>
        <path d="M74 44 Q70 6 100 6 Q130 6 126 44 Z" {...common} />
        <path d={LONG} {...common} />
        <path d="M80 34 Q100 62 120 34" fill="none" stroke={line} strokeWidth={2} />
        {garment === "hoodie-zip" ? seam("M100 50 L100 192") : <path d="M70 138 L130 138 L138 172 L62 172 Z" fill="none" stroke={line} strokeWidth={1.6} />}
        {garment === "hoodie" && <><line x1={94} y1={52} x2={93} y2={82} stroke={accent} strokeWidth={2} /><line x1={106} y1={52} x2={107} y2={82} stroke={accent} strokeWidth={2} /></>}
        {seam("M54 182 L146 182")}{seam("M155 142 L176 136")}{seam("M45 142 L24 136")}
      </>;
      break;
    case "sweatshirt":
      art = shape(LONG, <>{seam("M80 30 Q100 50 120 30")}{seam("M84 33 Q100 46 116 33")}{seam("M54 182 L146 182")}
        {seam("M155 142 L176 136")}{seam("M45 142 L24 136")}{shade("M126 104 L146 104 L146 184 L132 184 Z")}</>);
      break;
    case "jacket":
    case "jacket-puffer":
      art = shape(LONG, <>
        <path d="M80 30 L72 54 L96 64 L100 50 Z M120 30 L128 54 L104 64 L100 50 Z" fill={color} stroke={line} strokeWidth={1.5} />
        {seam("M100 60 L100 192")}
        {garment === "jacket-puffer"
          ? [76, 104, 132, 160].map((y) => <path key={y} d={`M54 ${y} Q100 ${y + 6} 146 ${y}`} fill="none" stroke={line} strokeWidth={1.6} />)
          : <><rect x={68} y={84} width={22} height={18} fill="none" stroke={line} /><rect x={110} y={84} width={22} height={18} fill="none" stroke={line} />{buttons([80, 110, 140, 170], 104)}</>}
      </>);
      break;
    case "jeans":
    case "jeans-wide":
    case "trousers":
    case "trousers-wide":
    case "cargo": {
      const wide = garment.endsWith("wide");
      art = shape(wide ? WIDE : PANTS, <>
        {seam("M62 44 L138 44")}{stitch("M100 44 L100 92")}
        {garment.startsWith("jeans") && <>{stitch("M66 50 Q76 70 92 54")}{stitch("M134 50 Q124 70 108 54")}</>}
        {garment === "cargo" && <><rect x={50} y={120} width={22} height={28} fill="none" stroke={line} strokeWidth={1.6} /><rect x={128} y={120} width={22} height={28} fill="none" stroke={line} strokeWidth={1.6} /></>}
        {shade(wide ? "M100 104 L106 218 L120 218 Z" : "M100 98 L108 218 L118 218 Z")}
      </>);
      break;
    }
    case "joggers":
      art = shape(JOGGER, <>{seam("M64 46 L136 46")}<line x1={96} y1={46} x2={94} y2={66} stroke={accent} strokeWidth={2} />
        <line x1={104} y1={46} x2={106} y2={66} stroke={accent} strokeWidth={2} />{seam("M58 200 L92 200")}{seam("M108 200 L142 200")}</>);
      break;
    case "shorts":
      art = shape(SHORTS, <>{seam("M60 72 L140 72")}{stitch("M100 72 L100 104")}</>);
      break;
    case "top":
      art = shape(TOP, <>{seam("M86 62 L114 62")}{shade("M66 150 L134 150 L131 205 L69 205 Z")}</>);
      break;
    case "tank":
      art = shape(TANK, <>{seam("M90 66 L110 66")}{Array.from({ length: 7 }, (_, i) => <line key={i} x1={78 + i * 7} y1={90} x2={78 + i * 7} y2={200} stroke={line} strokeWidth={1} />)}</>);
      break;
    case "blouse":
      art = <>
        <circle cx={52} cy={66} r={24} {...common} /><circle cx={148} cy={66} r={24} {...common} />
        <path d="M64 42 L84 32 Q100 46 116 32 L136 42 L138 205 L62 205 Z" {...common} />
        {seam("M84 32 Q100 50 116 32")}{seam("M64 120 Q100 128 136 120")}
      </>;
      break;
    case "dress":
      art = shape(DRESS, <>{seam("M92 30 Q100 44 108 30")}{seam("M73 96 Q100 104 127 96")}{shade("M100 104 L130 222 L160 222 Z")}{seam("M60 160 Q100 168 140 160")}</>);
      break;
    case "skirt":
      art = shape(SKIRT, <>{seam("M68 54 L132 54")}{[0, 1, 2, 3, 4, 5].map((i) => <line key={i} x1={78 + i * 9} y1={54} x2={52 + i * 19} y2={205} stroke={line} strokeWidth={1.2} />)}</>);
      break;
    case "skirt-mini":
      art = shape(MINI, <>{seam("M64 74 L136 74")}{stitch("M100 74 L100 110")}{stitch("M70 80 Q80 96 94 82")}</>);
      break;
    case "cap":
      art = <>
        <path d="M46 140 Q48 70 100 66 Q152 70 154 140 Z" {...common} />
        <path d="M40 140 Q100 128 160 140 L176 162 Q110 150 30 160 Z" {...common} />
        {seam("M100 66 L100 138")}{seam("M72 74 Q66 110 70 138")}{seam("M128 74 Q134 110 130 138")}<circle cx={100} cy={66} r={4} fill={line} />
      </>;
      break;
    case "tote":
      art = <>
        <path d="M74 80 Q74 30 100 30 Q126 30 126 80" fill="none" stroke={color} strokeWidth={9} />
        <path d="M44 80 L156 80 L148 212 L52 212 Z" {...common} />{stitch("M48 92 L152 92")}
      </>;
      break;
    case "backpack":
      art = <>
        <path d="M80 46 Q80 26 100 26 Q120 26 120 46" fill="none" stroke={color} strokeWidth={7} />
        <rect x={50} y={42} width={100} height={170} rx={30} {...common} />
        <rect x={66} y={120} width={68} height={62} rx={12} fill={color} stroke={line} strokeWidth={1.6} />
        {seam("M58 92 Q100 82 142 92")}{seam("M76 132 L124 132")}
      </>;
      break;
    case "sling":
      art = <>
        <path d="M36 40 L150 140" stroke={accent} strokeWidth={8} strokeLinecap="round" opacity={0.7} />
        <rect x={50} y={110} width={110} height={70} rx={24} {...common} />{seam("M58 130 Q105 122 152 130")}
      </>;
      break;
    case "socks":
      art = <>
        <path d="M60 30 L92 30 L92 150 Q92 176 66 182 L40 186 Q28 186 30 170 Q32 158 46 154 L60 150 Z" {...common} />
        <path d="M110 46 L142 46 L142 166 Q142 192 116 198 L90 202 Q78 202 80 186 Q82 174 96 170 L110 166 Z" {...common} />
        {seam("M60 46 L92 46")}{seam("M110 62 L142 62")}
      </>;
      break;
    case "belt":
      art = <>
        <path d="M30 150 Q100 60 170 110" fill="none" stroke={color} strokeWidth={22} strokeLinecap="round" />
        <path d="M30 150 Q100 60 170 110" fill="none" stroke={line} strokeWidth={1.2} strokeDasharray="4 4" />
        <rect x={20} y={136} width={30} height={30} rx={4} fill="none" stroke="#b9a36a" strokeWidth={5} />
      </>;
      break;
    default:
      art = shape(TEE);
  }

  return (
    <svg viewBox="0 0 200 240" className={className} role="img" aria-label={label ?? garment}>
      <ellipse cx={100} cy={228} rx={64} ry={6} fill="rgba(0,0,0,0.06)" />
      {art}
    </svg>
  );
}
