# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import shutil,os,json,hashlib,sys,subprocess,argparse,tempfile
from verification.runtime_provenance import RECORD, OMITTED_VESSELS, check_runtime, runtime_hashes, verify_record
parser=argparse.ArgumentParser(description='Create a private native Mercury package with the verified saves.')
parser.add_argument('runtime',type=Path)
parser.add_argument('replays',type=Path)
parser.add_argument('package',type=Path)
args=parser.parse_args()
runtime=args.runtime.resolve()
replays=args.replays.resolve()
package=args.package.resolve()
repo=Path(__file__).resolve().parent.parent
if package.exists():raise SystemExit('Package already exists')

def stage_package(package, report_file, carpenter_file):
    report = json.loads(report_file.read_text())
    carpenter = json.loads(carpenter_file.read_text())
    hashes = report['runtime_sha256']
    check_runtime(hashes, carpenter['runtime_sha256'], 'Carpenter reconstruction')
    def copy_runtime_file(source, destination):
        # Keep the qualified build independent from subsequent in-place rebuilds.
        if Path(source).relative_to(runtime).as_posix() in hashes:
            return shutil.copy2(source, destination)
        return os.link(source, destination)

    shutil.copytree(runtime, package, copy_function=copy_runtime_file)
    # Exclude unrelated NASSP resources inherited from the private runtime template.
    for parent in ['Config','Textures','Meshes','Sound','Scenarios','Doc','Missions','Script']:
        for p in sorted((package/'resources'/parent).rglob('*'),key=lambda p:len(p.parts),reverse=True):
            if p.is_dir() and 'apollo' in p.name.lower():shutil.rmtree(p)
    for name in OMITTED_VESSELS:
        p=package/'engine/NativeModules/Vessel'/name
        if p.exists():shutil.rmtree(p)
    for p in (package/'user').iterdir():
        if p.is_dir():shutil.rmtree(p)
        else:p.unlink()
    (package/'user/Scenarios').mkdir(parents=True)
    verified=package/'resources/Scenarios/Mercury - Native Linux Saves'
    verified.mkdir()
    cases=[('freedom7-launch','01 Freedom 7 - ascent.scn','ProjectMercuryRedstone','Mercury_LC5'),
        ('freedom7-reentry','02 Freedom 7 - splashdown.scn','ProjectMercuryRedstone','Mercury_LC5'),
        ('libertybell7-flight','03 Liberty Bell 7 - splashdown.scn','ProjectMercuryRedstone','Mercury_LC5'),
        ('friendship7-launch','04 Friendship 7 - Earth orbit.scn','ProjectMercuryAtlas','Mercury_LC14'),
        ('friendship7-three-orbits','05 Friendship 7 - before retrosequence.scn','ProjectMercuryAtlas','Mercury_LC14'),
        ('friendship7-retro-entry','06 Friendship 7 - splashdown.scn','ProjectMercuryAtlas','Mercury_LC14'),
        ('aurora7-launch','07 Aurora 7 - Earth orbit.scn','ProjectMercuryAtlas','Mercury_LC14'),
        ('sigma7-launch','08 Sigma 7 - Earth orbit.scn','ProjectMercuryAtlas','Mercury_LC14'),
        ('faith7-launch','09 Faith 7 - Earth orbit.scn','ProjectMercuryAtlas','Mercury_LC14')]
    for index, (mission, title) in enumerate([('aurora7','Aurora 7'), ('sigma7','Sigma 7'), ('faith7','Faith 7')]):
        for offset, (phase, label) in enumerate([('coast','before retrosequence'), ('retro-entry','splashdown')]):
            number = 10 + 2 * index + offset
            cases.append((f'{mission}-{phase}', f'{number} {title} - {label}.scn', 'ProjectMercuryAtlas', 'Mercury_LC14'))
    for number, (phase, label) in enumerate([('launch', 'Earth orbit'), ('coast', 'before retrosequence'),
                                            ('retro-entry', 'splashdown')], start=16):
        cases.append((f'carpenter-{phase}', f'{number} Aurora 7 - Carpenter - {label}.scn', 'ProjectMercuryAtlas', 'Mercury_LC14'))
    verified_saves = {row['case']: row['save_sha256'] for results in (report, carpenter)
                      for row in results['flight_replays']}
    if set(verified_saves) != {case for case, *_ in cases}:
        raise ValueError('Packaged saves differ from the qualified flights')
    fixtures = json.loads((repo/'Native/verification/launcher-manifest.json').read_text())
    manifest = [row for row in fixtures if row['scenario'].startswith('resources/Scenarios/Project Mercury/')]
    for case,name,module,pad in cases:
        f=verified/name;shutil.copy2(replays/case/'saved.scn',f)
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        if digest != verified_saves[case]:
            raise ValueError(f'{case}: save changed since verification')
        fixture = {'scenario': str(f.relative_to(package)), 'scenario_sha256': digest,
                   'module': [f'ProjectMercury/{module}.so', f'ProjectMercury/{pad}.so'], 'interactive': True}
        if case.startswith('carpenter-'):
            fixture.update(vessel='MA-7', saved_state=['  CARPENTERRETRO 1'])
        manifest.append(fixture)

    q=package/'qualification';q.mkdir()
    (q/'launcher-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    shutil.copy2(report_file, q/'results.json')
    shutil.copy2(carpenter_file, q/'carpenter-results.json')
    shutil.copy2(repo/'Native/README.md',package/'README-MERCURY.md')
    for f in ['thruster-removal.patch','initial-vessels.patch','prepare-engine.py']:
        shutil.copy2(repo/'Native'/f,q/f)
    shutil.copy2(repo/'LICENSE',package/'licenses/ProjectMercuryX-source-GPL-3.0.txt')
    (package/'licenses/ProjectMercuryX-assets.txt').write_text('Original Project Mercury X v3.1 assets downloaded from https://www.orbiter-forum.com/resources/project-mercury-x.2666/download\nArchive SHA256 b35f077878c800ba49e6b4ab40a76544b190a754349166ee1ec7ec86b540cbc8\nSee resources/Doc/Addons/Project Mercury X/Project Mercury X manual.pdf chapter 9 for original licenses and permissions. Original authors: asbjos, estar, 4th rock and kev shanow. Assets retain their original licenses; this local integration does not relicense them. The generated saves derive from the original scenarios and retain their CC BY-NC-SA 4.0 attribution to asbjos.\n')
    for name in verified_saves:
        case = replays/name
        out=q/'replays'/case.name;out.mkdir(parents=True,exist_ok=True)
        for name in ['input.scn','replay.csv','saved.scn','console.log','XRSound.log','audio-server.txt',RECORD]:
            source=case/name
            if source.is_file():shutil.copy2(source,out/name)
        verify_record(out, hashes)
    check_runtime(hashes, runtime_hashes(package), 'staged package')

# Check all flights against the requested runtime before staging any distributable files.
package.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=package.parent, prefix='.mercury-package-') as workspace:
    workspace = Path(workspace)
    report_file = workspace/'results.json'
    subprocess.run([sys.executable, str(repo/'Native/verification/verify-flights.py'),
                    str(runtime), str(replays), str(report_file)], check=True)
    carpenter_file = workspace/'carpenter-results.json'
    subprocess.run([sys.executable, str(repo/'Native/verification/verify-flights.py'),
                    str(runtime), str(replays), str(carpenter_file), '--carpenter-only'], check=True)
    staged = workspace/'package'
    stage_package(staged, report_file, carpenter_file)
    staged.rename(package)
print(package)
