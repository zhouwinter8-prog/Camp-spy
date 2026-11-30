"""Persistent, source-backed name/category knowledge, separate from locations."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time
import unicodedata


def key(text):
    return ' '.join(unicodedata.normalize('NFKC', text).casefold().split())


def matches_name(observed, name):
    observed, name = key(observed), key(name)
    if len(name) < 2:
        return False
    if observed == name:
        return True
    # Chinese spelling must match a whole Chinese run. Latin OCR fragments may
    # surround it; another Chinese name or a spelling correction cannot match.
    if re.fullmatch(r'[\u4e00-\u9fff]+', name):
        return name in re.findall(r'[\u4e00-\u9fff]+', observed)
    return bool(re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', observed))


class CategoryMemory:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS categories(name TEXT,category TEXT,source TEXT,learned REAL,PRIMARY KEY(name,category))')

    def remember(self, name, category, source):
        name = key(name)
        if len(name) < 2 or not category or category == '未知' or not source:
            return False
        with closing(sqlite3.connect(self.path)) as db, db:
            if db.execute('SELECT 1 FROM categories WHERE name=? AND category=?', (name, category)).fetchone():
                return False
            db.execute('INSERT INTO categories VALUES(?,?,?,?)', (name, category, json.dumps(source, ensure_ascii=False), time.time()))
        return True

    def lookup(self, text):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute('SELECT name,category,source FROM categories').fetchall()
        matches = [r for r in rows if matches_name(text, r[0])]
        # Conflicting knowledge or multiple named shops need fresh understanding.
        if not matches or len({r[0] for r in matches}) != 1 or len({r[1] for r in matches}) != 1:
            return None
        name, category, source = matches[0]
        return dict(name=name, category=category, source=json.loads(source))
