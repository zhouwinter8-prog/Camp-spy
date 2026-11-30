"""Read-only billing in a fresh process/event loop, avoiding Modal client loop reuse."""
import argparse
import asyncio
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from assistant.cloud.budget import billing

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--app',required=True)
    parser.add_argument('--out',required=True)
    args=parser.parse_args()
    asyncio.run(asyncio.wait_for(billing(Path(args.out).parent,args.app,Path(args.out).name),45))
