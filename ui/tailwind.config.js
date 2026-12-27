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
          'ivory-medium': '#eaf1ff',
          'slate-dark': '#141b45',
          'cloud-medium': '#7480ae',
          'cloud-dark': '#4a5480',
          'oat': '#c6d3f2',
          'accent': '#2b45e0',
          'clay': '#b8296b',
        },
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
        'anthropic': '0px 2px 4px rgba(20, 27, 69, 0.06)',
        'anthropic-hover': '0 6px 20px -4px rgba(20, 27, 69, 0.12)',
      },
    },
  },
  plugins: [],
}
