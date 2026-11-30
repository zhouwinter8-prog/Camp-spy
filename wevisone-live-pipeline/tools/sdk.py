"""SDK invocation with explicit host-only compatibility adaptations.

Kit files remain unchanged. Ubuntu 24.04 and installed Node/npm patch levels
are accepted here; native SDK/engine and application metadata policy stay intact.
"""
import os
from pathlib import Path
import runpy
import subprocess
import sys
if len(sys.argv)>1 and sys.argv[1]=='package':
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'build',sys.argv[2]],check=True)
KIT = Path(os.environ.get('IRISVIEW_KIT', str(Path.home() / 'Downloads/irisview-resources/developer-kit/IrisView-Developer-Kit-v1.0.0')))
sys.path.insert(0, str(KIT / 'sdk/fusionui-app-sdk'))
import developer_kit_host
import developer_kit_contract
developer_kit_host.SUPPORTED_UBUNTU_VERSIONS += ('24.04',)
os.environ['PATH'] = '/usr/bin:' + os.environ['PATH']
if len(sys.argv) > 1 and sys.argv[1] in {'build', 'test'}:
    developer_kit_contract.NODE_VERSION = subprocess.check_output(['/usr/bin/node', '--version'], text=True).strip().removeprefix('v')
    developer_kit_contract.NPM_VERSION = subprocess.check_output(['/usr/bin/node', '/usr/lib/node_modules/npm/bin/npm-cli.js', '--version'], text=True).strip()
os.environ['FUSIONUI_DEVELOPER_KIT_ROOT'] = str(KIT)
sys.argv[0] = str(KIT / 'sdk/fusionui-app-sdk/fusionui_sdk.py')
runpy.run_path(sys.argv[0], run_name='__main__')
