import {fileURLToPath} from 'node:url';
const user=process.env.TRIAL_USER_ID;
if(user && !/^[a-f0-9-]{36}$/.test(user))throw new Error('Invalid trial identity');
process.env.PORT=process.env.TRIAL_USER_PORT||'8791';
process.env.HOST='127.0.0.1';
process.env.COMPANION_DATA_DIR=fileURLToPath(new URL(user?`../.trial/users/${user}/`:'../.trial/data/',import.meta.url));
process.env.COMPANION_MEDIA_DISABLED='true';
process.env.MEMORY_VECTOR_ENABLED='false';
// Trial users must not notify the developer's personal phone.
process.env.CRISIS_ALERT_ENABLED='false';
process.env.PIPECAT_REJECT_BUSY='true';
await import('../server.mjs');
