// 路演静态页服务：只暴露 roadshow 相关页面，端口与 deck 内写死的 8765 保持一致。
// 用法：node roadshow-serve.mjs
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = dirname(fileURLToPath(import.meta.url));
const port = Number(process.env.ROADSHOW_PORT || 8765);

const routes = {
  '/': ['roadshow-deck.html', 'text/html; charset=utf-8'],
  '/roadshow-deck.html': ['roadshow-deck.html', 'text/html; charset=utf-8'],
  '/roadshow-demo.html': ['roadshow-demo.html', 'text/html; charset=utf-8'],
  '/roadshow-demo.svg': ['roadshow-demo.svg', 'image/svg+xml; charset=utf-8'],
};

const server = createServer((req, res) => {
  const pathname = decodeURIComponent(new URL(req.url, `http://127.0.0.1:${port}`).pathname);
  const entry = routes[pathname];
  if (!entry || !['GET', 'HEAD'].includes(req.method)) {
    res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
    return res.end('not found');
  }
  try {
    const body = readFileSync(join(root, entry[0]));
    res.writeHead(200, { 'Content-Type': entry[1], 'Cache-Control': 'no-store' });
    res.end(req.method === 'HEAD' ? undefined : body);
  } catch {
    res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('read failed');
  }
});

server.listen(port, '127.0.0.1', () => console.log(`Roadshow pages: http://127.0.0.1:${port}/roadshow-deck.html`));
