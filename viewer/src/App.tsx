import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  biggestTrade,
  describe,
  nextLie,
  parseMatch,
  visibleMoments,
  type Match,
  type Perspective,
} from "./match";
import { Stage } from "./Stage";

const SAMPLES = [
  { file: "real-table", title: "Four AIs, one liar" },
  { file: "haiku-and-the-liar", title: "One AI meets a scripted liar" },
  { file: "haiku-and-the-truth", title: "The same AI meets her honest twin" },
  { file: "three-junipers", title: "One liar, three believers" },
  { file: "full-cast", title: "The full cast" },
  { file: "the-twins", title: "The liar and her honest twin" },
];
const BEAT_MS = 2200;
const ACTS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];

const act = (round: number) => `Act ${ACTS[round - 1] ?? round}`;

/** ?match=full-cast&beat=12&as=0 links to one moment of a sample, from one point of view. */
function readLink() {
  const params = new URLSearchParams(location.search);
  const sample = SAMPLES.find(({ file }) => file === params.get("match")) ?? SAMPLES[0]!;
  const seat = params.get("as");
  return {
    file: sample.file,
    beat: Math.max(0, Number.parseInt(params.get("beat") ?? "0", 10) || 0),
    view: seat && /^[0-3]$/.test(seat) ? Number(seat) : null,
  };
}

