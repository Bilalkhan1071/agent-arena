// Cut-paper artwork: the goods and the puppets. All flat shapes with one ink outline.
import type { ReactNode } from "react";
import type { Good } from "./match";

const GOOD_SHAPES: Record<Good, ReactNode> = {
  ore: (
    <>
      <path d="M4 20 8 8l9-4 8 6 3 11-7 6H9z" fill="#8f9bb3" />
      <path d="m8 8 7 6 10-4M15 14l-6 13M15 14l6 13" fill="none" />
    </>
  ),
  silk: (
    <>
      <path d="M9 7h14v18H9z" fill="#e8558a" />
      <path d="M9 12l14-3M9 17l14-3M9 22l14-3" fill="none" />
      <path d="M6 4h20v4H6zM6 24h20v4H6z" fill="#fff6e3" />
    </>
  ),
  spice: (
    <>
      <path d="M11 9c8-3 15 3 14 9-1 5-7 10-19 9 7-3 5-7 3-11-1-3 0-6 2-7z" fill="#ef7d22" />
      <path d="M11 10c0-3 1-5 5-6" fill="none" />
    </>
  ),
  salt: (
    <>
      <path d="m16 3 11 6v13l-11 7-11-7V9z" fill="#cfeef2" />
      <path d="m5 9 11 6 11-6M16 15v14" fill="none" />
    </>
  ),
};

export function GoodIcon({ good, size = 28 }: { good: Good; size?: number }) {
  return (
    <svg className="good" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      {GOOD_SHAPES[good]}
    </svg>
  );
}

const SKIN = { pip: "#f7c9a0", juniper: "#b8744a", marlow: "#e9b48e", vesper: "#8a5236", hester: "#f0cfae" };

function Eyes({ y = 62, look = 0 }: { y?: number; look?: number }) {
  return (
    <>
      <circle className="ink" cx={50 + look} cy={y} r="3.2" />
      <circle className="ink" cx={70 + look} cy={y} r="3.2" />
    </>
  );
}

