#!/usr/bin/env python3
# Build interleaved tile-part variants of a 4-tile (32x32), 6-parts/tile J2K stream.
# Base: /tmp/ilv64_R.j2k (opj_compress -t 32,32 -n 6 -TP R -TLM on 64x64 PPM)
import struct, sys, os

BASE = '/tmp/ilv64_R.j2k'
OUT = os.path.dirname(os.path.abspath(__file__)) + '/repo'
os.makedirs(OUT, exist_ok=True)

d = open(BASE, 'rb').read()

def parse_main(d):
    # main header ends at first SOT
    i = d.find(b'\xff\x90')
    return d[:i], i

def parse_chunks(d, start):
    chunks = []
    p = start
    while p + 2 <= len(d) and d[p:p+2] == b'\xff\x90':
        psot = int.from_bytes(d[p+6:p+10], 'big')
        chunks.append(bytearray(d[p:p+psot]))
        p += psot
    eoc = d[p:]
    return chunks, eoc

mh, so = parse_main(d)
chunks, eoc = parse_chunks(d, so)
assert len(chunks) == 24, len(chunks)

# parts[t][r]
parts = [[None]*6 for _ in range(4)]
for c in chunks:
    isot = int.from_bytes(c[4:6], 'big')
    tpsot = c[10]
    parts[isot][tpsot] = c
    assert c[11] == 6

def set_tpsot(c, v):
    c = bytearray(c); c[10] = v; return c
def set_tnsot(c, v):
    c = bytearray(c); c[11] = v; return c

def find_tlm(mh):
    i = mh.find(b'\xff\x55')
    if i < 0: return None, None
    L = int.from_bytes(mh[i+2:i+4], 'big')
    return i, i + 2 + L

def make_tlm(entries):
    # entries: list of (tile, length). ST=1 (1-byte tile), SP=1 (4-byte length)
    payload = bytearray([0, 0x50])
    for t, l in entries:
        payload += bytes([t & 0xff]) + int(l).to_bytes(4, 'big')
    seg = b'\xff\x55' + (len(payload)+2).to_bytes(2, 'big') + bytes(payload)
    return seg

def rebuild_mh_with_tlm(mh, entries):
    i, j = find_tlm(mh)
    if i is None:
        # insert before first SOT (at end of main header)
        return mh + make_tlm(entries)
    return mh[:i] + make_tlm(entries) + mh[j:]

def strip_tlm(mh):
    i, j = find_tlm(mh)
    if i is None: return mh
    return mh[:i] + mh[j:]

def write(name, mh2, chunklist, eoc2=b'\xff\xd9'):
    out = bytes(mh2) + b''.join(bytes(c) for c in chunklist) + eoc2
    p = os.path.join(OUT, name)
    open(p, 'wb').write(out)
    return p

# --- base control (re-encode as-is) ---
plain = [parts[t][r] for t in range(4) for r in range(6)]
write('ilv_base.j2k', mh, plain)

# --- RR order builder ---
def rr_order():
    return [(t, r) for r in range(6) for t in range(4)]

rr = rr_order()

# 1. valid RR, TNsot only in last part (6), TLM rebuilt consistent in RR order
ch = []
tlm_entries = []
for (t, r) in rr:
    c = bytearray(parts[t][r])
    c[11] = 6 if r == 5 else 0
    ch.append(c)
    tlm_entries.append((t, len(parts[t][r])))
write('ilv_rr_tlm.j2k', rebuild_mh_with_tlm(mh, tlm_entries), ch)

# 2. RR, all TNsot=0, TLM consistent (nb_tps=6 per tile, TPsot 0..5 in bounds)
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 0; ch.append(c)
write('ilv_rr_tlm_notnsot.j2k', rebuild_mh_with_tlm(mh, tlm_entries), ch)

# 3. RR, TNsot last only, TLM removed
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 6 if r == 5 else 0; ch.append(c)
write('ilv_rr_notlm.j2k', strip_tlm(mh), ch)

# 4. RR, TNsot last only, TLM kept in ORIGINAL contiguous order (entries as encoded)
orig_entries = [(t, len(parts[t][r])) for t in range(4) for r in range(6)]
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 6 if r == 5 else 0; ch.append(c)
write('ilv_rr_tlm_origorder.j2k', rebuild_mh_with_tlm(mh, orig_entries), ch)

# 5. RR, all TNsot=0, TLM with 1 entry per tile (nb_tps=1 -> TPsot 1..5 OOB in stocks)
one_entries = [(t, len(parts[t][0])) for t in range(4)]
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 0; ch.append(c)
write('ilv_rr_tlm1_notnsot.j2k', rebuild_mh_with_tlm(mh, one_entries), ch)

# 6. RR, TNsot=6 only last, TLM 1 entry/tile (invalidated at last part; OOB at parts 1..4)
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 6 if r == 5 else 0; ch.append(c)
write('ilv_rr_tlm1_tnsot.j2k', rebuild_mh_with_tlm(mh, one_entries), ch)

# 7. RR with out-of-order TPsot for tile0: swap position of tile0 p1 and p2 in stream
seq = []
for (t, r) in rr:
    seq.append((t, r))
i1 = seq.index((0, 1)); i2 = seq.index((0, 2))
seq[i1], seq[i2] = seq[i2], seq[i1]
ch = []
for (t, r) in seq:
    c = bytearray(parts[t][r]); c[11] = 6 if r == 5 else 0; ch.append(c)
write('ilv_rr_badorder.j2k', rebuild_mh_with_tlm(mh, tlm_entries), ch)

# 8. RR, TNsot last = 5 for tile0 (TPsot=5 >= TNsot=5 -> stock error)
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r])
    if t == 0 and r == 5:
        c[11] = 5
    else:
        c[11] = 6 if r == 5 else 0
    ch.append(c)
write('ilv_rr_tnsot5.j2k', rebuild_mh_with_tlm(mh, tlm_entries), ch)

# 9. RR, TLM entries with lengths inflated +16 on the first entry of each tile
bad = []
for (t, l) in tlm_entries:
    bad.append((t, l + (16 if True else 0)))
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 6 if r == 5 else 0; ch.append(c)
write('ilv_rr_tlm_lenbad.j2k', rebuild_mh_with_tlm(mh, bad), ch)

# 10. RR, TLM with entries in RR order but tile labels permuted (0->? rotate)
perm = [( (t+1) % 4, l) for (t, l) in tlm_entries]
ch = []
for (t, r) in rr:
    c = bytearray(parts[t][r]); c[11] = 6 if r == 5 else 0; ch.append(c)
write('ilv_rr_tlm_perm.j2k', rebuild_mh_with_tlm(mh, perm), ch)

print('wrote to', OUT)
for f in sorted(os.listdir(OUT)):
    if f.startswith('ilv_'):
        print(' ', f, os.path.getsize(os.path.join(OUT, f)))
