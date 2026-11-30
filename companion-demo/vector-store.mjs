import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { randomUUID } from 'node:crypto';

export function createVectorStore(dataRoot, { python = process.env.VECTOR_PYTHON || 'python', worker = fileURLToPath(new URL('./scripts/vector-worker.py', import.meta.url)) } = {}) {
  let child, ready = false, loading = false, error = '', buffer = '', indexed = 0, closed = false;
  const pending = new Map();
  const installed = () => existsSync(new URL('./vendor/vector/fastembed', import.meta.url)) && existsSync(new URL('./models/memory-embedding/manifest.json', import.meta.url));
  function start() {
    if (child || closed || !installed() || process.env.MEMORY_VECTOR_ENABLED === 'false') return;
    loading = true; error = ''; buffer = '';
    child = spawn(python, ['-u', worker, dataRoot + '/vectors'], { windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
    const proc = child;
    const boot = setTimeout(() => { if (!ready) { error = '向量模型加载超时'; proc.kill(); } }, 90000);
    proc.stdout.setEncoding('utf8');
    proc.stdout.on('data', chunk => {
      buffer += chunk; let end;
      while ((end = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0,end); buffer = buffer.slice(end+1);
        let event; try { event = JSON.parse(line); } catch { continue; }
        if (event.event === 'ready') { ready = true; loading = false; indexed = event.indexed; clearTimeout(boot); }
        if (event.event === 'startup-error') { error = event.error; loading = false; clearTimeout(boot); }
        const task = pending.get(event.id);
        if (task) { pending.delete(event.id); clearTimeout(task.timer); if (event.indexed !== undefined) indexed = event.indexed; event.error ? task.reject(new Error(event.error)) : task.resolve(event); }
      }
    });
    proc.stderr.on('data', () => {});
    proc.stdin.on('error', () => {});
    proc.on('error', () => { error = '无法启动 Python 向量服务'; });
    proc.on('close', () => {
      if (child !== proc) return;
      clearTimeout(boot); child = null; ready = loading = false;
      for (const task of pending.values()) { clearTimeout(task.timer); task.reject(new Error('本地向量服务已停止')); } pending.clear();
    });
  }
  function request(op, payload, timeout = 20000) {
    if (!ready || !child) return Promise.reject(new Error('向量服务尚未就绪'));
    if (pending.size >= 12) return Promise.reject(new Error('向量服务繁忙'));
    return new Promise((resolve,reject) => {
      const id = randomUUID();
      const timer = setTimeout(() => { pending.delete(id); reject(new Error('向量请求超时')); },timeout);
      pending.set(id,{resolve,reject,timer});
      child.stdin.write(JSON.stringify({id,op,...payload})+'\n', e => { if(e) {clearTimeout(timer);pending.delete(id);reject(new Error('向量进程通信失败'));} });
    });
  }
  return { start,
    status: () => ({ ready, loading, installed: installed(), enabled: process.env.MEMORY_VECTOR_ENABLED !== 'false', error, indexed, model: 'BAAI/bge-small-zh-v1.5', dimensions: 512, database: 'Qdrant Local', local: true }),
    sync: documents => request('sync', {documents}, 120000),
    search: query => request('search', {query}, 6000),
    close() { closed = true; child?.kill(); }
  };
}
