"""Server-only Zion ZAI transport. Semantic plan validation belongs to the caller."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time


PROJECT_ID = 'KrABb5MLBxL'
AGENT_ID = 'y0sdr8mb5'
INPUT_KEY = 'nbrv7ijj7'
MODEL = 'azure/gpt-4.1-nano'


class ZionError(RuntimeError):
    """A sanitized provider failure safe to return to the local console."""


def cli_prefix():
    """Execute npx directly through Node on Windows, never cmd with user data."""
    if os.name != 'nt' and os.environ.get('ZION_WINDOWS_NODE'):
        node = os.environ['ZION_WINDOWS_NODE']
        entry = os.environ.get('ZION_WINDOWS_NPX')
        if not entry or not Path(node).is_file():
            raise ZionError('Set valid ZION_WINDOWS_NODE and ZION_WINDOWS_NPX for Windows Zion interop.')
        return [node, entry, '-y', 'zion-mcp@2.8.3']
    npx = shutil.which('npx.cmd' if os.name == 'nt' else 'npx')
    if not npx:
        raise ZionError('Zion requires Node.js and npx on the server.')
    if os.name != 'nt':
        return [npx, '-y', 'zion-mcp@2.8.3']
    node = shutil.which('node.exe')
    entry = Path(npx).parent / 'node_modules' / 'npm' / 'bin' / 'npx-cli.js'
    if not node or not entry.is_file():
        raise ZionError('Cannot locate the server-side npx Node entry point.')
    return [node, str(entry), '-y', 'zion-mcp@2.8.3']


class ZionInterpreter:
    def __init__(self, *, project_id=PROJECT_ID, agent_id=AGENT_ID,
                 input_key=INPUT_KEY, timeout=55, poll_interval=1,
                 graphql=None, clock=time.monotonic, sleep=time.sleep):
        for value in (project_id, agent_id, input_key):
            if not re.fullmatch(r'[A-Za-z0-9_-]+', value):
                raise ValueError('Invalid Zion identifier')
        if timeout <= 0 or poll_interval <= 0:
            raise ValueError('Timeout and polling interval must be positive')
        self.project_id, self.agent_id, self.input_key = project_id, agent_id, input_key
        self.timeout, self.poll_interval = timeout, poll_interval
        self._graphql = graphql or self._cli_graphql
        self._clock, self._sleep = clock, sleep

    @property
    def metadata(self):
        return {'provider': 'zion', 'transport': 'zion-cli-runtime-graphql',
                'project_id': self.project_id, 'agent_id': self.agent_id, 'model': MODEL}

    def _cli_graphql(self, query, variables, timeout):
        env = dict(os.environ, MCP_LOG_FILE='off', MCP_LOG_LEVEL='error',
                   MCP_AUTO_UPGRADE='0', MCP_LOG_GQL='0')
        if os.name != 'nt' and env.get('ZION_WINDOWS_NODE'):
            # WSL only forwards named variables into Windows interop processes.
            forwarded = env.get('WSLENV', '').split(':')
            forwarded += ['MCP_LOG_FILE', 'MCP_LOG_LEVEL', 'MCP_AUTO_UPGRADE', 'MCP_LOG_GQL']
            env['WSLENV'] = ':'.join(dict.fromkeys(filter(None, forwarded)))
        command = cli_prefix() + ['runtime', 'graphql', '--projectExId', self.project_id,
                                 '--query', query, '--variables', json.dumps(variables, ensure_ascii=False)]
        try:
            result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                    timeout=timeout, env=env, shell=False,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            raise ZionError('Zion request timed out.') from None
        except OSError:
            raise ZionError('Zion runtime could not start.') from None
        if result.returncode:
            raise ZionError('Zion runtime failed; check server-side Zion login and connectivity.')
        try:
            data = json.loads(result.stdout)
        except (ValueError, TypeError):
            raise ZionError('Zion returned an invalid transport response.') from None
        if not isinstance(data, dict) or data.get('error') or data.get('errors'):
            raise ZionError('Zion rejected the runtime request; check backend deployment and login.')
        result_data = data.get('data', data)
        if not isinstance(result_data, dict):
            raise ZionError('Zion returned an invalid transport response.')
        return result_data

    def interpret(self, payload):
        """Return the model's JSON object; never execute its proposed operations."""
        if not isinstance(payload, dict):
            raise ValueError('Interpreter payload must be an object')
        request = json.dumps(payload, ensure_ascii=False, allow_nan=False)
        if len(request) > 32000:
            raise ValueError('Interpreter context is too large')
        deadline = self._clock() + self.timeout
        operation = 'fz_zai_' + self.agent_id.replace('-', '_')
        query = f'mutation($request:String){{{operation}({self.input_key}:$request)}}'
        started = self._graphql(query, {'request': request}, max(.01, deadline - self._clock()))
        conversation = started.get(operation)
        if isinstance(conversation, bool) or not isinstance(conversation, (int, str)) or not str(conversation).isdigit():
            raise ZionError('Zion did not start a conversation.')
        poll = ('query($id:Long!){fz_zai_conversation_result(conversationId:$id)'
                '{conversationId status data}}')
        while self._clock() < deadline:
            remaining = deadline - self._clock()
            response = self._graphql(poll, {'id': conversation}, max(.01, remaining))
            state = response.get('fz_zai_conversation_result')
            if not isinstance(state, dict):
                raise ZionError('Zion returned an invalid conversation result.')
            status = state.get('status')
            if status == 'COMPLETED':
                raw = state.get('data')
                try:
                    parsed = json.loads(raw) if isinstance(raw, str) else raw
                except ValueError:
                    raise ZionError('Zion did not return valid JSON.') from None
                if not isinstance(parsed, dict):
                    raise ZionError('Zion did not return a JSON object.')
                return parsed
            if status not in ('IN_PROGRESS', 'STREAMING'):
                raise ZionError('Zion model invocation failed.')
            self._sleep(min(self.poll_interval, max(0, deadline - self._clock())))
        raise ZionError('Zion model response timed out.')
