"""Bounded backup extraction. No links, devices, absolute/parent paths, duplicates or overwrites."""
import argparse
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import hashlib
import re

MAX_FILES=100000
MAX_BYTES=40*1024**3


def extract(archive, destination, *, bundle=False, check_only=False):
    destination=Path(destination)
    for ancestor in (destination,*destination.parents):
        if ancestor.is_symlink() or (hasattr(ancestor,'is_junction') and ancestor.is_junction()):
            raise ValueError('El destino no puede atravesar enlaces')
    if destination.exists() and any(destination.iterdir()):raise ValueError('El destino debe estar vacío')
    with tarfile.open(archive,'r:') as source:
        members=[];names=set();size=0
        for item in source:
            name=PurePosixPath(item.name)
            if (name.is_absolute() or '..' in name.parts or '\\' in item.name or ':' in item.name
                or not name.parts or not (item.isfile() or item.isdir()) or name.as_posix() in names):
                raise ValueError('Entrada de backup insegura')
            if bundle and (item.name not in {'db.dump','storage.tar','SHA256SUMS'} or not item.isfile()):
                raise ValueError('Contenido inesperado en bundle')
            names.add(name.as_posix());size+=item.size
            if len(names)>MAX_FILES or size>MAX_BYTES:raise ValueError('Backup supera los límites locales')
            members.append(item)
        if bundle and names!={'db.dump','storage.tar','SHA256SUMS'}:raise ValueError('Bundle incompleto')
        if check_only:return
        # Validate every entry before writing any file. Destination is owned and empty.
        destination.mkdir(parents=True,exist_ok=True)
        for item in members:
            target=destination/Path(*PurePosixPath(item.name).parts)
            if item.isdir():target.mkdir(parents=True,exist_ok=True);continue
            target.parent.mkdir(parents=True,exist_ok=True)
            with source.extractfile(item) as data, target.open('xb') as output:
                shutil.copyfileobj(data,output,1024*1024)
    if bundle:
        manifest=(destination/'SHA256SUMS').read_text(encoding='ascii')
        lines=manifest.splitlines()
        if len(lines)!=2:raise ValueError('Manifiesto inválido')
        checked=set()
        for line in lines:
            match=re.fullmatch(r'([0-9a-f]{64}) [ *](db\.dump|storage\.tar)',line)
            if not match or match[2] in checked:raise ValueError('Manifiesto inválido')
            checked.add(match[2])
            with (destination/match[2]).open('rb') as payload:
                if hashlib.file_digest(payload,'sha256').hexdigest()!=match[1]:raise ValueError('Hash de backup discordante')


def verify_encrypted(archive):
    archive=Path(archive)
    expected=Path(str(archive)+'.sha256').read_text(encoding='utf-8')
    if not re.fullmatch(r'[0-9a-f]{64} [ *][^\r\n]+\n?',expected):raise ValueError('Sidecar inválido')
    with archive.open('rb') as payload:
        if hashlib.file_digest(payload,'sha256').hexdigest()!=expected[:64]:raise ValueError('Hash cifrado discordante')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path);parser.add_argument('destination',type=Path,nargs='?')
    parser.add_argument('--bundle',action='store_true')
    parser.add_argument('--check-only',action='store_true')
    parser.add_argument('--verify-encrypted',action='store_true')
    args=parser.parse_args()
    try:
        if args.verify_encrypted:verify_encrypted(args.archive)
        elif args.destination is not None:extract(args.archive,args.destination,bundle=args.bundle,check_only=args.check_only)
        else:raise ValueError('Falta destino')
    except (ValueError,OSError,tarfile.TarError):parser.exit(2,'RESTORE_ARCHIVE_REJECTED\n')


if __name__=='__main__':main()
