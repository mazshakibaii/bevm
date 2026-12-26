"""compare.py TESTS HOST OUT SHARD SHARDS: run every block of the tests through HOST and compare it with its header.

Writes the counts to OUT.json and every difference to OUT.diff. Each test runs twice, with and without records."""
import collections, hashlib, json, re, subprocess, sys
path, host, out, shard, shards = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
n = collections.Counter(); log = open(out + '.diff', 'w')
h = lambda x: x[2:] if len(x) % 2 == 0 else '0' + x[2:]
z = lambda x: h(x) or '00'
i = lambda x: int(x, 16)
def item(b, at):
    """(payload start, end, is list) of the RLP item at `at`"""
    c = b[at]
    if c < 0x80: return at, at + 1, False
    if c < 0xb8: return at + 1, at + 1 + c - 0x80, False
    if c < 0xc0: w = c - 0xb7; s = at + 1 + w; return s, s + int.from_bytes(b[at+1:s], 'big'), False
    if c < 0xf8: return at + 1, at + 1 + c - 0xc0, True
    w = c - 0xf7; s = at + 1 + w; return s, s + int.from_bytes(b[at+1:s], 'big'), True
def items(b, at):
    s, e, _ = item(b, at); r = []
    while s < e:
        x = item(b, s); r.append((s,) + x); s = x[1]
    return r
def raws(rlp):
    b = bytes.fromhex(rlp[2:]); top = items(b, 0)
    return [(b[at:e] if l else b[s:e]).hex() for at, s, e, l in items(b, top[1][0])]
def fork(net, time):
    m = re.fullmatch(r'(.+?)To(.+)AtTime15k', net)
    return net if not m else m[1] if time < 15000 else m[2] if m[2] == 'Amsterdam' else 'Amsterdam' + m[2]
def block(d, b, hd, plain):
    f = fork(d['network'], i(hd['timestamp']))
    if f not in d['config']['blobSchedule']: raise SystemExit('fork ' + f)
    ams = 'blockAccessListHash' in hd
    fr = d['config']['blobSchedule'][f]['baseFeeUpdateFraction']
    L = ['B %s %s' % ('Amsterdam' if ams else 'Osaka', ' '.join(z(hd.get(k, '0x00')) for k in ('number', 'timestamp', 'coinbase', 'gasLimit', 'baseFeePerGas', 'mixHash', 'excessBlobGas')) + ' ' + z(fr) + ' ' + ' '.join(z(hd.get(k, '0x00')) for k in ('slotNumber', 'parentBeaconBlockRoot', 'parentHash', 'hash')))]
    L += ['X ' + r for r in raws(b['rlp'])]
    ws = b['withdrawals'] if 'withdrawals' in b else b['rlp_decoded']['withdrawals']
    L += ['W %s %s' % (z(w['address']), z('0x%064x' % (i(w['amount']) * 10**9))) for w in ws]
    return L + ['E ' + ('plain' if plain else 'list')]
def script(d, bad=None, plain=False):
    L = ['T %s %s' % (d['n'], z(d['config']['chainid']))]
    for a, v in d['pre'].items():
        L.append('a %s %s %s %s' % (z(a), z(v['nonce']), z(v['balance']), h(v['code'])))
        L += ['s %s %s %s' % (z(a), z(k), z(x)) for k, x in v['storage'].items()]
    g = d['genesisBlockHeader']; L.append('H %s %s' % (z(g['number']), z(g['hash'])))
    for k, b in enumerate(d['blocks']):
        if 'blockHeader' in b: L += block(d, b, b['blockHeader'], plain)
        elif k == bad: L += block(d, b, b['rlp_decoded']['blockHeader'], plain)
        if k == bad: break
    if bad is None: L.append('D')
    return L
def call(scripts):
    r = subprocess.run([host], input='\n'.join('\n'.join(s) for s in scripts) + '\n', capture_output=True, text=True)
    runs = []
    for l in r.stdout.splitlines():
        f = l.split(' ')
        if f[0] == 'T': runs.append({'blocks': [], 'dump': [], 'done': False})
        elif f[0] == 'E': runs[-1]['blocks'].append([])
        elif f[0] == 'D': runs[-1]['done'] = True
        elif f[0] in 'as': runs[-1]['dump'].append(l)
        else: runs[-1]['blocks'][-1].append(f)
    return r.returncode, runs, r.stderr[-300:]
DEPOSIT, EVENT = '00000000219ab540356cbb839cbe05303d7705fa', '649bbc62d0e31342afea4e5cd82d4049e7e1ee912fc0889aa790803be39038c5'
def requests(lines):
    dep = b''
    for f in lines:
        if f[0] == 'L' and f[1][24:] == DEPOSIT and f[2][:64] == EVENT:
            x = bytes.fromhex(f[3])
            if len(x) != 576: return 'bad deposit'
            dep += x[192:240] + x[288:320] + x[352:360] + x[416:512] + x[544:552]
    rs = ([b'\0' + dep] if dep else []) + [bytes.fromhex(f[1]) for f in lines if f[0] == 'Q' and len(f[1]) > 2]
    return hashlib.sha256(b''.join(hashlib.sha256(r).digest() for r in rs)).hexdigest()
