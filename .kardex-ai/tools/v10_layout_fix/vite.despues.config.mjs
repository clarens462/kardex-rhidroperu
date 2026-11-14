// DEV_LAYOUT: construye y sirve el frontend (despues) de D:/KardexFixLayout sin escribir en el worktree ni en node_modules. Solo localhost.
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const root = 'D:/KardexFixLayout/frontend';
export default async ({ command }) => ({ root, cacheDir: 'D:/KardexDevLayout/run/vite-cache-despues',
  plugins: command === 'build' ? [(await import(pathToFileURL(path.join(root, 'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default()] : [],
  build: { outDir: 'D:/KardexDevLayout/frontend-dist-despues', emptyOutDir: true },
  preview: { host: '127.0.0.1', port: 5352, strictPort: true, proxy: { '/api': { target: 'http://127.0.0.1:8181', changeOrigin: true } } } });
