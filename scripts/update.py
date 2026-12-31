#!/usr/bin/env python3
"""每天自动更新规则：拉取上游规则 + 合并 custom/ 里的自定义域名，生成根目录下的 *.yaml。

只用 Python 标准库，GitHub Actions 自带的 Python 就能跑。
某个上游拉取失败时，保留该文件的旧版本，不会把规则清空。
"""
import datetime
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BM = "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Clash"
V2FLY = "https://raw.githubusercontent.com/v2fly/domain-list-community/master/data"
VPSDANCE = "https://raw.githubusercontent.com/VPSDance/ai-proxy-rules/main/rules/clash"

# 输出文件 -> (标题, 上游列表)。上游为空表示只用 custom/ 里手动维护的内容。
# EXCLUDE：生成某个文件时，去掉已经出现在其他文件里的规则（避免重复）。
RULES = {
    "whatsapp": ("WhatsApp（含 App 进程，放在 Muse 前面，保证整个 App 走同一个出口）",
                 [f"{BM}/Whatsapp/Whatsapp_No_Resolve.yaml"]),
    "dreamina": ("Dreamina（CapCut AI 生图/视频）", []),
    "muse": ("Muse (Meta AI)", [f"{VPSDANCE}/meta-ai.yaml"]),
    "manus": ("Manus AI 智能体", [
        f"{VPSDANCE}/manus.yaml",
        f"{V2FLY}/manus",
    ]),
    "claude": ("Claude（Anthropic，含 Mac 版 Claude 和 Claude Code 进程）",
               [f"{VPSDANCE}/anthropic.yaml", f"{V2FLY}/anthropic"]),
    "chatgpt": ("ChatGPT / OpenAI（含 Sora、Codex）",
                [f"{VPSDANCE}/openai.yaml", f"{V2FLY}/openai"]),
    "gemini": ("Gemini / Google AI（AI Studio、NotebookLM 等，走「谷歌服务」分组）",
               [f"{VPSDANCE}/google-ai.yaml", f"{V2FLY}/google-deepmind"]),
    "ai": ("AI 工具（ChatGPT / Claude / Gemini / Grok / Perplexity / Copilot 等，不含 Muse、Manus）",
           [f"{VPSDANCE}/global.yaml"]),
    "wise": ("Wise 国际汇款（原 TransferWise）", [f"{V2FLY}/wise"]),
    "finance": ("美国支付与金融（PayPal / Venmo / Stripe / Cash App / Zelle / 美国银行）", [
        f"{BM}/PayPal/PayPal.yaml",
        f"{V2FLY}/stripe",
        f"{V2FLY}/squareup",
    ]),
    "blued": ("Blued", [f"{BM}/Blued/Blued.yaml"]),
    "lgbt": ("LGBT 社交应用（Grindr / Hornet / Jack'd / Scruff / Romeo / Taimi / HER）", []),
    "streaming": ("流媒体（Netflix / Disney+ / HBO / Prime Video / Spotify）", [
        f"{BM}/Netflix/Netflix_Classical.yaml",
        f"{BM}/Disney/Disney.yaml",
        f"{BM}/HBO/HBO.yaml",
        f"{BM}/PrimeVideo/PrimeVideo.yaml",
        f"{BM}/Spotify/Spotify.yaml",
    ]),
    "tiktok": ("TikTok", [f"{BM}/TikTok/TikTok.yaml"]),
    "douyin": ("抖音（含抖音火山版、汽水音乐、西瓜视频、今日头条）", [
        f"{BM}/DouYin/DouYin.yaml",
        f"{V2FLY}/douyin",
    ]),
    "xiaohongshu": ("小红书（含 RedNote）", [
        f"{BM}/XiaoHongShu/XiaoHongShu.yaml",
        f"{V2FLY}/xiaohongshu",
    ]),
    "cnsite": ("中国大陆网站（屏蔽境外 IP 的政府/公共服务网站，如住建部四库一平台）", []),
    "chinamedia": ("国内流媒体（爱奇艺 / 优酷 / 腾讯视频 / 芒果TV / B站 / 央视 / QQ音乐 / 网易云音乐等）",
                   [f"{BM}/ChinaMedia/ChinaMedia_No_Resolve.yaml"]),
    "usshop": ("美国购物（Target、Best Buy、Walmart、Costco、Home Depot 等风控严的零售商）", []),
    "ukfinance": ("英国金融（Marriott Bonvoy 借记卡 / Currensea、Aiia 开放银行等）", []),
    "cscec": ("中建集团", []),
    "x": ("X（原 Twitter）", [f"{BM}/Twitter/Twitter_No_Resolve.yaml"]),
    "wechat": ("微信 / 企业微信", [f"{BM}/WeChat/WeChat.yaml"]),
    "line": ("LINE", [
        f"{BM}/Line/Line.yaml",
        f"{V2FLY}/line",
    ]),
    "apple": ("Apple", [f"{BM}/Apple/Apple_Classical.yaml"]),
    "google": ("Google（含 YouTube）", [
        f"{BM}/Google/Google.yaml",
        f"{BM}/YouTube/YouTube.yaml",
    ]),
}

