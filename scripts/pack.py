#!/usr/bin/env python3
"""Read-only CurseForge snapshot -> Pakku -> verified local release."""
import argparse
import fcntl
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
POLICY = json.loads((ROOT / 'workflow.json').read_text())


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args, cwd=ROOT):
    if args[0] == 'pakku':
        logs = ROOT / '.work' / 'logs'
        logs.mkdir(parents=True, exist_ok=True)
        log = logs / (args[1] + '-' + uuid.uuid4().hex + '.log')
        with log.open('w') as output:
            result = subprocess.run(args, cwd=cwd, stdout=output, stderr=subprocess.STDOUT)
        if result.returncode:
            print('\n'.join(log.read_text(errors='replace').splitlines()[-12:]))
            raise SystemExit(f'Pakku {args[1]} failed. Details: {log}')
        print(f'Pakku {args[1]} completed. Log: {log.relative_to(ROOT)}')
    else:
        subprocess.run(args, cwd=cwd, check=True)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def lock_pairs(pack):
    return {(int(p['id']['curseforge']), int(f['id']))
            for p in read(pack / 'pakku-lock.json')['projects']
            for f in p['files'] if f['type'] == 'curseforge'}


def copy_tree(source, dest):
    # Never follow symlinks from the live instance into unrelated files.
    require(not source.is_symlink(), f'Review override directory symlink: {source}')
    if not source.exists():
        return
    for p in source.rglob('*'):
        require(not p.is_symlink(), f'Review symlink before snapshot: {p}')
        if not p.is_file() or p.name == '.DS_Store' or p.suffix == '.bak':
            continue
        relative = str(Path(source.name) / p.relative_to(source))
        if any(fnmatch.fnmatchcase(relative, pattern) for pattern in POLICY['excluded_paths']):
            continue
        q = dest / p.relative_to(source)
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)


