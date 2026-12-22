import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import streamUiCatalog from './buildUiCatalog.mjs';

export default defineConfig({
  plugins: [react(), streamUiCatalog()],
  clearScreen: false,
  server: { port: 5173, strictPort: true },
});
