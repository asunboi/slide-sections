#!/usr/bin/env python3
"""Build the native macOS wrapper using Apple's installed command-line tools."""
import argparse
from pathlib import Path
import plistlib
import platform
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]

def run(*args):
    subprocess.run([str(a) for a in args], check=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT.parent/'Slide Sections.app')
    parser.add_argument('--universal',action='store_true',help='Build for both Apple Silicon and Intel')
    parser.add_argument('--build-dir',type=Path,default=Path(tempfile.gettempdir())/'slide-sections-compiler-cache')
    args=parser.parse_args()
    output=args.output.resolve()
    # Build into a new temporary directory; never partly overwrite a running app.
    if output.exists():
        parser.error('Output already exists. Choose a new --output path.')
    with tempfile.TemporaryDirectory(prefix='slide-sections-build-') as build:
        build=Path(build)
        app=build/'Slide Sections.app'
        macos=app/'Contents/MacOS'
        resources=app/'Contents/Resources'
        macos.mkdir(parents=True)
        resources.mkdir(parents=True)
        server=resources/'server'
        server.mkdir()
        for name in ['app.py','deck.py','studio.py','plots.py','builds.py']:
            shutil.copy2(ROOT/name,server/name)
        shutil.copytree(ROOT/'static',server/'static')
        (app/'Contents/Info.plist').write_bytes(plistlib.dumps({
            'CFBundleName':'Slide Sections',
            'CFBundleDisplayName':'Slide Sections',
            'CFBundleIdentifier':'local.alexsun.slidesections',
            'CFBundleExecutable':'SlideSections',
            'CFBundlePackageType':'APPL',
            'CFBundleShortVersionString':'2.0.0',
            'CFBundleVersion':'6',
            'CFBundleIconFile':'AppIcon',
            'LSMinimumSystemVersion':'13.0',
            'NSHighResolutionCapable':True,
            'NSPrincipalClass':'NSApplication',
            'NSAppTransportSecurity':{'NSAllowsLocalNetworking':True},
            'LSApplicationCategoryType':'public.app-category.productivity',
        }))
        cache=args.build_dir/'module-cache'
        cache.mkdir(parents=True,exist_ok=True)
        architectures=['arm64','x86_64'] if args.universal else [platform.machine()]
        binaries=[]
        for arch in architectures:
            executable=args.build_dir/f'SlideSections-{arch}'
            binaries.append(executable)
            if executable.exists() and executable.stat().st_mtime > (ROOT/'mac/SlideSections.swift').stat().st_mtime:
                continue
            print(f'Compiling native app for {arch}…',flush=True)
            run('/usr/bin/swiftc','-swift-version','5','-O','-target',f'{arch}-apple-macos13.0',
                '-module-cache-path',cache,ROOT/'mac/SlideSections.swift','-o',executable,
                '-framework','Cocoa','-framework','WebKit','-framework','UniformTypeIdentifiers')
        run('/usr/bin/lipo','-create',*binaries,'-output',macos/'SlideSections')
        run('/usr/bin/swiftc','-module-cache-path',cache,ROOT/'mac/Icon.swift','-o',build/'make-icon','-framework','AppKit')
        run(build/'make-icon',build/'icon.png')
        iconset=build/'AppIcon.iconset'
        iconset.mkdir()
        for size in [16,32,128,256,512]:
            for scale in [1,2]:
                suffix='@2x' if scale==2 else ''
                run('/usr/bin/sips','-z',str(size*scale),str(size*scale),build/'icon.png','--out',iconset/f'icon_{size}x{size}{suffix}.png')
        # Modern ICNS stores these PNG representations directly. Writing the
        # container avoids iconutil's dependence on the host's image services.
        chunks=[]
        for tag,name in [('icp4','icon_16x16.png'),('icp5','icon_32x32.png'),('icp6','icon_32x32@2x.png'),('ic07','icon_128x128.png'),('ic08','icon_256x256.png'),('ic09','icon_512x512.png'),('ic10','icon_512x512@2x.png')]:
            png=(iconset/name).read_bytes()
            chunks.append(tag.encode()+struct.pack('>I',len(png)+8)+png)
        body=b''.join(chunks)
        (resources/'AppIcon.icns').write_bytes(b'icns'+struct.pack('>I',len(body)+8)+body)
        run('/usr/bin/codesign','--force','--sign','-',app)
        output.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(app,output)
    run('/usr/bin/codesign','--verify','--deep','--strict',output)
    print(f'Built {output}')

if __name__=='__main__':main()
