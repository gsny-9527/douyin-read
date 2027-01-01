#!/usr/bin/env python3
"""自研抖音分享读取：标题/作者/图片/视频地址。不登录、不用 Cookie、不接付费 API。

用法: dy.py <分享链接 | 整段分享文本 | 文章分享口令> [输出目录]

三类输入:
1. 完整链接: v.douyin.com 短链、douyin.com/video|note/<id>、iesdouyin 分享页。
2. 整段分享文本: 文本里含上面任意链接即可。
3. 文章分享口令: 没有链接, 形如「【标题】长按复制打开抖音, 即可阅读文章 ➝➝口令码」。
   口令本身只能被抖音 App 读剪贴板识别, 网页端无法直接解析; 本工具提取【】里的
   标题, 用公开搜索 (Bing RSS) 找同题抖音作品, 校验标题匹配后走分享页解析。
   注意: 搜到的是同题作品, 不保证是口令的原作品 (作者可能不同); 搜不到或标题
   对不上时明说失败, 请改发完整链接或截图。
"""
import json, re, sys, os, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
DESKTOP_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def fetch(url, ua=UA):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.geturl(), r.read().decode("utf-8", "ignore")


def normalize(s):
    return re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "", s or "").lower()


def parse_share_page(url, outdir):
    """解析分享页内嵌数据, 成功返回 dict, 失败返回 None。"""
    m = re.search(r"douyin\.com/(video|note)/(\d{10,})", url)
    if m and "iesdouyin" not in url:
        url = "https://www.iesdouyin.com/share/%s/%s/" % (m.group(1), m.group(2))
    try:
        final, html = fetch(url)
    except Exception as e:
        print("打开链接失败: %s" % e, file=sys.stderr)
        return None
    m2 = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})</script>", html, re.S)
    if not m2:
        print("分享页没有内嵌数据, 可能被风控或链接失效: %s" % final, file=sys.stderr)
        return None
    try:
        d = json.loads(m2.group(1))
    except Exception:
        print("分享页数据解析失败", file=sys.stderr)
        return None
    item = None
    for page in d.get("loaderData", {}).values():
        if isinstance(page, dict) and "videoInfoRes" in page:
            lst = page["videoInfoRes"].get("item_list") or []
            if lst:
                item = lst[0]
    if not item:
        print("没解析到作品数据", file=sys.stderr)
        return None
    os.makedirs(outdir, exist_ok=True)
    result = {"id": item.get("aweme_id"), "desc": item.get("desc"),
              "author": (item.get("author") or {}).get("nickname"), "images": [], "video": None}
    for i, im in enumerate(item.get("images") or []):
        urls = im.get("url_list") or []
        if not urls:
            continue
        try:
            req = urllib.request.Request(urls[0], headers={"User-Agent": UA, "Referer": "https://www.douyin.com/"})
            data = urllib.request.urlopen(req, timeout=30).read()
        except Exception as e:
            print("第%d张图下载失败: %s" % (i, e), file=sys.stderr)
            continue
        path = os.path.join(outdir, "%d.webp" % i)
        open(path, "wb").write(data)
        result["images"].append(path)
    v = item.get("video") or {}
    play = (v.get("play_addr") or {}).get("url_list") or []
    if play:
        result["video"] = play[0]
    return result


def search_same_title(title):
    """用 Bing RSS 公开搜索找同题抖音作品, 返回 [(kind, id, result_title)]。"""
    items = []
    for qtext in (title, title + " 抖音"):
        q = urllib.parse.quote(qtext)
        try:
            _, xml = fetch("https://www.bing.com/search?q=%s&format=rss" % q, ua=DESKTOP_UA)
            items.extend(ET.fromstring(xml).iter("item"))
        except Exception as e:
            print("公开搜索失败: %s" % e, file=sys.stderr)
    root_items = items
    core = normalize(title)
    chunks = [core[i:i + 4] for i in range(0, max(len(core) - 3, 1), 4)] or [core]
    out = []
    for it in root_items:
        link = it.findtext("link") or ""
        rtitle = it.findtext("title") or ""
        desc = it.findtext("description") or ""
        m = re.search(r"douyin\.com/(video|note)/(\d{10,})", link)
        if not m:
            continue
        hay = normalize(rtitle + desc)
        score = sum(1 for c in chunks if c in hay) / len(chunks)
        if score >= 0.6:
            out.append((score, m.group(1), m.group(2), rtitle))
    out.sort(key=lambda x: (x[1] == "note", x[0]), reverse=True)
    return [(k, i, t) for _, k, i, t in out]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    text = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else "."
    m = re.search(r"https?://[^\s]+", text)
    if m:
        result = parse_share_page(m.group(0).rstrip("，。；、)）]】\"'"), outdir)
        if result:
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        return 1
    mt = re.search(r"【(.+?)】", text, re.S)
    if mt and ("长按复制" in text or "打开抖" in text or "阅读文章" in text):
        title = mt.group(1).strip()
        print("这是抖音文章分享口令, 没有链接, 网页端无法直接解析; 已提取标题《%s》, 正在用公开搜索找同题作品…" % title, file=sys.stderr)
        for kind, aweme_id, rtitle in search_same_title(title):
            result = parse_share_page("https://www.iesdouyin.com/share/%s/%s/" % (kind, aweme_id), outdir)
            if result:
                result["via"] = "search-fallback"
                result["note"] = "口令无链接, 这是公开搜索找到的同题作品, 不保证是口令原作品(作者可能不同), 请核对作者与内容"
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
        print("没搜到标题匹配的抖音作品。口令只能被抖音 App 识别, 请改发完整分享链接或截图; 也可手动在抖音搜标题《%s》。" % title, file=sys.stderr)
        return 1
    print("没找到链接, 也不是认得出的文章分享口令。请发完整分享链接、整段分享文本, 或带【标题】的文章口令。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
