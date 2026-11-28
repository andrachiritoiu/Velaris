/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        space: {
          ink: '#071018',
          panel: '#0b151e',
          line: '#223340',
          text: '#e5eef2',
          muted: '#8ca0ab',
          dim: '#5c707b',
          cyan: '#9ce7df',
          blue: '#83a8e8',
          amber: '#efbf79',
          red: '#e68283',
          green: '#a6d8ad',
        },
      },
      fontFamily: {
        display: ['"DM Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        panel: '0 22px 70px rgba(0, 0, 0, .26)',
      },
    },
  },
  plugins: [],
}
