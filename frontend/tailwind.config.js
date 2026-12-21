/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Barlow Condensed", "Inter", "sans-serif"],
      },
      colors: {
        stadium: {
          950: "#080d18",
          900: "#0c1322",
          850: "#111b2e",
          800: "#172238",
          700: "#24324d",
        },
        gold: {
          300: "#fde08d",
          400: "#f5c542",
          500: "#d4a017",
          600: "#a8790f",
        },
      },
    },
  },
  plugins: [],
};
