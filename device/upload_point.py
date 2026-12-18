"""Reference for a companion computer that receives measurements and a frame from a boat."""
import argparse
import json
import os
import time
from pathlib import Path
import httpx
import mimetypes

def upload(base,packet,frame,token):
    # Caller keeps the packet AND image until success. Never generate a new
    # timestamp, point or run ID during a retry.
    raw=Path(frame).read_bytes()
    if not raw or len(raw)>8388608:
        raise ValueError("Frame must be between 1 byte and 8 MiB")
    mime=mimetypes.guess_type(str(frame))[0]
    if mime not in ("image/jpeg","image/png","image/webp"):
        raise ValueError("Use JPEG, PNG or WebP")
    url=base.rstrip("/")+"/api/telemetry/capture"
    with httpx.Client(headers={"X-Station-Key":token},timeout=100,trust_env=False) as client:
        for attempt in range(3):
            try:
                res=client.post(url,data={"reading":json.dumps(packet)},files={"image":("frame",raw,mime)})
                if res.status_code==429:
                    raise RuntimeError("Quota exhausted. Retain the packet and pause uploads. Retry-After: "+res.headers.get("Retry-After","unknown"))
                if 400<=res.status_code<500:
                    raise RuntimeError(str(res.status_code)+" "+res.text[:250])
                res.raise_for_status()
                return res.json()
            except (httpx.TransportError,httpx.HTTPStatusError):
                if attempt==2:
                    raise
                time.sleep(2**attempt)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("packet",type=Path)
    parser.add_argument("frame",type=Path)
    parser.add_argument("--base",default="http://127.0.0.1:8000")
    args=parser.parse_args()
    result=upload(args.base,json.loads(args.packet.read_text()),args.frame,os.environ.get("STATION_KEY",""))
    print(json.dumps(result,indent=2))