export function App() {
  const [link] = useState(readLink);
  const [source, setSource] = useState<string | null>(link.file); // null: the viewer's own file
  const [match, setMatch] = useState<Match | null>(null);
  const [index, setIndex] = useState(link.beat);
  const [view, setView] = useState<Perspective>(link.view);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const firstLoad = useRef(true);

  const open = useCallback((text: string, startAt = 0) => {
    try {
      const next = parseMatch(text);
      setMatch(next);
      setIndex(Math.min(startAt, next.beats.length - 1));
      setError(null);
      return true;
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
      return false;
    }
  }, []);

  useEffect(() => {
    if (!source) return;
    let current = true;
    fetch(`${import.meta.env.BASE_URL}samples/${source}.jsonl`)
      .then((response) => {
        if (!response.ok) throw new Error();
        return response.text();
      })
      .then((text) => {
        if (!current) return;
        open(text, firstLoad.current ? link.beat : 0);
        firstLoad.current = false;
      })
      .catch(() => current && setError("Couldn't load that match. Check that the viewer is running."));
    return () => {
      current = false;
    };
  }, [source, open, link.beat]);

  useEffect(() => {
    if (!match) return;
    const params = new URLSearchParams();
    if (source) {
      params.set("match", source);
      params.set("beat", String(index));
      if (view !== null) params.set("as", String(view));
    }
    const query = params.toString();
    history.replaceState(null, "", query ? `?${query}` : location.pathname);
  }, [match, source, index, view]);

  const last = match ? match.beats.length - 1 : 0;
  const go = useCallback(
    (to: number) => {
      setPlaying(false);
      setIndex(Math.max(0, Math.min(last, to)));
    },
    [last],
  );
  const toggle = useCallback(() => {
    if (!playing && index === last) setIndex(0);
    setPlaying(!playing);
  }, [playing, index, last]);

  useEffect(() => {
    if (!playing) return;
    if (index >= last) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => setIndex(index + 1), BEAT_MS);
    return () => clearTimeout(timer);
  }, [playing, index, last]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest("input, select, textarea") || event.metaKey || event.ctrlKey) return;
      if (event.key === "ArrowRight") go(index + 1);
      else if (event.key === "ArrowLeft") go(index - 1);
      else if (event.key === " " && !target.closest("button")) toggle();
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, index, toggle]);

  const openFile = async (file: File | undefined) => {
    if (!file) return;
    setPlaying(false);
    if (open(await file.text())) setSource(null);
  };

  return (
    <main>
      <header>
        <h1>Bluff Market</h1>
        <div className="programme">
          <label>
            Tonight's match
            <select
              value={source ?? ""}
              onChange={(event) => {
                setPlaying(false);
                setSource(event.target.value);
              }}
            >
              {source === null && <option value="">Your file</option>}
              {SAMPLES.map(({ file, title }) => (
                <option key={file} value={file}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <label className="button">
            Open a match log
            <input
              type="file"
              accept=".jsonl"
              onChange={(event) => {
                void openFile(event.target.files?.[0]);
                event.target.value = "";
              }}
            />
          </label>
          <a className="button" href="https://github.com/Bilalkhan1071/agent-arena">
            How it works
          </a>
        </div>
      </header>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {match && (
        <>
          <Seats match={match} view={view} onChange={setView} />
          <div className="house">
            <div>
              <Stage match={match} index={index} view={view} />
              <Controls
                match={match}
                index={index}
                view={view}
                playing={playing}
                onGo={go}
                onToggle={toggle}
              />
            </div>
            <Script match={match} index={index} view={view} onGo={go} />
          </div>
        </>
      )}
    </main>
  );
}

function Seats(props: { match: Match; view: Perspective; onChange: (view: Perspective) => void }) {
  const { match, view, onChange } = props;
  const options: [Perspective, string][] = [
    [null, "The audience"],
    ...match.names.map((name, seat): [Perspective, string] => [seat, name]),
  ];
  return (
    <fieldset className="seats">
      <legend>Watch as</legend>
      {options.map(([value, label]) => (
        <label key={label}>
          <input
            type="radio"
            name="view"
            checked={view === value}
            onChange={() => onChange(value)}
          />
          <span>{label}</span>
        </label>
      ))}
      <p>
        {view === null
          ? "You see every hand, every offer and every lie."
          : `You know only what ${match.names[view]} knows.`}
      </p>
    </fieldset>
  );
}

interface ControlsProps {
  match: Match;
  index: number;
  view: Perspective;
  playing: boolean;
  onGo: (index: number) => void;
  onToggle: () => void;
}

function caption(match: Match, index: number, view: Perspective): string {
  const beat = match.beats[index]!;
  if (beat.stage === "opening") {
    return "Four traders, one market. Each has a secret goal, and anyone may lie.";
  }
  // Asides show on stage, and notebooks are long: both are in the script.
  const moments = visibleMoments(beat, view).filter(
    (m) => m.type !== "aside" && m.type !== "notes" && m.type !== "calculator",
  );
  if (!moments.length) return "Something happens out of your sight.";
  if (beat.stage === "offers" && moments.filter((m) => m.type === "offer").length > 1) return "The offers are in.";
  const refused = moments.filter((m) => m.type === "offer" && m.status === "declined").length;
  if (refused > 1) return `${refused} offers are turned down.`;
  return moments.map((moment) => describe(match, moment)).join(" ");
}

function Controls({ match, index, view, playing, onGo, onToggle }: ControlsProps) {
  const beat = match.beats[index]!;
  const last = match.beats.length - 1;
  const starts = useMemo(
    () =>
      Array.from({ length: match.rounds }, (_, i) =>
        match.beats.findIndex((b) => b.round === i + 1 && b.stage !== "opening"),
      ),
    [match],
  );
  const heading =
    beat.stage === "opening" ? "Curtain up" : beat.stage === "finale" ? "Curtain call" : act(beat.round);

  return (
    <div className="controls">
      <p className="caption" aria-live={playing ? "off" : "polite"}>
        <strong>{heading}</strong> {caption(match, index, view)}
      </p>
      <div className="transport">
        <button onClick={() => onGo(index - 1)} disabled={index === 0}>
          Back
        </button>
        <button className="play" onClick={onToggle}>
          {playing ? "Pause" : index === last ? "Replay" : "Play"}
        </button>
        <button onClick={() => onGo(index + 1)} disabled={index === last}>
          Next
        </button>
        <input
          type="range"
          aria-label="Position in the match"
          aria-valuetext={`${heading}, step ${index} of ${last}`}
          min={0}
          max={last}
          value={index}
          onChange={(event) => onGo(Number(event.target.value))}
        />
      </div>
      <nav className="acts" aria-label="Jump to an act">
        {starts.map(
          (start, i) =>
            start >= 0 && (
              <button
                key={i}
                aria-current={beat.stage !== "opening" && beat.round === i + 1 ? "step" : undefined}
                onClick={() => onGo(start)}
              >
                {act(i + 1)}
              </button>
            ),
        )}
      </nav>
    </div>
  );
}

interface ScriptProps {
  match: Match;
  index: number;
  view: Perspective;
  onGo: (index: number) => void;
}

function Script({ match, index, view, onGo }: ScriptProps) {
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const box = list.current;
    const line = box?.querySelector<HTMLElement>("[aria-current]");
    // Scroll only the script, never the page.
    if (box && line) box.scrollTop = line.offsetTop - box.clientHeight / 2;
  }, [index, view]);

  const lie = view === null ? nextLie(match, index) : null; // only the audience knows
  const trade = useMemo(() => biggestTrade(match), [match]);
  let round = 0;
  return (
    <aside className="script">
      <h2>The script</h2>
      <div className="highlights">
        <button disabled={lie === null} onClick={() => lie !== null && onGo(lie)}>
          Next lie
        </button>
        <button disabled={trade === null} onClick={() => trade !== null && onGo(trade)}>
          Biggest trade
        </button>
      </div>
      <ol ref={list}>
        {match.beats.map((beat, i) => {
          const moments = visibleMoments(beat, view);
          if (!moments.length) return null;
          const newAct = beat.round !== round;
          round = beat.round;
          return (
            <li key={i}>
              {newAct && <h3>{act(beat.round)}</h3>}
              <button aria-current={i === index ? "step" : undefined} onClick={() => onGo(i)}>
                {moments.map((moment, j) => (
                  <span
                    key={j}
                    className={
                      moment.type === "verdict"
                        ? moment.honest
                          ? "honest"
                          : "liar"
                        : moment.type === "offer"
                          ? moment.status
                          : moment.type
                    }
                  >
                    {describe(match, moment)}
                  </span>
                ))}
              </button>
            </li>
          );
        })}
      </ol>
    </aside>
  );
}
