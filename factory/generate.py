"""
Copyright © Devin B. Royal. All Rights Reserved.
File: factory/generate.py
Purpose: Generate a customer website from a Business Launch template + JSON
config, emit sitemap.xml, and run output checks. Stdlib only.
Usage: python3 factory/generate.py --template lawn-care --config cfg.json --out dir --base-url https://example.com
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def render(template_text, config):
    services = config.get("services", [])
    services_list = "\n".join(f"<li>{s}</li>" for s in services)
    values = dict(config)
    values["services_list"] = services_list
    out = template_text
    for key, val in values.items():
        out = out.replace("{{" + key + "}}", str(val))
    return out


def check_site(out_dir):
    problems = []
    index_path = os.path.join(out_dir, "index.html")
    if not os.path.exists(index_path):
        return ["index.html missing"]
    with open(index_path, encoding="utf-8") as fh:
        text = fh.read()
    if "{{" in text or "}}" in text:
        problems.append("unreplaced template placeholder remains")
    for needle in ("<title>", 'name="viewport"', 'name="description"'):
        if needle not in text:
            problems.append(f"missing required markup: {needle}")
    if not os.path.exists(os.path.join(out_dir, "sitemap.xml")):
        problems.append("sitemap.xml missing")
    if not os.path.exists(os.path.join(out_dir, "styles.css")):
        problems.append("styles.css missing")
    return problems


def generate(template, config_path, out_dir, base_url):
    tpl_dir = os.path.join(ROOT, "templates", template)
    if not os.path.isdir(tpl_dir):
        raise SystemExit(f"unknown template: {template}")
    with open(config_path, encoding="utf-8") as fh:
        config = json.load(fh)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(tpl_dir, "index.html"), encoding="utf-8") as fh:
        index = render(fh.read(), config)
    with open(os.path.join(tpl_dir, "styles.css"), encoding="utf-8") as fh:
        css = render(fh.read(), config)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(index)
    with open(os.path.join(out_dir, "styles.css"), "w", encoding="utf-8") as fh:
        fh.write(css)
    base = base_url.rstrip("/")
    sitemap = ('<?xml version="1.0" encoding="UTF-8"?>\n'
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
               f"<url><loc>{base}/</loc></url>\n</urlset>\n")
    with open(os.path.join(out_dir, "sitemap.xml"), "w", encoding="utf-8") as fh:
        fh.write(sitemap)
    problems = check_site(out_dir)
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base-url", default="https://example.com")
    args = ap.parse_args()
    problems = generate(args.template, args.config, args.out, args.base_url)
    if problems:
        print("CHECKS FAILED:", "; ".join(problems))
        sys.exit(1)
    print(f"OK: generated {args.template} site at {args.out} (checks passed)")


if __name__ == "__main__":
    main()

# Copyright © Devin B. Royal. All Rights Reserved.
