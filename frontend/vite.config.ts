import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'node:path';
import fs from 'node:fs';

function evalsPlugin() {
  return {
    name: 'serve-evals-json',
    configureServer(server: {
      middlewares: {
        use: (
          path: string,
          fn: (req: unknown, res: { setHeader: (k: string, v: string) => void; end: (s: string) => void }) => void
        ) => void;
      };
    }) {
      server.middlewares.use('/api/evals', (_req, res) => {
        const evalsDir = path.resolve(import.meta.dirname, '..', 'evals');
        const readJson = (f: string) => {
          const p = path.join(evalsDir, f);
          return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf-8')) : null;
        };
        const readCsv = (f: string) => {
          const p = path.join(evalsDir, f);
          if (!fs.existsSync(p)) return [];
          const lines = fs.readFileSync(p, 'utf-8').trim().split(/\r?\n/);
          if (lines.length < 2) return [];
          const headers = lines[0].split(',').map((h: string) => h.replace(/^"|"$/g, '').trim());
          return lines.slice(1).map((line: string) => {
            const vals: string[] = [];
            let cur = '';
            let q = false;
            for (const ch of line) {
              if (ch === '"') q = !q;
              else if (ch === ',' && !q) {
                vals.push(cur);
                cur = '';
              } else cur += ch;
            }
            vals.push(cur);
            const obj: Record<string, string> = {};
            headers.forEach((h: string, i: number) => {
              obj[h] = (vals[i] || '').replace(/^"|"$/g, '');
            });
            return obj;
          });
        };
        res.setHeader('Content-Type', 'application/json');
        res.end(
          JSON.stringify({
            task1: { summary: readJson('task1_eval_summary.json'), rows: readCsv('task1_eval_results.csv') },
            task2: { summary: readJson('task2_eval_summary.json'), rows: readCsv('task2_eval_results.csv') },
            task3: { summary: readJson('task3_eval_summary.json'), rows: readCsv('task3_eval_results.csv') },
          })
        );
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), evalsPlugin()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, 'src'),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 3000,
  },
});
