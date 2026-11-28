/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        // Console tokens, mapped onto the landing palette (DESIGN.md "Dusk Over the Island").
        // The old role names stay so existing panels pick up the new world without rewrites.
        space: {
          void: '#110D4C', // inset wells: inputs, code, error backgrounds
          abyss: '#16115E', // night: the page ground
          panel: '#1C1668', // second neutral layer: panels, the stage card
          raised: '#241D7A', // hover / raised rows
          line: '#2D2788', // hairline rules
          edge: '#3730AA', // indigo: strong rules, inactive tracks
          text: '#FFF4E6', // paper
          muted: '#CCC2C8', // paper soft
          dim: '#9A90AD', // paper faint (labels, meta)
          teal: '#FFC85C', // gold: keyed, live, verified (was teal)
          sky: '#A59CFF', // light indigo: ground segment / info
          violet: '#A59CFF',
          gold: '#FF9C6E', // soft ember: services, caution
          coral: '#FF653F', // ember: action, incident, readable traffic
          green: '#FFC85C', // the world has no green; success is gold
          ember: '#FF653F',
          night: '#16115E',
          indigo: '#3730AA',
        },
      },
      fontFamily: {
        display: ['"Made Tommy"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"Made Tommy"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      // Border-not-shadow: panels are separated by rules, not lifted.
      boxShadow: {
        panel: 'none',
        glow: '0 0 0 4px rgba(255, 200, 92, 0.2)',
      },
    },
  },
  plugins: [],
}
