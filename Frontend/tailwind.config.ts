import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#EDE6D6",
        chalk: "#FAF7F0",
        ink: "#191512",
        smoke: "#3A342D",
        signal: "#2B2BE8",
        sulphur: "#E8FF4D",
        clay: "#D33A20",
      },
      fontFamily: {
        display: ["var(--font-display)", "Helvetica Neue", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      fontSize: {
        mega: ["clamp(3rem, 13vw, 11rem)", { lineHeight: "0.82", letterSpacing: "-0.04em" }],
        huge: ["clamp(2.25rem, 7vw, 5rem)", { lineHeight: "0.9", letterSpacing: "-0.03em" }],
      },
      boxShadow: {
        slab: "10px 10px 0 0 var(--tw-shadow-color)",
        slabsm: "5px 5px 0 0 var(--tw-shadow-color)",
      },
      keyframes: {
        marquee: { from: { transform: "translateX(0)" }, to: { transform: "translateX(-50%)" } },
      },
      animation: { marquee: "marquee 28s linear infinite" },
    },
  },
  plugins: [],
};

export default config;
