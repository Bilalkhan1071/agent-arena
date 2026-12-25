// Turns a match log into beats: the moments a viewer steps through.

export const GOODS = ["ore", "silk", "spice", "salt"] as const;
export type Good = (typeof GOODS)[number];
export type Units = Partial<Record<Good, number>>;

/** A seat, or null for the audience, which sees everything. */
export type Perspective = number | null;

export type Claim =
  | { kind: "holds"; good: Good; comparison: "at_least" | "at_most"; count: number }
  | { kind: "wants"; good: Good; wanted: boolean };

export interface Offer {
  id: string;
  from: number;
  to: number;
  give: Units;
  want: Units;
}

interface Header {
  record: "match";
  version: number;
  seed: number;
  agents: { id: string; name: string }[];
  config: { rounds: number; contract_size: number; contract_bonus: number };
  holdings: Units[];
  values: Units[];
}

interface Decision {
  record: "decision";
  round: number;
  phase: string;
  seat: number;
  rejected: { reason: string } | null;
}

type GameEvent = { record: "event"; round: number; audience: number[] } & (
  | { type: "message"; data: { seat: number; text: string; claim: Claim | null } }
  | { type: "claim_checked"; data: { seat: number; true: boolean } }
  | { type: "offer" | "trade" | "trade_failed" | "offer_declined"; data: Offer }
  | { type: "game_over"; data: { scores: number[]; winners: number[]; holdings: Units[] } }
);

export type OfferStatus = "open" | "traded" | "declined" | "failed";

export type Moment =
  | { type: "message"; seat: number; text: string; claim: Claim | null }
  | { type: "verdict"; seat: number; honest: boolean }
  | { type: "offer"; offer: Offer; status: OfferStatus }
  | { type: "illegal"; seat: number; reason: string }
  | { type: "result"; scores: number[]; winners: number[] };

export interface Beat {
  round: number;
  stage: "opening" | "talk" | "offers" | "outcome" | "finale";
  /** What happened, each with the seats allowed to see it. */
  moments: { audience: number[]; moment: Moment }[];
  /** Every seat's goods after this beat. */
  holdings: Units[];
}

export interface Match {
  seed: number;
  names: string[];
  ids: string[];
  values: Units[];
  rounds: number;
  contractSize: number;
  contractBonus: number;
  beats: Beat[];
}

const LOG_VERSION = 2;
const OUTCOMES = { trade: "traded", trade_failed: "failed", offer_declined: "declined" } as const;

export function parseMatch(text: string): Match {
  let records: unknown[];
  try {
    records = text
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => JSON.parse(line));
  } catch {
    throw new Error("This isn't a match log. Choose a .jsonl file saved by the arena command.");
  }
  const header = records[0] as Header | undefined;
  if (header?.record !== "match") {
    throw new Error("This file doesn't start like a match log.");
  }
  if (header.version !== LOG_VERSION) {
    throw new Error(`This log is version ${header.version}; the viewer reads version ${LOG_VERSION}.`);
  }
  const match: Match = {
    seed: header.seed,
    names: header.agents.map((agent) => agent.name),
    ids: header.agents.map((agent) => agent.id),
    values: header.values,
    rounds: header.config.rounds,
    contractSize: header.config.contract_size,
    contractBonus: header.config.contract_bonus,
    beats: [],
  };
  match.beats = toBeats(match, header.holdings, records.slice(1) as (Decision | GameEvent)[]);
  return match;
}

function toBeats(match: Match, start: Units[], records: (Decision | GameEvent)[]): Beat[] {
  let holdings = start;
  const beats: Beat[] = [{ round: 1, stage: "opening", moments: [], holdings }];
  let finished = false;

  const add = (round: number, stage: Beat["stage"], audience: number[], moment: Moment) => {
    const last = beats[beats.length - 1]!;
    const status = moment.type === "offer" ? moment.status : null;
    // All offers arrive at once, and all refusals go together. Everything else is its own beat.
    const joins =
      last.round === round &&
      last.stage === stage &&
      (moment.type === "verdict" ||
        stage === "offers" ||
        (status === "declined" &&
          last.moments.every(({ moment: m }) => m.type === "offer" && m.status === "declined")));
    if (joins) {
      last.moments.push({ audience, moment });
      last.holdings = holdings;
    } else {
      beats.push({ round, stage, moments: [{ audience, moment }], holdings });
    }
  };

  for (const record of records) {
    const { round } = record;
    if (record.record === "decision") {
      if (record.rejected) {
        const stage = ({ talk: "talk", propose: "offers" } as const)[record.phase] ?? "outcome";
        const { reason } = record.rejected;
        add(round, stage, [record.seat], { type: "illegal", seat: record.seat, reason });
      }
      continue;
    }
    const { audience } = record;
    switch (record.type) {
      case "message":
        add(round, "talk", audience, { type: "message", ...record.data });
        break;
      case "claim_checked": {
        const { seat, true: honest } = record.data;
        add(round, "talk", audience, { type: "verdict", seat, honest });
        break;
      }
      case "offer":
        add(round, "offers", audience, { type: "offer", offer: record.data, status: "open" });
        break;
      case "trade":
      case "trade_failed":
      case "offer_declined": {
        const offer = record.data;
        if (record.type === "trade") holdings = afterTrade(holdings, offer);
        const status = OUTCOMES[record.type];
        add(round, "outcome", audience, { type: "offer", offer, status });
        break;
      }
      case "game_over": {
        const { scores, winners } = record.data;
        const ours = holdings.map((held, seat) => scoreOf(match, seat, held));
        if (ours.join() !== scores.join()) {
          throw new Error("This log's trades don't add up to its final scores. It may be damaged.");
        }
        add(round, "finale", audience, { type: "result", scores, winners });
        finished = true;
      }
    }
  }
  if (!finished) throw new Error("This log stops before the match ends.");
  return beats;
}