def sync():
    source = Path(read(ROOT / '.local.json')['instance']).resolve()
    require(source != ROOT and ROOT not in source.parents and source not in ROOT.parents,
            'Workspace and live instance must be separate.')
    metadata = source / 'minecraftinstance.json'
    original_metadata = digest(metadata)
    data = read(metadata)
    require(data['guid'] == POLICY['source_guid'], 'Source instance GUID changed; review before syncing.')
    stage = ROOT / '.work' / ('sync-' + uuid.uuid4().hex)
    stage.mkdir(parents=True)
    current = ROOT / 'pack'
    cfg = read(current / 'pakku.json') if (current / 'pakku.json').exists() else {
        'name': POLICY['name'], 'version': '0.0.1', 'author': '',
        'overrides': POLICY['shared_folders'],
        'client_overrides': POLICY['client_folders'] + ['shaderpacks/*.txt'],
        'server_overrides': ['neoforge-installer.jar', 'start-server.sh', 'SERVER-README.txt'],
        # Keep the client distribution faithful to the tested live instance.
        'export_server_side_projects_to_client': True,
        'projects': {}
    }
    cfg['overrides'] = POLICY['shared_folders']
    cfg['client_overrides'] = POLICY['client_folders'] + ['shaderpacks/*.txt']
    inventory, known = [], set()
    for addon in data['installedAddons']:
        f = addon['installedFile']
        folder, name = addon['categorySection']['path'], addon['fileNameOnDisk']
        require(folder in ['mods', 'resourcepacks', 'shaderpacks'], f'Review new project type: {folder}')
        require(Path(name).name == name, 'Unsafe project filename')
        p = source / folder / name
        known.add((folder, name))
        if not addon.get('isEnabled', True):
            continue
        require(p.is_file() and not p.is_symlink(), f'Installed file missing: {p}')
        content = p.read_bytes()
        for h in f.get('hashes', []):
            algo = {1: 'sha1', 2: 'md5'}.get(h['type'])
            if algo:
                require(hashlib.new(algo, content).hexdigest() == h['value'], f'Changed JAR/archive: {name}')
        tags = set(f.get('gameVersion', []))
        side = 'CLIENT' if folder != 'mods' or ('Client' in tags and 'Server' not in tags) else (
            'SERVER' if 'Server' in tags and 'Client' not in tags else 'BOTH')
        side = POLICY['side_overrides'].get(str(addon['addonID']), side)
        cfg['projects'].setdefault(str(addon['addonID']), {}).update(side=side, update_strategy='NONE')
        target = stage / folder / name
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(p, target)
        inventory.append({'projectID': addon['addonID'], 'fileID': f['id'], 'name': addon['name'],
                          'path': folder + '/' + name, 'side': side,
                          'side_evidence': 'explicit policy' if str(addon['addonID']) in POLICY['side_overrides'] else (
                              'file environment tags' if tags & {'Client', 'Server'} else 'unspecified; BOTH fallback'),
                          'sha256': hashlib.sha256(content).hexdigest()})
    unknown = [str(p.relative_to(source)) for folder in ['mods', 'resourcepacks', 'shaderpacks']
               for p in (source / folder).iterdir()
               if p.suffix in ['.jar', '.zip'] and (folder, p.name) not in known]
    require(not unknown, f'Unmanaged archives need explicit review: {unknown}')
    for folder in POLICY['shared_folders'] + POLICY['client_folders']:
        copy_tree(source / folder, stage / folder)
    for p in (source / 'shaderpacks').glob('*.txt'):
        require(not p.is_symlink(), 'Review shader settings symlink')
        shutil.copy2(p, stage / 'shaderpacks' / p.name)
    # Explicitly carry release-only server bootstrap files from the previous snapshot.
    for name in ['neoforge-installer.jar', 'start-server.sh', 'SERVER-README.txt']:
        if (current / name).exists():
            shutil.copy2(current / name, stage / name)
    loader = data['baseModLoader']['name']
    manifest = {'minecraft': {'version': data['gameVersion'], 'modLoaders': [{'id': loader, 'primary': True}]},
                'manifestType': 'minecraftModpack', 'manifestVersion': 1, 'name': POLICY['name'],
                'version': cfg['version'], 'author': cfg.get('author', ''), 'overrides': 'overrides',
                'files': [{'projectID': x['projectID'], 'fileID': x['fileID'], 'required': True} for x in inventory]}
    write(stage / 'manifest.json', manifest)
    if (current / 'pakku.json').exists() and read(current / 'pakku.json') == cfg:
        shutil.copy2(current / 'pakku.json', stage / 'pakku.json')
    else:
        write(stage / 'pakku.json', cfg)
    expected_pairs = {(x['projectID'], x['fileID']) for x in inventory}
    previous_lock = current / 'pakku-lock.json'
    if (previous_lock.exists() and lock_pairs(current) == expected_pairs
        and read(previous_lock).get('loaders') == {'neoforge': loader.removeprefix('neoforge-')}
        and read(previous_lock).get('mc_versions') == [data['gameVersion']]):
        shutil.copy2(previous_lock, stage / 'pakku-lock.json')
        print('Exact project versions unchanged; reusing the existing Pakku lockfile.')
    else:
        run('pakku', 'import', 'manifest.json', cwd=stage)
    require((stage / 'pakku-lock.json').exists(), 'Pakku did not create a lockfile; check API access.')
    require(lock_pairs(stage) == expected_pairs,
            'Pakku import skipped or substituted a project; snapshot has NOT been promoted.')
    require(read(stage / 'pakku-lock.json')['loaders'] == {'neoforge': loader.removeprefix('neoforge-')},
            'Unexpected loader in imported lockfile.')
    # Detect concurrent edits while copying; leave the previous workspace intact on failure.
    for p in stage.rglob('*'):
        if p.is_file() and (source / p.relative_to(stage)).is_file():
            require(digest(p) == digest(source / p.relative_to(stage)), f'Live file changed during sync: {p.name}')
    require(digest(metadata) == original_metadata, 'Instance metadata changed during sync; retry when idle.')
    inputs = {str(p.relative_to(stage)): digest(p) for p in stage.rglob('*') if p.is_file()
              and p.name not in ['pakku-lock.json', 'pakku.json', 'manifest.json'] and '.pakku' not in p.parts}
    write(stage / 'inventory.json', inventory)
    write(stage / 'inputs.json', inputs)
    if current.exists():
        current.rename(ROOT / '.work' / ('previous-' + uuid.uuid4().hex))
    stage.rename(current)
    print(f'Synced {len(inventory)} exact project files, preserving configs. Live instance was read only.')


