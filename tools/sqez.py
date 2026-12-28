"""Korg "SQEZ" packed images: LZ + Huffman (the LHA -lh5- family) behind a 14-byte header.

Header: 'SQEZ', packed size, unpacked size (both 32-bit little-endian), CRC-16 of the unpacked data.
Decoder written from Korg's unpacker at 0x080272c0 (main 2.10).
"""
import struct

DICBIT, MAXMATCH, THRESHOLD = 13, 256, 3
DICSIZ = 1 << DICBIT
NC, NT, NP = 510, 19, 14          # literals+lengths, code lengths, positions
CBIT, TBIT, PBIT = 9, 5, 4
HEADER = 14

_CRC = []
for _i in range(256):
    _r = _i
    for _ in range(8):
        _r = (_r >> 1) ^ 0xA001 if _r & 1 else _r >> 1
    _CRC.append(_r)


class SqezError(Exception):
    pass


def crc16(data):
    r = 0
    for c in data:
        r = _CRC[(r ^ c) & 0xFF] ^ (r >> 8)
    return r


class _Bits:
    def __init__(self, data):
        self.d, self.pos, self.buf, self.n = data, 0, 0, 0

    def peek(self, k):
        while self.n < k:
            c = self.d[self.pos] if self.pos < len(self.d) else 0
            self.pos += 1
            self.buf = ((self.buf << 8) | c) & 0xFFFFFFFFFF
            self.n += 8
        return (self.buf >> (self.n - k)) & ((1 << k) - 1)

    def skip(self, k):
        self.peek(k)
        self.n -= k

    def get(self, k):
        if not k:
            return 0
        v = self.peek(k)
        self.n -= k
        return v


def _codes(lens):
    """Canonical codes, shortest first, then by symbol number."""
    code, out = 0, {}
    for n in range(1, 17):
        for s, l in enumerate(lens):
            if l == n:
                out[s] = (code, n)
                code += 1
        code <<= 1
    return out


class _Table:
    def __init__(self, lens, single=None):
        self.single = single
        if single is None:
            if sum(65536 >> l for l in lens if l) != 65536:
                raise SqezError('bad Huffman table')
            self.map = {(n, c): s for s, (c, n) in _codes(lens).items()}

    def read(self, b):
        if self.single is not None:
            return self.single
        for n in range(1, 17):
            s = self.map.get((n, b.peek(n)))
            if s is not None:
                b.skip(n)
                return s
        raise SqezError('bad code')


def _read_pt(b, nn, nbit, special):
    n = b.get(nbit)
    if n == 0:
        return _Table(None, b.get(nbit))
    if n > nn:
        raise SqezError('bad table size')
    lens, i = [0] * nn, 0
    while i < n:
        c = b.peek(16) >> 13
        if c == 7:
            b.skip(3)
            while b.get(1):
                c += 1
        else:
            b.skip(3)
        lens[i] = c
        i += 1
        if i == special:
            i += b.get(2)
    return _Table(lens)


def _read_c(b, t):
    n = b.get(CBIT)
    if n == 0:
        return _Table(None, b.get(CBIT))
    lens, i = [0] * NC, 0
    while i < n:
        c = t.read(b)
        if c <= 2:
            i += 1 if c == 0 else b.get(4) + 3 if c == 1 else b.get(CBIT) + 20
        else:
            lens[i] = c - 2
            i += 1
    return _Table(lens)


def parse_header(blob):
    if blob[:4] != b'SQEZ':
        raise SqezError('no SQEZ mark')
    return struct.unpack_from('<IIH', blob, 4)


def tokens(blob):
    """[(block tokens)...]; a token is an int literal or (length, distance)."""
    csize, usize, _ = parse_header(blob)
    b, out, blocks = _Bits(blob[HEADER:HEADER + csize]), 0, []
    while out < usize:
        n = b.get(16) or 65536
        t = _read_pt(b, NT, TBIT, 3)
        c = _read_c(b, t)
        p = _read_pt(b, NP, PBIT, -1)
        blk = []
        for _ in range(n):
            s = c.read(b)
            if s < 256:
                blk.append(s)
                out += 1
            else:
                q = p.read(b)
                if q:
                    q = (1 << (q - 1)) + b.get(q - 1)
                blk.append((s - 253, q + 1))
                out += s - 253
        blocks.append(blk)
    if out != usize or b.pos - b.n // 8 > csize:
        raise SqezError('packed data does not end where the header says')
    return blocks


