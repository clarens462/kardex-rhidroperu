// DEV_UI02: construye y sirve el frontend (antes) de D:/KardexFixUI02 sin escribir en el worktree ni en node_modules. Solo localhost.
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const root = 'D:/KardexFixUI02/frontend';
export default async ({ command }) => ({ root, cacheDir: 'D:/KardexDevUI02/run/vite-cache-antes',
  plugins: command === 'build' ? [(await import(pathToFileURL(path.join(root, 'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default()] : [],
  build: { outDir: 'D:/KardexDevUI02/frontend-dist-antes', emptyOutDir: true },
  preview: { host: '127.0.0.1', port: 5341, strictPort: true, proxy: { '/api': { target: 'http://127.0.0.1:8171', changeOrigin: true } } } });
