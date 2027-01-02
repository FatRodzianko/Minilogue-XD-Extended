// Patches Korg's minilogue xd 2.10 file in the browser. The same steps, checks and messages
// as tools/patching.py, xdfw.py and sqez.py. tests/test_web.py compares the two.

const BASE = 0x08000000, HDR = 0x100, BODY = 0xc0000, MAIN = 0x80000, BOOT_END = 0x8000;
const MARK = 0x7fc00, MAIN_SUM = 0x7fd00, EXT_SUM = 0x8000e;
const CODE_END = 0x0807fc00, V_CODE = 0x0801eee0, V_END = 0x08020000, V_USER = 0x0800f000;
const FORMAT = 1;

export class PatchError extends Error {}    // a check failed: no file may be offered
export class WrongFile extends Error {}     // the user chose a file that can't be patched

// ---- SQEZ packing (LHA's -lh5-) ----

const DICBIT = 13, DICSIZ = 1 << DICBIT, MAXMATCH = 256, THRESHOLD = 3;
const NC = 510, NT = 19, NP = 14, CBIT = 9, TBIT = 5, PBIT = 4, HEADER = 14;

export function crc16(data) {
  let r = 0;
  for (const c of data) {
    r ^= c;
    for (let i = 0; i < 8; i++) r = r & 1 ? (r >> 1) ^ 0xa001 : r >> 1;
  }
  return r;
}

const u32 = (b, o) => (b[o] | b[o + 1] << 8 | b[o + 2] << 16 | b[o + 3] << 24) >>> 0;
function put32(b, o, v) { for (let i = 0; i < 4; i++) b[o + i] = v >>> (8 * i); }

class Bits {
  constructor(d) { this.d = d; this.pos = 0; }                  // pos counts bits
  peek(k) {
    let v = 0;
    for (let i = this.pos; i < this.pos + k; i++) v = v << 1 | (this.d[i >> 3] ?? 0) >> (7 - (i & 7)) & 1;
    return v;
  }
  get(k) { const v = this.peek(k); this.pos += k; return v; }
}

// Canonical codes, shortest first, then by symbol number: symbol -> [code, length]
function codes(lens) {
  const out = [];
  let code = 0;
  for (let n = 1; n <= 16; n++) {
    lens.forEach((l, s) => { if (l === n) out[s] = [code++, n]; });
    code *= 2;
  }
  return out;
}

class Table {
  constructor(lens, single) {
    this.single = single;
    if (single !== undefined) return;
    if (lens.reduce((a, l) => a + (l ? 65536 >> l : 0), 0) !== 65536) throw new PatchError("bad Huffman table");
    this.map = new Map();
    codes(lens).forEach(([c, n], s) => this.map.set(n << 16 | c, s));
  }
  read(b) {
    if (this.single !== undefined) return this.single;
    const v = b.peek(16);
    for (let n = 1; n <= 16; n++) {
      const s = this.map.get(n << 16 | v >> (16 - n));
      if (s !== undefined) { b.pos += n; return s; }
    }
    throw new PatchError("bad code");
  }
}

function readPt(b, nn, nbit, special) {
  const n = b.get(nbit);
  if (!n) return new Table(null, b.get(nbit));
  if (n > nn) throw new PatchError("bad table size");
  const lens = Array(nn).fill(0);
  for (let i = 0; i < n;) {
    let c = b.get(3);
    if (c === 7) while (b.get(1)) c++;
    lens[i++] = c;
    if (i === special) i += b.get(2);
  }
  return new Table(lens);
}

function readC(b, t) {
  const n = b.get(CBIT);
  if (!n) return new Table(null, b.get(CBIT));
  const lens = Array(NC).fill(0);
  for (let i = 0; i < n;) {
    const c = t.read(b);
    if (c > 2) lens[i++] = c - 2;
    else i += c === 0 ? 1 : c === 1 ? b.get(4) + 3 : b.get(CBIT) + 20;
  }
  return new Table(lens);
}

