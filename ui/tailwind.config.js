/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        anthropic: {
          'ivory-light': '#ffffff',
          'ivory-medium': '#fdf8f5',
          'slate-dark': '#3a241b',
          'cloud-medium': '#a07f70',
          'cloud-dark': '#70574c',
          'oat': '#edd9cf',
          'accent': '#9c4526',
          'clay': '#7d351b',
        },
        // Older pages use these names for success and caution: keep them on the two hues.
        emerald: { 100: '#d5e6db', 300: '#b1cfbc', 500: '#3f6b51', 600: '#3f6b51', 800: '#2f523d' },
        amber: { 600: '#9c4526' },
      },
      fontFamily: {
        serif: ['Bricolage Grotesque', 'Inter', 'system-ui', 'sans-serif'] /* display face for titles */,
        sans: ['Inter', 'Anthropic Sans', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Anthropic Mono', 'Menlo', 'monospace'],
      },
      borderRadius: {
        'small': '0.25rem',
        'main': '0.5rem',
        'large': '1rem',
        'xl': '1.5rem',
        'round': '9999px',
      },
      boxShadow: {
        'anthropic': '0px 2px 4px rgba(58, 36, 27, 0.06)',
        'anthropic-hover': '0 6px 20px -4px rgba(58, 36, 27, 0.12)',
      },
    },
  },
  plugins: [],
}
