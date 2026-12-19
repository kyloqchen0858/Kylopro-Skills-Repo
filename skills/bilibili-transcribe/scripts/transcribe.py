"""Single Bilibili part to time-coded text. No credentials or media in output."""
import argparse
import http.cookiejar
import json
from pathlib import Path
from urllib.request import Request, build_opener, HTTPCookieProcessor, urlopen
from urllib.parse import urlsplit
import re

HEAD = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"}


def api(client, endpoint):
    with client.open(Request("https://api.bilibili.com/x/" + endpoint, headers=HEAD), timeout=20) as response:
        payload = json.load(response)
    if payload["code"]:
        raise SystemExit(f"Bilibili {payload['code']} on {endpoint.split('?')[0]}")
    return payload["data"]


def subtitles(client, query):
    tracks = api(client, "player/v2?" + query).get("subtitle", {}).get("subtitles") or []
    for track in tracks:
        if not track["lan"].startswith(("zh", "ai-zh")):
            continue
        url = track["subtitle_url"]
        if url.startswith("//"):
            url = "https:" + url
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith((".hdslb.com", ".bilibili.com", ".bilivideo.com")):
            continue
        with urlopen(Request(url, headers=HEAD), timeout=20) as response:
            body = json.load(response)["body"]
        if body:
            return [(item["from"], item["to"], item["content"]) for item in body]


def audio(client, query, duration):
    import av
    import numpy as np
    data = api(client, "player/playurl?" + query + "&qn=80&fnval=16&fourk=0")
    tolerance = min(5, max(1, duration * .01))
    if data.get("is_preview") or abs(data.get("timelength", 0)/1000-duration) > tolerance:
        raise SystemExit("Preview or duration mismatch. Check access and login.")
    tracks = (data.get("dash") or {}).get("audio") or []
    if not tracks:
        raise SystemExit("No DASH audio. Check login and access.")
    track = min(tracks, key=lambda t: t["bandwidth"])
    urls = [track.get("baseUrl") or track["base_url"]] + (track.get("backupUrl") or track.get("backup_url") or [])
    for index, url in enumerate(urls, 1):
        try:
            if not url.startswith("https://"):
                continue
            headers = "".join(f"{k}: {v}\r\n" for k, v in HEAD.items())
            with av.open(url, options={"headers": headers}, timeout=(20, 20)) as source:
                resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
                chunks = [f.to_ndarray().ravel() for frame in source.decode(audio=0)
                          for f in resampler.resample(frame)]
                chunks.extend(f.to_ndarray().ravel() for f in resampler.resample(None))
            if abs(sum(map(len, chunks))/16000-duration) <= tolerance:
                return np.concatenate(chunks).astype("float32") / 32768
            print("Incomplete source", index)
        except Exception as error:
            print("Source", index, type(error).__name__)
    raise SystemExit("No full audio available. No transcript saved.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bv", type=lambda v: v.strip())
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--cookies")
    parser.add_argument("--model", default="small")
    parser.add_argument("--out", type=Path, default=Path("transcripts"))
    args = parser.parse_args()
    if not re.fullmatch(r"BV[a-zA-Z0-9]{10}", args.bv):
        parser.error("Pass a BV ID, not a URL")
    jar = http.cookiejar.MozillaCookieJar()
    if args.cookies:
        jar.load(args.cookies, ignore_discard=True)
    client = build_opener(HTTPCookieProcessor(jar))
    pages = api(client, "player/pagelist?bvid=" + args.bv)
    if not 1 <= args.page <= len(pages):
        parser.error("Invalid part number")
    part = pages[args.page - 1]
    duration = part["duration"]
    query = f"bvid={args.bv}&cid={part['cid']}"
    stem = args.out / f"{args.bv}-P{args.page}"
    if any(stem.with_suffix(ext).exists() for ext in (".json", ".txt")):
        parser.error("Output exists. Choose another --out directory.")
    segments = None
    source = "bilibili"
    if args.cookies:
        try:
            if api(client, "web-interface/nav").get("isLogin"):
                segments = subtitles(client, query)
            else:
                print("No active login")
        except (Exception, SystemExit) as error:
            print("Login or subtitles unavailable", type(error).__name__)
    if not segments:
        samples = audio(client, query, duration)
        source = "faster-whisper"
        from faster_whisper import WhisperModel
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        result, _ = model.transcribe(samples, language="zh", beam_size=3, vad_filter=True)
        segments = [(s.start, s.end, s.text.strip()) for s in result if s.text.strip()]
    if not segments:
        raise SystemExit("Empty transcript")
    status = "tail-review-needed" if abs(segments[-1][1]-duration) > max(5, duration*.01) else "tail-ok"
    payload = dict(bvid=args.bv, page=args.page, cid=part["cid"], duration=duration, source=source,
                   status=status, segments=[dict(start=a, end=b, text=t) for a,b,t in segments])
    args.out.mkdir(parents=True, exist_ok=True)
    for ext, body in [(".json", json.dumps(payload, ensure_ascii=False, indent=2)),
                      (".txt", "".join(f"[{a:.2f}-{b:.2f}] {t}\n" for a,b,t in segments))]:
        with stem.with_suffix(ext).open("x", encoding="utf-8") as out:
            out.write(body)
    print(args.bv, source, duration, len(segments), status)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(type(error).__name__ + ": check network, cookie format, dependencies and model")