export function unpack(blob) {
  if (String.fromCharCode(...blob.subarray(0, 4)) !== "SQEZ") throw new PatchError("no SQEZ mark");
  const csize = u32(blob, 4), usize = u32(blob, 8), crc = blob[12] | blob[13] << 8;
  if (usize > BODY) throw new PatchError("packed data is too large");
  const b = new Bits(blob.subarray(HEADER, HEADER + csize)), out = new Uint8Array(usize);
  let at = 0;
  while (at < usize) {
    const n = b.get(16) || 65536;
    const c = readC(b, readPt(b, NT, TBIT, 3)), p = readPt(b, NP, PBIT, -1);
    for (let i = 0; i < n; i++) {
      const s = c.read(b);
      if (s < 256) { out[at++] = s; continue; }
      let q = p.read(b);
      if (q) q = (1 << (q - 1)) + b.get(q - 1);
      if (q + 1 > at) throw new PatchError("copy from before the start");
      for (let k = s - 253; k; k--, at++) out[at] = out[at - q - 1];
    }
  }
  if (at !== usize || Math.ceil(b.pos / 8) > csize) throw new PatchError("packed data does not end where the header says");
  if (crc16(out) !== crc) throw new PatchError("CRC mismatch");
  return out;
}

// The packer follows ar002 by Haruhiko Okumura, the origin of the -lh5- method. Its source
// says: "You may copy, distribute, and rewrite this program freely."
const NIL = 0, PERC = 0x8000, BUFSIZ = 16384;

class Matcher {
  constructor(data) {
    const D = DICSIZ;
    this.src = data;
    this.at = 0;
    this.text = new Uint8Array(2 * D + MAXMATCH);
    this.level = new Int32Array(D + 256).fill(1, D);
    this.childcount = new Int32Array(D + 256);
    this.position = new Int32Array(D + 256);
    this.parent = new Int32Array(2 * D);
    this.prev = new Int32Array(2 * D);
    this.next = new Int32Array(3 * D + (D / 512 + 1) * 255 + 1);
    for (let i = 1; i < D - 1; i++) this.next[i] = i + 1;
    this.avail = 1;
    this.remainder = this.fill(D, D + MAXMATCH);
    this.matchlen = this.matchpos = 0;
    this.pos = D;
    this.insert();
  }
  fill(at, n) {
    const c = this.src.subarray(this.at, this.at + n);
    this.text.set(c, at);
    this.at += c.length;
    return c.length;
  }
  child(q, c) {
    let r = this.next[q + (c << (DICBIT - 9)) + 2 * DICSIZ];
    this.parent[NIL] = q;
    while (this.parent[r] !== q) r = this.next[r];
    return r;
  }
  makechild(q, c, r) {
    const { next, prev } = this, h = q + (c << (DICBIT - 9)) + 2 * DICSIZ, t = next[h];
    next[h] = r;
    next[r] = t;
    prev[t] = r;
    prev[r] = h;
    this.parent[r] = q;
    this.childcount[q]++;
  }
  split(old) {
    const { next, prev } = this, node = this.avail;
    this.avail = next[node];
    this.childcount[node] = 0;
    let t = prev[old];
    prev[node] = t;
    next[t] = node;
    t = next[old];
    next[node] = t;
    prev[t] = node;
    this.parent[node] = this.parent[old];
    this.level[node] = this.matchlen;
    this.position[node] = this.pos;
    this.makechild(node, this.text[this.matchpos + this.matchlen], old);
    this.makechild(node, this.text[this.pos + this.matchlen], this.pos);
  }
  insert() {
    const { next, prev, parent, position, level, text, pos } = this, D = DICSIZ;
    let q, r;
    if (this.matchlen >= 4) {
      this.matchlen--;
      r = (this.matchpos + 1) | D;
      while ((q = parent[r]) === NIL) r = next[r];
      while (level[q] >= this.matchlen) { r = q; q = parent[q]; }
      let t = q;
      while (position[t] & PERC) { position[t] = pos; t = parent[t]; }
      if (t < D) position[t] = pos | PERC;
    } else {
      q = text[pos] + D;
      const c = text[pos + 1];
      r = this.child(q, c);
      if (r === NIL) { this.makechild(q, c, pos); this.matchlen = 1; return; }
      this.matchlen = 2;
    }
    for (;;) {
      let j, mp;
      if (r >= D) { j = MAXMATCH; mp = r; } else { j = level[r]; mp = position[r] & ~PERC; }
      if (mp >= pos) mp -= D;
      this.matchpos = mp;
      for (; this.matchlen < j; this.matchlen++) {
        if (text[pos + this.matchlen] !== text[mp + this.matchlen]) { this.split(r); return; }
      }
      if (this.matchlen >= MAXMATCH) break;
      position[r] = pos;
      q = r;
      r = this.child(q, text[pos + this.matchlen]);
      if (r === NIL) { this.makechild(q, text[pos + this.matchlen], pos); return; }
      this.matchlen++;
    }
    let t = prev[r];
    prev[pos] = t;
    next[t] = pos;
    t = next[r];
    next[pos] = t;
    prev[t] = pos;
    parent[pos] = q;
    parent[r] = NIL;
    next[r] = pos;
  }
  remove() {
    const { next, prev, parent, position, pos } = this, D = DICSIZ;
    if (parent[pos] === NIL) return;
    let r = prev[pos], s = next[pos];
    next[r] = s;
    prev[s] = r;
    r = parent[pos];
    parent[pos] = NIL;
    if (r >= D || --this.childcount[r] > 1) return;
    let t = position[r] & ~PERC, u, q = parent[r];
    if (t >= pos) t -= D;
    s = t;
    while ((u = position[q]) & PERC) {
      u &= ~PERC;
      if (u >= pos) u -= D;
      if (u > s) s = u;
      position[q] = s | D;
      q = parent[q];
    }
    if (q < D) {
      if (u >= pos) u -= D;
      if (u > s) s = u;
      position[q] = s | D | PERC;
    }
    s = this.child(r, this.text[t + this.level[r]]);
    t = prev[s];
    u = next[s];
    next[t] = u;
    prev[u] = t;
    t = prev[r];
    next[t] = s;
    prev[s] = t;
    t = next[r];
    prev[t] = s;
    next[s] = t;
    parent[s] = parent[r];
    parent[r] = NIL;
    next[r] = this.avail;
    this.avail = r;
  }
  step() {
    this.remainder--;
    if (++this.pos === 2 * DICSIZ) {
      this.text.copyWithin(0, DICSIZ);
      this.remainder += this.fill(DICSIZ + MAXMATCH, DICSIZ);
      this.pos = DICSIZ;
    }
    this.remove();
    this.insert();
  }
}