def verify(directory):
    release = read(directory / 'release.json')
    inv = read(directory / 'inventory.json')
    c, s = directory / release['client'], directory / release['server']
    for p in [c, s]:
        require(digest(p) == release['sha256'][p.name], f'Archive checksum changed: {p.name}')
    with zipfile.ZipFile(c) as client, zipfile.ZipFile(s) as server:
        for z in [client, server]:
            require(z.testzip() is None, 'ZIP integrity check failed')
            require(len(z.namelist()) == len(set(z.namelist())), 'Duplicate ZIP entries')
            for n in z.namelist():
                parts = Path(n).parts
                require(not n.startswith('/') and '..' not in parts, f'Unsafe archive path: {n}')
                require(not any(x in parts for x in ['saves', 'logs', '.git', '.env', 'credentials', 'minecraftinstance.json', 'servers.dat']),
                        f'Private/runtime file in archive: {n}')
                relative = n.removeprefix('overrides/')
                require(not any(fnmatch.fnmatchcase(relative, pattern) for pattern in POLICY['excluded_paths']),
                        f'Excluded runtime/personal file in archive: {n}')
        m = json.loads(client.read('manifest.json'))
        require(m['name'] == POLICY['name'] and m['version'] == release['version'], 'Client identity/version mismatch')
        require({(f['projectID'], f['fileID']) for f in m['files']} == {(x['projectID'], x['fileID']) for x in inv},
                'Client manifest does not exactly match installed instance')
        require(m['minecraft'] == release['minecraft'], 'Minecraft/loader mismatch')
        require({n for n in server.namelist() if n.startswith('mods/') and n.endswith('.jar')} ==
                {x['path'] for x in inv if x['path'].startswith('mods/') and x['side'] != 'CLIENT'}, 'Server mod set mismatch')
        for x in inv:
            if x['path'].startswith('mods/') and x['side'] != 'CLIENT':
                require(hashlib.sha256(server.read(x['path'])).hexdigest() == x['sha256'], f'Server mod hash mismatch: {x["name"]}')
        for name, sha in read(directory / 'inputs.json').items():
            if name.split('/')[0] in POLICY['shared_folders']:
                for z, prefix in [(client, 'overrides/'), (server, '')]:
                    require(hashlib.sha256(z.read(prefix + name)).hexdigest() == sha, f'Config/override mismatch: {name}')
            elif name.split('/')[0] in POLICY['client_folders'] or (name.startswith('shaderpacks/') and name.endswith('.txt')):
                require(hashlib.sha256(client.read('overrides/' + name)).hexdigest() == sha, f'Client override mismatch: {name}')
                require(name not in server.namelist(), f'Client override present on server: {name}')
        require(not any(n.startswith(('resourcepacks/', 'shaderpacks/')) for n in server.namelist()), 'Client assets in server ZIP')
        for name in ['start-server.sh', 'SERVER-README.txt', 'neoforge-installer.jar']:
            require(name in server.namelist(), f'Server bootstrap missing: {name}')
            expected = read(directory / 'inputs.json').get(name)
            if expected:
                require(hashlib.sha256(server.read(name)).hexdigest() == expected, f'Server bootstrap hash mismatch: {name}')
    print(f'PASS: both ZIPs, exact mod versions, server filtering, configs, and checksums ({len(inv)} projects).')


