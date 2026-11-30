export const APP_API_PREFIX = '/api/v1';

export function normalizeApiPath(pathname) {
  if (pathname === APP_API_PREFIX) return '/api';
  if (pathname.startsWith(APP_API_PREFIX + '/')) return '/api' + pathname.slice(APP_API_PREFIX.length);
  return pathname;
}

export function isAllowedNativeOrigin(origin, allowedOrigins) {
  return !origin || allowedOrigins.includes(origin);
}

export function appCapabilities({ model, voice, tts, call, memory, settings }) {
  return {
    apiVersion: 'v1',
    accountModel: 'single-user-local',
    chat: { available: !!model.configured, model: model.model },
    voiceInput: { available: !!voice.ready, local: true, engine: voice.engine },
    speechOutput: { available: !!tts.ready, local: true, engine: tts.engine },
    realtimeCall: { available: !!call.installed && !!call.voice, active: !!call.active, engine: call.engine },
    memory: { available: !!memory.enabled, method: memory.method },
    modules: settings.modules
  };
}
