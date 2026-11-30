import { createHash } from 'node:crypto';

const eligible = risk => risk?.stage === 'confirm'
  && risk.temporal === 'ongoing'
  && risk.immediate === true;

function safeEndpoint(value) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (url.protocol === 'https:') return url;
  if (url.protocol !== 'http:' || !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)) return null;
  return url;
}

export function createCrisisNotifier({
  enabled = false,
  userOptIn = false,
  recipientConsent = false,
  endpoint = '',
  apiKey = '',
  fetchImpl = fetch,
  timeoutMs = 2500
} = {}) {
  const url = safeEndpoint(endpoint);
  const ready = enabled && userOptIn && recipientConsent && !!apiKey && !!url;
  const status = {
    configured: !!url && !!apiKey,
    enabled: ready,
    mode: ready ? 'enabled' : enabled ? 'needs-configuration-or-consent' : 'off'
  };

  async function notify(risk, { idempotencyId = '' } = {}) {
    if (!eligible(risk)) return { status: 'not-eligible' };
    if (!ready) return { status: 'off' };
    const idempotencyKey = createHash('sha256').update(`bramble-crisis-v1:${idempotencyId}`).digest('hex');
    try {
      const response = await fetchImpl(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-API-Key': apiKey,
          'Idempotency-Key': idempotencyKey
        },
        body: JSON.stringify({ severity: 'P1', subject: 'companion-user', policy_id: 'default' }),
        signal: AbortSignal.timeout(timeoutMs)
      });
      if (!response.ok) return { status: 'failed' };
      let result = {};
      try { result = await response.json(); } catch { return { status: 'failed' }; }
      return result.created === false
        ? { status: 'deduplicated' }
        : { status: 'accepted' };
    } catch {
      return { status: 'failed' };
    }
  }

  return { status, notify };
}
