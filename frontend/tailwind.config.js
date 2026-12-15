/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{vue,js,ts}'],
  theme: {
    extend: {
      // Medcons palette — giá trị nằm trong CSS variables (assets/main.css) để có dark mode.
      // Tên token giữ nguyên (sc-navy = slate chủ đạo, sc-royal = teal nhấn) để màn hình cũ tự nhận màu mới.
      colors: {
        'sc-navy': 'rgb(var(--c-navy) / <alpha-value>)',
        'sc-navy-deep': 'rgb(var(--c-navy-deep) / <alpha-value>)',
        'sc-navy-900': 'rgb(var(--c-navy-900) / <alpha-value>)',
        'sc-royal': 'rgb(var(--c-royal) / <alpha-value>)',
        'sc-royal-light': 'rgb(var(--c-royal-light) / <alpha-value>)',
        'sc-royal-50': 'rgb(var(--c-royal-50) / <alpha-value>)',
        'sc-bg': 'rgb(var(--c-bg) / <alpha-value>)',
        'sc-bg-soft': 'rgb(var(--c-bg-soft) / <alpha-value>)',
        'sc-surface': 'rgb(var(--c-surface) / <alpha-value>)',
        'sc-border': 'rgb(var(--c-border) / <alpha-value>)',
        'sc-border-strong': 'rgb(var(--c-border-strong) / <alpha-value>)',
        'sc-text': 'rgb(var(--c-text) / <alpha-value>)',
        'sc-text-soft': 'rgb(var(--c-text-soft) / <alpha-value>)',
        'sc-text-muted': 'rgb(var(--c-text-muted) / <alpha-value>)',
        'sc-success': 'rgb(var(--c-success) / <alpha-value>)',
        'sc-warning': 'rgb(var(--c-warning) / <alpha-value>)',
        'sc-danger': 'rgb(var(--c-danger) / <alpha-value>)',
        'sc-info': 'rgb(var(--c-info) / <alpha-value>)',
        'sc-critical': 'rgb(var(--c-critical) / <alpha-value>)',
        'sc-high': 'rgb(var(--c-high) / <alpha-value>)',
        'sc-medium': 'rgb(var(--c-medium) / <alpha-value>)',
        'sc-low': 'rgb(var(--c-low) / <alpha-value>)',
      },
      fontFamily: {
        sans: ['"Be Vietnam Pro"', '"Noto Sans"', 'Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Roboto Mono"', 'monospace'],
      },
      fontSize: {
        'xs': ['11px', '16px'],
        'sm': ['13px', '20px'],
        'base': ['14px', '22px'],
        'lg': ['16px', '24px'],
        'xl': ['20px', '28px'],
        '2xl': ['24px', '32px'],
        '3xl': ['32px', '40px'],
        'kpi': ['34px', '40px'],
      },
      spacing: {
        '1': '4px', '2': '8px', '3': '12px', '4': '16px', '5': '20px',
        '6': '24px', '8': '32px', '10': '40px', '12': '48px', '16': '64px',
        '18': '72px',
      },
      borderRadius: {
        'sm': '5px', 'md': '7px', 'lg': '10px', 'xl': '14px', '2xl': '18px',
      },
      boxShadow: {
        'sc-xs': '0 1px 2px 0 rgba(20, 30, 40, 0.06)',
        'sc-sm': '0 1px 3px 0 rgba(20, 30, 40, 0.08), 0 1px 2px -1px rgba(20, 30, 40, 0.05)',
        'sc-md': '0 6px 16px -4px rgba(20, 30, 40, 0.12), 0 2px 6px -2px rgba(20, 30, 40, 0.07)',
        'sc-lg': '0 16px 32px -8px rgba(20, 30, 40, 0.16), 0 6px 14px -6px rgba(20, 30, 40, 0.09)',
        'sc-xl': '0 28px 56px -14px rgba(20, 30, 40, 0.24)',
        'sc-focus': '0 0 0 3px rgba(11, 116, 104, 0.22)',
        'sc-glow': '0 0 0 1px rgba(11, 116, 104, 0.25), 0 8px 24px -8px rgba(11, 116, 104, 0.35)',
      },
      transitionTimingFunction: {
        'sc': 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      keyframes: {
        'sc-fade-up': {
          '0%':   { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'sc-fade-in': {
          '0%':   { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'sc-scale-in': {
          '0%':   { opacity: '0', transform: 'scale(0.97)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        'sc-pulse-ring': {
          '0%':   { transform: 'scale(0.8)', opacity: '0.55' },
          '70%':  { transform: 'scale(2.2)', opacity: '0' },
          '100%': { transform: 'scale(2.2)', opacity: '0' },
        },
        'sc-shimmer': {
          '0%':   { backgroundPosition: '-360px 0' },
          '100%': { backgroundPosition: '360px 0' },
        },
      },
      animation: {
        'sc-fade-up': 'sc-fade-up 0.5s cubic-bezier(0.22, 1, 0.36, 1) both',
        'sc-fade-in': 'sc-fade-in 0.4s ease both',
        'sc-scale-in': 'sc-scale-in 0.22s cubic-bezier(0.22, 1, 0.36, 1) both',
        'sc-pulse-ring': 'sc-pulse-ring 2s cubic-bezier(0.22, 1, 0.36, 1) infinite',
        'sc-shimmer': 'sc-shimmer 1.4s linear infinite',
      },
    },
  },
  plugins: [],
}
