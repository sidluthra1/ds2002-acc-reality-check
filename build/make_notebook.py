"""Assemble build/part*.py (# %% cell markers) into the final notebook.

Usage: python build/make_notebook.py   (writes ACC_Reality_Check.ipynb in the project root)
Answer placeholders such as '# Q1_ANSWER' are replaced with build/answers/Q1.md when that file exists.
"""
import glob
import os
import re

import json

import nbformat

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, 'ACC_Reality_Check.ipynb')
CONFIG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))


def fill(text):
    members = CONFIG['members']
    text = text.replace("['TEAM MEMBER 1', 'TEAM MEMBER 2', 'TEAM MEMBER 3']", repr(members))
    for i, m in enumerate(members, 1):
        text = text.replace(f'MEMBER_{i}', m)
    text = text.replace('API_URL_MD', f"[{CONFIG['api_url']}]({CONFIG['api_url']}) (interactive docs at [{CONFIG['api_url']}/docs]({CONFIG['api_url']}/docs))")
    text = text.replace('API_URL_PY', CONFIG['api_url'])
    return text.replace('VIDEO_URL', CONFIG['video_url'])


def cells_from(path):
    text = open(path, encoding='utf-8').read()
    chunks = re.split(r'^# %%(.*)$', text, flags=re.M)
    cells = []
    for marker, body in zip(chunks[1::2], chunks[2::2]):
        body = body.strip('\n')
        if '[markdown]' in marker:
            md = '\n'.join(line[2:] if line.startswith('# ') else line.lstrip('#') for line in body.splitlines())
            key = md.strip()
            ans = os.path.join(HERE, 'answers', f'{key}.md')
            if re.fullmatch(r'[A-Za-z0-9_]+', key) and os.path.exists(ans):
                md = open(ans, encoding='utf-8').read().strip()
            cells.append(nbformat.v4.new_markdown_cell(fill(md)))
        else:
            cells.append(nbformat.v4.new_code_cell(fill(body)))
    return cells


nb = nbformat.v4.new_notebook()
for part in sorted(glob.glob(os.path.join(HERE, 'part*.py'))):
    nb.cells.extend(cells_from(part))
nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
nbformat.write(nb, OUT)
print(f'wrote {OUT} with {len(nb.cells)} cells')
