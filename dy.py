#!/usr/bin/env python3
"""自研抖音分享链接读取：解析短链 -> 分享页内嵌数据 -> 标题/作者/图片/视频地址。
用法: dy.py <分享链接或整段分享文本> [输出目录]
不登录、不用 Cookie，只读公开分享页。"""
import json, re, sys, os, urllib.request

UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.geturl(), r.read().decode("utf-8", "ignore")

def main():
    text = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else "."
    m = re.search(r"https?://[^\s]+", text)
    if not m:
        print("没找到链接"); return 1
    final, html = fetch(m.group(0))
    m2 = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})</script>", html, re.S)
    if not m2:
        print("分享页没有内嵌数据，可能被风控或链接失效:", final); return 1
    d = json.loads(m2.group(1))
    item = None
    for page in d.get("loaderData", {}).values():
        if isinstance(page, dict) and "videoInfoRes" in page:
            lst = page["videoInfoRes"].get("item_list") or []
            if lst: item = lst[0]
    if not item:
        print("没解析到作品数据"); return 1
    os.makedirs(outdir, exist_ok=True)
    result = {"id": item.get("aweme_id"), "desc": item.get("desc"),
              "author": (item.get("author") or {}).get("nickname"), "images": [], "video": None}
    for i, im in enumerate(item.get("images") or []):
        urls = im.get("url_list") or []
        if not urls: continue
        req = urllib.request.Request(urls[0], headers={"User-Agent": UA, "Referer": "https://www.douyin.com/"})
        data = urllib.request.urlopen(req, timeout=30).read()
        path = os.path.join(outdir, f"{i}.webp")
        open(path, "wb").write(data)
        result["images"].append(path)
    v = item.get("video") or {}
    play = (v.get("play_addr") or {}).get("url_list") or []
    if play: result["video"] = play[0]
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
