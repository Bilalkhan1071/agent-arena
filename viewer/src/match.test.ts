import { readdirSync, readFileSync } from "node:fs";
import { describe as group, expect, it } from "vitest";
import {
  GOODS,
  biggestTrade,
  calloutFor,
  canSeeStall,
  describe,
  nextLie,
  parseMatch,
  visibleMoments,
  type Match,
} from "./match";

const folder = new URL("../public/samples/", import.meta.url);
const files = readdirSync(folder).filter((name) => name.endsWith(".jsonl"));
const read = (name: string) => readFileSync(new URL(name, folder), "utf8");
const samples = files.map((name) => [name, parseMatch(read(name))] as const);

const everyMoment = (match: Match, view: number | null) =>
  match.beats.flatMap((beat) => visibleMoments(beat, view));

group.each(samples)("%s", (name, match) => {
  it("keeps 8 of every good in play", () => {
    for (const beat of match.beats) {
      for (const good of GOODS) {
        expect(beat.holdings.reduce((sum, held) => sum + (held[good] ?? 0), 0)).toBe(8);
      }
    }
  });

  it("shows the audience every event in the log", () => {
    const events = read(name).split("\n").filter((line) => line.includes('"record": "event"'));
    const shown = everyMoment(match, null).filter(
      (moment) => !["aside", "calculator", "notes", "illegal"].includes(moment.type),
    );
    expect(shown).toHaveLength(events.length);
  });

  it.each([0, 1, 2, 3])("hides lies and other traders' offers from seat %i", (seat) => {
    for (const moment of everyMoment(match, seat)) {
      expect(moment.type).not.toBe("verdict");
      if (moment.type === "offer" && moment.status !== "traded") {
        expect([moment.offer.from, moment.offer.to]).toContain(seat);
      }
    }
    match.beats.forEach((beat, index) => {
      for (const other of [0, 1, 2, 3]) {
        const callout = calloutFor(match, index, other, seat);
        if (callout?.type === "message") expect(callout.honest).toBeNull();
        if (beat.stage !== "finale") expect(canSeeStall(seat, other, beat)).toBe(other === seat);
      }
    });
  });

  it("ends with one finale naming a winner", () => {
    const last = match.beats[match.beats.length - 1]!;
    expect(last.stage).toBe("finale");
    expect(describe(match, last.moments[0]!.moment)).toMatch(/win/);
  });
});

group("bad files", () => {
  const good = read(files[0]!);
  it.each([
    ["not JSON", "hello", /isn't a match log/],
    ["something else", '{"record": "other"}', /doesn't start/],
    ["an old version", good.replace('"version": 3', '"version": 1'), /version 1/],
    ["a cut-off log", good.split("\n").slice(0, 40).join("\n"), /stops before/],
    ["changed scores", good.replace('"scores": [', '"scores": [9'), /don't add up/],
  ])("explains %s", (_, text, message) => {
    expect(() => parseMatch(text)).toThrow(message);
  });
});

it("tells only the author about an illegal move", () => {
  const lines = read(files[0]!).split("\n");
  const index = lines.findIndex((line) => line.includes('"phase": "propose", "seat": 0'));
  lines[index] = lines[index]!.replace('"rejected": null', '"rejected": {"reason": "too greedy"}');
  const match = parseMatch(lines.join("\n"));
  const sees = (view: number | null) => everyMoment(match, view).some((m) => m.type === "illegal");
  expect([sees(null), sees(0), sees(1)]).toEqual([true, true, false]);
});

it("shows an LLM's aside to the audience and its author only", () => {
  const lines = read(files[0]!).split("\n");
  for (const phase of ["talk", "propose"]) {
    const index = lines.findIndex((line) => line.includes(`"phase": "${phase}", "seat": 0`));
    lines[index] = lines[index]!.replace('"llm": null', '"llm": {"aside": "Watch this."}');
  }
  const match = parseMatch(lines.join("\n"));
  const asides = (view: number | null) =>
    match.beats.map((_, i) => calloutFor(match, i, 0, view)?.aside).filter(Boolean).length;
  expect(asides(null)).toBeGreaterThan(1);
  expect(asides(0)).toBe(asides(null));
  expect(asides(1)).toBe(0);
});

it("shows notes when they change, and calculator use, to the audience and their author", () => {
  const lines = read(files[0]!).split("\n");
  for (const [phase, notes] of [["talk", "Seat 2 lies."], ["propose", "Seat 2 lies."]]) {
    const index = lines.findIndex((line) => line.includes(`"phase": "${phase}", "seat": 0`));
    const llm = JSON.stringify({ aside: "", notes, tools: phase === "propose" ? [{}] : [] });
    lines[index] = lines[index]!.replace('"llm": null', `"llm": ${llm}`);
  }
  const match = parseMatch(lines.join("\n"));
  const count = (type: string, view: number | null) =>
    everyMoment(match, view).filter((m) => m.type === type).length;
  expect([count("notes", null), count("notes", 0), count("notes", 1)]).toEqual([1, 1, 0]);
  expect([count("calculator", null), count("calculator", 1)]).toEqual([1, 0]);
});

it("finds lies in turn and the biggest trade", () => {
  const match = parseMatch(read("three-junipers.jsonl"));
  const first = nextLie(match, 0)!;
  const second = nextLie(match, first)!;
  expect(second).toBeGreaterThan(first);
  expect(nextLie(match, match.beats.length)).toBe(first);
  const trade = match.beats[biggestTrade(match)!]!;
  expect(trade.moments[0]!.moment).toMatchObject({ type: "offer", status: "traded" });
});