// data -> blocks of tokens: a literal n, or [length, distance]
function parse(data) {
  const m = new Matcher(data), blocks = [];
  let blk = [], used = 0, k = 0;
  const output = (tok, size) => {
    if (k++ % 8 === 0) {
      if (used >= BUFSIZ - 24) { blocks.push(blk); blk = []; used = 0; }
      used++;
    }
    blk.push(tok);
    used += size;
  };
  const clip = () => { m.matchlen = Math.min(m.matchlen, m.remainder); };
  clip();
  while (m.remainder > 0) {
    const n = m.matchlen, p = m.matchpos;
    m.step();
    clip();
    if (m.matchlen > n || n < THRESHOLD) output(m.text[m.pos - 1], 1);
    else {
      output([n, ((m.pos - p - 2) & (DICSIZ - 1)) + 1], 3);
      for (let i = 1; i < n; i++) m.step();
      clip();
    }
  }
  blocks.push(blk);
  return blocks;
}

// Huffman code lengths (16 at most), or [null, the only symbol]
function lengths(count) {
  const n = count.length, freq = [...count], heap = [0], order = [], kids = [];
  count.forEach((f, i) => { if (f) heap.push(i); });
  if (heap.length < 3) return [null, heap[1] ?? 0];
  const down = (i) => {
    const k = heap[i];
    for (let j; (j = 2 * i) < heap.length; i = j) {
      if (j + 1 < heap.length && freq[heap[j]] > freq[heap[j + 1]]) j++;
      if (freq[k] <= freq[heap[j]]) break;
      heap[i] = heap[j];
    }
    heap[i] = k;
  };
  for (let i = (heap.length - 1) >> 1; i; i--) down(i);
  let k = n;
  for (;; k++) {
    const i = heap[1];
    if (i < n) order.push(i);
    heap[1] = heap.pop();
    down(1);
    const j = heap[1];
    if (j < n) order.push(j);
    freq[k] = freq[i] + freq[j];
    kids[k] = [i, j];
    heap[1] = k;
    down(1);
    if (heap.length <= 2) break;
  }
  const cnt = Array(17).fill(0), stack = [[k, 0]];
  while (stack.length) {
    const [s, d] = stack.pop();
    if (s < n) cnt[Math.min(d, 16)]++;
    else for (const c of kids[s]) stack.push([c, d + 1]);
  }
  let cum = 0;
  for (let i = 1; i <= 16; i++) cum += cnt[i] * 2 ** (16 - i);
  for (; cum !== 65536; cum--) {
    cnt[16]--;
    for (let i = 15; i; i--) if (cnt[i]) { cnt[i]--; cnt[i + 1] += 2; break; }
  }
  const lens = Array(n).fill(0);
  let at = 0;
  for (let i = 16; i; i--) for (let j = cnt[i]; j; j--) lens[order[at++]] = i;
  return [lens];
}

