#!/usr/bin/env python3
"""GitHub Actions shard worker: download remaining TRexBackUp media by post ID
from public preview, transcribe (faster-whisper base fa int8, same settings as
local pool) / OCR (tesseract fas+eng psm11), write outputs mirroring work/ layout.
Usage: shard.py <shard_index> <num_shards> [manifest.json] [outdir]
Balanced assignment: greedy by weight (audio duration sec, photo ~25s est).
Idempotent: existing outputs skipped. Failures listed in failures.json, exit 0
if >=90% of shard succeeded so artifacts still upload."""
import os, sys, re, json, html, time, urllib.request, subprocess
import multiprocessing as mp

UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}

def fetch(url, tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:
            last = e; time.sleep(2 * (i + 1))
    raise last

def media_urls(post):
    """Return (voice/audio urls, photo urls) in page order from embed preview."""
    h = fetch(f'https://t.me/TRexBackUp/{post}?embed=1').decode('utf-8', 'ignore')
    voices = []
    for m in re.finditer(r'<audio[^>]*src="([^"]+)"', h):
        u = html.unescape(m.group(1))
        if u not in voices: voices.append(u)
    videos = []
    for m in re.finditer(r'<video[^>]*src="([^"]+)"', h):
        u = html.unescape(m.group(1))
        if u not in videos: videos.append(u)
    photos = []
    for m in re.finditer(r"tgme_widget_message_photo_wrap[^>]*background-image:url\('([^']+)'\)", h):
        if m.group(1) not in photos: photos.append(m.group(1))
    return voices, videos, photos

def download_item(item, tmpdir):
    voices, videos, photos = media_urls(item['post'])
    if item['type'] == 'audio':
        # .wav stems are extracted video audio; .ogg are voice notes
        urls = videos if item['src_name'].endswith('.wav') else (voices or videos)
    else:
        urls = photos
    idx = item['idx']
    if idx >= len(urls):
        # single-media posts sometimes stored with _0; fall back to first
        if len(urls) == 1: idx = 0
        else: raise RuntimeError(f"post {item['post']}: need idx {idx}, found {len(urls)} urls")
    data = fetch(urls[idx])
    if len(data) < 200: raise RuntimeError(f"post {item['post']}: tiny download {len(data)}B")
    ext = os.path.splitext(item['src_name'])[1]
    path = os.path.join(tmpdir, f"{item['post']}_{idx}{ext}")
    open(path, 'wb').write(data)
    return path

def asr_worker(q, rq):
    os.environ.update(OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    from faster_whisper import WhisperModel
    model = WhisperModel('base', device='cpu', compute_type='int8', cpu_threads=1)
    while True:
        item = q.get()
        if item is None: break
        try:
            src = download_item(item, item['_tmp'])
            segs, info = model.transcribe(src, language='fa', beam_size=1, vad_filter=True,
                                          condition_on_previous_text=False, temperature=0)
            lines = [f"[{int(s.start//60)}:{int(s.start%60):02d}] {s.text.strip()}" for s in segs]
            out = os.path.join(item['_outdir'], item['out_rel'])
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
            rq.put(('ok', item['out_rel']))
        except Exception as e:
            rq.put(('fail', item['out_rel'], repr(e)))

def ocr_worker(q, rq):
    while True:
        item = q.get()
        if item is None: break
        try:
            src = download_item(item, item['_tmp'])
            r = subprocess.run(['tesseract', src, 'stdout', '-l', 'fas+eng', '--psm', '11'],
                               capture_output=True, timeout=300)
            if r.returncode != 0:
                raise RuntimeError(f"tesseract rc={r.returncode} {r.stderr[:200]!r}")
            out = os.path.join(item['_outdir'], item['out_rel'])
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, 'wb').write(r.stdout)
            if item['kind'] == 'ocr_dir_done':
                open(out + '.done', 'wb').write(b'0')
            rq.put(('ok', item['out_rel']))
        except Exception as e:
            rq.put(('fail', item['out_rel'], repr(e)))

def assign(manifest, shard, nshards):
    def weight(it):
        return (it['duration'] or 300) if it['type'] == 'audio' else 25
    loads = [0.0] * nshards; mine = []
    for it in sorted(manifest, key=weight, reverse=True):
        s = min(range(nshards), key=lambda i: loads[i])
        loads[s] += weight(it)
        if s == shard: mine.append(it)
    return mine, loads

def main():
    shard, nshards = int(sys.argv[1]), int(sys.argv[2])
    manifest_path = sys.argv[3] if len(sys.argv) > 3 else 'manifest.json'
    outdir = sys.argv[4] if len(sys.argv) > 4 else 'out'
    manifest = json.load(open(manifest_path))
    mine, loads = assign(manifest, shard, nshards)
    print(f"shard {shard}/{nshards}: {len(mine)} items "
          f"({sum(i['type']=='audio' for i in mine)} audio, {sum(i['type']=='photo' for i in mine)} photo), "
          f"est load {loads[shard]/3600:.2f}h audio-equiv", flush=True)
    tmp = os.path.join(outdir, '_tmp'); os.makedirs(tmp, exist_ok=True)
    todo = []
    for it in mine:
        if os.path.exists(os.path.join(outdir, it['out_rel'])): continue
        it['_tmp'] = tmp; it['_outdir'] = outdir; todo.append(it)
    ctx = mp.get_context('fork'); rq = ctx.Queue()
    queues = {'audio': ctx.Queue(), 'photo': ctx.Queue()}
    procs = []
    for _ in range(3):
        p = ctx.Process(target=asr_worker, args=(queues['audio'], rq), daemon=True); p.start(); procs.append(p)
    for _ in range(1):
        p = ctx.Process(target=ocr_worker, args=(queues['photo'], rq), daemon=True); p.start(); procs.append(p)
    for it in todo: queues[it['type']].put(it)
    for _ in range(3): queues['audio'].put(None)
    queues['photo'].put(None)
    ok = 0; failures = []
    for _ in range(len(todo)):
        msg = rq.get()
        if msg[0] == 'ok': ok += 1
        else: failures.append({'out_rel': msg[1], 'error': msg[2]})
        if (ok + len(failures)) % 50 == 0:
            print(f"progress {ok+len(failures)}/{len(todo)} ok={ok} fail={len(failures)}", flush=True)
    json.dump(failures, open(os.path.join(outdir, 'failures.json'), 'w'), indent=1)
    print(f"DONE shard {shard}: ok={ok} fail={len(failures)} of {len(todo)}", flush=True)
    for f in failures[:20]: print('FAIL', f)
    sys.exit(0 if not todo or ok >= 0.9 * len(todo) else 1)

if __name__ == '__main__':
    main()
