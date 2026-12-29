#!/usr/bin/env python3
"""Compile one reviewed private Markdown commit. Invoked by an approved host workflow."""
import argparse
import importlib.util
import os
from pathlib import Path
import re
import subprocess


def changed_synthesis(private,before,after):
    if any(not re.fullmatch(r'[0-9a-f]{40}',v) for v in (before,after)):
        raise ValueError('Exact input commit SHAs required')
    paths=subprocess.check_output(['git','diff','--name-only',before,after,'--','sources/synthesis/'],cwd=private,text=True).splitlines()
    if len(paths)!=1 or not re.fullmatch(r'sources/synthesis/\d{4}-\d{2}-\d{2}-(morning|evening)\.md',paths[0]):
        raise ValueError('Submit exactly one morning or evening edition Markdown file')
    original=Path(private)/paths[0];path=original.resolve()
    if original.is_symlink() or not path.is_relative_to(Path(private).resolve()) or not path.is_file():
        raise ValueError('Unsafe synthesis path')
    return path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--private-root',type=Path,required=True)
    p.add_argument('--before');p.add_argument('--after');p.add_argument('--github-output',type=Path)
    p.add_argument('--backup')
    args=p.parse_args()
    path=None if args.backup else changed_synthesis(args.private_root,args.before,args.after)
    edition=args.backup or path.stem
    if edition.endswith('-midday'):
        raise ValueError('Midday AI synthesis and recovery are disabled')
    if path and path.stat().st_size>60000:
        raise ValueError('Oversized synthesis')
    spec=importlib.util.spec_from_file_location('synthesis_resilience',Path(__file__).with_name('resilience.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value)
    if not value.compile_slot(args.root,args.private_root,edition,path):
        if args.backup and os.getenv('GITHUB_EVENT_NAME') == 'schedule':
            value.module('delivery').monitor(args.root,args.private_root,edition)
        return
    # Keep editorial conflicts out of public main and outside generation retries.
    value.module('backend').archive_registry(args.root)
    if args.github_output:
        with args.github_output.open('a',encoding='utf-8') as stream:
            stream.write('edition_id='+edition+'\n')


if __name__=='__main__':main()
