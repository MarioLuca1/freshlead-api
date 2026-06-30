/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: "#0f172a",
        accent: "#10b981",
        secondary: "#2563eb",
        muted: "#94a3b8",
        surface: "#f8fafc",
      },
    },
  },
  plugins: [],
}
