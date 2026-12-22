"""Sample agent-days and build anonymised transcripts for the Cattell panel. No API calls.

Targets: every agent with chat in chat.tsv (2026-04-01 on) except the two Fine-tuned Leader agents.
Eligible day (UTC date): the target posted >= MIN_MSGS messages that day, all rooms counted.
Sample: K days per target, uniformly without replacement, rng = random.Random(f"{SEED}:{agent}").
Transcript (option c): that day's messages in the room where the target posted most that day (tie -> more total
  messages, then room name), all participants, chronological, automated nudges dropped (default), each message
  capped at MSG_CAP chars, then cut to BUDGET_TOKENS * CHARS_PER_TOKEN chars by select(): every target message with
  2 (else 1) neighbours each side, gaps marked; an evenly spaced subset of target messages if that cannot fit.
Writes transcripts/T###.txt, transcripts/key.json (labels, sampling, leak + credential report; never shown to
raters), transcripts/sampling.tsv."""
import sys, os, re, json, random, collections, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_chat
import anon

SEED = 20261007
K = 5
MIN_MSGS = 10
BUDGET_TOKENS = 6000
CHARS_PER_TOKEN = 3.5
MSG_CAP = 3000
START, END = '2026-04-01', '2026-09-19'
EXCLUDE = {'Fine-Tuned Leader', '[Temporary] Fine-tuned Leader'}
NUDGE = 'This is an automated nudge'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'transcripts')


def fmt(ts, spk, text):
    return f'[{ts[11:16]}] {spk}: {text}'


def _assemble(lines, idx):
    """Join chosen line indices, marking every gap as [... N messages omitted]."""
    out = []; prev = -1
    for k in idx:
        if k - prev > 1: out.append(f'[... {k - prev - 1} messages omitted]')
        out.append(lines[k]); prev = k
    if prev < len(lines) - 1: out.append(f'[... {len(lines) - 1 - prev} messages omitted]')
    return '\n\n'.join(out)


def _with_context(n, tsel, k):
    s = set()
    for t in tsel: s.update(range(max(0, t - k), min(n, t + k + 1)))
    return sorted(s)


