"""Incremental schema changes in the existing unified SQLite database."""
import json
import time


def init(memory):
    with memory.lock:
        memory.db.executescript('''
            CREATE TABLE IF NOT EXISTS agent_state(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS agent_suggestions(
                entity_id INTEGER,profile_key TEXT,value TEXT,created REAL,
                PRIMARY KEY(entity_id,profile_key,value));
            CREATE TABLE IF NOT EXISTS agent_notifications(
                intent INTEGER,name TEXT,category TEXT,stage TEXT,
                PRIMARY KEY(intent,name,category,stage));
        ''')
        migrate(memory, 'intents', [('priority', 'INTEGER DEFAULT 0'),
                                    ('paused', 'INTEGER DEFAULT 0')])
        migrate(memory, 'dialogue', [('request_id', 'INTEGER'), ('source', 'TEXT')])
        memory.db.commit()


def migrate(memory, table, fields):
    columns = {row['name'] for row in memory.rows('PRAGMA table_info(' + table + ')')}
    for name, definition in fields:
        if name not in columns:
            memory.db.execute('ALTER TABLE ' + table + ' ADD COLUMN ' + name + ' ' + definition)


def get(memory, key, default=None):
    rows = memory.rows('SELECT value FROM agent_state WHERE key=?', (key,))
    return json.loads(rows[0]['value']) if rows else default


def put(memory, key, value):
    memory.db.execute('INSERT OR REPLACE INTO agent_state VALUES(?,?)',
                      (key, json.dumps(value, ensure_ascii=False)))
    memory.db.commit()


def say(memory, request_id, source, role, text, evidence=None):
    memory.db.execute('''INSERT INTO dialogue(session,at,role,text,evidence,request_id,source)
                         VALUES(?,?,?,?,?,?,?)''',
                      (memory.session_id, time.time(), role, text,
                       json.dumps(evidence or [], ensure_ascii=False), request_id, source))
    memory.db.commit()