class Out {
  constructor() { this.out = []; this.v = 0; this.n = 0; }
  put(n, x) {
    while (n--) {
      this.v = this.v << 1 | x >> n & 1;
      if (++this.n === 8) { this.out.push(this.v); this.v = this.n = 0; }
    }
  }
}

const used = (lens) => { let n = lens.length; while (n && !lens[n - 1]) n--; return n; };
const bitLength = (p) => 32 - Math.clz32(p);

function runs(lens, n) {
  const ops = [];
  for (let i = 0; i < n;) {
    if (lens[i]) { ops.push([lens[i++] + 2, 0, 0]); continue; }
    let c = 0;
    while (i < n && !lens[i]) { i++; c++; }
    if (c <= 2) while (c--) ops.push([0, 0, 0]);
    else if (c <= 18) ops.push([1, 4, c - 3]);
    else if (c === 19) ops.push([0, 0, 0], [1, 4, 15]);
    else ops.push([2, CBIT, c - 20]);
  }
  return ops;
}

function writePt(o, lens, only, nbit, special) {
  if (!lens) { o.put(nbit, 0); o.put(nbit, only); return; }
  const n = used(lens);
  o.put(nbit, n);
  for (let i = 0; i < n;) {
    const k = lens[i++];
    if (k <= 6) o.put(3, k);
    else o.put(k - 3, 2 ** (k - 3) - 2);
    if (i === special) {
      while (i < 6 && !lens[i]) i++;
      o.put(2, (i - 3) & 3);
    }
  }
}

function writeBlock(o, blk) {
  const cf = Array(NC).fill(0), pf = Array(NP).fill(0);
  for (const t of blk) {
    if (typeof t === "number") cf[t]++;
    else { cf[t[0] + 253]++; pf[bitLength(t[1] - 1)]++; }
  }
  o.put(16, blk.length);
  const table = (lens, only) => lens ? codes(lens) : { [only]: [0, 0] };
  const [clen, conly] = lengths(cf);
  if (!clen) for (const [nb, v] of [[TBIT, 0], [TBIT, 0], [CBIT, 0], [CBIT, conly]]) o.put(nb, v);
  else {
    const n = used(clen), ops = runs(clen, n), tf = Array(NT).fill(0);
    for (const [s] of ops) tf[s]++;
    const [tlen, tonly] = lengths(tf), tc = table(tlen, tonly);
    writePt(o, tlen, tonly, TBIT, 3);
    o.put(CBIT, n);
    for (const [s, nb, v] of ops) { o.put(tc[s][1], tc[s][0]); o.put(nb, v); }
  }
  const [plen, ponly] = lengths(pf), cc = table(clen, conly), pc = table(plen, ponly);
  writePt(o, plen, ponly, PBIT, -1);
  for (const t of blk) {
    if (typeof t === "number") { o.put(cc[t][1], cc[t][0]); continue; }
    const p = t[1] - 1, q = bitLength(p), c = cc[t[0] + 253];
    o.put(c[1], c[0]);
    o.put(pc[q][1], pc[q][0]);
    if (q > 1) o.put(q - 1, p & (2 ** (q - 1) - 1));
  }
}

const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);

