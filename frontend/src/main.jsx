import './foundations.css';
import { applyTheme, readTheme } from './theme.js';
import React from 'react';
import ReactDOM from 'react-dom/client';
import { getCurrentWindow } from '@tauri-apps/api/window';

applyTheme(readTheme());
window.addEventListener('storage', event => {
  if (event.key === 'streamxr.theme' || event.key === null) applyTheme(readTheme());
});
const root = ReactDOM.createRoot(document.getElementById('root'));
const observer = window.__TAURI_INTERNALS__ && getCurrentWindow().label === 'work-observer';
const dashboard = window.__TAURI_INTERNALS__ && (getCurrentWindow().label === 'learning-dashboard' || new URLSearchParams(location.search).get('view') === 'learning-dashboard');
const entry = dashboard ? import('./LearningDashboard.jsx') : observer ? import('./WorkObserver.jsx') : import('./App.jsx');
entry.then(({ default: View }) => root.render(<View />));
