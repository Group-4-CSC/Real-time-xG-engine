"""Fetch only the selected Open Data files and verify them against pinned Git blobs."""
import argparse
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

PIN = '4b73468fc5b0f1950f9f66fada70ad3a4f9327cb'
DEVELOPMENT = (27, 1)
HOLDOUT = (90,)


def fetch(checkout, output):
    tree = subprocess.check_output(['git', '-C', str(checkout), 'ls-tree', '-r', PIN, 'data'], text=True)
    blobs = {}
    for line in tree.splitlines():
        metadata, name = line.split('\t', 1)
        blobs[name] = metadata.split()[2]

    def grab(name):
        path = output / name
        def verify(content):
            header = f'blob {len(content)}\0'.encode()
            return hashlib.sha1(header + content).hexdigest() == blobs[name]
        if path.is_file() and verify(path.read_bytes()):
            return path
        url = f'https://raw.githubusercontent.com/statsbomb/open-data/{PIN}/{name}'
        for attempt in range(3):
            try:
                with urlopen(url, timeout=30) as response:
                    content = response.read()
                break
            except OSError:
                if attempt == 2:
                    raise
        if not verify(content):
            raise ValueError(f'Git blob mismatch: {name}')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    ids = set()
    for season in (*DEVELOPMENT, *HOLDOUT):
        index = grab(f'data/matches/11/{season}.json')
        ids.update(match['match_id'] for match in json.loads(index.read_bytes()))
    with ThreadPoolExecutor(max_workers=12) as pool:
        for _ in pool.map(grab, sorted(f'data/events/{match}.json' for match in ids)):
            pass
    print(f'Verified {len(ids)} event files and three match indexes at {PIN}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('statsbomb_git_checkout', type=Path)
    parser.add_argument('data_destination', type=Path)
    args = parser.parse_args()
    fetch(args.statsbomb_git_checkout, args.data_destination)
