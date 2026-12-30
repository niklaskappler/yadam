import assert from "node:assert/strict";
import test from "node:test";
import { findKey, findLoudness, findTempo, measure, PEAKS, RATE } from "../app/sound-analysis.ts";

const sound = (seconds: number, value: (time: number, index: number) => number) => Float32Array.from({ length: Math.round(seconds * RATE) }, (_, index) => value(index / RATE, index));
const tone = (hertz: number, time: number) => Math.sin(2 * Math.PI * hertz * time);
/** Always the same noise, so the test cannot fail by chance. */
function noise() {
  let seed = 1;
  return () => (seed = seed * 16807 % 2147483647) / 1073741824 - 1;
}
/** Notes of a chord with overtones, as steps above A. */
const chord = (steps: number[], time: number) => steps.reduce((sum, step) => sum + [1, 2, 3].reduce((part, overtone) => part + tone(220 * 2 ** (step / 12) * overtone, time) / overtone, 0), 0) / 10;

test("clicks tell the tempo", () => {
  for (const bpm of [84, 120, 133]) {
    const random = noise();
    const clicks = sound(24, (time) => random() * Math.exp(-(time % (60 / bpm)) * 60));
    assert.ok(Math.abs((findTempo(clicks) ?? 0) - bpm) < .6, `${findTempo(clicks)} should be ${bpm}`);
  }
});

test("noise and silence have no tempo and no key", () => {
  const random = noise();
  const { bpm, key } = measure([sound(12, () => random() * .3)]);
  assert.deepEqual({ bpm, key }, { bpm: null, key: null });
  assert.deepEqual({ ...measure([new Float32Array(RATE)]), peaks: "" }, { duration: 1, loudness: null, bpm: null, key: null, peaks: "" });
});

test("chords tell the key", () => {
  const play = (chords: number[][]) => sound(12, (time) => chord(chords[Math.floor(time) % chords.length], time));
  // A major: I, IV, V, I. A minor: i, iv, v, i.
  assert.equal(findKey(play([[0, 4, 7], [5, 9, 12], [7, 11, 14], [0, 4, 7]])), "A major");
  assert.equal(findKey(play([[0, 3, 7], [5, 8, 12], [7, 10, 14], [0, 3, 7]])), "A minor");
});

test("loudness follows the standard", () => {
  // The reference of ITU-R BS.1770: a full tone of 997 Hz in one channel is -3.01 LUFS, and in two it is 0.
  const full = sound(3, (time) => tone(997, time));
  assert.ok(Math.abs((findLoudness([full]) ?? 0) + 3) < .15);
  assert.ok(Math.abs(findLoudness([full, full]) ?? 9) < .15);
});

test("the waveform shows where a sound is loud", () => {
  const { peaks, duration } = measure([sound(4, (time) => tone(300, time) * (time < 2 ? .5 : .05))]);
  const values = Buffer.from(peaks, "base64");
  assert.deepEqual([values.length, duration], [PEAKS, 4]);
  assert.ok(values[10] > 250 && values[200] < 30);
});
