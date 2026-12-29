"""Build the independent Studio V4 offline distribution with a verified Linux runtime."""
import argparse
import hashlib
from pathlib import Path
import re
import tarfile

from build_platform import build

OUT=Path("dist/clonjurer-studio-v4-amd64")


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def package(tag,code_only):
    if not re.fullmatch('clonjurer-studio-runtime:4[-.a-z0-9]*',tag):
        raise ValueError('Expected a dedicated v4 runtime')
    OUT.mkdir(parents=True,exist_ok=True)
    build(OUT)
    install=Path('ops/install.sh').read_text()
    for old,new in [
        ('image=clonjurer-studio-runtime:2','image='+tag),
        ('name=clonjurer-studio\n','name=clonjurer-studio-v4\n'),
        ('clonjurer-studio-data:/data','clonjurer-studio-v4-data:/data'),
        ('clonjurer_remote','clonjurer_studio_v4'),
        ('clonjurer-site-','clonjurer-v4-site-'),
        ('18997','19497'),('18998','19498'),('18999','19499'),
        ('    start=(python app.py)','''    if [[ -f "$root/studio.env" ]]; then
      args+=(--env-file "$root/studio.env")
    fi
    start=(python app.py)'''),
        ('spec=$(printf','''if [[ "$mode" == platform && -f "$root/studio.env" ]]; then
  digest=$(sha256sum "$root/studio.env" | cut -d' ' -f1)
fi
spec=$(printf''')]:
        if old not in install:
            raise RuntimeError('Installer template has changed: '+old)
        install=install.replace(old,new)
    (OUT/'install.sh').write_text(install)
    (OUT/'install.sh').chmod(0o755)
    if code_only:
        return
    (OUT/'README.md').write_bytes(Path("docs/STUDIO-V4.md").read_bytes())
    runtime=OUT/'runtime.tar.gz'
    if digest(runtime)!=(OUT/'runtime.sha256').read_text().split()[0]:
        raise ValueError('Invalid runtime checksum')
    dest=OUT.with_suffix('.tar')
    with tarfile.open(dest,'w') as archive:
        for filename in ['README.md','install.sh','platform.tar.gz','platform.sha256',
                         'runtime.tar.gz','runtime.sha256','runtime.id']:
            f=OUT/filename
            entry=tarfile.TarInfo(str(Path(OUT.name)/filename))
            entry.size=f.stat().st_size
            entry.mode=0o755 if filename=='install.sh' else 0o644
            with f.open('rb') as src:
                archive.addfile(entry,src)
    dest.with_suffix('.tar.sha256').write_text(digest(dest)+'  '+dest.name+'\n')
    print(dest, dest.stat().st_size)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--tag',default='clonjurer-studio-runtime:4-rc')
    cli.add_argument('--code-only',action='store_true')
    args=cli.parse_args()
    package(args.tag,args.code_only)
