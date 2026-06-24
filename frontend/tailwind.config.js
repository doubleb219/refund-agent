/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        approve: '#16a34a',
        deny: '#dc2626',
        escalate: '#d97706',
      },
    },
  },
  plugins: [],
}