def judge(d, k, b, hd, lines):
    """Compare a block that ran; the names of what differs"""
    ams = 'blockAccessListHash' in hd; bad = []
    x = [f for f in lines if f[0] == 'X']
    if x: return ['ended: ' + ' '.join(x[0][1:])]
    G = [f for f in lines if f[0] == 'G'][0]; R = [f for f in lines if f[0] == 'R']
    used = max(int(G[1]), int(G[2])) if ams else sum(int(f[2]) for f in R)
    if used != i(hd['gasUsed']): bad.append('gasUsed')
    if requests(lines) != hd['requestsHash'][2:]: bad.append('requestsHash')
    if 'receipts' in b:
        n['runs with receipts to compare'] += 1
        tot = 0; ok = len(R) == len(b['receipts'])
        for f, r in zip(R, b['receipts']):
            tot += int(f[2]); ok &= tot == i(r['cumulativeGasUsed']) and (f[1] == 'true') == r['status']
        L = [(f[1][24:], f[2], f[3]) for f in lines if f[0] == 'L']
        E = [(z(l['address']), ''.join(t[2:] for t in l['topics']), l['data'][2:]) for r in b['receipts'] for l in r['logs']]
        if not ok: bad.append('receipts')
        if L != E: bad.append('logs')
    if ams:
        A = [f for f in lines if f[0] == 'A']
        if A:
            if A[0][1] != hd['blockAccessListHash'][2:]: bad.append('list'); log.write('%s block %d\n got %s\n want %s\n' % (d['id'], k, A[0][3], json.dumps(b.get('blockAccessList'))))
            if int(A[0][2]) > i(hd['gasLimit']) // 2000: bad.append('items')
    return bad
def dump(accounts):
    s = set()
    for a, v in accounts.items():
        s.add('a %064x %d %064x %s' % (i(a), i(v['nonce']), i(v['balance']), v['code'][2:]))
        for k, x in v['storage'].items():
            if i(x): s.add('s %064x %064x %064x' % (i(a), i(k), i(x)))
    return s
def flush(batch):
    if not batch: return
    for plain in (False, True):
        tag = 'plain ' if plain else ''
        code, runs, err = call([script(d, plain=plain) for d in batch])
        if code or len(runs) != len(batch):
            if len(batch) > 1:
                for d in batch: flush([d])
                return
            n[tag + 'HOST FAILED'] += 1; log.write('%s host %d %s\n' % (batch[0]['id'], code, err))
            n[tag + 'valid Amsterdam: not run, host failed'] += sum('blockAccessListHash' in b.get('blockHeader', {}) for b in batch[0]['blocks']); return
        for d, r in zip(batch, runs):
            valid = [(k, b) for k, b in enumerate(d['blocks']) if 'blockHeader' in b]; assert len(valid) == len(r['blocks'])
            if not plain: d['lines'] = r
            for (k, b), lines in zip(valid, r['blocks']):
                hd = b['blockHeader']; ams = 'Amsterdam' if 'blockAccessListHash' in hd else 'older'
                bad = judge(d, k, b, hd, lines)
                n['%svalid %s: total' % (tag, ams)] += 1
                if bad and bad[0].startswith('ended'): n['%svalid %s: %s' % (tag, ams, bad[0])] += 1; log.write('%s block %d %s\n' % (d['id'], k, bad[0]))
                else:
                    n['%svalid %s: ran' % (tag, ams)] += 1
                    if ams == 'Amsterdam' and not plain: n['valid Amsterdam: list ' + ('different' if 'list' in bad else 'equal')] += 1
                    for x in bad: n['%svalid %s: differs in %s' % (tag, ams, x)] += 1; log.write('%s%s block %d differs in %s\n' % (tag, d['id'], k, x))
            if 'postState' in d:
                same = set(r['dump']) == dump(d['postState']); n[tag + 'post state ' + ('equal' if same else 'different')] += 1
                if not same: log.write('%s%s post state\n  extra %s\n  missing %s\n' % (tag, d['id'], sorted(set(r['dump']) - dump(d['postState']))[:4], sorted(dump(d['postState']) - set(r['dump']))[:4]))
            else: n[tag + 'post state not given'] += 1
            if plain:
                cut = lambda bs: [[f for f in ls if f[0] != 'A'] for ls in bs]
                same = cut(d['lines']['blocks']) == cut(r['blocks']) and set(d['lines']['dump']) == set(r['dump'])
                n['test: record and no record ' + ('agree' if same else 'DISAGREE')] += 1
                if not same: log.write(d['id'] + ' record changes result\n')
    # Blocks that must be refused for their list or their system calls: each alone, after the valid ones before it.
    for d in batch:
        for k, b in enumerate(d['blocks']):
            if 'blockHeader' in b: continue
            e = b['expectException']; n['invalid: total'] += 1
            if not re.search('ACCESS_LIST|BAL_|SYSTEM_CONTRACT|INVALID_REQUESTS', e): n['invalid: not run, not about lists or system calls'] += 1; continue
            if 'rlp_decoded' not in b: n['invalid: not run, no decoded block'] += 1; continue
            code, runs, err = call([script(d, bad=k)])
            if code: n['invalid: HOST FAILED ' + e] += 1; continue
            hd = b['rlp_decoded']['blockHeader']
            bad = judge(d, k, {}, hd, runs[0]['blocks'][-1]) if 'blockAccessListHash' in hd else ['no list hash in header']
            # A header may hold the hash of a wrong list: then the list in the block differs from the header or from ours.
            n['invalid %s: %s' % (e, ', '.join(bad) or 'NOTHING DIFFERS')] += 1
            log.write('invalid %s block %d %s: %s\n' % (d['id'], k, e, bad))
batch = []; size = 0
for at, l in enumerate(open(path)):
    if at % shards != shard: continue
    d = json.loads(l); d['n'] = at; n['tests'] += 1; batch.append(d); size += len(l)
    if len(batch) >= 100 or size > 20_000_000: flush(batch); batch = []; size = 0
flush(batch)
json.dump(n, open(out + '.json', 'w'), indent=1)
for k, v in sorted(n.items()): print(v, k)
