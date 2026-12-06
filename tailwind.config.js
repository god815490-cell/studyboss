/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    "./templates/**/*.html",
    "./static/js/**/*.js"
  ],
  theme: {
    extend: {
      colors: {
        // Sunlit Ceramic & Liquid Glass Palette (WCAG AA >= 4.5:1)
        sand: 'rgb(var(--sb-canvas-rgb) / <alpha-value>)',
        ceramic: 'rgb(var(--sb-surface-rgb) / <alpha-value>)',
        'ceramic-elevated': 'rgb(var(--sb-elevated-rgb) / <alpha-value>)',
        espresso: 'rgb(var(--sb-ink-rgb) / <alpha-value>)',
        stone: 'rgb(var(--sb-muted-rgb) / <alpha-value>)',
        terracotta: '#D95D39',
        sunlit: '#FDE6C4',
        peach: '#F8C9A0',

        // 3 Disciplined Ceramic Indicator Accents
        coral: '#E86A4A',   // HP Boss / cảnh báo
        mint: '#2EAE7D',    // Đúng / hoàn thành
        cobalt: '#3B6EF6',  // XP / mục tiêu đang active

        // Theme-synchronized semantic tokens (keeps child pages & modals cohesive)
        night: 'rgb(var(--sb-recessed-rgb) / <alpha-value>)',
        slate: 'rgb(var(--sb-canvas-rgb) / <alpha-value>)',
        dungeon: 'rgb(var(--sb-surface-rgb) / <alpha-value>)',
        card: 'rgb(var(--sb-elevated-rgb) / <alpha-value>)',
        ivory: 'rgb(var(--sb-ink-rgb) / <alpha-value>)',
        muted: 'rgb(var(--sb-muted-rgb) / <alpha-value>)',
        gold: 'rgb(var(--sb-accent-rgb) / <alpha-value>)',
        'gold-deep': '#9E3A1C',
        correct: '#2EAE7D',
        hp: '#E86A4A',
        xp: '#3B6EF6',
        ice: '#3B6EF6',
      },
      fontFamily: {
        serif: ['"Philosopher"', '"Be Vietnam Pro"', '"Segoe UI"', 'Georgia', 'serif'],
        sans: ['"Be Vietnam Pro"', '"Segoe UI"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'Consolas', '"Courier New"', 'monospace'],
      },
      boxShadow: {
        'glass': '0 12px 32px -12px rgba(92, 67, 46, 0.12), 0 2px 6px -1px rgba(92, 67, 46, 0.05)',
        'glass-lg': '0 22px 48px -16px rgba(92, 67, 46, 0.18), 0 4px 14px -2px rgba(92, 67, 46, 0.06)',
        'ceramic': '0 4px 16px -8px rgba(92, 67, 46, 0.10), 0 1px 2px rgba(31, 26, 23, 0.04)',
        'ceramic-hover': '0 14px 28px -12px rgba(92, 67, 46, 0.16), 0 2px 6px rgba(31, 26, 23, 0.05)',
        'pill': '0 14px 36px -12px rgba(92, 67, 46, 0.18), 0 2px 8px -2px rgba(31, 26, 23, 0.06)',
        // Soft warm equivalents for existing shadow utility tokens
        'hard': '0 16px 36px -14px rgba(92, 67, 46, 0.16), 0 2px 6px rgba(31, 26, 23, 0.05)',
        'hard-sm': '0 6px 16px -8px rgba(92, 67, 46, 0.12), 0 1px 3px rgba(31, 26, 23, 0.05)',
        'hard-gold': '0 10px 24px -10px rgba(217, 93, 57, 0.28)',
        'hard-gold-lg': '0 16px 32px -12px rgba(217, 93, 57, 0.34)',
        'hard-hp': '0 10px 24px -10px rgba(232, 106, 74, 0.30)',
        'hard-correct': '0 10px 24px -10px rgba(46, 174, 125, 0.28)',
      },
      transitionTimingFunction: {
        'tactile': 'cubic-bezier(0.22, 1, 0.36, 1)',
        'spring-soft': 'cubic-bezier(0.16, 1, 0.3, 1)',
      },
    },
  },
  plugins: [],
};
