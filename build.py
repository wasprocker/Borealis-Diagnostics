"""Build the standalone CE7 ARM tile and its public SPAppstore index."""
import json, shutil, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent
vendor = root / 'vendor'
pin = 'a5ff9c18846f41927f01d5d5110e9dc9ea142e59'
if not vendor.exists():
    subprocess.check_call(['git','clone','--no-checkout','https://github.com/aaayd/SPAppstore.git',str(vendor)])
    subprocess.check_call(['git','-C',str(vendor),'checkout','--detach',pin])
if (vendor/'.git').exists():
    assert subprocess.check_output(['git','-C',str(vendor),'rev-parse','HEAD'],text=True).strip()==pin
ihu = vendor/'ihu'
view = vendor/'view'
sys.path.insert(0,str(ihu))
import manifest, toolchain
work = root/'build'
work.mkdir(exist_ok=True)
cfg = manifest.read_conf(root/'app.conf')
pkg = work/'pkg'
repo = work/'repository'
pkg.mkdir(exist_ok=True)
(pkg/'qml').mkdir(exist_ok=True)

def adapt():
    # Keep the native HMI state transitions. Repurpose the two unused debug slots.
    src=(view/'shell.cpp').read_text(encoding='utf-8')
    src=src.replace('L"Homebrew"','L"Pontus Diagnostics"')
    # Give the start slot a single int argument. Qt 5's metadata stores
    # return type, parameter types and parameter names in that order.
    for old,new in [('6, 0, 48, 2, 0x0a','6, 1, 48, 2, 0x0a'),
                    ('7, 0, 49, 2, 0x0a','7, 0, 51, 2, 0x0a'),
                    ('43, 43, 43, 43, 43, 43,','43, 43, 43, 43, 43, 2, 2, 43,')]:
        assert src.count(old)==1,old
        src=src.replace(old,new)
    src=src[:src.index('  /* Only logged,')] + '''  else if (id == 4 && a && a[1]) beginRead(*static_cast<int *>(a[1]));
  else if (id == 5) endRead();
''' + src[src.index('}\n\nstatic bool link_signal'):]
    src='\n'.join(l for l in src.splitlines() if '2notifyImageOperation' not in l and '2notifySwitchImage' not in l and 'sysui->requestSwitchImageOperationOnTile' not in l)
    src=src.replace('  shell->start();','''  if (root) {
    bool beginOK=link_signal(root,"2scanAsked(int)",shell,"1onGesture(int)",L"scan");
    bool stopOK=link_signal(root,"2cancelAsked()",shell,"1onSwitch()",L"cancel");
    root->setProperty("nativeReady",QVariant(beginOK && stopOK ? 1 : 0));
  }
  shell->start();''')
    src=src.replace('allowed = on;', 'allowed = on;\n    if (!on) endRead();')
    assert 'scanAsked' in src and '2notifyImageOperation' not in src and 'if (!on) endRead' in src
    (work/'shell.cpp').write_text('void beginRead(int); void endRead();\n'+src+'\n',encoding='utf-8')

def assets():
    manifest.write_manifest(cfg,str(pkg/'ManifestFile.ini'))
    for f in ['main.qml','Data.js']:
        shutil.copyfile(root/f,pkg/'qml'/f)
    shutil.copyfile(vendor/'LICENSE.md',pkg/'LICENSE.md')
    shutil.copyfile(ihu/'openihu'/'LICENSE',pkg/'OpenIHU.txt')
    img=Image.new('RGBA',(704,704))
    d=ImageDraw.Draw(img)
    d.rounded_rectangle((14,14,690,690),radius=160,fill='#102430')
    d.arc((113,111,591,589),135,405,fill='#72e6cd',width=37)
    d.line([(86,382),(220,382),(298,303),(362,460),(438,344),(480,382),(618,382)],fill='#f0f8ff',width=34,joint='curve')
    d.ellipse((314,518,390,594),fill='#72e6cd')
    for f,n in [('icon',84),('app_pane',84),('mini',80),('tile_icon',176)]:
        img.resize((n,n),Image.Resampling.LANCZOS).save(pkg/(f+'.png'))
    meta=dict(version=cfg['VersionName'],ihu=['3.0'],author='wasprocker',
              summary='Experimental read-only diagnostics. Parked use only. Built-in gateway access unverified.')
    (pkg/'store.json').write_text(json.dumps(meta),encoding='utf-8')

def compile_tile():
    tc=toolchain.Ihu(str(ihu/'openihu'),str(work))
    tc.imports('coredll',[str(ihu/'openihu/spec/coredll.spec'),str(ihu/'coredll_store.spec')])
    tc.imports('ws2',[str(ihu/'ws2.spec')],prelude='#include "ihu_ws2_types.h"')
    tc.cxx_imports('qt',str(view/'qt.imports'))
    objects=[]
    for src in [root/'main.cpp',work/'shell.cpp']:
        obj=str(work/(src.stem+'.o'))
        subprocess.check_call(tc.cxx+tc.cflags+tc.cxxflags+['-I',str(view),'-I',str(ihu),'-Wall','-c',str(src),'-o',obj])
        objects.append(obj)
    exe=tc.link(cfg['ViewProcess'],objects,['coredll','ws2','qt'])
    # Compare every imported function against the 3.0 and 3.2 firmware list.
    sys.path.insert(0,str(vendor/'tests'))
    import names
    dlls,_=names.known()
    imports=toolchain.pe_info(exe)[1]
    missing=[(d,n) for d,ns in imports.items() for n in ns if n not in dlls.get(d.lower(),set())]
    late=(view/'qt.imports').read_text().split('@late IVIExtension.dll')[1].splitlines()
    late=[n.strip() for n in late if n.startswith('?')]
    late.append('?registerAppDescriptions@QIVIBuiltInSystemUI@@QAAXVQString@@00W4SliderType@1@III_N@Z')
    missing += [('IVIExtension.dll',n) for n in late if n not in dlls['iviextension.dll']]
    assert imports and not missing, missing
    print('IHU 3.0 verified imports:',sum(map(len,imports.values()))+len(late))
    shutil.copyfile(exe,pkg/cfg['ViewProcess'])
    assert {f.name for f in pkg.glob('*.exe')}=={cfg['ViewProcess']}, 'Build into a clean package directory'

def publish_folder():
    def tool(*args):
        subprocess.check_call([sys.executable,str(vendor/'tools/repo-tool.py'),*map(str,args)])
    repo.mkdir(exist_ok=True)
    index=repo/'spappstore.json'
    index.write_text(json.dumps(dict(format=1,name="Pontus Diagnostics",discoverable=True,apps=[])),encoding='utf-8')
    tool('add',repo,pkg,'--summary','IHU 3.0 offline self-test, quick connection checks and read-only scan. Module access unverified. Experimental. Parked use only.')
    tool('check',repo,'--offline')
    data=json.loads(index.read_text(encoding='utf-8'))
    assert data['discoverable'] is True and data['apps'][0]['ihu']==['3.0']
    assert 'spappstore' in (root/'README.md').read_text(encoding='utf-8').lower()
    assert data['apps'][0]['name']==cfg['ApplicationName']=='Pontus Diagnostics'
    print('Homebrew repository:',repo)

if __name__=='__main__':
    adapt()
    assets()
    if '--assets' not in sys.argv:
        compile_tile()
        publish_folder()
