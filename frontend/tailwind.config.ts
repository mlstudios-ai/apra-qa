import type { Config } from "tailwindcss";

/**
 * Colors are CSS variables (defined in app/globals.css) so light/dark theming works via
 * prefers-color-scheme + a data-theme override. Tailwind classes (bg-paper, text-ink, …)
 * resolve to those variables. This is the mockup's token system, ported.
 */
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        paper: "var(--paper)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-2)",
        ink: "var(--ink)",
        "ink-soft": "var(--ink-soft)",
        "ink-faint": "var(--ink-faint)",
        line: "var(--line)",
        "line-soft": "var(--line-soft)",
        accent: "var(--accent)",
        "accent-ink": "var(--accent-ink)",
        "accent-tint": "var(--accent-tint)",
        "accent-line": "var(--accent-line)",
        warn: "var(--warn)",
      },
      fontFamily: {
        sans: ["var(--font-sans)"],
        mono: ["var(--font-mono)"],
      },
      maxWidth: {
        thread: "47rem",
      },
      boxShadow: {
        sm2: "var(--shadow-sm)",
        panel: "-24px 0 60px -34px rgba(0,0,0,.5)",
      },
      keyframes: {
        rise: {
          from: { opacity: "0", transform: "translateY(7px)" },
          to: { opacity: "1", transform: "none" },
        },
        blink: { "50%": { opacity: "0" } },
        pulse2: {
          "0%,100%": { opacity: "0.35", transform: "scale(.8)" },
          "50%": { opacity: "1", transform: "scale(1.15)" },
        },
      },
      animation: {
        rise: "rise .5s cubic-bezier(.2,.7,.2,1) both",
        blink: "blink 1s steps(2) infinite",
        pulse2: "pulse2 1.15s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
