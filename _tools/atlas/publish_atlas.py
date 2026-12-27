"""Verify or publish committed atlas files on the LAN site. No third-party dependencies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
import subprocess
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
ATLAS = '人类阅读/图集/'
BASE = 'http://192.168.2.251:8099/kb/place/' + quote(ATLAS)
HOST = 'xyh@192.168.2.251'
DEST = '/data/kb/place/人类阅读/图集'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def revision(ref):
    return git('rev-parse', '--verify', f'{ref}^{{commit}}').decode().strip()


def files(rev):
    output = git('ls-tree', '-r', '-z', '--name-only', rev, '--', ATLAS)
    result = {}
    for path in output.decode().split('\0'):
        if not path:
            continue
        name = path.removeprefix(ATLAS)
        parts = PurePosixPath(name).parts
        if len(parts) == 1 and name.endswith(('.html', '.js', '.css')) or (
            len(parts) == 2 and parts[0] == 'img' and name.endswith(('.webp', '.svg'))
        ):
            result[name] = git('show', f'{rev}:{path}')
    if 'index.html' not in result:
        raise ValueError(f'No atlas index at {rev}')
    return result


def check(filenames, *, absent=()):
    def read(item):
        name, expected = item
        try:
            req = Request(BASE + quote(name), headers={'Cache-Control': 'no-cache'})
            with urlopen(req, timeout=12) as reply:
                body = reply.read()
                if reply.status != 200:
                    return f'{name} HTTP {reply.status}'
                if expected is None:
                    return f'{name} already exists'
                if body != expected:
                    return f'{name} differs from the Git revision'
        except HTTPError as exc:
            if expected is not None or exc.code != 404:
                return f'{name} HTTP {exc.code}'
        except OSError as exc:
            return f'{name} {exc}'
        return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        errors = [item for item in pool.map(read, [*filenames.items(), *((p, None) for p in absent)]) if item]
    for error in errors:
        print(error)
    print(f'HTTP verification: {len(filenames) + len(absent) - len(errors)}/{len(filenames) + len(absent)}')
    return not errors


def publish(fileset, baseline):
    import io
    import shlex
    import tarfile

    removed = baseline.keys() - fileset.keys()
    if removed:
        raise ValueError(f'Handle removals separately: {sorted(removed)}')
    changed = [name for name in fileset if baseline.get(name) != fileset[name]]
    added = fileset.keys() - baseline.keys()
    if not check(baseline, absent=sorted(added)):
        return False
    if not changed:
        print('No content changes')
        return True

    # Publish assets first, then regular pages and finally the index.
    changed.sort(key=lambda name: (name == 'index.html', name.endswith('.html'), name))
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode='w:gz') as tar:
        for name in changed:
            info = tarfile.TarInfo(name)
            info.size = len(fileset[name])
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(fileset[name]))

    quoted_dest = shlex.quote(DEST)
    script = f'''set -eu
dest={quoted_dest}
tmp=$(mktemp -d "$dest/.publish.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
tar -xzf - -C "$tmp"
for name do
    [ -f "$tmp/$name" ]
    [ -d "$dest/$(dirname -- "$name")" ]
done
for name do
    mv -f -- "$tmp/$name" "$dest/$name"
done
'''
    remote = ' '.join(['sh', '-c', shlex.quote(script), 'atlas-publish', *(shlex.quote(name) for name in changed)])
    subprocess.run(['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=8', HOST, remote],
                   input=archive.getvalue(), check=True, timeout=90)
    print(f'Published {len(changed)} files')
    return check(fileset)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('revision', nargs='?', default='HEAD')
    parser.add_argument('--publish-from', metavar='BASELINE',
                        help='publish after confirming the LAN matches this Git revision')
    args = parser.parse_args()
    rev = revision(args.revision)
    expected = files(rev)
    print(f'Atlas {rev[:12]} ({len(expected)} committed files)')
    if args.publish_from:
        return 0 if publish(expected, files(revision(args.publish_from))) else 1
    return 0 if check(expected) else 1


if __name__ == '__main__':
    raise SystemExit(main())
