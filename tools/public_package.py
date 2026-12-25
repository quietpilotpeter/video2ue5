"""Check the explicit public file list, optionally verify Git's index and build a local ZIP."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = 'tools/public-files.txt'
MEDIA = {
    'examples/beach/comparison.jpg': 'dbaf11992d448ef51a8f967ee0be9e4a079209fa0b0382ee407521102bb2cf5d',
    'examples/beach/preview.webp': '0e5799bf01519ecf1cf892f84ab85126088eee087d6fd26428cd2df0da980c71',
    'examples/cellar/frame-325.jpg': 'c12b65128e7e2d5dcaa538c822154ef51c665362c3e78fe058b15e64b74d952b',
    'examples/cellar/preview.webp': 'a66c7f5c6277f6afef2094a5290643caccffe8a9b4ca805eaafc5ab4e2334521',
    'examples/corridor/Corridor-4K.mp4': 'f1dce402a1b3f09509dc8952fb4acb20906cb1e194e6c051c91fbafc94b0b801',
    'examples/corridor/comparison.jpg': 'e55385fe1e9124fa8c512026aef19ca9c5b24fc332892fd2701610b71336729b',
    'examples/corridor/preview.webp': '31ac44f156a2de4cef2598c2484d5d8d04cbd1e81222630b51a2b05ee7453cb9',
    'examples/dice/reference.jpg': '5d47cfe2e9f72eb69d7daa904fdaa7ef6a255feba0b178af0a2b311105559052',
    'examples/dice/match.png': 'c2b8351007ebed5c192c44c36ff3d263e0f415e74925f8186385fd0dd6bfe1a5',
    'examples/dice/match-preview.webp': '6cec2076ef4d49feb3c6f20b4a0b628d2c0889debac47a6bfb4115db8e42109d',
    'examples/dice/reference-preview.webp': '29b31a913898dc09825406477f700ea09ad1202525a1a0dde36587d5ff6354ee',
    'examples/dice/side.png': '9950feabdca89c9bbec88f3225d6f84ff5c594052d113b15ab0642e4ee8309ef',
}
TEXT = {'.txt','.html','.js','.md','.py','.yaml','.yml','.json'}
BLOCK = re.compile(r'(?i)(?<![a-z])(?:[a-z]:[\\/](?:users|documents|work|codex|projects)[\\/]|/(?:users|home)/[^/\s]+/|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|data:(?:video|audio|image)/[\w+.-]+;base64,\s*[a-z0-9+/])')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def clean(name, raw):
    path = PurePosixPath(name)
    require(not path.is_absolute() and path.as_posix() == name and '..' not in path.parts and
            not any(c in name for c in '\\:\0') and not set(path.parts) & {'.git','private','runs','.env'},
            'Invalid public path '+name)
    if name in MEDIA:
        require(hashlib.sha256(raw).hexdigest() == MEDIA[name], 'Unreviewed media '+name)
        return raw
    require(path.suffix in TEXT or name in {'LICENSE','VERSION','.gitignore','.gitattributes'},
            'Forbidden public format '+name)
    require(name != 'examples/apartment/review.html' and b'\0' not in raw, 'Private or binary file '+name)
    text = raw.decode('utf8')
    require(not BLOCK.search(text), 'Review embedded data, credential or local path in '+name)
    return raw.replace(b'\r\n', b'\n')


def inputs(root=ROOT):
    names = (root/FILES).read_text(encoding='utf8').splitlines()
    require(names == sorted(set(names)) and len(set(n.casefold() for n in names)) == len(names),
            'Use sorted, unique public filenames')
    require({FILES,'SKILL.md','VERSION','LICENSE','README.md','README.zh-CN.md',
             'scripts/structure.py','tools/public_package.py',*MEDIA} <= set(names), 'Missing required public files')
    data = {}
    for n in names:
        p = root/n
        require(p.resolve(strict=True) == p.absolute() and p.is_file(), 'Check public path '+n)
        data[n] = clean(n,p.read_bytes())
    for n, raw in data.items():
        if not n.endswith('.md'):
            continue
        for link in re.findall(r'\]\(([^)\s]+)\)', raw.decode('utf8')):
            local = link.split('#')[0]
            if local and not local.startswith(('http://','https://','mailto:')):
                ref = ((root/n).parent/local).resolve().relative_to(root).as_posix()
                require(ref in data, f'Link from {n} missing in package: {ref}')
    return data


def check_index(data, root=ROOT):
    def git(*args, stdin=None):
        return subprocess.run(['git','--no-optional-locks',*args],cwd=root,input=stdin,
                              check=True,stdout=subprocess.PIPE).stdout
    tracked = {}
    for row in git('ls-files','-s','-z').split(b'\0'):
        if row:
            head, name = row.split(b'\t',1)
            mode, oid, stage = head.split()
            require(mode in (b'100644',b'100755') and stage == b'0', 'Check unresolved files and links')
            tracked[name.decode('utf8')] = oid
    require(set(tracked)==set(data), 'Index does not match public file list. Extra: '+
            str(sorted(tracked.keys()-data.keys()))+' Missing: '+str(sorted(data.keys()-tracked.keys())))
    buf = git('cat-file','--batch',stdin=b''.join(o+b'\n' for o in tracked.values()))
    pos = 0
    for name, oid in tracked.items():
        end = buf.index(b'\n',pos)
        found, kind, count = buf[pos:end].split()
        start = end+1
        pos = start+int(count)+1
        require(found == oid and kind == b'blob' and buf[start:pos-1] == data[name], 'Stale Git index: '+name)


def package(data, out):
    out = out.absolute()
    require(not out.exists() and not out.is_symlink() and out.suffix.lower()=='.zip', 'Supply a fresh ZIP filename')
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        new = Path(tmp)/'release.zip'
        with ZipFile(new, 'x') as z:
            for name, content in data.items():
                member = ZipInfo('video-to-ue5-open/'+name)
                member.create_system = 3
                member.external_attr = 0o100644 << 16
                z.writestr(member,content,compress_type=ZIP_DEFLATED,compresslevel=9)
        with ZipFile(new) as z:
            require(len(z.namelist()) == len(data) and all(z.read('video-to-ue5-open/'+n) == v
                    for n,v in data.items()), 'ZIP readback failed')
        with new.open('rb') as src, out.open('xb') as dst:
            import shutil
            shutil.copyfileobj(src,dst)
    print(out,hashlib.sha256(out.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-index',action='store_true',help='Compare staged names and bytes, read-only')
    parser.add_argument('--out',type=Path,help='Write to a new .zip file')
    args = parser.parse_args()
    content = inputs()
    if args.check_index:
        check_index(content)
    print('Verified',len(content),'files, version',content['VERSION'].decode().strip())
    if args.out:
        package(content,args.out)
