// Measures length, loudness, tempo and key of a sound. It knows nothing about files or browsers, so tests can run it.

export interface Measured {
  /** In seconds. */
  duration: number;
  /** In LUFS, as streaming services measure it. Null for silence. */
  loudness: number | null;
  /** Beats per minute, or null without a clear beat. */
  bpm: number | null;
  /** Such as "A minor", or null without a clear key. */
  key: string | null;
  /** The loudest value of each part of the sound, from 0 to 255, as Base64. */
  peaks: string;
}

/** Enough for tempo and key. Sounds have to be converted to it first. */
export const RATE = 22050;
export const PEAKS = 240;
/** Long mixes and recordings are measured in the middle. */
const MAX_MEASURED = 180 * RATE;
export const notes = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

/** Magnitudes of the frequencies in a block. Its length must be a power of two. */
function createSpectrum(size: number) {
  const window = Float32Array.from({ length: size }, (_, index) => .5 - .5 * Math.cos(2 * Math.PI * index / size));
  const cosine = Float32Array.from({ length: size / 2 }, (_, index) => Math.cos(2 * Math.PI * index / size));
  const sine = Float32Array.from({ length: size / 2 }, (_, index) => -Math.sin(2 * Math.PI * index / size));
  const bits = Math.log2(size);
  const order = Uint32Array.from({ length: size }, (_, index) => {
    let turned = 0;
    for (let bit = 0; bit < bits; bit++) turned |= (index >> bit & 1) << bits - 1 - bit;
    return turned;
  });
  const real = new Float32Array(size);
  const imaginary = new Float32Array(size);
  const magnitudes = new Float32Array(size / 2);
  return (samples: Float32Array, start: number) => {
    for (let index = 0; index < size; index++) {
      real[index] = (samples[start + order[index]] ?? 0) * window[order[index]];
      imaginary[index] = 0;
    }
    for (let half = 1; half < size; half *= 2) {
      const stride = size / (2 * half);
      for (let block = 0; block < size; block += 2 * half) {
        for (let offset = 0; offset < half; offset++) {
          const [low, high, turn] = [block + offset, block + offset + half, offset * stride];
          const r = real[high] * cosine[turn] - imaginary[high] * sine[turn];
          const i = real[high] * sine[turn] + imaginary[high] * cosine[turn];
          real[high] = real[low] - r;
          imaginary[high] = imaginary[low] - i;
          real[low] += r;
          imaginary[low] += i;
        }
      }
    }
    for (let index = 0; index < size / 2; index++) magnitudes[index] = Math.hypot(real[index], imaginary[index]);
    return magnitudes;
  };
}

const HOP = 256;
const FRAMES = RATE / HOP;
const [SLOWEST, FASTEST] = [60, 190];

/** How much new sound starts at each moment. */
function onsets(samples: Float32Array) {
  const size = 1024;
  const spectrum = createSpectrum(size);
  const bands = 40;
  const edges = Array.from({ length: bands + 1 }, (_, band) => Math.max(band + 1, Math.round(2 ** (band / bands * Math.log2(size / 2 - 1)))));
  const count = Math.max(0, Math.floor((samples.length - size) / HOP));
  const result = new Float32Array(count);
  let before = new Float32Array(bands);
  for (let frame = 0; frame < count; frame++) {
    const magnitudes = spectrum(samples, frame * HOP);
    const now = new Float32Array(bands);
    for (let band = 0; band < bands; band++) {
      let sum = 0;
      for (let bin = edges[band]; bin < Math.max(edges[band] + 1, edges[band + 1]); bin++) sum += magnitudes[bin] ** 2;
      now[band] = Math.log10(1e-4 + sum);
      if (frame) result[frame] += Math.max(0, now[band] - before[band]);
    }
    before = now;
  }
  // Only what stands out from its surroundings is a beat.
  const reach = Math.round(FRAMES / 2);
  let sum = 0;
  const sums = Float64Array.from(result, (value) => sum += value);
  return result.map((value, index) => {
    const [from, until] = [Math.max(0, index - reach), Math.min(count - 1, index + reach)];
    return Math.max(0, value - (sums[until] - sums[from]) / Math.max(1, until - from));
  });
}

/** Loops are cut to whole bars, so their length says a lot about their tempo. */
function wholeBars(bpm: number, seconds: number) {
  const beats = Math.round(seconds * bpm / 60 / 4) * 4;
  const whole = beats * 60 / seconds;
  return seconds < 40 && beats && Math.abs(whole / bpm - 1) < .012 ? whole : 0;
}