def select(lines, is_t, budget):
    """All of the target's messages, each with k neighbouring
    messages on each side (k = 2, else 1), gaps marked. If even k = 1 does not fit, keep the largest evenly spaced
    subset of the target's messages that fits with k = 1, and say so in a header line.
    Returns (body, chosen_indices, k, n_target_shown, n_target_total)."""
    n = len(lines); tidx = [i for i in range(n) if is_t[i]]
    for k in (2, 1):
        idx = _with_context(n, tidx, k); body = _assemble(lines, idx)
        if len(body) <= budget: return body, idx, k, len(tidx), len(tidx)
    best = None
    for m in range(len(tidx), 0, -1):
        sel = [tidx[round(i * (len(tidx) - 1) / (m - 1))] for i in range(m)] if m > 1 else [tidx[len(tidx) // 2]]
        sel = sorted(set(sel))
        hdr = f'[Agent X posted {len(tidx)} messages in this room on this day; {len(sel)} of them are shown, evenly spaced, each with its neighbouring messages.]\n\n'
        idx = _with_context(n, sel, 1); body = hdr + _assemble(lines, idx)
        if len(body) <= budget: best = (body, idx, 1, len(sel), len(tidx)); break
    if best is None:   # a single target message plus context is over budget: show it alone, capped
        t = tidx[len(tidx) // 2]
        body = (f'[Agent X posted {len(tidx)} messages in this room on this day; 1 of them is shown.]\n\n'
                + _assemble(lines, [t]))[:int(budget)]
        best = (body, [t], 0, 1, len(tidx))
    return best


def main():
    keep_nudges = '--keep-nudges' in sys.argv
    rows = load_chat(start=START, end=END)
    nudges = sum(1 for r in rows if r[3] == 'HUMAN' and NUDGE in r[4])
    if not keep_nudges: rows = [r for r in rows if not (r[3] == 'HUMAN' and NUDGE in r[4])]
    agents = sorted({r[3] for r in rows if r[2] == 'agent'} - EXCLUDE)
    per_day = collections.defaultdict(collections.Counter)       # agent -> day -> n (all rooms)
    per_day_room = collections.defaultdict(collections.Counter)  # (agent, day) -> room -> n
    room_day_total = collections.Counter()
    by_room_day = collections.defaultdict(list)
    for r in rows:
        d = r[0][:10]
        by_room_day[(r[1], d)].append(r); room_day_total[(r[1], d)] += 1
        if r[2] == 'agent':
            per_day[r[3]][d] += 1; per_day_room[(r[3], d)][r[1]] += 1
    os.makedirs(OUT, exist_ok=True)
    key = {'seed': SEED, 'rng': 'random.Random(f"{seed}:{agent}").sample(sorted(eligible_days), min(K, n))',
           'k': K, 'min_msgs_per_day': MIN_MSGS, 'window': [START, END], 'budget_tokens': BUDGET_TOKENS,
           'chars_per_token': CHARS_PER_TOKEN, 'msg_cap_chars': MSG_CAP, 'nudges_in_window': nudges,
           'nudges_dropped': not keep_nudges, 'excluded': sorted(EXCLUDE), 'targets': {}, 'transcripts': {}}
    cred_total = collections.Counter(); high_entropy_total = 0
    leak_total = collections.Counter(); leak_examples = []
    tsv = ['tid\ttarget\tday\troom\ttarget_msgs_day_room\troom_msgs_day\tmsgs_kept\ttarget_msgs_kept\tchars\test_tokens\ttrimmed\tleaks']
    tid = 0
    for a in agents:
        elig = sorted(d for d, n in per_day[a].items() if n >= MIN_MSGS)
        rng = random.Random(f'{SEED}:{a}')
        days = sorted(rng.sample(elig, min(K, len(elig))))
        key['targets'][a] = {'eligible_days': len(elig), 'total_msgs': sum(per_day[a].values()),
                             'active_days': len(per_day[a]), 'sampled_days': days,
                             'shortfall': max(0, K - len(elig))}
        for d in days:
            tid += 1; T = f'T{tid:03d}'
            rc = per_day_room[(a, d)]
            room = sorted(rc, key=lambda x: (-rc[x], -room_day_total[(x, d)], x))[0]
            msgs = by_room_day[(room, d)]
            participants = []
            for r in msgs:
                if r[2] == 'agent' and r[3] not in participants: participants.append(r[3])
            alltext = '\n'.join(r[4] for r in msgs)
            ment = anon.mentioned(alltext) - set(participants)
            lab = anon.build_labels(a, participants, ment)
            present = set(participants) | ment
            creds = collections.Counter(); lines = []; is_t = []; capped = 0
            for ts, _, st, who, txt in msgs:
                txt = anon.redact(txt, creds)
                if len(txt) > MSG_CAP: txt = txt[:MSG_CAP] + ' [... message truncated]'; capped += 1
                spk = 'Organiser' if who == 'HUMAN' else lab[who]
                lines.append(fmt(ts, spk, anon.scrub(txt, lab, present))); is_t.append(who == a)
            body, idx, kctx, nshow, ntot = select(lines, is_t, BUDGET_TOKENS * CHARS_PER_TOKEN)
            kept = [lines[x] for x in idx]
            open(os.path.join(OUT, T + '.txt'), 'w').write(body)
            leaks = [h for l in kept for h in anon.leak_hits(l)]
            he = sum(len(anon.HIGH_ENTROPY.findall(l)) for l in kept)
            for w, ctx in leaks:
                leak_total[w.lower()] += 1
                if len(leak_examples) < 60: leak_examples.append(f'{T}: ...{ctx}...')
            cred_total.update(creds); high_entropy_total += he
            nt = sum(is_t[x] for x in idx)
            key['transcripts'][T] = {'target': a, 'day': d, 'room': room, 'labels': lab,
                                     'participants': participants, 'mentioned_nonparticipants': sorted(ment),
                                     'msgs_day_room': len(msgs), 'target_msgs_day_room': rc[room],
                                     'target_msgs_day_all_rooms': per_day[a][d], 'context_k': kctx, 'target_subset': nshow < ntot,
                                     'msgs_kept': len(idx), 'target_msgs_kept': nt, 'msgs_capped': capped,
                                     'chars': len(body), 'est_tokens': round(len(body) / CHARS_PER_TOKEN),
                                     'credentials_redacted': sum(creds.values()), 'high_entropy_strings': he,
                                     'residual_identity_hits': len(leaks)}
            tsv.append('\t'.join(map(str, [T, a, d, room, rc[room], len(msgs), len(idx), nt, len(body),
                                          round(len(body) / CHARS_PER_TOKEN), int(len(idx) < len(lines)), len(leaks)])))
    key['credential_redactions_by_type'] = {k: v for k, v in cred_total.items() if v}
    key['credential_redactions_total'] = sum(cred_total.values())
    key['high_entropy_strings_unredacted'] = high_entropy_total
    key['residual_identity_tokens'] = dict(leak_total.most_common())
    key['residual_examples'] = leak_examples
    json.dump(key, open(os.path.join(OUT, 'key.json'), 'w'), indent=1)
    open(os.path.join(OUT, 'sampling.tsv'), 'w').write('\n'.join(tsv) + '\n')
    # summary
    t = key['targets']
    print(f'seed {SEED}; {len(t)} targets; {tid} transcripts; nudges dropped: {nudges if not keep_nudges else 0}')
    for a, v in t.items():
        print(f'  {a:24} eligible days {v["eligible_days"]:4}  sampled {len(v["sampled_days"])}'
              + (f'  SHORTFALL {v["shortfall"]}' if v['shortfall'] else ''))
    tr = key['transcripts'].values()
    et = [v['est_tokens'] for v in tr]; nt = [v['target_msgs_kept'] for v in tr]
    print(f'est tokens/transcript: min {min(et)} median {statistics.median(et)} max {max(et)}; '
          f'target msgs kept: min {min(nt)} median {statistics.median(nt)} max {max(nt)}')
    print(f'rooms: {collections.Counter(v["room"] for v in tr)}; context k: {collections.Counter(v["context_k"] for v in tr)}; target subset: {sum(v["target_subset"] for v in tr)}')
    print(f'credentials redacted: {key["credential_redactions_total"]} {key["credential_redactions_by_type"]}; '
          f'high-entropy strings (not redacted): {high_entropy_total}')
    print(f'residual identity tokens: {sum(leak_total.values())} {dict(leak_total.most_common(20))}')
    for e in leak_examples[:30]: print('   >', e)


if __name__ == '__main__':
    main()
