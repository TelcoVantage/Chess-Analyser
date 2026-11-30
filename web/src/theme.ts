/** Dark mode: follow the system by default, with a manual override that sticks. */

import { type Theme, loadTheme, saveTheme } from './store';

const ORDER: Theme[] = ['system', 'light', 'dark'];
const LABELS: Record<Theme, string> = { system: 'Auto', light: 'Light', dark: 'Dark' };

export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === 'system') {
    root.removeAttribute('data-theme');
  } else {
    root.setAttribute('data-theme', theme);
  }
}

export function nextTheme(theme: Theme): Theme {
  return ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
}

export function themeLabel(theme: Theme): string {
  return LABELS[theme];
}

/** Wire up a button that cycles Auto → Light → Dark. */
export function installThemeToggle(button: HTMLElement | null): void {
  let theme = loadTheme();
  applyTheme(theme);
  if (!button) return;
  const render = (): void => {
    button.textContent = themeLabel(theme);
    button.setAttribute('aria-label', `Colour theme: ${themeLabel(theme)}`);
  };
  render();
  button.addEventListener('click', () => {
    theme = nextTheme(theme);
    saveTheme(theme);
    applyTheme(theme);
    render();
  });
}