def unpack(blob):
    _, usize, crc = parse_header(blob)
    out = bytearray()
    for blk in tokens(blob):
        for t in blk:
            if isinstance(t, int):
                out.append(t)
            else:
                n, d = t
                if d > len(out):
                    raise SqezError('copy from before the start')
                for _ in range(n):
                    out.append(out[-d])
    if crc16(out) != crc:
        raise SqezError('CRC mismatch')
    return bytes(out)


# ---------------------------------------------------------------- packer
# Follows the packer of ar002 by Haruhiko Okumura, the origin of LHA's -lh5- method: a trie
# finds the longest match, one step of lazy matching, then a Huffman table for each block.
# The ar002 source says: "You may copy, distribute, and rewrite this program freely."

_NIL, _PERC = 0, 0x8000
BUFSIZ = 16384


class _Matcher:
    def __init__(self, data):
        D = DICSIZ
        self.src, self.at = data, 0
        self.text = bytearray(2 * D + MAXMATCH)
        top = 3 * D + (D // 512 + 1) * 255
        self.level = [0] * (D + 256)
        self.childcount = [0] * (D + 256)
        self.position = [0] * (D + 256)
        for i in range(D, D + 256):
            self.level[i] = 1
        self.parent = [0] * (2 * D)
        self.prev = [0] * (2 * D)
        self.next = [0] * (top + 1)
        for i in range(1, D - 1):
            self.next[i] = i + 1
        self.avail = 1
        self.remainder = self._fill(D, D + MAXMATCH)
        self.matchlen = self.matchpos = 0
        self.pos = D
        self._insert()

    def _fill(self, at, n):
        c = self.src[self.at:self.at + n]
        self.text[at:at + len(c)] = c
        self.at += len(c)
        return len(c)

    def _child(self, q, c):
        r = self.next[q + (c << (DICBIT - 9)) + 2 * DICSIZ]
        self.parent[_NIL] = q
        while self.parent[r] != q:
            r = self.next[r]
        return r

    def _makechild(self, q, c, r):
        nx, pv = self.next, self.prev
        h = q + (c << (DICBIT - 9)) + 2 * DICSIZ
        t = nx[h]
        nx[h] = r
        nx[r] = t
        pv[t] = r
        pv[r] = h
        self.parent[r] = q
        self.childcount[q] += 1

    def _split(self, old):
        nx, pv = self.next, self.prev
        new = self.avail
        self.avail = nx[new]
        self.childcount[new] = 0
        t = pv[old]
        pv[new] = t
        nx[t] = new
        t = nx[old]
        nx[new] = t
        pv[t] = new
        self.parent[new] = self.parent[old]
        self.level[new] = self.matchlen
        self.position[new] = self.pos
        self._makechild(new, self.text[self.matchpos + self.matchlen], old)
        self._makechild(new, self.text[self.pos + self.matchlen], self.pos)

    def _insert(self):
        nx, pv, par, D = self.next, self.prev, self.parent, DICSIZ
        text, pos, position = self.text, self.pos, self.position
        if self.matchlen >= 4:
            self.matchlen -= 1
            r = (self.matchpos + 1) | D
            while par[r] == _NIL:
                r = nx[r]
            q = par[r]
            while self.level[q] >= self.matchlen:
                r = q
                q = par[q]
            t = q
            while position[t] & _PERC:
                position[t] = pos
                t = par[t]
            if t < D:
                position[t] = pos | _PERC
        else:
            q = text[pos] + D
            c = text[pos + 1]
            r = self._child(q, c)
            if r == _NIL:
                self._makechild(q, c, pos)
                self.matchlen = 1
                return
            self.matchlen = 2
        while True:
            if r >= D:
                j, mp = MAXMATCH, r
            else:
                j, mp = self.level[r], position[r] & ~_PERC
            if mp >= pos:
                mp -= D
            self.matchpos = mp
            n = self.matchlen
            while n < j:
                if text[pos + n] != text[mp + n]:
                    self.matchlen = n
                    self._split(r)
                    return
                n += 1
            self.matchlen = n
            if n >= MAXMATCH:
                break
            position[r] = pos
            q = r
            r = self._child(q, text[pos + n])
            if r == _NIL:
                self._makechild(q, text[pos + n], pos)
                return
            self.matchlen += 1
        t = pv[r]
        pv[pos] = t
        nx[t] = pos
        t = nx[r]
        nx[pos] = t
        pv[t] = pos
        par[pos] = q
        par[r] = _NIL
        nx[r] = pos

    def _delete(self):
        nx, pv, par, D = self.next, self.prev, self.parent, DICSIZ
        pos, position = self.pos, self.position
        if par[pos] == _NIL:
            return
        r, s = pv[pos], nx[pos]
        nx[r] = s
        pv[s] = r
        r = par[pos]
        par[pos] = _NIL
        if r >= D:
            return
        self.childcount[r] -= 1
        if self.childcount[r] > 1:
            return
        t = position[r] & ~_PERC
        if t >= pos:
            t -= D
        s, q = t, par[r]
        while True:
            u = position[q]
            if not u & _PERC:
                break
            u &= ~_PERC
            if u >= pos:
                u -= D
            if u > s:
                s = u
            position[q] = s | D
            q = par[q]
        if q < D:
            if u >= pos:
                u -= D
            if u > s:
                s = u
            position[q] = s | D | _PERC
        s = self._child(r, self.text[t + self.level[r]])
        t, u = pv[s], nx[s]
        nx[t] = u
        pv[u] = t
        t = pv[r]
        nx[t] = s
        pv[s] = t
        t = nx[r]
        pv[t] = s
        nx[s] = t
        par[s] = par[r]
        par[r] = _NIL
        nx[r] = self.avail
        self.avail = r

    def step(self):
        self.remainder -= 1
        self.pos += 1
        if self.pos == 2 * DICSIZ:
            self.text[0:DICSIZ + MAXMATCH] = self.text[DICSIZ:]
            self.remainder += self._fill(DICSIZ + MAXMATCH, DICSIZ)
            self.pos = DICSIZ
        self._delete()
        self._insert()


def _parse(data):
    """data -> blocks of tokens."""
    m = _Matcher(data)
    blocks, blk, used, k = [], [], 0, 0

    def output(tok):
        nonlocal blk, used, k
        if k % 8 == 0:
            if used >= BUFSIZ - 24:
                blocks.append(blk)
                blk, used = [], 0
            used += 1
        k += 1
        blk.append(tok)
        used += 1 if isinstance(tok, int) else 3

    m.matchlen = min(m.matchlen, m.remainder)
    while m.remainder > 0:
        n, p = m.matchlen, m.matchpos
        m.step()
        m.matchlen = min(m.matchlen, m.remainder)
        if m.matchlen > n or n < THRESHOLD:
            output(m.text[m.pos - 1])
        else:
            output((n, ((m.pos - p - 2) & (DICSIZ - 1)) + 1))
            for _ in range(n - 1):
                m.step()
            m.matchlen = min(m.matchlen, m.remainder)
    blocks.append(blk)
    return blocks


def _lengths(freq):
    """Huffman code lengths (16 at most), or (None, only symbol)."""
    n = len(freq)
    freq = list(freq) + [0] * n
    heap = [0] + [i for i in range(n) if freq[i]]
    if len(heap) < 3:
        return None, heap[1] if len(heap) > 1 else 0

    def down(i):
        k = heap[i]
        while 2 * i < len(heap):
            j = 2 * i
            if j + 1 < len(heap) and freq[heap[j]] > freq[heap[j + 1]]:
                j += 1
            if freq[k] <= freq[heap[j]]:
                break
            heap[i] = heap[j]
            i = j
        heap[i] = k

    for i in range((len(heap) - 1) // 2, 0, -1):
        down(i)
    order, kids, k = [], {}, n
    while True:
        i = heap[1]
        if i < n:
            order.append(i)
        last = heap.pop()
        heap[1] = last
        down(1)
        j = heap[1]
        if j < n:
            order.append(j)
        freq[k] = freq[i] + freq[j]
        kids[k] = (i, j)
        heap[1] = k
        down(1)
        if len(heap) <= 2:
            break
        k += 1
    cnt = [0] * 17
    stack = [(k, 0)]
    while stack:
        s, d = stack.pop()
        if s < n:
            cnt[min(d, 16)] += 1
        else:
            stack += [(kids[s][0], d + 1), (kids[s][1], d + 1)]
    cum = sum(cnt[i] << (16 - i) for i in range(1, 17))
    while cum != 65536:
        cnt[16] -= 1
        for i in range(15, 0, -1):
            if cnt[i]:
                cnt[i] -= 1
                cnt[i + 1] += 2
                break
        cum -= 1
    lens, it = [0] * n, iter(order)
    for i in range(16, 0, -1):
        for _ in range(cnt[i]):
            lens[next(it)] = i
    return lens, None


class _Out:
    def __init__(self):
        self.v, self.n, self.out = 0, 0, bytearray()

    def put(self, n, x):
        self.v = (self.v << n) | (x & ((1 << n) - 1))
        self.n += n
        while self.n >= 8:
            self.n -= 8
            self.out.append((self.v >> self.n) & 0xFF)
        self.v &= (1 << self.n) - 1


def _runs(lens):
    n = NC
    while n and not lens[n - 1]:
        n -= 1
    ops, i = [], 0
    while i < n:
        if lens[i]:
            ops.append((lens[i] + 2, 0, 0))
            i += 1
            continue
        c = 0
        while i < n and not lens[i]:
            i += 1
            c += 1
        if c <= 2:
            ops += [(0, 0, 0)] * c
        elif c <= 18:
            ops.append((1, 4, c - 3))
        elif c == 19:
            ops += [(0, 0, 0), (1, 4, 15)]
        else:
            ops.append((2, CBIT, c - 20))
    return n, ops


def _write_pt(o, lens, only, nbit, special):
    if lens is None:
        o.put(nbit, 0)
        o.put(nbit, only)
        return
    n = len(lens)
    while n and not lens[n - 1]:
        n -= 1
    o.put(nbit, n)
    i = 0
    while i < n:
        k = lens[i]
        i += 1
        if k <= 6:
            o.put(3, k)
        else:
            o.put(k - 3, (1 << (k - 3)) - 2)
        if i == special:
            while i < 6 and not lens[i]:
                i += 1
            o.put(2, (i - 3) & 3)


def _write_block(o, blk):
    cf, pf = [0] * NC, [0] * NP
    for t in blk:
        if isinstance(t, int):
            cf[t] += 1
        else:
            cf[t[0] + 253] += 1
            pf[(t[1] - 1).bit_length()] += 1
    o.put(16, len(blk))
    clen, conly = _lengths(cf)
    if clen is None:
        for nb, v in ((TBIT, 0), (TBIT, 0), (CBIT, 0), (CBIT, conly)):
            o.put(nb, v)
        cc = {conly: (0, 0)}
    else:
        n, ops = _runs(clen)
        tf = [0] * NT
        for s, _, _ in ops:
            tf[s] += 1
        tlen, tonly = _lengths(tf)
        _write_pt(o, tlen, tonly, TBIT, 3)
        tc = {tonly: (0, 0)} if tlen is None else _codes(tlen)
        o.put(CBIT, n)
        for s, nb, v in ops:
            o.put(tc[s][1], tc[s][0])
            o.put(nb, v)
        cc = _codes(clen)
    plen, ponly = _lengths(pf)
    _write_pt(o, plen, ponly, PBIT, -1)
    pc = {ponly: (0, 0)} if plen is None else _codes(plen)
    for t in blk:
        if isinstance(t, int):
            o.put(cc[t][1], cc[t][0])
        else:
            o.put(cc[t[0] + 253][1], cc[t[0] + 253][0])
            p = t[1] - 1
            q = p.bit_length()
            o.put(pc[q][1], pc[q][0])
            if q > 1:
                o.put(q - 1, p)


def pack_tokens(blocks, data):
    o = _Out()
    for blk in blocks:
        _write_block(o, blk)
    o.put(7, 0)
    return b'SQEZ' + struct.pack('<IIH', len(o.out), len(data), crc16(data)) + bytes(o.out)


def pack(data):
    """Pack, then prove it unpacks to the same bytes."""
    data = bytes(data)
    if not data:
        raise SqezError('nothing to pack')
    blob = pack_tokens(_parse(data), data)
    if unpack(blob) != data:
        raise SqezError('packer self-check failed')
    return blob
