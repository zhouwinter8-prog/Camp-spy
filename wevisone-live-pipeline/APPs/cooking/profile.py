"""Confirmed, bounded kitchen preferences, independent of any active meal.

Callers must obtain explicit user confirmation before calling update or forget.
Only current facts are retained; there is no preference-value history.
"""

import json
import re
import sqlite3
import threading
import time


KEYS = frozenset({'burners', 'default_servings', 'disliked_ingredients', 'preferred_deadline'})


class ProfileRevisionConflict(ValueError):
    """A confirmed change was based on an out-of-date profile."""

    def __init__(self, expected_revision, current_revision):
        self.expected_revision = expected_revision
        self.current_revision = current_revision
        super().__init__(f'厨房档案版本已更新：当前{current_revision}，请求{expected_revision}。请刷新后重新确认。')


def _text(value, name, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{name}必须为1到{limit}字符的文字。')


def _revision(value):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError('expected_revision必须为非负整数。')


def _key(key):
    if not isinstance(key, str) or key not in KEYS:
        raise ValueError('不支持的厨房档案字段。')


def _changes(changes):
    if not isinstance(changes, dict) or not changes:
        raise ValueError('changes必须为非空字典。')
    for key, value in changes.items():
        _key(key)
        if key in ('burners', 'default_servings'):
            upper = 4 if key == 'burners' else 12
            if type(value) is not int or not 1 <= value <= upper:
                raise ValueError(f'{key}必须为1到{upper}的整数。')
        elif key == 'preferred_deadline':
            if not isinstance(value, str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', value):
                raise ValueError('preferred_deadline必须为HH:MM格式的有效时间。')
        else:
            if not isinstance(value, list) or len(value) > 10:
                raise ValueError('disliked_ingredients必须为最多10项的列表。')
            for ingredient in value:
                _text(ingredient, '食材', 30)
            if len(set(value)) != len(value):
                raise ValueError('disliked_ingredients不能包含重复食材。')


class ProfileStore:
    """SQLite persistence with atomic optimistic revisions across connections."""

    def __init__(self, db_path, clock=time.time):
        self.clock = clock
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None, timeout=10)
        self.db.execute('PRAGMA busy_timeout=10000')
        self.db.execute('PRAGMA secure_delete=ON')
        self.db.execute('''CREATE TABLE IF NOT EXISTS kitchen_profile (
            id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL)''')
        initial = dict(revision=0, values={}, facts=[], updated_at=None)
        self.db.execute('INSERT OR IGNORE INTO kitchen_profile VALUES (1, ?)', (json.dumps(initial),))

    def close(self):
        with self.lock:
            self.db.close()

    def _read(self):
        return json.loads(self.db.execute('SELECT state FROM kitchen_profile WHERE id=1').fetchone()[0])

    def snapshot(self):
        with self.lock:
            return self._read()

    def update(self, changes, source_text, source='text', expected_revision=None):
        """Persist already-confirmed changes; reject the entire batch if invalid."""
        # Detach mutable input before validation and transaction processing.
        if not isinstance(changes, dict):
            raise ValueError('changes必须为非空字典。')
        changes = {key: list(value) if isinstance(value, list) else value for key, value in changes.items()}
        _changes(changes)
        _text(source_text, 'source_text', 1000)
        _text(source, 'source', 80)
        _revision(expected_revision)
        return self._mutate(changes, (), source_text, source, expected_revision)

    def forget(self, keys, source_text, expected_revision=None):
        """Delete confirmed facts and their evidence, without retaining old values."""
        if not isinstance(keys, list) or not keys:
            raise ValueError('keys必须为非空列表。')
        keys = list(keys)
        for key in keys:
            _key(key)
        if len(set(keys)) != len(keys):
            raise ValueError('keys不能包含重复字段。')
        _text(source_text, 'source_text', 1000)
        _revision(expected_revision)
        return self._mutate({}, keys, source_text, 'text', expected_revision)

    def _mutate(self, changes, forgotten, source_text, source, expected_revision):
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                state = self._read()
                if expected_revision is not None and expected_revision != state['revision']:
                    raise ProfileRevisionConflict(expected_revision, state['revision'])
                now = self.clock()
                facts = {fact['key']: fact for fact in state['facts']}
                for key in forgotten:
                    facts.pop(key, None)
                for key, value in changes.items():
                    facts[key] = dict(key=key, value=value, source_text=source_text,
                                      source=source, confirmed_at=now)
                ordered_facts = [facts[key] for key in sorted(facts)]
                state = dict(revision=state['revision'] + 1,
                             values={fact['key']: fact['value'] for fact in ordered_facts},
                             facts=ordered_facts, updated_at=now)
                self.db.execute('UPDATE kitchen_profile SET state=? WHERE id=1',
                                (json.dumps(state, ensure_ascii=False),))
                self.db.commit()
                # Return detached data, including independent facts/values lists.
                return json.loads(json.dumps(state, ensure_ascii=False))
            except Exception:
                self.db.rollback()
                raise
