"""Load root-owned configuration without expanding secrets into shell/command arguments."""
import argparse
import os
from pathlib import Path
import stat
import sys

ALLOWED={'DATABASE_URL','JWT_SECRET_KEY','KARDEX_STORAGE_ROOT'}


def parse_config(text):
    values={}
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        key,separator,value=line.partition('=')
        if not separator or key not in ALLOWED or key in values or not value or '\x00' in value:
            raise ValueError('Configuración inválida; no se muestran valores')
        values[key]=value
    if set(values)!=ALLOWED:raise ValueError('Faltan claves de configuración')
    return values


def read_protected_config(path):
    if os.name!='posix':raise RuntimeError('Este lector requiere permisos POSIX verificados')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'r',encoding='utf-8') as source:
        info=os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or stat.S_IMODE(info.st_mode)&0o037 or info.st_size>16384:
            raise RuntimeError('La configuración debe ser regular, de root y sin escritura de grupo ni acceso global')
        return parse_config(source.read())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=Path('/etc/kardex/kardex.env'))
    parser.add_argument('--expected-db',required=True)
    parser.add_argument('--expected-host',choices=['127.0.0.1','::1'],required=True)
    parser.add_argument('--expected-port',type=int,required=True)
    parser.add_argument('--expected-server',required=True)
    parser.add_argument('--organization-code',required=True,help='Código de la organización cliente de esta instalación')
    parser.add_argument('--organization-name',required=True,help='Nombre comercial de la organización cliente')
    args=parser.parse_args()
    try:values=read_protected_config(args.config)
    except (OSError,ValueError,RuntimeError):parser.exit(2,'Configuración protegida no válida o no accesible\n')
    environment={**os.environ,**values,'KARDEX_INSTALL_DATABASE_URL':values['DATABASE_URL']}
    backend=Path(__file__).resolve().parents[2]/'backend'
    command=[sys.executable,str(backend/'scripts/install_clean.py'),'--initialize-admin',
             '--expected-db',args.expected_db,'--expected-host',args.expected_host,
             '--expected-port',str(args.expected_port),'--expected-server',args.expected_server,
             '--organization-code',args.organization_code,'--organization-name',args.organization_name]
    os.execve(sys.executable,command,environment)


if __name__=='__main__':main()
