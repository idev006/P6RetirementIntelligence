import daisyui from 'daisyui'

export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Pattaya', 'Leelawadee UI', 'Noto Sans Thai', 'sans-serif'] },
    },
  },
  plugins: [daisyui],
  daisyui: {
    logs: false,
    themes: [{
      studio: {
        primary: '#16324f', 'primary-content': '#ffffff',
        secondary: '#1e6b3a', 'secondary-content': '#ffffff',
        accent: '#b7791f', neutral: '#1c2430',
        'base-100': '#ffffff', 'base-200': '#f5f6f8', 'base-300': '#d8dde4',
        info: '#2563a8', success: '#1e6b3a', warning: '#b7791f', error: '#a32d2d',
      },
    }],
  },
}
