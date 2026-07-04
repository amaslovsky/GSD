import type { Config } from 'tailwindcss';

const config: Config = {
  content: [
    './app/**/*.{ts,tsx}',
    './components/**/*.{ts,tsx}',
    './hooks/**/*.{ts,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        finally: {
          bg: '#0d1117',
          panel: '#0f1620',
          accent: '#ecad0a',
          blue: '#209dd7',
          purple: '#753991',
        },
      },
    },
  },
  plugins: [],
};

export default config;
