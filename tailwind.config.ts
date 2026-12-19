import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./app/**/*.{js,ts,jsx,tsx,mdx}', './components/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    extend: {
      colors: {
        void: '#030305',
        cyan: { DEFAULT: '#00F0FF', soft: '#8AF8FF' },
        violet: { DEFAULT: '#7000FF', soft: '#B58BFF' },
      },
      fontFamily: {
        display: ['var(--font-display)', 'sans-serif'],
        sans: ['var(--font-sans)', 'sans-serif'],
      },
      boxShadow: {
        glow: '0 0 60px rgba(0,240,255,.14)',
        violet: '0 0 70px rgba(112,0,255,.18)',
      },
      backgroundImage: {
        'hero-radial': 'radial-gradient(ellipse at 50% 45%, rgba(0,240,255,.09), transparent 55%)',
        'glass-edge': 'linear-gradient(135deg, rgba(255,255,255,.16), rgba(255,255,255,.025))',
      },
    },
  },
  plugins: [],
};
export default config;