export function pack(data) {
  if (!data.length) throw new PatchError("nothing to pack");
  const o = new Out();
  for (const blk of parse(data)) writeBlock(o, blk);
  o.put(7, 0);
  const blob = new Uint8Array(HEADER + o.out.length), crc = crc16(data);
  blob.set([0x53, 0x51, 0x45, 0x5a]);
  put32(blob, 4, o.out.length);
  put32(blob, 8, data.length);
  blob.set([crc & 0xff, crc >> 8], 12);
  blob.set(o.out, HEADER);
  if (!same(unpack(blob), data)) throw new PatchError("packer self-check failed");
  return blob;
}

// ---- the update file ----

function sum16(b, lo, hi) {
  let s = 0;
  for (let i = lo; i < hi; i += 2) s += b[i] | b[i + 1] << 8;
  return s & 0xffff;
}

function balance(b, lo, hi, at) {
  b[at] = b[at + 1] = 0;
  const v = -sum16(b, lo, hi) & 0xffff;
  b[at] = v & 0xff;
  b[at + 1] = v >> 8;
}

const hex = (n) => n.toString(16).padStart(8, "0");
const hexOf = (b) => Array.from(b, (v) => v.toString(16).padStart(2, "0")).join("");

function apply(image, changes, allowed, part) {
  const out = image.slice(), done = new Set();
  for (const { at, old, now } of changes) {
    const o = at - BASE;
    if (!now.length || old.length !== now.length || !allowed(at, at + now.length)
        || now.some((_, i) => done.has(at + i))) {
      throw new PatchError(`${part}: a change at ${hex(at)} is not allowed`);
    }
    const there = out.subarray(o, o + old.length);
    if (!same(there, old)) throw new PatchError(`${part}: unexpected bytes at ${hex(at)}: ${hexOf(there.slice(0, 16))}`);
    out.set(now, o);
    now.forEach((_, i) => done.add(at + i));
  }
  return out;
}

// Only for Korg's exact file: patch() has checked its SHA-256, and checks the result's.
function make(vsb, data) {
  const out = vsb.slice(), body = out.subarray(HDR);
  body.set(apply(body.slice(0, MAIN), data.main, (a, b) => a >= BASE + BOOT_END && b <= CODE_END, "main"));

  // The packed voice image is followed by its size, then the packed factory programs and their
  // count. The new image has another size, so the rest moves and the table at MAIN is updated.
  const table = (f) => MAIN + u32(body, MAIN + f);
  const blobAt = (o) => body.slice(o, o + HEADER + u32(body, o + 4));
  const at = table(0x10), programs = blobAt(table(0x20)), count = u32(body, table(0x28));
  const voice = apply(unpack(blobAt(at)), data.voice,
    (a, b) => a >= BASE && b <= V_END && (b <= V_USER || a >= V_CODE), "voice");
  body.fill(0xff, at);
  const place = (o, blob, word) => {
    const w = ((o + blob.length + 3) & ~3) + 4;
    if (w + 4 > BODY) throw new PatchError("does not fit in the external flash");
    body.set(blob, o);
    put32(body, w, word);
    return w;
  };
  const size = place(at, pack(voice), voice.length), end = place(size + 4, programs, count);
  put32(body, MAIN + 0x14, size - MAIN);
  put32(body, MAIN + 0x20, size + 4 - MAIN);
  put32(body, MAIN + 0x28, end - MAIN);

  out.set(data.number, 0x2a);
  body.set(data.number, MARK + 12);
  balance(body, 0, MAIN, MAIN_SUM);
  balance(body, MAIN, BODY, EXT_SUM);
  return out;
}

export async function sha256(bytes) {
  return hexOf(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)));
}

/** Korg's file to the tested file, byte for byte, or an error. */
export async function patch(vsb, data) {
  if (await sha256(vsb) !== data.stock.sha256) throw new PatchError("the input isn't Korg's file");
  const out = make(vsb, data);
  if (await sha256(out) !== data.output.sha256) throw new PatchError("the result isn't the tested file");
  return out;
}

// ---- the data file ----

function fromHex(s) {
  if (typeof s !== "string" || !/^([0-9a-f]{2})*$/i.test(s)) throw new Error("not hex");
  return Uint8Array.from(s.match(/../g) ?? [], (h) => parseInt(h, 16));
}

