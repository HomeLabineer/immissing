import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';

// The version is written once, in server/pyproject.toml
const version = readFileSync(new URL('../server/pyproject.toml', import.meta.url), 'utf8').match(/^version = "(.+)"$/m)?.[1] ?? '0.0.0';

export default defineConfig({
  plugins: [tailwindcss(), sveltekit({ adapter: adapter({ fallback: 'index.html' }) })],
  define: { __IMMISSING_VERSION__: JSON.stringify(version) },
  // The licenses of everything in the panel, linked from Settings > About
  build: { license: { fileName: 'licenses.txt' } },
  // `npm run dev:live` talks to a server started with `python -m immissing` on port 8090
  server: { proxy: { '/api': 'http://127.0.0.1:8090' } },
});