function afterTrade(holdings: Units[], { from, to, give, want }: Offer): Units[] {
  return holdings.map((held, seat) => {
    if (seat !== from && seat !== to) return held;
    const [out, into] = seat === from ? [give, want] : [want, give];
    return Object.fromEntries(
      GOODS.map((good) => [good, (held[good] ?? 0) - (out[good] ?? 0) + (into[good] ?? 0)]),
    );
  });
}

export function favourite(match: Match, seat: number): Good {
  const worth = (good: Good) => match.values[seat]![good] ?? 0;
  return GOODS.reduce((best, good) => (worth(good) > worth(best) ? good : best));
}

export function scoreOf(match: Match, seat: number, held: Units): number {
  const points = GOODS.reduce(
    (sum, good) => sum + (held[good] ?? 0) * (match.values[seat]![good] ?? 0),
    0,
  );
  const contract = (held[favourite(match, seat)] ?? 0) >= match.contractSize;
  return points + (contract ? match.contractBonus : 0);
}

/** The only place that decides what a perspective may see. */
export function visibleMoments(beat: Beat, view: Perspective): Moment[] {
  return beat.moments
    .filter(({ audience }) => view === null || audience.includes(view))
    .map(({ moment }) => moment);
}

export function canSeeStall(view: Perspective, seat: number, beat: Beat): boolean {
  return view === null || view === seat || beat.stage === "finale";
}

/** What hangs over a trader: their words while the market talks, then their offer. */
export type Callout =
  | { type: "message"; text: string; claim: Claim | null; honest: boolean | null; fresh: boolean }
  | { type: "offer"; offer: Offer; status: OfferStatus; fresh: boolean };

export function calloutFor(
  match: Match,
  index: number,
  seat: number,
  view: Perspective,
): Callout | null {
  const now = match.beats[index]!;
  if (now.stage === "opening" || now.stage === "finale") return null;
  let callout: Callout | null = null;
  for (let i = index; i >= 0 && match.beats[i]!.round === now.round; i--) {
    const beat = match.beats[i]!;
    const talking = beat.stage === "talk";
    if (talking !== (now.stage === "talk")) break;
    const moments = visibleMoments(beat, view);
    for (const m of moments) {
      if (callout) break;
      if (m.type === "message" && m.seat === seat) {
        const verdict = moments.find((v) => v.type === "verdict" && v.seat === seat);
        const honest = verdict?.type === "verdict" ? verdict.honest : null;
        callout = { type: "message", text: m.text, claim: m.claim, honest, fresh: i === index };
      } else if (m.type === "offer" && m.offer.from === seat) {
        callout = { type: "offer", offer: m.offer, status: m.status, fresh: i === index };
      }
    }
  }
  return callout;
}

export function describeUnits(units: Units): string {
  return GOODS.filter((good) => units[good])
    .map((good) => `${units[good]} ${good}`)
    .join(" and ");
}

export function describeClaim(claim: Claim): string {
  if (claim.kind === "wants") return `${claim.wanted ? "wants" : "doesn't want"} ${claim.good}`;
  const bound = claim.comparison === "at_least" ? "at least" : "at most";
  return `holds ${bound} ${claim.count} ${claim.good}`;
}

/** One plain sentence per visible moment, for the script and screen readers. */
export function describe(match: Match, moment: Moment): string {
  const who = (seat: number) => match.names[seat]!;
  switch (moment.type) {
    case "message": {
      const said = moment.text && `“${moment.text}”`;
      return `${who(moment.seat)}: ${said || `(${moment.claim ? describeClaim(moment.claim) : "nothing"})`}`;
    }
    case "verdict":
      return moment.honest ? "That's true." : "That's a lie.";
    case "illegal":
      return `${who(moment.seat)} tried an illegal move: ${moment.reason}.`;
    case "result": {
      const winners = moment.winners.map(who).join(" and ");
      return `${winners} ${moment.winners.length > 1 ? "share the win" : "wins"} with ${Math.max(...moment.scores)} points.`;
    }
    case "offer": {
      const { from, to, give, want } = moment.offer;
      const terms = `${describeUnits(give)} for ${describeUnits(want)}`;
      switch (moment.status) {
        case "open":
          return `${who(from)} offers ${who(to)} ${terms}.`;
        case "traded":
          return `Deal! ${who(from)} gives ${who(to)} ${terms}.`;
        case "declined":
          return `${who(to)} turns down ${who(from)}: ${terms}.`;
        case "failed":
          return `${who(to)} accepts ${who(from)}'s ${terms}, but the goods are already gone.`;
      }
    }
  }
}
