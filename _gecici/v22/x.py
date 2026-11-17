import tarfile, sys, os, hashlib
src, dst = sys.argv[1], sys.argv[2]; n = ch = 0
with tarfile.open(src) as t:
    for m in t.getmembers():
        if not m.isfile(): continue
        data = t.extractfile(m).read(); p = os.path.join(dst, m.name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.exists(p) and open(p,'rb').read() == data: n += 1; continue
        with open(p, 'wb') as f: f.write(data)
        ch += 1
        if open(p,'rb').read() != data: print('MISMATCH', p)
print(dst, 'same', n, 'written', ch)
