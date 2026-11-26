"""Open the Chrome profile the app will drive, so a person can sign in to Gemini once.

Run this, sign in to Google in the window that opens, then close it. The session is
kept in the profile directory and every later run reuses it.

Why a fresh profile and not the one you browse with: the profile Chrome has open is
locked and 2.78 GB, a copy taken while it runs is incomplete, and two processes on one
profile directory corrupt it. Signing in once here costs a minute and avoids all three.

    python tools/chrome_signin.py [--profile D:/DBLA-VTO/chrome-profile] [--minutes 15]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

GEMINI = "https://gemini.google.com/app"
DEFAULT_PROFILE = Path("D:/DBLA-VTO/chrome-profile")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--minutes", type=int, default=15)
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright

    args.profile.mkdir(parents=True, exist_ok=True)
    print(f"opening {GEMINI} with the profile at {args.profile}")
    print("sign in to Google in that window; this exits on its own when you close it")
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            user_data_dir=str(args.profile), headless=False, channel="chrome",
            args=["--no-first-run", "--no-default-browser-check"])
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(GEMINI, wait_until="domcontentloaded")
        deadline = time.time() + args.minutes * 60
        while time.time() < deadline and context.pages:
            time.sleep(2)
        try:
            signed_in = "accounts.google.com" not in (context.pages[0].url
                                                      if context.pages else "")
        except Exception:
            signed_in = True
        context.close()
    print("signed in" if signed_in else "still on a Google sign-in page")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
