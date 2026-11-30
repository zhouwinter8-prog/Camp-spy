import http from 'node:http';
import { WebSocket, WebSocketServer } from 'ws';

const host = process.env.PIPECAT_BRIDGE_HOST || '0.0.0.0';
const port = Number(process.env.PIPECAT_BRIDGE_PORT || 3016);
const apiPort = Number(process.env.PIPECAT_API_PORT || 8790);
const path = '/api/v1/call/live';
const allowedOrigins = new Set(['http://localhost:3015', 'http://127.0.0.1:3015']);
const server = http.createServer((req, res) => {
  if (req.method === 'GET' && req.url === '/health') {
    res.writeHead(200, { 'content-type': 'application/json', 'cache-control': 'no-store' });
    res.end(JSON.stringify({ ready: true, target: `127.0.0.1:${apiPort}` }));
    return;
  }
  res.writeHead(404);
  res.end();
});
const wss = new WebSocketServer({ noServer: true, maxPayload: 8192 });

// 1005/1006 是 ws 内部保留码，不能作为 close() 的第一个参数发出去；直接透传会抛
// TypeError 并让整个桥接进程退出，之后所有通话都会「连不上」。这里统一转成可发送的码。
function isSendableCloseCode(code) {
  return Number.isInteger(code) && ((code >= 1000 && code <= 1003) || (code >= 1007 && code <= 1014) || (code >= 3000 && code <= 4999));
}

function forwardClose(socket, code, reason) {
  try {
    if (isSendableCloseCode(code)) socket.close(code, reason);
    else socket.close(1000, '通话结束');
  } catch {
    socket.terminate();
  }
}

server.on('upgrade', (req, socket, head) => {
  const url = new URL(req.url, `http://${host}:${port}`);
  const requestHost = String(req.headers.host || '').split(':')[0];
  const validHost = requestHost === 'localhost' || requestHost === '127.0.0.1' || /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[0-1])\.)/.test(requestHost);
  const originAllowed = !req.headers.origin || allowedOrigins.has(req.headers.origin) || /\/\/(localhost|127\.0\.0\.1|192\.168\.|10\.|172\.(1[6-9]|2\d|3[0-1])\.)/.test(req.headers.origin);
  if (url.pathname !== path || !validHost || !originAllowed) {
    socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n');
    return;
  }
  wss.handleUpgrade(req, socket, head, client => wss.emit('connection', client));
});

wss.on('connection', client => {
  const upstream = new WebSocket(`ws://127.0.0.1:${apiPort}${path}`, {
    headers: { Origin: `http://127.0.0.1:${apiPort}` },
    maxPayload: 8192,
  });
  const queued = [];
  let queuedBytes = 0;
  client.on('message', (data, binary) => {
    if (upstream.readyState === WebSocket.OPEN) {
      upstream.send(data, { binary });
      return;
    }
    queuedBytes += data.length;
    if (queuedBytes > 128_000) {
      client.close(1008, '音频缓冲过多');
      upstream.close();
      return;
    }
    queued.push([data, binary]);
  });
  upstream.on('open', () => {
    for (const [data, binary] of queued.splice(0)) upstream.send(data, { binary });
    queuedBytes = 0;
  });
  upstream.on('message', (data, binary) => {
    if (client.readyState === WebSocket.OPEN) client.send(data, { binary });
  });
  upstream.on('close', (code, reason) => {
    if (client.readyState === WebSocket.OPEN) forwardClose(client, code, reason);
  });
  upstream.on('error', () => {
    if (client.readyState === WebSocket.OPEN) client.close(1011, '本机语音服务连接失败');
  });
  client.on('close', () => upstream.close());
  client.on('error', () => upstream.terminate());
});

server.listen(port, host, () => console.log(`Pipecat local WebSocket bridge: http://${host}:${port} -> 127.0.0.1:${apiPort}`));

// 路演现场宁可记录错误也不能让桥接进程整体退出：一旦退出，页面会一直报
// 「无法连接本机 Pipecat WebSocket」。
process.on('uncaughtException', (error) => console.error('[bridge] uncaught exception:', error?.message || error));
process.on('unhandledRejection', (error) => console.error('[bridge] unhandled rejection:', error?.message || error));