EXCLUDE = {"ai": ["cnsite", "dreamina", "muse", "manus", "claude", "chatgpt", "gemini"], "x": ["ai", "claude", "chatgpt", "gemini"]}
# 共用的剔除清单：上游把通用第三方服务（sentry、stripe 等）也算进各家 AI，这里统一剔除
EXCLUDE_FILES = {"claude": ["ai.exclude"], "chatgpt": ["ai.exclude"], "gemini": ["ai.exclude"]}

RULE_TYPES = ("DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-REGEX", "IP-CIDR",
              "IP-CIDR6", "IP-ASN", "PROCESS-NAME", "PROCESS-PATH", "GEOIP", "GEOSITE")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "my-rules-updater"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def parse_clash_yaml(text):
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s*-\s+(.+?)\s*$", line)
        if m and m.group(1).split(",")[0] in RULE_TYPES:
            out.append(m.group(1).strip("'\""))
    return out


def parse_v2fly(text):
    out = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if not line or line.startswith(("include:", "regexp:", "keyword:")):
            continue
        dom = line.split()[0]  # 去掉 @attr
        if dom.startswith("full:"):
            out.append(f"DOMAIN,{dom[5:]}")
        else:
            out.append(f"DOMAIN-SUFFIX,{dom.removeprefix('domain:')}")
    return out


def parse_upstream(url, text):
    rules = parse_v2fly(text) if url.startswith(V2FLY) else parse_clash_yaml(text)
    if not rules:
        raise ValueError("上游返回内容里没有规则")
    return rules


def read_custom(name):
    path = os.path.join(ROOT, "custom", f"{name}.txt")
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def existing_rules(name):
    path = os.path.join(ROOT, f"{name}.yaml")
    if not os.path.exists(path):
        return set()
    return set(parse_clash_yaml(open(path, encoding="utf-8").read()))


IP_TYPES = ("IP-CIDR,", "IP-CIDR6,", "IP-ASN,", "IP-SUFFIX,")


def no_resolve(rule):
    """IP 类规则统一加 no-resolve：域名请求经过时不再为匹配它而做 DNS 解析（省电、更快）。"""
    if rule.startswith(IP_TYPES) and not rule.endswith(",no-resolve"):
        return rule + ",no-resolve"
    return rule


def build(name, title, upstreams):
    rules = []
    for url in upstreams:
        rules += parse_upstream(url, fetch(url))
    rules += read_custom(name)
    excluded = set()
    for other in EXCLUDE.get(name, []):
        excluded |= existing_rules(other)
    excluded |= set(read_custom(f"{name}.exclude"))
    for extra in EXCLUDE_FILES.get(name, []):
        excluded |= set(read_custom(extra))  # custom/<name>.exclude.txt 里手动剔除的
    rules = [no_resolve(r) for r in rules]
    excluded = {no_resolve(r) for r in excluded}
    rules = [r for r in rules if r not in excluded]
    seen, uniq = set(), []
    for r in rules:
        if r not in seen:
            seen.add(r)
            uniq.append(r)
    if not uniq:
        raise ValueError("合并后为空")
    lines = [f"# NAME: {title}"]
    lines += [f"# SOURCE: {u}" for u in upstreams]
    lines += [f"# CUSTOM: custom/{name}.txt", f"# TOTAL: {len(uniq)}", "payload:"]
    lines += [f"  - {r}" for r in uniq]
    return "\n".join(lines) + "\n"


def main():
    failed = []
    for name, (title, upstreams) in RULES.items():
        path = os.path.join(ROOT, f"{name}.yaml")
        try:
            content = build(name, title, upstreams)
        except Exception as e:  # 拉取或解析失败：保留旧文件
            print(f"[跳过] {name}: {e}", file=sys.stderr)
            failed.append(name)
            continue
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        if content != old:
            open(path, "w", encoding="utf-8").write(content)
            print(f"[更新] {name}.yaml ({content.count(chr(10) + '  - ')} 条)")
        else:
            print(f"[无变化] {name}.yaml")
    print(f"完成于 {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M} UTC")
    if len(failed) == len(RULES):
        sys.exit(1)


if __name__ == "__main__":
    main()