const PUPPETS: Record<string, ReactNode> = {
  // Pip, the jester
  random: (
    <>
      <path d="M22 130c2-28 16-38 38-38s36 10 38 38z" fill="#f3b63a" />
      <path d="M60 92v38h38c-2-28-16-38-38-38z" fill="#4aa7b8" />
      <circle cx="60" cy="64" r="26" fill={SKIN.pip} />
      <path d="M34 58C26 34 14 32 8 40c2-22 30-30 52-10 22-20 50-12 52 10-6-8-18-6-26 18-16-8-36-8-52 0z" fill="#e8558a" />
      <path d="M60 30c22-20 50-12 52 10-6-8-18-6-26 18-8-4-17-6-26-6z" fill="#f3b63a" />
      <circle cx="8" cy="42" r="6" fill="#fff6e3" />
      <circle cx="112" cy="42" r="6" fill="#fff6e3" />
      <Eyes y={66} />
      <path d="M48 76c6 9 18 9 24 0z" fill="#fff6e3" />
    </>
  ),
  // Juniper, the open-hearted gardener
  trusting: (
    <>
      <path d="M22 130c2-28 16-38 38-38s36 10 38 38z" fill="#7fb24a" />
      <path d="M44 94h32v36H44z" fill="#fff6e3" />
      <circle cx="32" cy="66" r="13" fill="#3a2430" />
      <circle cx="88" cy="66" r="13" fill="#3a2430" />
      <circle cx="60" cy="64" r="26" fill={SKIN.juniper} />
      <path d="M10 48c10-8 22-8 26-8 2-20 46-20 48 0 4 0 16 0 26 8-30 10-70 10-100 0z" fill="#f3b63a" />
      <path d="M36 40c14 6 34 6 48 0" fill="none" />
      <path d="M82 38c-2-12 4-18 12-20 2 10-2 18-12 20z" fill="#7fb24a" />
      <Eyes y={65} />
      <path d="M50 74c5 6 15 6 20 0" fill="none" />
    </>
  ),
  // Marlow, the sceptic
  skeptical: (
    <>
      <path d="M20 130c2-28 16-38 40-38s38 10 40 38z" fill="#4c5a8c" />
      <path d="m48 92 12 16 12-16v38H48z" fill="#fff6e3" />
      <circle cx="60" cy="64" r="26" fill={SKIN.marlow} />
      <path d="M36 42V10h48v32z" fill="#3a3560" />
      <path d="M36 32h48v10H36z" fill="#e8558a" />
      <path d="M24 42h72v6H24z" fill="#3a3560" />
      <Eyes y={63} look={2} />
      <circle cx="72" cy="63" r="9" fill="none" />
      <path d="M81 65c4 8 2 18-2 26M42 56l12-2" fill="none" />
      <path d="M42 78c6-8 14-6 18-2 4-4 12-6 18 2-8 4-14 2-18 0-4 2-10 4-18 0z" fill="#3a2430" />
    </>
  ),
  // Vesper, the masked bluffer
  bluffer: (
    <>
      <path d="M18 130c2-28 18-38 42-38s40 10 42 38z" fill="#a8326b" />
      <path d="M34 98c8 12 44 12 52 0l6 10c-14 16-50 16-64 0z" fill="#fff6e3" />
      <path d="M30 88C18 60 30 28 60 28s42 32 30 60l-10-4H40z" fill="#2c2038" />
      <circle cx="60" cy="66" r="24" fill={SKIN.vesper} />
      <path d="M36 56c10-22 38-22 48 0-14-6-34-6-48 0z" fill="#2c2038" />
      <path d="M22 50c14 4 24 6 38 10 14-4 24-6 38-10-4 20-12 26-22 24-8-2-12-6-16-6s-8 4-16 6c-10 2-18-4-22-24z" fill="#f3b63a" />
      <path d="M42 62q8-4 12 4-8 4-12-4zM78 62q-8-4-12 4 8 4 12-4z" fill="#20182b" />
      <path d="M50 81c6 2 14 2 20-4-2 10-14 12-20 4z" fill="#d92b1f" />
      <path d="M88 34c2-16 12-22 22-22 0 14-8 24-22 22z" fill="#4aa7b8" />
    </>
  ),
  // Hester, the honest twin
  shrewd: (
    <>
      <path d="M18 130c2-28 18-38 42-38s40 10 42 38z" fill="#4aa7b8" />
      <path d="m46 92 14 12 14-12 6 12-20 14-20-14z" fill="#fff6e3" />
      <circle cx="60" cy="24" r="13" fill="#8c8798" />
      <path d="M32 66c-4-44 60-44 56 0-10-16-46-16-56 0z" fill="#8c8798" />
      <circle cx="60" cy="66" r="25" fill={SKIN.hester} />
      <path d="M35 60c6-24 44-24 50 0-12-10-38-10-50 0z" fill="#8c8798" />
      <Eyes y={66} />
      <path d="M41 60h17v13H41zM62 60h17v13H62zM58 65h4" fill="none" />
      <path d="M52 82h16" fill="none" />
    </>
  ),
};

// The automaton: any LLM. Each seat gets its own coat.
const COATS = ["#e8558a", "#4aa7b8", "#7fb24a", "#ef7d22"];

function Automaton({ coat }: { coat: string }) {
  return (
    <>
      <path d="M20 130c2-26 14-36 40-36s38 10 40 36z" fill={coat} />
      <circle cx="60" cy="112" r="5" fill="#f3b63a" />
      <path d="M50 84h20v12H50z" fill="#8f9bb3" />
      <path d="M94 66h10M104 54c14-8 14 14 0 12 14-2 14 20 0 12z" fill="#f3b63a" />
      <path d="M28 36h64a6 6 0 0 1 6 6v38a8 8 0 0 1-8 8H30a8 8 0 0 1-8-8V42a6 6 0 0 1 6-6z" fill="#cfd6e4" />
      <path d="M60 36V20" fill="none" />
      <circle cx="60" cy="14" r="7" fill={coat} />
      <circle cx="44" cy="58" r="10" fill="#fff6e3" />
      <circle cx="76" cy="58" r="10" fill="#fff6e3" />
      <circle className="ink" cx="46" cy="59" r="4" />
      <circle className="ink" cx="78" cy="59" r="4" />
      <path d="M42 75h36v7H42zM51 75v7M60 75v7M69 75v7" fill="#fff6e3" />
    </>
  );
}

/** The puppet for a known character, or the automaton for an LLM. */
export function Puppet({ id, seat }: { id: string; seat: number }) {
  return (
    <svg className="puppet" viewBox="0 0 120 132" aria-hidden="true">
      {PUPPETS[id] ?? <Automaton coat={COATS[seat % COATS.length]!} />}
    </svg>
  );
}
