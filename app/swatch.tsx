import type { Color } from "./types";

// These show what is in a picture. They are content, not colors of the interface.
const samples: Record<Color, string> = {
  red: "#d32f2f", orange: "#ef7d1a", yellow: "#f2cc2f", green: "#4a9c4e", teal: "#2ba6a0", blue: "#2f6fd0",
  purple: "#7d4cc2", pink: "#e87aa8", brown: "#7b5233", black: "#151515", gray: "#8d9096", white: "#ffffff",
};

export const colorLabel = (color: Color) => color[0].toUpperCase() + color.slice(1);

export function Swatch({ color }: { color: Color }) {
  return <i className="swatch" style={{ background: samples[color] }} aria-hidden="true" />;
}
