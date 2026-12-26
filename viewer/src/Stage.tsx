import type { CSSProperties } from "react";
import { GoodIcon, Puppet } from "./art";
import {
  GOODS,
  calloutFor,
  canSeeStall,
  describeClaim,
  favourite,
  scoreOf,
  visibleMoments,
  type Callout,
  type Match,
  type Offer,
  type Perspective,
  type Units,
} from "./match";

interface StageProps {
  match: Match;
  index: number;
  view: Perspective;
}

export function Stage({ match, index, view }: StageProps) {
  const beat = match.beats[index]!;
  const moments = visibleMoments(beat, view);
  const trade = moments.find((m) => m.type === "offer" && m.status === "traded");
  const result = moments.find((m) => m.type === "result");

  return (
    <section className="stage" aria-label="Stage">
      <div className="valance" aria-hidden="true" />
      <div className="cast">
        {match.names.map((_, seat) => (
          <Trader
            key={seat}
            match={match}
            index={index}
            seat={seat}
            view={view}
            won={result?.type === "result" ? result.winners.includes(seat) : null}
          />
        ))}
        {trade?.type === "offer" && <Flight key={index} offer={trade.offer} />}
      </div>
      <div className="footlights" aria-hidden="true" />
    </section>
  );
}

interface TraderProps extends StageProps {
  seat: number;
  won: boolean | null;
}

function Trader({ match, index, seat, view, won }: TraderProps) {
  const beat = match.beats[index]!;
  const callout = calloutFor(match, index, seat, view);
  const open = canSeeStall(view, seat, beat);
  const held = beat.holdings[seat]!;
  const active = callout?.fresh ?? false;

  return (
    <article className={`trader ${active ? "active" : ""} ${won ? "won" : ""}`}>
      <div className="callout-space">
        {callout && <CalloutCard key={`${index}-${callout.fresh}`} callout={callout} match={match} />}
        {won !== null && (
          <p className="final-score">
            {scoreOf(match, seat, held)}
            <span>{won ? "Winner" : "points"}</span>
          </p>
        )}
      </div>
      <Puppet id={match.ids[seat]!} seat={seat} />
      <div className="stall">
        <h2>
          {match.names[seat]} <span>Seat {seat}</span>
        </h2>
        {open ? (
          <Shelf match={match} seat={seat} held={held} />
        ) : (
          <div className="shutter">Goods and goal hidden</div>
        )}
      </div>
    </article>
  );
}

function Shelf({ match, seat, held }: { match: Match; seat: number; held: Units }) {
  const best = favourite(match, seat);
  const progress = Math.min(held[best] ?? 0, match.contractSize);
  const complete = progress === match.contractSize;
  return (
    <>
      <ul className="shelf">
        {GOODS.map((good) => {
          const count = held[good] ?? 0;
          const value = match.values[seat]![good] ?? 0;
          return (
            <li key={good} className={good === best ? "best" : ""}>
              <span className="stack" aria-hidden="true">
                {Array.from({ length: Math.min(count, 8) }, (_, i) => (
                  <GoodIcon key={i} good={good} />
                ))}
              </span>
              <strong>{count}</strong>
              <span className="good-name">{good}</span>
              <span className="worth">{value} pt{value === 1 ? "" : "s"}</span>
            </li>
          );
        })}
      </ul>
      <p className={`contract ${complete ? "complete" : ""}`}>
        <span>
          {complete ? "Contract filled" : `Contract: ${progress} of ${match.contractSize} ${best}`}
        </span>
        <strong>{scoreOf(match, seat, held)} pts</strong>
      </p>
    </>
  );
}

const STAMPS = { open: null, traded: "Deal", declined: "No deal", failed: "Sold out" } as const;

function CalloutCard({ callout, match }: { callout: Callout; match: Match }) {
  const fresh = callout.fresh ? "fresh" : "";
  if (callout.type === "message") {
    const { text, claim, honest } = callout;
    return (
      <div className={`callout bubble ${fresh}`}>
        {text && <p>{text}</p>}
        {claim && <p className="claim">Claims: {describeClaim(claim)}</p>}
        {honest === false && <span className="stamp lie">Lie</span>}
        {honest === true && <span className="true-mark">True</span>}
        <Aside text={callout.aside} />
      </div>
    );
  }
  const { offer, status } = callout;
  const stamp = STAMPS[status];
  return (
    <div className={`callout ticket ${status} ${fresh}`}>
      <p className="ticket-to">To {match.names[offer.to]}</p>
      <p className="terms">
        <Bundle units={offer.give} />
        <span className="for">for</span>
        <Bundle units={offer.want} />
      </p>
      {stamp && <span className={`stamp ${status}`}>{stamp}</span>}
      <Aside text={callout.aside} />
    </div>
  );
}

/** What an LLM player tells the audience. Other traders never see it. */
function Aside({ text }: { text: string }) {
  return text ? <p className="aside">Aside: {text}</p> : null;
}

function Bundle({ units }: { units: Units }) {
  return (
    <span className="bundle">
      {GOODS.filter((good) => units[good]).map((good) => (
        <span key={good} aria-label={`${units[good]} ${good}`}>
          {units[good]}
          <GoodIcon good={good} size={24} />
        </span>
      ))}
    </span>
  );
}

/** Goods arcing between the two stalls. Positions come from CSS, per layout. */
function Flight({ offer }: { offer: Offer }) {
  const throws = [
    { from: offer.from, to: offer.to, units: offer.give },
    { from: offer.to, to: offer.from, units: offer.want },
  ];
  return (
    <div className="flights" aria-hidden="true">
      {throws.flatMap(({ from, to, units }) =>
        GOODS.flatMap((good) =>
          Array.from({ length: units[good] ?? 0 }, (_, i) => (
            <span
              key={`${from}-${good}-${i}`}
              className={`flying from-${from} to-${to}`}
              style={{ "--delay": `${i * 90}ms` } as CSSProperties}
            >
              <GoodIcon good={good} size={40} />
            </span>
          )),
        ),
      )}
    </div>
  );
}
