/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: 'var(--bg-canvas)',
        surface: 'var(--bg-surface)',
        'surface-2': 'var(--bg-surface-2)',
        ink: 'var(--text-ink)',
        'ink-muted': 'var(--text-muted)',
        line: 'var(--border-line)',
        brand: {
          DEFAULT: 'var(--brand)',
          hover: 'var(--brand-hover)',
          soft: 'var(--brand-soft)',
          ink: 'var(--brand-ink)',
        },
        // Remap legacy dark-only classes smoothly so all 13 pages instantly support BOTH Light & Dark themes!
        navy: {
          950: 'var(--bg-canvas)',
          900: 'var(--bg-surface-2)',
          850: 'var(--bg-surface)',
          800: 'var(--bg-surface-2)',
          750: 'var(--bg-hover)',
          700: 'var(--border-line)',
          600: 'var(--border-strong)',
        },
        slate: {
          100: 'var(--slate-100)',
          200: 'var(--slate-200)',
          300: 'var(--slate-300)',
          400: 'var(--slate-400)',
          500: 'var(--slate-500)',
          600: 'var(--slate-600)',
          700: 'var(--border-strong)',
          800: 'var(--border-line)',
          900: 'var(--bg-surface-2)',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: {
        card: 'var(--shadow-card)',
      },
    },
  },
  plugins: [],
}
