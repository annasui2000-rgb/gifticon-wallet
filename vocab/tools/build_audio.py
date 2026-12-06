#!/usr/bin/env python3
"""단어장 발음 MP3 생성 스크립트

vocab/index.html 의 WORDS_DATA 를 읽어, 각 단어와 예문의 MP3 를
vocab/audio/ 아래에 만듭니다. 이미 있는 파일은 건너뜁니다(--force 로 재생성).

    python3 vocab/tools/build_audio.py            # 새 단어 것만 생성
    python3 vocab/tools/build_audio.py --force    # 전부 다시 생성

필요: edge-tts (pip install edge-tts), ffmpeg
파일 이름: <단어키>-w.mp3 (단어), <단어키>-s.mp3 (예문)
"""
import argparse
import asyncio
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # .../vocab
HTML = ROOT / "index.html"
OUT = ROOT / "audio"
VOICE = "en-US-JennyNeural"


def word_key(word: str) -> str:
    """앱(JS)의 audioKey() 와 같은 규칙이어야 합니다."""
    k = word.strip().lower()
    k = re.sub(r"[^a-z0-9]+", "-", k)
    return k.strip("-")


def load_words():
    src = HTML.read_text(encoding="utf-8")
    block = src.split('<script id="words-data">')[1].split("</script>")[0]
    # JSON 이 아닌 JS 객체 리터럴이라 정규식으로 필드를 뽑습니다.
    items = []
    for m in re.finditer(r"\{[^{}]*?word:\"([^\"]+)\"[^{}]*?example:\"([^\"]*)\"", block, re.S):
        items.append({"word": m.group(1), "example": m.group(2)})
    return items


async def tts(text: str, path: Path, rate: str):
    import edge_tts
    tmp = path.with_suffix(".raw.mp3")
    com = edge_tts.Communicate(text, VOICE, rate=rate)
    await com.save(str(tmp))
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp),
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad=pad_dur=0.15",
         "-ar", "24000", "-ac", "1", "-b:a", "48k", str(path)],
        check=True,
    )
    tmp.unlink(missing_ok=True)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    words = load_words()
    if not words:
        sys.exit("WORDS_DATA 를 읽지 못했습니다.")
    print(f"{len(words)}개 항목")

    made = skipped = 0
    for w in words:
        key = word_key(w["word"])
        jobs = [(w["word"], OUT / f"{key}-w.mp3", "-8%")]
        if w.get("example"):
            jobs.append((w["example"], OUT / f"{key}-s.mp3", "-4%"))
        for text, path, rate in jobs:
            if path.exists() and not args.force:
                skipped += 1
                continue
            for attempt in range(3):
                try:
                    await tts(text, path, rate)
                    break
                except Exception as e:  # 네트워크 일시 오류 재시도
                    if attempt == 2:
                        print(f"  실패: {text[:40]} ({e})")
                    await asyncio.sleep(1.5)
            else:
                continue
            made += 1
            print(f"  {path.name}: {text[:50]}")
    print(f"생성 {made}개 / 건너뜀 {skipped}개 → {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
