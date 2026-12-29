# -*- coding: utf-8 -*-
"""
設定總覽頁「管理版」的登入密碼
================================
執行後輸入兩次新密碼（畫面不會顯示），會把加鹽雜湊寫進 104woo.html 並推送上線。
密碼本身不會寫進任何檔案，忘記了就重跑一次設新的。

用法：
  python set_admin_password.py
  python set_admin_password.py --no-push     只改檔案，不 commit、不推送

🔴 這道密碼只擋一般訪客，擋不住懂技術的人：總覽頁是公開的靜態網頁，
   資料全在原始碼裡，管理版的修改也只存在自己的瀏覽器。
   不要拿其他地方在用的密碼來設。
"""
import getpass
import hashlib
import re
import secrets
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
PAGE = REPO / "104woo.html"
LINE = re.compile(r"const ADMIN_PW = \{[^}\n]*\};")
ITERATIONS = 600_000
MIN_LEN = 12


def write_hash(password):
    """把密碼的 PBKDF2-SHA256 雜湊寫進 104woo.html（同一行，保留原換行格式）。"""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS).hex()
    with open(PAGE, encoding="utf-8", newline="") as f:
        html = f.read()
    line = f"const ADMIN_PW = {{salt:'{salt.hex()}', iter:{ITERATIONS}, hash:'{digest}'}};"
    html, n = LINE.subn(line, html)
    if n != 1:
        raise SystemExit(f"104woo.html 裡找到 {n} 處 ADMIN_PW，應該剛好 1 處，沒有寫入。")
    with open(PAGE, "w", encoding="utf-8", newline="") as f:
        f.write(html)


def git(*args):
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def main():
    push = "--no-push" not in sys.argv
    if push and git("status", "--porcelain", "--", PAGE.name).stdout.strip():
        raise SystemExit("104woo.html 還有沒提交的修改，請先處理完再換密碼。")

    pw = getpass.getpass(f"新密碼（至少 {MIN_LEN} 字，不能全是數字）：")
    if len(pw) < MIN_LEN or pw.isdigit():
        raise SystemExit(f"太弱了：至少 {MIN_LEN} 字，而且不能全是數字。沒有變更。")
    if getpass.getpass("再輸入一次：") != pw:
        raise SystemExit("兩次輸入不一樣。沒有變更。")

    write_hash(pw)
    if not push:
        print("已寫入 104woo.html，尚未提交。")
        return
    r = git("commit", "-m", "chore: 更換管理版密碼", "--only", "--", PAGE.name)
    if r.returncode:
        raise SystemExit(f"提交失敗：{r.stderr or r.stdout}")
    r = git("push", "origin", "main")
    if r.returncode:
        raise SystemExit(f"已提交但推送失敗，請再執行一次 git push：{r.stderr}")
    print("完成。GitHub 發布約需 3 分鐘，之後用新密碼登入。")


if __name__ == "__main__":
    main()
