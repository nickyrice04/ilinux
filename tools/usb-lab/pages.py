#!/usr/bin/env python3
"""Write only USB1's two public copy pages into a fresh folder."""
import argparse
import hashlib
from html import escape
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGES = (
    ("stock", "Stock Lab desktop · v2", "745d179ecce7401d88be1e882694eb145460d1ba23f691b9683b700ada7fe7ca"),
    ("recovery", "Lab Recovery enrollment", "c207d7df6dca398ab90c437c3ff6f8a53fe992621d6e8dd056e25b78064277db"),
)


class CopyText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_textarea = False
        self.content = []

    def handle_starttag(self, tag, attrs):
        if tag == "textarea":
            self.in_textarea = True

    def handle_endtag(self, tag):
        if tag == "textarea":
            self.in_textarea = False

    def handle_data(self, data):
        if self.in_textarea:
            self.content.append(data)


def write_pages(output):
    pages = {}
    for stage, title, pin in PAGES:
        raw = (HERE / f"{stage}-command.txt").read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin or raw.count(b"\n") != 1 or not raw.endswith(b"\n"):
            raise ValueError(f"Unexpected USB1 {stage} command")
        command = raw[:-1].decode("ascii")
        page = (f'<!doctype html><meta charset="utf-8"><title>USB1 · {title}</title>'
                f'<h1>USB1 · {title}</h1><p>Click the command, press Command-A and Command-C, '
                'then switch to Terminal and paste once.</p>'
                f'<textarea aria-label="{title} command" readonly rows="9" cols="90">{escape(command)}</textarea>')
        reader = CopyText()
        reader.feed(page)
        reader.close()
        if "".join(reader.content) != command:
            raise ValueError("Browser text differs from the reviewed command")
        pages[stage] = page
    output.mkdir(mode=0o700)
    for stage, page in pages.items():
        (output / f"{stage}.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new directory for the private M1 page server")
    write_pages(parser.parse_args().output)
