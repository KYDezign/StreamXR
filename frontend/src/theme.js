const key = 'streamxr.theme';

export function readTheme() {
  return localStorage.getItem(key) === 'light' ? 'light' : 'dark';
}

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
}

export function saveTheme(theme) {
  localStorage.setItem(key, theme);
  applyTheme(theme);
  return theme;
}
