/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        space: {
          void: '#05060e',
          abyss: '#090b18',
          panel: '#0b0e1e',
          raised: '#11152b',
          line: '#1d2340',
          edge: '#2a3156',
          text: '#e8ecfb',
          muted: '#8a96b8',
          dim: '#565f80',
          teal: '#4fe3c7',
          sky: '#6ea8ff',
          violet: '#9d7bff',
          gold: '#ffb15c',
          coral: '#ff7a6b',
          green: '#7fe0a6',
        },
      },
      fontFamily: {
        display: ['"Space Grotesk"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        panel: '0 30px 80px -30px rgba(0, 0, 0, 0.8)',
        glow: '0 0 0 1px rgba(79, 227, 199, 0.25), 0 0 40px -8px rgba(79, 227, 199, 0.35)',
      },
    },
  },
  plugins: [],
}
