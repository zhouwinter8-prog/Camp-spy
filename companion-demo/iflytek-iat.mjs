import { createHmac } from 'node:crypto';
import { WebSocket } from 'ws';

const HOST = 'iat-api.xfyun.cn';
const ENDPOINT = `wss://${HOST}/v2/iat`;

export function buildIflytekIatUrl({ apiKey, apiSecret, now = new Date() }) {
  if (!apiKey || !apiSecret) throw new Error('讯飞语音听写凭据未配置。');
  const date = now.toUTCString();
  const signatureOrigin = `host: ${HOST}\ndate: ${date}\nGET /v2/iat HTTP/1.1`;
  const signature = createHmac('sha256', apiSecret).update(signatureOrigin).digest('base64');
  const authorizationOrigin = `api_key="${apiKey}", algorithm="hmac-sha256", headers="host date request-line", signature="${signature}"`;
  const params = new URLSearchParams({
    authorization: Buffer.from(authorizationOrigin).toString('base64'),
    date,
    host: HOST,
  });
  return `${ENDPOINT}?${params.toString()}`;
}

function decodeResult(message) {
  const payload = JSON.parse(message);
  if (payload.code !== 0) throw new Error(`讯飞语音识别错误（${payload.code}）`);
  const pieces = payload.data?.result?.ws || [];
  return pieces.flatMap(piece => piece.cw || []).map(candidate => candidate.w || '').join('');
}

export function transcribeIflytekPcm(audio, { appId, apiKey, apiSecret, timeoutMs = 18000, WebSocketImpl = WebSocket } = {}) {
  if (!appId || !apiKey || !apiSecret) return Promise.reject(new Error('请在后端配置 IFLYTEK_APP_ID、IFLYTEK_API_KEY 和 IFLYTEK_API_SECRET。'));
  if (!Buffer.isBuffer(audio) || audio.length < 1600 || audio.length > 16_000 * 60 * 2) return Promise.reject(new Error('讯飞语音段需为 0.05 到 60 秒的 PCM 音频。'));
  if (audio.length % 2 !== 0) return Promise.reject(new Error('讯飞语音段 PCM 字节数无效。'));

  return new Promise((resolve, reject) => {
    let socket;
    let settled = false;
    const segments = new Map();
    const deadline = setTimeout(() => finish(new Error('讯飞语音识别超时，请重试。')), timeoutMs);
    const finish = (error, result) => {
      if (settled) return;
      settled = true;
      clearTimeout(deadline);
      if (socket && socket.readyState < WebSocketImpl.CLOSING) socket.close();
      error ? reject(error) : resolve({ text: result.slice(0, 4000), emotion: null, provider: 'iflytek' });
    };
    try { socket = new WebSocketImpl(buildIflytekIatUrl({ apiKey, apiSecret })); }
    catch { finish(new Error('无法建立讯飞语音识别连接。')); return; }
    socket.on('open', () => {
      const chunkBytes = 1280; // 40 ms, 16 kHz mono PCM16
      const chunks = [];
      for (let offset = 0; offset < audio.length; offset += chunkBytes) chunks.push(audio.subarray(offset, Math.min(offset + chunkBytes, audio.length)));
      let index = 0;
      const sendNext = () => {
        if (settled || socket.readyState !== WebSocketImpl.OPEN) return;
        if (index >= chunks.length) {
          socket.send(JSON.stringify({ data: { status: 2, format: 'audio/L16;rate=16000', encoding: 'raw', audio: '' } }));
          return;
        }
        const chunk = chunks[index++];
        const status = index === 1 ? 0 : 1;
        const frame = { data: { status, format: 'audio/L16;rate=16000', encoding: 'raw', audio: chunk.toString('base64') } };
        if (status === 0) frame.common = { app_id: appId };
        if (status === 0) frame.business = { language: 'zh_cn', domain: 'iat', accent: 'mandarin', dwa: 'wpgs', vad_eos: 600 };
        socket.send(JSON.stringify(frame));
        setTimeout(sendNext, 40);
      };
      sendNext();
    });
    socket.on('message', raw => {
      try {
        const payload = JSON.parse(raw.toString());
        if (payload.code !== 0) { finish(new Error(`讯飞语音识别错误（${payload.code}）`)); return; }
        const result = decodeResult(raw.toString());
        const detail = payload.data?.result;
        const sequence = Number.isInteger(detail?.sn) ? detail.sn : segments.size;
        if (detail?.pgs === 'rpl' && Array.isArray(detail.rg)) {
          const [start, end] = detail.rg;
          for (let index = start; index <= end; index++) segments.delete(index);
        }
        segments.set(sequence, result);
        if (payload.data?.status === 2) finish(undefined, [...segments.entries()].sort(([a], [b]) => a - b).map(([, part]) => part).join(''));
      } catch (error) { finish(error instanceof Error ? error : new Error('讯飞识别结果解析失败。')); }
    });
    socket.on('error', () => finish(new Error('讯飞语音识别连接失败，请检查网络和应用配置。')));
    socket.on('close', (code) => { if (!settled) finish(new Error(`讯飞语音识别连接提前关闭（${code}）。`)); });
  });
}
