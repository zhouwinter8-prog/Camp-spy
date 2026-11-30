export function endpoint(base) {
  const url = new URL(base);
  if (!['https:', 'http:'].includes(url.protocol)) throw new Error('API 地址必须使用 HTTP 或 HTTPS');
  return base.replace(/\/+$/, '') + '/chat/completions';
}

// A decoder is retained across chunks so split UTF-8 characters remain intact.
export async function* decodeSSE(body) {
  const decoder = new TextDecoder();
  let buffer = '';
  function parse(line) {
    if (!line.startsWith('data:')) return null;
    const value = line.slice(5).trim();
    if (!value) return null;
    if (value === '[DONE]') return { done: true };
    const data = JSON.parse(value);
    if (data.error) throw new Error('模型流返回错误');
    return { text: data.choices?.[0]?.delta?.content || '', finish: data.choices?.[0]?.finish_reason };
  }
  for await (const bytes of body) {
    buffer += decoder.decode(bytes, { stream: true });
    let cut;
    while ((cut = buffer.indexOf('\n')) >= 0) {
      const item = parse(buffer.slice(0, cut).replace(/\r$/, ''));
      buffer = buffer.slice(cut + 1);
      if (item?.done) return;
      if (item) yield item;
    }
  }
  buffer += decoder.decode();
  if (buffer.trim()) { const item = parse(buffer.trim()); if (item && !item.done) yield item; }
}

export async function* chat({ baseUrl, apiKey, model, messages, signal, maxTokens = 700, temperature = 0.7, thinking }) {
  if (!Number.isFinite(temperature) || temperature < 0 || temperature > 2) throw new Error('无效回复温度');
  const response = await fetch(endpoint(baseUrl), {
    method: 'POST', signal,
    headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, messages, stream: true, max_tokens: maxTokens, temperature, ...(thinking === 'disabled' && new URL(baseUrl).hostname === 'api.deepseek.com' ? { thinking: { type: 'disabled' } } : {}) })
  });
  if (!response.ok) {
    // Do not forward provider bodies: they may contain credential or request details.
    const meanings = { 401: 'API 密钥无效', 402: 'API 余额不足', 403: 'API 无访问权限', 404: '模型或接口地址不存在', 429: '请求过于频繁，请稍后重试' };
    throw new Error(meanings[response.status] || `模型服务错误（HTTP ${response.status}）`);
  }
  if (!response.headers.get('content-type')?.includes('text/event-stream')) throw new Error('模型接口没有返回 SSE 流，请检查兼容协议');
  yield* decodeSSE(response.body);
}
