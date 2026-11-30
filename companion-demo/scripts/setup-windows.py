"""Rebuild Windows dependencies at the new path. Does not copy or print secrets."""
import argparse,json,os,pathlib,shutil,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]

def plan(full=False,flavor='cpu'):
    steps=[('node dependencies',['npm','ci'])]
    if full:
        steps += [
            ('Whisper dependencies',[sys.executable,'-m','pip','install','--index-url','https://pypi.org/simple','--target','vendor/voice','-r','scripts/voice-requirements.txt']),
            ('Whisper model',['node','--use-env-proxy','scripts/download-voice.mjs']),
            ('Vector dependencies',[sys.executable,'-m','pip','install','--index-url','https://pypi.org/simple','--target','vendor/vector','-r','scripts/vector-lock.txt']),
            ('Vector model',[sys.executable,'scripts/download-vector-model.py']),
            ('Pipecat',[sys.executable,'scripts/install-pipecat.py']),
            ('ChatTTS runtime',[sys.executable,'scripts/install-chattts.py','--flavor',flavor]),
            ('ChatTTS model',[sys.executable,'scripts/download-chattts.py']),
            ('SenseVoice runtime',[sys.executable,'scripts/install-sensevoice.py']),
            ('SenseVoice model',['node','--use-env-proxy','scripts/download-sensevoice.mjs']),
        ]
    steps.append(('unit tests',['npm','test']))
    if full:
        steps.append(('SenseVoice inference',['node','verify-sensevoice.mjs']))
    return steps

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full',action='store_true',help='Install voice, TTS, vectors and models; requires downloads and disk space')
    parser.add_argument('--flavor',choices=['cpu','cu124'],default='cpu',help='Torch build; cu124 requires a compatible NVIDIA driver')
    parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    if args.dry_run:
        print(json.dumps(plan(args.full,args.flavor),indent=2));return
    if sys.platform!='win32' or sys.version_info[:2]!=(3,12):raise SystemExit('Use Windows and Python 3.12 (py -3.12).')
    node=shutil.which('node');npm=shutil.which('npm.cmd')
    if not node or not npm:raise SystemExit('Install Node.js 24.22.1 LTS including npm, then reopen the terminal.')
    npm_cli=pathlib.Path(npm).parent/'node_modules'/'npm'/'bin'/'npm-cli.js'
    if not npm_cli.exists():raise SystemExit('npm-cli.js not found next to npm.cmd; use a standard Node installation.')
    help_text=subprocess.check_output([node,'--help'],text=True,encoding='utf-8')
    if '--use-env-proxy' not in help_text or '--env-file-if-exists' not in help_text:raise SystemExit('Upgrade to Node.js 24.22.1 or newer supported Node 24 release.')
    version=subprocess.check_output([node,'-p','process.versions.node'],text=True).strip()
    if int(version.split('.')[0])<24:raise SystemExit('Node 24+ required.')
    env_path=ROOT/'.env'
    if not env_path.exists():shutil.copyfile(ROOT/'.env.example',env_path)
    environment=dict(os.environ)
    # Defaults use this machine's Python. Do not persist the previous account's paths.
    for key in ['VOICE_PYTHON','VECTOR_PYTHON','PIPECAT_PYTHON']:environment[key]=sys.executable
    for label,command in plan(args.full,args.flavor):
        print('\n== '+label+' ==',flush=True)
        if command[0]=='npm':command=[node,str(npm_cli),*command[1:]]
        elif command[0]=='node':command=[node,*command[1:]]
        subprocess.run(command,cwd=ROOT,env=environment,check=True)
    print('\nSetup complete. Configure your API key locally in .env, then use start.cmd.')
    print('Full setup excludes optional research datasets and music; see MIGRATION.md.')

if __name__=='__main__':main()
