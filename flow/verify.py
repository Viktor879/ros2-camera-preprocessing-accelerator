"""Byte verification of the recorded sources and evidence. Requires only Python."""
import hashlib
from pathlib import Path
files=Path('results/checksums.sha256').read_text().splitlines()
if not files:
    raise SystemExit('missing file list')
for line in files:
    expected, name=line.split('  ',1)
    if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=expected:
        raise SystemExit('modified file: '+name)
print(f'PASS {len(files)} source and result checksums')
