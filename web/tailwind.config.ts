import type { Config } from "tailwindcss";

// Altercast app theme. The logo keeps the brand gradient (brand/BRAND.md); the app uses the
// broadcast-gallery palette below. Flat surfaces, no glow.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // "Floodlit broadcast gallery": night-pitch navy surfaces, scoreboard amber for actions,
        // tally red only for live, commentary cyan for speech, turf green for OK.
        bg: "#0A111C",
        panel: "#111A29",
        raised: "#182335",
        line: "#22304A",
        ink: "#F2F5F9",
        muted: "#8C98AE",
        accent: "#FFB224", // scoreboard amber: buttons, links, focus, selection
        aqua: "#3FD0E0", // commentary cyan: speech, audio, speaking
        calm: "#5BC0BE",
        neutral: "#8A97A8",
        excited: "#F5A524",
        peak: "#FF4D6D",
        ok: "#3DDC97", // turf green
        ember: "#FF3B30", // tally red: on air / go live, nothing else
      },
      fontFamily: {
        sans: ["Barlow", "system-ui", "sans-serif"],
        display: ["Barlow Condensed", "Barlow", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      borderRadius: { panel: "14px" },
      boxShadow: {
        glow: "0 0 0 1px rgba(255,178,36,.45)",
        card: "0 1px 0 0 rgba(255,255,255,.04) inset, 0 20px 40px -24px rgba(0,0,0,.8)",
      },
      keyframes: {
        bar: { "0%,100%": { transform: "scaleY(.25)" }, "50%": { transform: "scaleY(1)" } },
        rise: { from: { opacity: "0", transform: "translateY(8px)" }, to: { opacity: "1", transform: "none" } },
        shimmer: { from: { backgroundPosition: "200% 0" }, to: { backgroundPosition: "-200% 0" } },
        ring: { "0%": { boxShadow: "0 0 0 0 rgba(243,18,96,.6)" }, "100%": { boxShadow: "0 0 0 14px rgba(243,18,96,0)" } },
      },
      animation: {
        bar: "bar 1.1s ease-in-out infinite",
        rise: "rise .45s cubic-bezier(.2,.7,.2,1) both",
        shimmer: "shimmer 2.2s linear infinite",
        ring: "ring 1.4s ease-out infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;
