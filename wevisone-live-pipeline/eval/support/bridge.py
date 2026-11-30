"""Passive live evidence collection; production bridge has no eval dependency."""
import os,runpy
if os.environ.get('REPLAY_TRACE'):
    from eval.replay import install
    install(os.environ['REPLAY_TRACE'])
runpy.run_module('assistant.input.server',run_name='__main__')
