"""Materialize pinned StatsBomb JSON blobs over HTTPS with a verified gzip cache."""

import gzip
import hashlib
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

from Analytics.fetch_final_xg_data import PIN


class VerifiedCache:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def verify(raw, oid):
        return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == oid

    def download(self, entry):
        path, oid = entry
        target = self.directory / f'{oid}.json.gz'
        if target.exists():
            return
        # Reuse the source cache from the earlier training where present.
        local = self.directory / path
        if local.is_file():
            raw = local.read_bytes()
            if self.verify(raw, oid):
                self.save(target, gzip.compress(raw, compresslevel=1, mtime=0))
                return
        request = Request(f'https://raw.githubusercontent.com/statsbomb/open-data/{PIN}/{path}',
                          headers={'Accept-Encoding': 'gzip'})
        for attempt in range(4):
            try:
                with urlopen(request, timeout=40) as response:
                    content = response.read()
                    zipped = response.headers.get('Content-Encoding') == 'gzip' or content.startswith(b'\x1f\x8b')
                raw = gzip.decompress(content) if zipped else content
                if not self.verify(raw, oid):
                    raise ValueError(f'Git blob checksum mismatch: {path}')
                self.save(target, content if zipped else gzip.compress(raw, compresslevel=1, mtime=0))
                return
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)

    @staticmethod
    def save(target, content):
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as transfer:
            temporary = Path(transfer.name)
            try:
                transfer.write(content)
                transfer.close()
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)

    def prepare(self, entries, workers):
        count = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for count, _ in enumerate(pool.map(self.download, entries), 1):
                if count % 250 == 0:
                    print(f'Cached {count:,} StatsBomb files', flush=True)
        print(f'Cached all {count:,} StatsBomb files', flush=True)

    def read(self, oid):
        raw = gzip.decompress((self.directory / f'{oid}.json.gz').read_bytes())
        if not self.verify(raw, oid):
            raise ValueError(f'Git blob checksum mismatch in cache: {oid}')
        return json.loads(raw)