export function findTempo(samples: Float32Array): number | null {
  const seconds = samples.length / RATE;
  const strength = onsets(samples);
  const longest = Math.min(Math.floor(strength.length * .75), Math.round(24 * FRAMES));
  if (longest < FRAMES * 60 / SLOWEST * 2) return null;
  // Without the average, only regular sounds are alike. Otherwise, steady noise would be too.
  let average = 0;
  for (const value of strength) average += value / strength.length;
  for (let index = 0; index < strength.length; index++) strength[index] -= average;
  let energy = 0;
  for (const value of strength) energy += value * value;
  if (energy < 1e-6) return null;
  const likeness = new Float32Array(longest + 1);
  for (let lag = 1; lag <= longest; lag++) {
    let sum = 0;
    for (let index = lag; index < strength.length; index++) sum += strength[index] * strength[index - lag];
    likeness[lag] = sum / energy * strength.length / (strength.length - lag);
  }
  // A beat falls between two frames most of the time, so the neighbors count as well.
  const at = (lag: number) => {
    const low = Math.floor(lag);
    if (low < 1 || low + 1 > longest) return 0;
    return Math.max(likeness[low] * (1 - lag + low) + likeness[low + 1] * (lag - low), .7 * likeness[low - 1], .7 * (likeness[low + 2] ?? 0));
  };
  const score = (bpm: number, beats: number) => {
    const period = FRAMES * 60 / bpm;
    let sum = 0;
    let count = 0;
    for (let beat = 1; beat <= beats && beat * period < longest; beat++, count++) sum += at(beat * period);
    return count ? sum / count : 0;
  };
  // People tap along at a middle speed. Half and double the tempo fit the same music.
  const comfort = (bpm: number) => Math.exp(-.5 * (Math.log2(bpm / 112) / .7) ** 2);
  let [best, highest] = [0, 0];
  for (let bpm = SLOWEST; bpm <= FASTEST; bpm += .5) {
    const value = (score(bpm, 4) + .5 * score(bpm / 4, 2)) * comfort(bpm) * (wholeBars(bpm, seconds) ? 1.3 : 1);
    if (value > highest) [best, highest] = [bpm, value];
  }
  if (score(best, 4) < .09) return null;
  // Over many beats, small differences add up, which makes the result exact.
  let [exact, closest] = [best, 0];
  for (let bpm = best * .975; bpm <= best * 1.025; bpm += .02) {
    const value = score(bpm, 64);
    if (value > closest) [exact, closest] = [bpm, value];
  }
  return Math.round((wholeBars(exact, seconds) || exact) * 10) / 10;
}

// How well each step of the scale fits a key, from listening tests by Krumhansl and Kessler.
const major = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
const minor = [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];

function correlate(left: number[], right: number[]) {
  const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;
  const [a, b] = [mean(left), mean(right)];
  let [both, one, two] = [0, 0, 0];
  left.forEach((value, index) => {
    both += (value - a) * (right[index] - b);
    one += (value - a) ** 2;
    two += (right[index] - b) ** 2;
  });
  return one && two ? both / Math.sqrt(one * two) : 0;
}

export function findKey(samples: Float32Array): string | null {
  const size = 8192;
  const spectrum = createSpectrum(size);
  const chroma = new Array<number>(12).fill(0);
  const [first, last] = [Math.ceil(30 * size / RATE), Math.floor(1100 * size / RATE)];
  let [tonal, frames] = [0, 0];
  for (let start = 0; start + size / 2 < samples.length; start += size / 2) {
    const magnitudes = spectrum(samples, start);
    let loudest = 0;
    let sum = 0;
    for (let bin = first; bin <= last; bin++) {
      loudest = Math.max(loudest, magnitudes[bin]);
      sum += magnitudes[bin];
    }
    if (loudest < 1) continue;
    frames++;
    // Notes are narrow peaks. Drums and noise spread over all frequencies.
    tonal += loudest / (sum / (last - first));
    for (let bin = first; bin <= last; bin++) {
      const [left, value, right] = [magnitudes[bin - 1], magnitudes[bin], magnitudes[bin + 1]];
      if (value <= left || value < right || value < loudest * .03) continue;
      const exact = bin + .5 * (left - right) / (left - 2 * value + right || 1);
      // What sounds may be an overtone of a lower note, so that note counts too, but less.
      for (let overtone = 1; overtone <= 4; overtone++) {
        const pitch = 69 + 12 * Math.log2(exact * RATE / size / overtone / 440);
        const off = Math.abs(pitch - Math.round(pitch));
        if (pitch > 31) chroma[Math.round(pitch) % 12] += Math.sqrt(value / loudest) * (1 - off) * .6 ** (overtone - 1);
      }
    }
  }
  if (!frames || tonal / frames < 12) return null;
  const fits = notes.flatMap((note, root) => [["major", major], ["minor", minor]].map(([mode, profile]) =>
    ({ key: `${note} ${mode}`, fit: correlate(chroma.map((_, step) => chroma[(step + root) % 12]), profile as number[]) }))).sort((left, right) => right.fit - left.fit);
  return fits[0].fit > .62 ? fits[0].key : null;
}