export function load(text) {
  let d;
  try {
    d = JSON.parse(text);
    if (d.format !== FORMAT) throw new PatchError(`the patch data has format ${d.format}, this patcher reads ${FORMAT}`);
    const list = (entries) => entries.map((e) => {
      const now = fromHex(e.new), at = parseInt(e.at, 16);
      if (!(at >= 0)) throw new Error("no address");
      return { at, now, old: "blank" in e ? new Uint8Array(now.length).fill(fromHex(e.blank)[0]) : fromHex(e.old) };
    });
    const number = d.version.split(".").map(Number);
    if (number.length !== 2 || number.some((n) => !(n >= 0 && n <= 99))) throw new Error("no version");
    for (const k of ["stock", "output"]) if (!d[k].sha256 || !d[k].file) throw new Error(`no ${k}`);
    return { ...d, main: list(d.main), voice: list(d.voice), number };
  } catch (e) {
    if (e instanceof PatchError) throw e;
    throw new PatchError(`the patch data is damaged or missing (${e.message})`);
  }
}

/** The versions on offer, from versions.json, each with its patch data. The first is the default.
    read(name) gives the text of a data file. */
export async function loadAll(text, read) {
  try {
    const out = [];
    for (const e of JSON.parse(text)) {
      for (const k of ["version", "title", "about", "data"]) {
        if (typeof e[k] !== "string" || !e[k]) throw new Error("an entry is incomplete");
      }
      if (!/^[\w-][\w.-]*$/.test(e.data)) throw new Error(`not a file name: ${e.data}`);
      const d = load(await read(e.data));
      if (d.version !== e.version) throw new Error(`${e.data} is ${d.version}, not ${e.version}`);
      out.push({ ...d, title: e.title, about: e.about });
    }
    const count = (f) => new Set(out.map(f)).size;
    if (!out.length || count((d) => d.version) < out.length || count((d) => d.stock.sha256) > 1) {
      throw new Error("the versions do not fit together");
    }
    return out;
  } catch (e) {
    if (e instanceof PatchError) throw e;
    throw new PatchError(`the list of versions is damaged or missing (${e.message})`);
  }
}

// ---- which file did the user choose? ----

/** Returns if b is Korg's unmodified file. Otherwise throws WrongFile with a message that helps. */
export async function identify(b, versions) {
  const want = versions[0].stock.file, digest = await sha256(b);
  const text = (lo, hi) => String.fromCharCode(...b.subarray(lo, hi));
  if (digest === versions[0].stock.sha256) return;
  for (const d of versions) {
    if (digest === d.output.sha256) {
      throw new WrongFile(`This file is already patched, to version ${d.version} of this mod. It's ready to install.`);
    }
  }
  if (text(0, 4) === "PK\x03\x04") {
    throw new WrongFile(`This is a zip file. Extract it first, then choose ${want} from the extracted folder.`);
  }
  if (text(-512, -508) === "koly") throw new WrongFile(`This is a disk image, not the firmware file. The patcher needs ${want}.`);
  if (text(0, 16) !== "KORG SYSTEM FILE" || b.length < 0x2c) {
    throw new WrongFile(`This isn't a minilogue xd firmware file. Download the 2.10 updater from Korg and choose ${want}.`);
  }
  if (text(16, 32).replace(/\0+$/, "") !== "minilogue xd") {
    throw new WrongFile("This is a Korg firmware file, but not for the minilogue xd.");
  }
  const version = b[0x2a] * 256 + b[0x2b], korg = 2 * 256 + 10;
  const is = `This is version ${b[0x2a]}.${String(b[0x2b]).padStart(2, "0")}. `;
  if (version < korg) throw new WrongFile(is + "The patch only fits 2.10. Download 2.10 from Korg.");
  if (version > korg) {
    throw new WrongFile(is + "The patch only fits Korg's 2.10. If Korg has released a newer version, " +
      "this patch doesn't support it yet.");
  }
  if (b.length !== HDR + BODY) throw new WrongFile("This file is incomplete or damaged. Download it again from Korg.");
  throw new WrongFile("This file says 2.10 but isn't Korg's original. It may be damaged or modified. " +
    "Download it again from Korg.");
}
