import { fileURLToPath } from 'node:url'
import daisyui from 'daisyui'

const here = (path) => fileURLToPath(new URL(path, import.meta.url)).replaceAll('\\', '/')

export default {
  content: [here('./index.html'), here('./src') + '/**/*.{vue,js}'],
  theme: {
    extend: {
      fontFamily: { sans: ['"Bai Jamjuree"', '"Leelawadee UI"', '"Noto Sans Thai"', 'sans-serif'] },
    },
  },
  plugins: [daisyui],
  daisyui: {
    logs: false,
    themes: [{
      p6calc: {
        primary: '#14395b', 'primary-content': '#ffffff',
        secondary: '#0f766e', 'secondary-content': '#ffffff',
        accent: '#c88a1d', neutral: '#1b2635',
        'base-100': '#ffffff', 'base-200': '#f3f5f8', 'base-300': '#dbe1e9',
        info: '#2563a8', success: '#18794e', warning: '#f6c453', error: '#b3261e',
        '--rounded-box': '1.25rem', '--rounded-btn': '0.9rem',
      },
    }],
  },
}
