/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#f8f1fa',
          100: '#f0e0f5',
          200: '#e0c0ea',
          300: '#c994d9',
          400: '#ad63c0',
          500: '#933fab',
          600: '#782b90',
          700: '#62227a',
          800: '#4f1c62',
          900: '#3a1548',
          950: '#240c2e',
          DEFAULT: '#782B90',
        },
        accent: {
          50: '#fffee6',
          100: '#fffcb8',
          200: '#fff97a',
          300: '#fff643',
          400: '#fff200',
          500: '#e6d900',
          600: '#b3a900',
          DEFAULT: '#FFF200',
        },
        surface: {
          DEFAULT: 'rgb(var(--surface) / <alpha-value>)',
          muted: 'rgb(var(--surface-muted) / <alpha-value>)',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        card: '0 1px 2px rgb(15 23 42 / 0.04), 0 1px 3px rgb(15 23 42 / 0.06)',
        pop: '0 10px 30px -10px rgb(58 21 72 / 0.35)',
      },
    },
  },
  plugins: [],
}
