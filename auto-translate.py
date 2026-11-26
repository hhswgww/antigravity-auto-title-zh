#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auto Title Chinese for Antigravity
Automatically translates newly generated English conversation titles to natural Chinese.
"""

import os
import sys
import json
import re
import time
import subprocess
import urllib.request
import urllib.parse
from datetime import datetime

LOG_FILE = "/tmp/auto-title-zh.log"
CACHE_DIR = os.path.expanduser("~/.gemini/antigravity/plugin_data/auto-title-zh")
CACHE_FILE = os.path.join(CACHE_DIR, "cache.json")

GLOSSARY = [
    (re.compile(r"边缘浏览器"), "Edge 浏览器"),
    (re.compile(r"反重力"), "Antigravity"),
    (re.compile(r"双子座"), "Gemini"),
    (re.compile(r"编码模型|编程模型"), "代码模型"),
    (re.compile(r"比较"), "对比"),
    (re.compile(r"清除"), "清理"),
    (re.compile(r"拉取请求"), "PR"),
]

def log(msg):
    try:
        now = datetime.now().isoformat()
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{now}] {msg}\n")
    except Exception:
        pass

def has_chinese(s):
    return any("\u4e00" <= ch <= "\u9fa5" for ch in (s or ""))

def polish_zh(text):
    s = (text or "").strip()
    for pattern, replacement in GLOSSARY:
        s = pattern.sub(replacement, s)
    s = s.strip("\"'“”").rstrip("。")
    return s

def translate_to_zh(text):
    clean = (text or "").strip()
    if not clean:
        return ""
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=zh-CN&dt=t&q={urllib.parse.quote(clean)}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data and data[0]:
                raw_zh = "".join(item[0] for item in data[0] if item and item[0])
                return polish_zh(raw_zh)
    except Exception as e:
        log(f"Translation failed for '{clean}': {e}")
    return ""

def load_cache():
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def save_cache(cache):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def get_ls_credentials():
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf_token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if ls_addr and csrf_token:
        return ls_addr, csrf_token

    # Daemon hub_*.json auto-discovery
    daemon_dirs = [
        os.path.expanduser("~/.gemini/antigravity/daemon"),
        os.path.expanduser("~/.gemini/antigravity-cli/daemon"),
        os.path.expanduser("~/.gemini/antigravity-ide/daemon"),
    ]
    candidates = []
    for d in daemon_dirs:
        if not os.path.exists(d):
            continue
        try:
            for fname in os.listdir(d):
                if fname.startswith("hub_") and fname.endswith(".json"):
                    fpath = os.path.join(d, fname)
                    try:
                        mtime = os.path.getmtime(fpath)
                        with open(fpath, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        pid = data.get("pid", 0)
                        port = data.get("httpPort") or data.get("port")
                        csrf = (data.get("csrfToken") or data.get("csrf_token") or "").strip()
                        if not port or not csrf:
                            continue
                        alive = False
                        if pid > 0:
                            try:
                                os.kill(pid, 0)
                                alive = True
                            except Exception:
                                pass
                        candidates.append({
                            "alive": alive,
                            "mtime": mtime,
                            "port": port,
                            "csrf": csrf
                        })
                    except Exception:
                        pass
        except Exception:
            pass

    candidates.sort(key=lambda x: (1 if x["alive"] else 0, x["mtime"]), reverse=True)
    if candidates:
        best = candidates[0]
        return f"localhost:{best['port']}", best["csrf"]

    return "", ""

def call_ls(method, payload, ls_addr, csrf_token):
    url = f"http://{ls_addr}/product.v1.ConversationService/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf_token,
        }
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))

def watch_conversation(cid):
    log(f"Watcher started for {cid}")
    ls_addr, csrf_token = get_ls_credentials()
    if not ls_addr or not csrf_token:
        log(f"Watcher: missing LS credentials for {cid}")
        return

    # Antigravity typically generates titles 1-3s after message completion
    delays = [1.2, 2.0, 2.5, 3.0, 4.0]
    for delay in delays:
        time.sleep(delay)
        try:
            res = call_ls("GetConversation", {"conversationId": cid}, ls_addr, csrf_token)
            conv = res.get("conversation", res)
            if not conv:
                continue
            title = (conv.get("annotations", {}).get("title") or "").strip()
            summary = (conv.get("state", {}).get("summary") or "").strip()

            if has_chinese(title):
                log(f"Watcher for {cid}: title is already Chinese '{title}'")
                return

            target_text = title or summary
            if target_text and not has_chinese(target_text):
                log(f"Watcher translating for {cid}: '{target_text}' (current title='{title}')")
                zh_title = translate_to_zh(target_text)
                if zh_title and has_chinese(zh_title) and zh_title != title:
                    log(f"Watcher updating {cid} -> '{zh_title}'")
                    call_ls("UpdateConversation", {
                        "conversationId": cid,
                        "annotations": {"title": zh_title}
                    }, ls_addr, csrf_token)
                    cache = load_cache()
                    cache[cid] = {
                        "translated": True,
                        "original": target_text,
                        "title": zh_title,
                        "updatedAt": datetime.now().isoformat()
                    }
                    save_cache(cache)
                    return
        except Exception as e:
            log(f"Watcher error on {cid}: {e}")

def main():
    log("Hook invoked")
    
    # Try reading stdin
    stdin_data = {}
    try:
        if not sys.stdin.isatty():
            content = sys.stdin.read()
            if content:
                stdin_data = json.loads(content)
                log(f"Stdin event={stdin_data.get('hookEventName')} convId={stdin_data.get('conversationId')}")
    except Exception as e:
        log(f"Stdin read error: {e}")

    ls_addr, csrf_token = get_ls_credentials()
    if not ls_addr or not csrf_token:
        log("Missing LS credentials after discovery")
        print("{}")
        return

    log(f"Connected to LS at {ls_addr}")

    cache = load_cache()
    target_conv_id = (stdin_data.get("conversationId") or os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()

    convs_to_check = []
    if target_conv_id:
        try:
            res = call_ls("GetConversation", {"conversationId": target_conv_id}, ls_addr, csrf_token)
            c = res.get("conversation", res)
            if c:
                convs_to_check.append(c)
        except Exception as e:
            log(f"GetConversation failed for {target_conv_id}: {e}")

    # Also list recent conversations to catch any newly created ones
    try:
        list_res = call_ls("ListConversations", {"pageSize": 10}, ls_addr, csrf_token)
        recent_convs = list_res.get("conversations", [])
        for rc in recent_convs:
            if not any(c.get("id") == rc.get("id") for c in convs_to_check):
                convs_to_check.append(rc)
    except Exception as e:
        log(f"ListConversations failed: {e}")

    updated_any = False
    for conv in convs_to_check:
        cid = conv.get("id")
        if not cid:
            continue
        title = (conv.get("annotations", {}).get("title") or "").strip()
        summary = (conv.get("state", {}).get("summary") or "").strip()
        
        # If title already has Chinese, mark cached and continue
        if has_chinese(title):
            if cid not in cache:
                cache[cid] = {"translated": True, "title": title}
                updated_any = True
            continue

        # If already cached as translated and current title matches cached, skip
        if cache.get(cid, {}).get("translated") and cache[cid].get("title") == title:
            continue

        target_text = title or summary
        if not target_text:
            continue

        log(f"Translating for {cid}: '{target_text}' (current title='{title}')")
        zh_title = translate_to_zh(target_text)
        if zh_title and has_chinese(zh_title) and zh_title != title:
            log(f"Updating {cid} -> '{zh_title}'")
            try:
                call_ls("UpdateConversation", {
                    "conversationId": cid,
                    "annotations": {"title": zh_title}
                }, ls_addr, csrf_token)
                cache[cid] = {
                    "translated": True,
                    "original": target_text,
                    "title": zh_title,
                    "updatedAt": datetime.now().isoformat()
                }
                updated_any = True
            except Exception as e:
                log(f"UpdateConversation failed for {cid}: {e}")

    if updated_any:
        save_cache(cache)

    # If target conversation exists and still doesn't have a Chinese title, spawn watcher
    if target_conv_id:
        target_info = next((c for c in convs_to_check if c.get("id") == target_conv_id), None)
        curr_title = (target_info.get("annotations", {}).get("title") or "").strip() if target_info else ""
        if not has_chinese(curr_title):
            try:
                script_path = os.path.abspath(__file__)
                subprocess.Popen(
                    [sys.executable, script_path, "--watch", target_conv_id],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    start_new_session=True
                )
                log(f"Spawned async watcher for {target_conv_id}")
            except Exception as e:
                log(f"Failed to spawn watcher: {e}")

    print("{}")

if __name__ == "__main__":
    try:
        if len(sys.argv) >= 3 and sys.argv[1] == "--watch":
            watch_conversation(sys.argv[2])
        else:
            main()
    except Exception as err:
        log(f"Top-level error: {err}")
        print("{}")
