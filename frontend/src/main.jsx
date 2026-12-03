import React from 'react';
import ReactDOM from 'react-dom/client';
import { getCurrentWindow } from '@tauri-apps/api/window';

const root = ReactDOM.createRoot(document.getElementById('root'));
const observer = window.__TAURI_INTERNALS__ && getCurrentWindow().label === 'work-observer';
const entry = observer ? import('./WorkObserver.jsx') : import('./App.jsx');
entry.then(({ default: View }) => root.render(<View />));