def build(version):
    require(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?', version), 'Use a version such as 0.0.1 or 1.0.0-beta.1')
    destination = ROOT / 'dist' / version
    require(not destination.exists(), 'Release version already exists; choose a new version (no overwrite).')
    sync()
    pack = ROOT / 'pack'
    run('pakku', 'cfg', '--version', version, cwd=pack)
    manifest = read(pack / 'manifest.json')
    manifest['version'] = version
    write(pack / 'manifest.json', manifest)
    for name in ['start-server.sh', 'SERVER-README.txt']:
        shutil.copy2(ROOT / 'scripts' / name, pack / name)
    loader = read(pack / 'pakku-lock.json')['loaders']['neoforge']
    url = f'https://maven.neoforged.net/releases/net/neoforged/neoforge/{loader}/neoforge-{loader}-installer.jar'
    installer = pack / 'neoforge-installer.jar'
    def installer_matches():
        try:
            with zipfile.ZipFile(installer) as z:
                return z.testzip() is None and json.loads(z.read('install_profile.json'))['version'] == 'neoforge-' + loader
        except (OSError, zipfile.BadZipFile, KeyError, ValueError):
            return False
    if not installer_matches():
        run('curl', '--fail', '--location', '--silent', '--show-error', '--output', str(installer), url)
    require(installer_matches(), 'Official installer version or archive integrity mismatch')
    # Pakku 1.5.0 re-downloads server mods even when installed locally. Its export
    # cache reuses existing paths. Seed only exact, hash-verified snapshot JARs;
    # verify() independently checks every byte in the finished server archive.
    installed = subprocess.check_output(['pakku', '--version'], text=True)
    require('version 1.5.0' in installed, 'Review export cache behavior before changing the tested Pakku version (1.5.0).')
    for item in read(pack / 'inventory.json'):
        if item['path'].startswith('mods/') and item['side'] != 'CLIENT':
            source = pack / item['path']
            require(digest(source) == item['sha256'], 'Snapshot JAR changed before export')
            target = pack / 'build/.cache/serverpack' / item['path']
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    write(pack / 'inputs.json', {str(p.relative_to(pack)): digest(p) for p in pack.rglob('*')
          if p.is_file() and not {'build', '.pakku'} & set(p.relative_to(pack).parts)
          and p.name not in ['pakku-lock.json', 'pakku.json', 'manifest.json', 'inputs.json', 'inventory.json']})
    run('pakku', 'export', cwd=pack)
    temporary = ROOT / '.work' / ('release-' + uuid.uuid4().hex)
    temporary.mkdir()
    names = {}
    for kind, folder in [('client', 'curseforge'), ('server', 'serverpack')]:
        candidates = list((pack / 'build' / folder).glob(f'*{version}.zip'))
        require(len(candidates) == 1, f'Expected one {kind} ZIP for this version; found {candidates}')
        name = f'GenCraft-Terra-Viva-{version}-{kind}.zip'
        shutil.copy2(candidates[0], temporary / name)
        names[kind] = name
    inv = read(pack / 'inventory.json')
    previous = sorted((ROOT / 'dist').glob('*/inventory.json'), key=lambda p: p.stat().st_mtime) if (ROOT / 'dist').exists() else []
    old = {x['projectID']: x for x in read(previous[-1])} if previous else {}
    new = {x['projectID']: x for x in inv}
    changes = [f'# GenCraft - Terra Viva {version}', '', 'Local build; unpublished.', '']
    for pid in sorted(old.keys() | new.keys()):
        if pid not in old: changes.append(f'- Added: {new[pid]["name"]} (file {new[pid]["fileID"]})')
        elif pid not in new: changes.append(f'- Removed: {old[pid]["name"]}')
        elif old[pid]['fileID'] != new[pid]['fileID']: changes.append(f'- Updated: {new[pid]["name"]}: {old[pid]["fileID"]} → {new[pid]["fileID"]}')
    inputs = read(pack / 'inputs.json')
    old_inputs = read(previous[-1].with_name('inputs.json')) if previous else {}
    changes += ['', f'Changed pack files: {sum(inputs.get(k) != old_inputs.get(k) for k in inputs.keys() | old_inputs.keys())}.',
                'Review config changes with git diff before publishing.']
    (temporary / 'CHANGELOG.md').write_text('\n'.join(changes) + '\n')
    write(temporary / 'inventory.json', inv)
    write(temporary / 'inputs.json', inputs)
    write(temporary / 'release.json', {'version': version, **names,
          'sha256': {n: digest(temporary / n) for n in names.values()},
          'project_id': POLICY['project_id'], 'minecraft': read(pack / 'manifest.json')['minecraft'], 'published': False})
    verify(temporary)
    (temporary / 'SHA256SUMS').write_text(''.join(f'{digest(temporary / n)}  {n}\n' for n in names.values()))
    destination.parent.mkdir(exist_ok=True)
    temporary.rename(destination)
    print(f'Local release ready: {destination}. Nothing uploaded or tagged.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['sync', 'build', 'verify'])
    parser.add_argument('version', nargs='?')
    args = parser.parse_args()
    os.chdir(ROOT)
    (ROOT / '.work').mkdir(exist_ok=True)
    workflow_lock = (ROOT / '.work/workflow.lock').open('w')
    try:
        fcntl.flock(workflow_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Another sync/build/verification is running. Wait for it to finish.')
    if args.action == 'sync': sync()
    elif args.action == 'build':
        require(args.version, 'Supply a release version.')
        build(args.version)
    else:
        require(args.version, 'Supply a release version.')
        verify(ROOT / 'dist' / args.version)
