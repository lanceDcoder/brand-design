/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './app/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        dark: {
          50: '#f2f7f5',
          100: '#e5eeeb',
          200: '#cbd8d3',
          300: '#afbfba',
          400: '#879b96',
          500: '#60736f',
          600: '#40514e',
          700: '#2b3937',
          800: '#1c2726',
          900: '#121a19',
          950: '#090e0e',
        },
        profit: '#a6d879',
        loss: '#f0786d',
        warning: '#e7b86b',
        info: '#82c8dc',
        signal: '#c1e27b',
      },
    },
  },
  plugins: [],
}