/** Loudness after ITU-R BS.1770: how ears hear it, without the quiet parts. */
export function findLoudness(channels: Float32Array[], rate = RATE): number | null {
  const shelf = Math.tan(Math.PI * 1681.974450955533 / rate);
  const [high, band, quality] = [10 ** (3.999843853973347 / 20), (10 ** (3.999843853973347 / 20)) ** .4996667741545416, .7071752369554196];
  const base = 1 + shelf / quality + shelf * shelf;
  const pass = Math.tan(Math.PI * 38.13547087602444 / rate);
  const under = 1 + pass / .5003270373238773 + pass * pass;
  const filters = [
    [(high + band * shelf / quality + shelf * shelf) / base, 2 * (shelf * shelf - high) / base, (high - band * shelf / quality + shelf * shelf) / base,
      2 * (shelf * shelf - 1) / base, (1 - shelf / quality + shelf * shelf) / base],
    [1, -2, 1, 2 * (pass * pass - 1) / under, (1 - pass / .5003270373238773 + pass * pass) / under],
  ];
  const step = Math.round(rate / 10);
  const parts = new Float64Array(Math.ceil(channels[0].length / step));
  for (const samples of channels) {
    const memory = [0, 0, 0, 0];
    for (let index = 0; index < samples.length; index++) {
      let value = samples[index];
      filters.forEach(([b0, b1, b2, a1, a2], stage) => {
        const out = b0 * value + memory[stage * 2];
        memory[stage * 2] = b1 * value - a1 * out + memory[stage * 2 + 1];
        memory[stage * 2 + 1] = b2 * value - a2 * out;
        value = out;
      });
      parts[Math.floor(index / step)] += value * value;
    }
  }
  // Blocks of 400 milliseconds that overlap. A shorter sound is one block.
  const blocks: number[] = [];
  for (let part = 0; part + 4 <= Math.floor(channels[0].length / step); part++) blocks.push((parts[part] + parts[part + 1] + parts[part + 2] + parts[part + 3]) / (4 * step));
  if (!blocks.length) blocks.push(parts.reduce((sum, value) => sum + value, 0) / Math.max(1, channels[0].length));
  const mean = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length;
  const level = (power: number) => -.691 + 10 * Math.log10(power);
  const audible = blocks.filter((power) => level(power) > -70);
  if (!audible.length) return null;
  const limit = level(mean(audible)) - 10;
  return Math.round(level(mean(audible.filter((power) => level(power) > limit))) * 10) / 10;
}

function findPeaks(channels: Float32Array[]) {
  const { length } = channels[0];
  const peaks = new Float32Array(PEAKS);
  for (const samples of channels) {
    for (let index = 0; index < length; index++) {
      const part = Math.floor(index * PEAKS / length);
      const value = Math.abs(samples[index]);
      if (value > peaks[part]) peaks[part] = value;
    }
  }
  const loudest = Math.max(...peaks, 1e-6);
  return btoa(String.fromCharCode(...Array.from(peaks, (value) => Math.round(value / loudest * 255))));
}

export function measure(channels: Float32Array[]): Measured {
  const { length } = channels[0];
  const duration = length / RATE;
  const start = Math.max(0, Math.floor((length - MAX_MEASURED) / 2));
  const middle = Float32Array.from(channels[0].subarray(start, start + MAX_MEASURED));
  if (channels[1]) channels[1].subarray(start, start + MAX_MEASURED).forEach((value, index) => { middle[index] = (middle[index] + value) / 2; });
  return { duration: Math.round(duration * 100) / 100, loudness: findLoudness(channels), bpm: findTempo(middle), key: findKey(middle), peaks: findPeaks(channels) };
}
