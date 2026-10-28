"""A user agent as people say it: "Chrome on macOS", "Safari on iPhone",
"python-httpx 0.28". Shown with signed-in devices and the audit log."""

import re

# Order matters: Edge and Opera say "Chrome", Chrome says "Safari".
_BROWSERS = (
    ("Edge", re.compile(r"Edg(?:e|A|iOS)?/(\d+)")),
    ("Opera", re.compile(r"(?:OPR|Opera)/(\d+)")),
    ("Firefox", re.compile(r"(?:Firefox|FxiOS)/(\d+)")),
    ("Chrome", re.compile(r"(?:Chrome|CriOS)/(\d+)")),
    ("Safari", re.compile(r"Version/(\d+)[\d.]* (?:Mobile/\S+ )?Safari/")),
)
_SYSTEMS = (
    ("iPhone", re.compile(r"iPhone")),
    ("iPad", re.compile(r"iPad")),
    ("Android", re.compile(r"Android")),
    ("Windows", re.compile(r"Windows")),
    ("ChromeOS", re.compile(r"CrOS")),
    ("macOS", re.compile(r"Mac OS X|Macintosh")),
    ("Linux", re.compile(r"Linux")),
)
# A program, not a browser: "python-httpx/0.28.1" → "python-httpx 0.28".
_PROGRAM = re.compile(r"^([A-Za-z][\w.-]{0,40})/(\d+(?:\.\d+)?)")


def describe(ua: str | None) -> str | None:
    if not ua:
        return None
    ua = ua[:500]
    browser = next((name for name, rx in _BROWSERS if rx.search(ua)), None)
    system = next((name for name, rx in _SYSTEMS if rx.search(ua)), None)
    if browser and system:
        return f"{browser} on {system}"
    if browser or (system and ua.startswith("Mozilla/")):
        return browser or f"A browser on {system}"
    program = _PROGRAM.match(ua)
    if program and program.group(1) != "Mozilla":
        return f"{program.group(1)} {program.group(2)}"
    return ua[:40]
