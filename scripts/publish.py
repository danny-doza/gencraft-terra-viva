#!/usr/bin/env python3
"""Prepare an upload review; POST only with --approve-upload and a hidden token prompt."""
import argparse
import getpass
import json
from pathlib import Path
import subprocess

from pack import ROOT, POLICY, read, require, verify, write

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('version')
p.add_argument('kind', choices=['client', 'server'])
p.add_argument('--parent-file-id', type=int)
p.add_argument('--release-type', choices=['alpha', 'beta', 'release'], default='alpha')
p.add_argument('--approve-upload', action='store_true')
a = p.parse_args()
require(Path(a.version).name == a.version and a.version not in ['.', '..'], 'Invalid version directory')
directory = ROOT / 'dist' / a.version
verify(directory)
release = read(directory / 'release.json')
require(release['project_id'] == POLICY['project_id'] == 1853808, 'Project ID changed; review destination first.')
require(a.kind != 'server' or (a.parent_file_id and a.parent_file_id > 0), 'Server upload requires the matching client file ID.')
require(a.kind != 'client' or a.parent_file_id is None, 'Client uploads must not have a parent file.')
archive = directory / release[a.kind]
metadata = {'changelog': (directory / 'CHANGELOG.md').read_text(), 'changelogType': 'markdown',
            'displayName': f'GenCraft - Terra Viva {a.version}' + (' Server Pack' if a.kind == 'server' else ''),
            'releaseType': a.release_type, 'isMarkedForManualRelease': True}
if a.kind == 'server':
    metadata['parentFileID'] = a.parent_file_id
else:
    metadata['gameVersionNames'] = ['1.21.1', 'NeoForge']
write(directory / f'upload-{a.kind}-metadata.json', metadata)
print(json.dumps({'projectID': POLICY['project_id'], 'file': str(archive),
                  'sha256': release['sha256'][archive.name], 'metadata': metadata}, indent=2))
if not a.approve_upload:
    print('PREVIEW ONLY: no network request. Review the changelog and hashes before --approve-upload.')
    raise SystemExit(0)
# Persist an attempt marker before POST. Never automatically retry a possibly successful upload.
attempt = directory / f'upload-{a.kind}-attempt.json'
require(not attempt.exists(), 'Previous upload attempt exists. Check CurseForge Files before manually clearing it; do not upload twice.')
token = getpass.getpass('CurseForge UPLOAD token (hidden; not the Pakku download key): ')
require(token and '\n' not in token and '\r' not in token, 'Empty/invalid upload token')
write(attempt, {'projectID': POLICY['project_id'], 'file': archive.name, 'parentFileID': a.parent_file_id,
                'sha256': release['sha256'][archive.name], 'status': 'attempted; check server before retry'})
# Token enters curl over stdin, never in command arguments, URLs, files, or logs.
escaped = token.replace('\\', '\\\\').replace('"', '\\"')
response = subprocess.run(['curl', '--fail-with-body', '--silent', '--show-error', '--max-time', '900',
    '--config', '-', '--form', f'metadata=<{directory / ("upload-" + a.kind + "-metadata.json")}',
    '--form', f'file=@{archive}', f'https://minecraft.curseforge.com/api/projects/{POLICY["project_id"]}/upload-file'],
    input=f'header = "X-Api-Token: {escaped}"\n', text=True, capture_output=True)
del token, escaped
if response.returncode:
    print(f'Upload returned curl status {response.returncode}. Inspect the project Files page before retrying.')
    raise SystemExit(1)
try:
    result = json.loads(response.stdout)
    require(isinstance(result.get('id'), int) and result['id'] > 0, 'Upload response did not contain a file ID; check Files before retrying.')
except (ValueError, AttributeError):
    raise SystemExit('Unexpected upload response; check Files before retrying.')
write(directory / f'upload-{a.kind}-receipt.json', result)
print(f'Uploaded file ID {result["id"]}; marked for manual release. Nothing has been publicly released by this script.')
if a.kind == 'server':
    print('The documented API cannot designate a Minecraft server pack. Verify/set the designation in the Authors Console.')
