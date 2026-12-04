/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        serif: ['"Noto Serif SC"', '"Songti SC"', '"STSong"', '"Playfair Display"', 'Georgia', 'serif'],
        sans: ['"PingFang SC"', '"Noto Sans SC"', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        hand: ['"PingFang SC"', '"Kaiti SC"', '"STKaiti"', 'cursive'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        editorial: '0 12px 32px -8px rgba(24, 24, 20, 0.08)',
        floating: '0 8px 30px rgba(24, 24, 20, 0.10)',
      },
    },
  },
  plugins: [],
}
