// Read-only upstream source inspection. Not application dependencies.
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
const revision = '01b59e861df723b50f4dc1e5585c5d2c15df884b';
const paths = [
  ...['ContentCreation', 'DailyManagement', 'EmotionAnalysis', 'HealthManagement', 'KnowledgeLearning', 'LeisureInteraction', 'SelfExploration', 'Share', 'SocialConnection', 'ThinkingTraining'].map(p => `frontend/src/pages/${p}/index.jsx`),
  ...['chatService', 'emotionDiaryService', 'emotionService', 'momentService', 'shareService', 'todoService', 'proactiveService'].map(p => `backend/src/services/${p}.js`),
  'backend/src/controllers/emotionAnalysisController.js', 'backend/src/routes/index.js', 'backend/src/models/emotionDiaryModel.js', 'backend/src/config/database.js',
  'frontend/src/pages/Chat/index.jsx', 'frontend/src/services/achievementService.js'
];
for (let i = 0; i < paths.length; i += 4) {
  const batch = await Promise.allSettled(paths.slice(i, i + 4).map(async path => {
    const r = await fetch(`https://api.github.com/repos/harvest0623/EmoSoul-Companion/contents/${path}?ref=${revision}`, { signal: AbortSignal.timeout(20000) });
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    const d = await r.json();
    let source = Buffer.from(d.content, 'base64').toString();
    source = source.replace(/sk-[A-Za-z0-9_-]+/g, '[REDACTED]');
    const dest = new URL('./.audit-emosoul/' + path, import.meta.url);
    await mkdir(dirname(fileURLToPath(dest)), { recursive: true });
    await writeFile(dest, source);
    return { path, lines: source.split('\n').length };
  }));
  for (const result of batch) console.log(JSON.stringify(result.status === 'fulfilled' ? result.value : { error: result.reason.message }));
}
