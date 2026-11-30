/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: ["./templates/**/*.html"],
  theme: {
    extend: {
      colors: {
        night: '#09090b',
        dungeon: '#121218',
        card: '#181822',
        gold: '#f5b83d',
        xp: '#8b5cf6',
        hp: '#f43f5e',
        correct: '#10b981',
        ice: '#38bdf8',
      },
      fontFamily: {
        serif: ['"Philosopher"', 'Georgia', 'Cambria', '"Times New Roman"', 'serif'],
        sans: ['"Be Vietnam Pro"', 'system-ui', '-apple-system', '"Segoe UI"', 'Roboto', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'Consolas', '"Courier New"', 'monospace'],
      },
      boxShadow: {
        'gold-glow': '0 0 25px -4px rgba(245, 197, 66, 0.5)',
        'hp-glow': '0 0 28px -4px rgba(255, 77, 109, 0.45)',
        'xp-glow': '0 0 25px -4px rgba(139, 92, 246, 0.45)',
      }
    }
  },
  plugins: [],
}
