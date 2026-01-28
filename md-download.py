#!/usr/bin/env python3
"""
md-download.py - Download media from markdown files and embed locally

Usage:
    Single file:
        python md-download.py scan File.md
        python md-download.py run plan.json

    Batch (entire directory):
        python md-download.py batch /path/to/dir [options]

    Options:
        --browser chrome|safari|firefox   Browser for cookies (YouTube & Patreon)
        --subs en,zh-Hans                 Subtitle languages for YouTube
        --dry-run                         Show what would be done
        --types youtube,patreon,image     Filter media types
        --skip-patreon-refs               Skip Patreon links that look like references

Note: YouTube now requires cookies to bypass bot detection. Always use --browser.

AI supervises between phases - can review/modify plan before execution.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional, List


# ============================================================================
# PHASE 1: SCAN - Extract links and generate download plan
# ============================================================================

def extract_patreon_images(content: str) -> list:
    """Extract Patreon CDN image URLs"""
    pattern = r'!\[([^\]]*)\]\((https://c\d+\.patreonusercontent\.com/[^)]+)\)'
    matches = re.findall(pattern, content)
    return [(alt, url) for alt, url in matches]


def extract_soundcloud_links(content: str) -> list:
    """Extract SoundCloud URLs (various formats)"""
    patterns = [
        r'\[([^\]]*)\]\((https://soundcloud\.com/[^)]+)\)',
        r'^(https://soundcloud\.com/[^\s]+)$',
        r'\[(https://soundcloud\.com/[^\]]+)\]\(\1\)',
    ]
    results = []
    for pattern in patterns:
        matches = re.findall(pattern, content, re.MULTILINE)
        for match in matches:
            if isinstance(match, tuple):
                url = match[-1]
            else:
                url = match
            if url not in [r[0] for r in results]:
                results.append((url, pattern))
    return results


def extract_youtube_links(content: str) -> list:
    """Extract YouTube URLs"""
    patterns = [
        r'(https?://(?:www\.)?youtube\.com/watch\?v=[^\s\)]+)',
        r'(https?://youtu\.be/[^\s\)]+)',
        r'(https?://(?:www\.)?youtube\.com/embed/[^\s\)]+)',
    ]
    results = []
    for pattern in patterns:
        matches = re.findall(pattern, content)
        results.extend(matches)
    return list(set(results))


def extract_patreon_posts(content: str, skip_refs: bool = False) -> list:
    """Extract Patreon post URLs (for video)"""
    all_urls = list(set(re.findall(r'(https?://(?:www\.)?patreon\.com/posts/[^\s\)\]]+)', content)))

    if not skip_refs:
        return all_urls

    result = []
    for url in all_urls:
        escaped = re.escape(url)
        if re.search(rf'^{escaped}\s*$', content, re.MULTILINE):
            result.append(url)
        elif re.search(rf'\[{escaped}\]\({escaped}\)', content):
            result.append(url)
        elif re.search(rf'\[[^\]]+\]\({escaped}\)', content):
            continue
        else:
            result.append(url)

    return result


def extract_web_images(content: str) -> list:
    """Extract general web image URLs (not Patreon CDN)"""
    pattern = r'!\[([^\]]*)\]\((https?://(?!c\d+\.patreonusercontent)[^)]+\.(?:png|jpg|jpeg|gif|webp)(?:\?[^)]*)?)\)'
    return re.findall(pattern, content, re.IGNORECASE)


def find_original_text(content: str, url: str, media_type: str) -> str:
    """Find the original markdown text containing this URL"""
    escaped_url = re.escape(url)

    if media_type == "image":
        pattern = rf'!\[[^\]]*\]\({escaped_url}\)'
    elif media_type == "soundcloud":
        patterns = [
            rf'\[{escaped_url}\]\({escaped_url}\)',
            rf'\[[^\]]*\]\({escaped_url}\)',
            rf'^{escaped_url}$',
        ]
        for p in patterns:
            match = re.search(p, content, re.MULTILINE)
            if match:
                return match.group(0)
        return url
    else:
        patterns = [
            rf'\[[^\]]*\]\({escaped_url}\)',
            rf'{escaped_url}',
        ]
        for p in patterns:
            match = re.search(p, content)
            if match:
                return match.group(0)
        return url

    match = re.search(pattern, content)
    return match.group(0) if match else url


def generate_filename(url: str, index: int, media_type: str) -> str:
    """Generate a meaningful filename"""
    if media_type == "soundcloud":
        parts = url.split("/")
        if len(parts) >= 5:
            track = parts[4].split("?")[0].split("/")[0]
            return f"{index:02d}-{track}.mp3"
        return f"{index:02d}-audio.mp3"
    elif media_type == "youtube":
        return f"{index:02d}-video.mp4"
    elif media_type == "patreon_video":
        return f"{index:02d}-patreon-video.mp4"
    else:
        ext = "png"
        if ".jpg" in url.lower() or ".jpeg" in url.lower():
            ext = "jpg"
        elif ".gif" in url.lower():
            ext = "gif"
        elif ".webp" in url.lower():
            ext = "webp"
        return f"{index:02d}-image.{ext}"


def scan_markdown(md_path: str, types: List[str] = None, skip_patreon_refs: bool = False) -> dict:
    """Scan markdown file and generate download plan"""
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    md_name = Path(md_path).stem
    base_dir = str(Path(md_path).parent)
    assets_dir = f"assets/{md_name}"

    downloads = []
    index = 1

    if types is None or "image" in types:
        for alt, url in extract_patreon_images(content):
            original = find_original_text(content, url, "image")
            filename = generate_filename(url, index, "image")
            downloads.append({
                "type": "image",
                "url": url,
                "filename": filename,
                "original_text": original,
                "replacement": f"![[{assets_dir}/{filename}]]"
            })
            index += 1

    if types is None or "soundcloud" in types:
        for url, pattern in extract_soundcloud_links(content):
            original = find_original_text(content, url, "soundcloud")
            filename = generate_filename(url, index, "soundcloud")
            downloads.append({
                "type": "soundcloud",
                "url": url,
                "filename": filename,
                "original_text": original,
                "replacement": f"![[{assets_dir}/{filename}]]"
            })
            index += 1

    if types is None or "youtube" in types:
        for url in extract_youtube_links(content):
            original = find_original_text(content, url, "youtube")
            filename = generate_filename(url, index, "youtube")
            downloads.append({
                "type": "youtube",
                "url": url,
                "filename": filename,
                "original_text": original,
                "replacement": f"![[{assets_dir}/{filename}]]"
            })
            index += 1

    if types is None or "patreon" in types:
        for url in extract_patreon_posts(content, skip_refs=skip_patreon_refs):
            if "/posts/" in url and not any(d["url"] == url for d in downloads):
                original = find_original_text(content, url, "patreon")
                filename = generate_filename(url, index, "patreon_video")
                downloads.append({
                    "type": "patreon",
                    "url": url,
                    "filename": filename,
                    "original_text": original,
                    "replacement": f"![[{assets_dir}/{filename}]]"
                })
                index += 1

    if types is None or "image" in types:
        for alt, url in extract_web_images(content):
            if not any(d["url"] == url for d in downloads):
                original = find_original_text(content, url, "image")
                filename = generate_filename(url, index, "image")
                downloads.append({
                    "type": "image",
                    "url": url,
                    "filename": filename,
                    "original_text": original,
                    "replacement": f"![[{assets_dir}/{filename}]]"
                })
                index += 1

    return {
        "file": Path(md_path).name,
        "base_dir": base_dir,
        "assets_dir": assets_dir,
        "downloads": downloads,
        "summary": {
            "total": len(downloads),
            "images": len([d for d in downloads if d["type"] == "image"]),
            "soundcloud": len([d for d in downloads if d["type"] == "soundcloud"]),
            "youtube": len([d for d in downloads if d["type"] == "youtube"]),
            "patreon": len([d for d in downloads if d["type"] == "patreon"]),
        }
    }


def scan_directory(dir_path: str, types: List[str] = None, skip_patreon_refs: bool = False) -> dict:
    """Scan all markdown files in a directory"""
    dir_path = Path(dir_path)
    md_files = sorted(dir_path.glob("*.md"))

    batch_plan = {
        "batch": True,
        "base_dir": str(dir_path),
        "files": [],
        "summary": {
            "total_files": 0,
            "total_downloads": 0,
            "images": 0,
            "soundcloud": 0,
            "youtube": 0,
            "patreon": 0,
        }
    }

    for md_file in md_files:
        plan = scan_markdown(str(md_file), types=types, skip_patreon_refs=skip_patreon_refs)
        if plan["downloads"]:
            batch_plan["files"].append(plan)
            batch_plan["summary"]["total_files"] += 1
            batch_plan["summary"]["total_downloads"] += plan["summary"]["total"]
            batch_plan["summary"]["images"] += plan["summary"]["images"]
            batch_plan["summary"]["soundcloud"] += plan["summary"]["soundcloud"]
            batch_plan["summary"]["youtube"] += plan["summary"]["youtube"]
            batch_plan["summary"]["patreon"] += plan["summary"]["patreon"]

    return batch_plan


def execute_batch(batch_plan: dict, browser: str = "chrome", subtitles: list = None, dry_run: bool = False, quiet: bool = False) -> dict:
    """Execute batch download plan"""
    all_results = {
        "files_processed": 0,
        "total_success": 0,
        "total_failed": 0,
        "total_skipped": 0,
        "file_results": []
    }

    for plan in batch_plan["files"]:
        if not quiet:
            print(f"\n[File] {plan['file']}")

        results = execute_plan(plan, browser, subtitles, dry_run, quiet)
        all_results["files_processed"] += 1
        all_results["total_success"] += len(results["success"])
        all_results["total_failed"] += len(results["failed"])
        all_results["total_skipped"] += len(results["skipped"])
        all_results["file_results"].append({
            "file": plan["file"],
            "success": len(results["success"]),
            "failed": len(results["failed"]),
            "skipped": len(results["skipped"]),
            "replaced": results.get("replaced", 0)
        })

    return all_results


# ============================================================================
# PHASE 2: EXECUTE - Download and replace
# ============================================================================

def download_image(url: str, output_path: str, show_progress: bool = True) -> tuple:
    """Download image using curl with progress. Returns (success, message)"""
    try:
        cmd = [
            "curl", "-L", "--max-time", "30",
            "-A", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
            "-o", output_path,
            url
        ]
        if not show_progress:
            cmd.insert(2, "-s")

        result = subprocess.run(cmd, capture_output=not show_progress, text=True)
        if result.returncode == 0 and os.path.exists(output_path):
            file_check = subprocess.run(["file", output_path], capture_output=True, text=True)
            if "image" in file_check.stdout.lower() or "PNG" in file_check.stdout or "JPEG" in file_check.stdout:
                size = os.path.getsize(output_path)
                return True, f"OK ({size//1024}KB)"
            else:
                os.remove(output_path)
                return False, f"Invalid file type: {file_check.stdout[:50]}"
        return False, "curl failed"
    except Exception as e:
        return False, str(e)


def download_soundcloud(url: str, output_path: str, show_progress: bool = True) -> tuple:
    """Download SoundCloud audio with progress. Returns (success, message)"""
    try:
        cmd = ["yt-dlp", "-x", "--audio-format", "mp3", "-o", output_path, url]
        if not show_progress:
            cmd.insert(1, "-q")

        result = subprocess.run(cmd, capture_output=not show_progress, text=True, timeout=120)
        if result.returncode == 0 or os.path.exists(output_path):
            return True, "OK"
        return False, "Download failed"
    except subprocess.TimeoutExpired:
        return False, "Timeout (120s)"
    except Exception as e:
        return False, str(e)


def download_youtube(url: str, output_path: str, subtitles: list = None,
                     browser: str = None, show_progress: bool = True) -> tuple:
    """Download YouTube video with progress. Returns (success, message)

    Args:
        url: YouTube video URL
        output_path: Output file path
        subtitles: List of subtitle language codes
        browser: Browser to extract cookies from (chrome/firefox/safari)
        show_progress: Whether to show download progress
    """
    try:
        cmd = [
            "yt-dlp",
            "--no-playlist",  # Only download single video, not entire playlist
            "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4",
            "-o", output_path,
            url
        ]

        # Add cookies from browser if specified (helps bypass bot detection)
        if browser:
            cmd.insert(1, "--cookies-from-browser")
            cmd.insert(2, browser)

        if not show_progress:
            cmd.insert(1, "-q")

        result = subprocess.run(cmd, capture_output=not show_progress, text=True, timeout=600)
        if result.returncode == 0:
            if subtitles:
                base = output_path.rsplit(".", 1)[0]
                sub_cmd = ["yt-dlp", "-q", "--write-auto-sub", "--sub-lang", ",".join(subtitles),
                           "--sub-format", "srt", "--skip-download", "-o", base, url]
                if browser:
                    sub_cmd.insert(1, "--cookies-from-browser")
                    sub_cmd.insert(2, browser)
                subprocess.run(sub_cmd, capture_output=True, timeout=60)
            return True, "OK"
        return False, "Download failed"
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)


def download_patreon(url: str, output_path: str, browser: str = "chrome", show_progress: bool = True) -> tuple:
    """Download Patreon video with progress. Returns (success, message)"""
    try:
        cmd = [
            "yt-dlp", "--cookies-from-browser", browser,
            "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4",
            "-o", output_path,
            url
        ]
        if not show_progress:
            cmd.insert(1, "-q")

        result = subprocess.run(cmd, capture_output=not show_progress, text=True, timeout=600)
        if result.returncode == 0:
            return True, "OK"
        return False, "Download failed"
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)


def execute_plan(plan: dict, browser: str = "chrome", subtitles: list = None, dry_run: bool = False, quiet: bool = False) -> dict:
    """Execute download plan. Returns results dict."""
    base_dir = plan["base_dir"]
    assets_path = os.path.join(base_dir, plan["assets_dir"])
    md_path = os.path.join(base_dir, plan["file"])

    os.makedirs(assets_path, exist_ok=True)

    results = {"success": [], "failed": [], "skipped": []}
    total = len(plan["downloads"])
    show_progress = not quiet

    for idx, item in enumerate(plan["downloads"], 1):
        output_path = os.path.join(assets_path, item["filename"])

        # Skip if exists
        if os.path.exists(output_path):
            if not quiet:
                print(f"  [{idx}/{total}] {item['filename']} - skipped (exists)")
            results["skipped"].append({**item, "message": "Already exists"})
            continue

        if dry_run:
            if not quiet:
                print(f"  [{idx}/{total}] {item['filename']} - dry-run")
            results["success"].append({**item, "message": "DRY RUN"})
            continue

        # Show what we're downloading
        if not quiet:
            print(f"  [{idx}/{total}] {item['filename']} ({item['type']})")

        # Download based on type
        dl_type = item["type"]
        if dl_type == "image":
            ok, msg = download_image(item["url"], output_path, show_progress)
        elif dl_type == "soundcloud":
            ok, msg = download_soundcloud(item["url"], output_path, show_progress)
        elif dl_type == "youtube":
            ok, msg = download_youtube(item["url"], output_path, subtitles, browser, show_progress)
        elif dl_type == "patreon":
            ok, msg = download_patreon(item["url"], output_path, browser, show_progress)
        else:
            ok, msg = False, f"Unknown type: {dl_type}"

        if ok:
            if not quiet:
                print(f"    -> OK")
            results["success"].append({**item, "message": msg})
        else:
            if not quiet:
                print(f"    -> FAILED: {msg}")
            results["failed"].append({**item, "message": msg})

    # Replace links in markdown for successful downloads
    if not dry_run and (results["success"] or results["skipped"]):
        with open(md_path, "r", encoding="utf-8") as f:
            content = f.read()

        replaced = 0
        for item in results["success"] + results["skipped"]:
            original = item["original_text"]
            replacement = item["replacement"]

            # Try exact match first
            if original in content:
                content = content.replace(original, replacement)
                replaced += 1
            else:
                # Try regex-based replacement with flexible whitespace
                # This handles non-breaking spaces (U+00A0) around URLs
                escaped = re.escape(original)
                # Allow optional whitespace (including non-breaking space) around the pattern
                pattern = rf'[\s\u00a0]*{escaped}[\s\u00a0]*'
                if re.search(pattern, content):
                    # Replace pattern with replacement, trimming extra whitespace
                    content = re.sub(pattern, replacement, content, count=1)
                    replaced += 1

        with open(md_path, "w", encoding="utf-8") as f:
            f.write(content)

        results["replaced"] = replaced

    return results


# ============================================================================
# CLI
# ============================================================================

def print_plan(plan: dict):
    """Pretty print the scan plan"""
    print(f"\n{'='*60}")
    print(f"File: {plan['file']}")
    print(f"Assets: {plan['assets_dir']}")
    print(f"{'='*60}")

    s = plan["summary"]
    print(f"\nSummary: {s['total']} items")
    print(f"   Images: {s['images']}")
    print(f"   SoundCloud: {s['soundcloud']}")
    print(f"   YouTube: {s['youtube']}")
    print(f"   Patreon: {s['patreon']}")

    print(f"\n{'-'*60}")
    print("Downloads:")
    for i, d in enumerate(plan["downloads"], 1):
        print(f"  {i}. [{d['type']}] {d['filename']}")
        print(f"      URL: {d['url'][:60]}...")
    print(f"{'-'*60}\n")


def print_results(results: dict):
    """Pretty print execution results"""
    print(f"\n{'='*60}")
    print("Execution Results")
    print(f"{'='*60}")

    print(f"\nSuccess: {len(results['success'])}")
    for item in results["success"]:
        print(f"   - {item['filename']}: {item['message']}")

    if results["skipped"]:
        print(f"\nSkipped: {len(results['skipped'])}")
        for item in results["skipped"]:
            print(f"   - {item['filename']}: {item['message']}")

    if results["failed"]:
        print(f"\nFailed: {len(results['failed'])}")
        for item in results["failed"]:
            print(f"   - {item['filename']}: {item['message']}")
            print(f"     URL: {item['url']}")

    if "replaced" in results:
        print(f"\nLinks replaced in markdown: {results['replaced']}")

    print(f"{'='*60}\n")


def print_batch_plan(batch_plan: dict):
    """Pretty print batch scan plan"""
    print(f"\n{'='*60}")
    print(f"Directory: {batch_plan['base_dir']}")
    print(f"{'='*60}")

    s = batch_plan["summary"]
    print(f"\nTotal: {s['total_files']} files, {s['total_downloads']} downloads")
    print(f"   Images: {s['images']}")
    print(f"   SoundCloud: {s['soundcloud']}")
    print(f"   YouTube: {s['youtube']}")
    print(f"   Patreon: {s['patreon']}")

    print(f"\n{'-'*60}")
    print("Files:")
    for plan in batch_plan["files"]:
        total = plan["summary"]["total"]
        types = []
        if plan["summary"]["images"]: types.append(f"{plan['summary']['images']} img")
        if plan["summary"]["soundcloud"]: types.append(f"{plan['summary']['soundcloud']} sc")
        if plan["summary"]["youtube"]: types.append(f"{plan['summary']['youtube']} yt")
        if plan["summary"]["patreon"]: types.append(f"{plan['summary']['patreon']} patreon")
        print(f"  - {plan['file']}: {total} items ({', '.join(types)})")
    print(f"{'-'*60}\n")


def print_batch_results(results: dict, quiet: bool = False):
    """Pretty print batch execution results"""
    if quiet:
        status = "OK" if results["total_failed"] == 0 else "FAILED"
        print(f"[{status}] {results['files_processed']} files | {results['total_success']} ok | {results['total_failed']} failed | {results['total_skipped']} skipped")
        if results["total_failed"] > 0:
            for fr in results["file_results"]:
                if fr["failed"] > 0:
                    print(f"  FAILED: {fr['file']}: {fr['failed']} failed")
        return

    print(f"\n{'='*60}")
    print("Batch Execution Results")
    print(f"{'='*60}")

    print(f"\nSummary:")
    print(f"   Files processed: {results['files_processed']}")
    print(f"   Total success: {results['total_success']}")
    print(f"   Total failed: {results['total_failed']}")
    print(f"   Total skipped: {results['total_skipped']}")

    print(f"\n{'-'*60}")
    print("Per-file results:")
    for fr in results["file_results"]:
        status = "OK" if fr["failed"] == 0 else "FAILED"
        print(f"  [{status}] {fr['file']}: {fr['success']} ok, {fr['failed']} failed, {fr['replaced']} replaced")
    print(f"{'='*60}\n")


def parse_args(args: list) -> dict:
    """Parse command line arguments"""
    options = {
        "browser": "chrome",
        "subtitles": None,
        "dry_run": False,
        "types": None,
        "skip_patreon_refs": False,
        "quiet": False,
        "auto": False,
    }

    i = 0
    while i < len(args):
        if args[i] == "--browser" and i + 1 < len(args):
            options["browser"] = args[i + 1]
            i += 2
        elif args[i] == "--subs" and i + 1 < len(args):
            options["subtitles"] = args[i + 1].split(",")
            i += 2
        elif args[i] == "--dry-run":
            options["dry_run"] = True
            i += 1
        elif args[i] == "--types" and i + 1 < len(args):
            options["types"] = args[i + 1].split(",")
            i += 2
        elif args[i] == "--skip-patreon-refs":
            options["skip_patreon_refs"] = True
            i += 1
        elif args[i] == "--quiet" or args[i] == "-q":
            options["quiet"] = True
            i += 1
        elif args[i] == "--auto":
            options["auto"] = True
            i += 1
        else:
            i += 1

    return options


def main():
    if len(sys.argv) < 2:
        print("""
md-download - AI-supervised media downloader for Obsidian

Usage:
  Single file:
    python md-download.py scan <file.md> [options]
    python md-download.py run <plan.json> [options]

  Batch (entire directory):
    python md-download.py batch <directory> [options]

Options:
  --browser chrome|safari|firefox   Browser for cookies (YouTube & Patreon)
  --subs en,zh-Hans                 Subtitle languages for YouTube
  --dry-run                         Show what would be done
  --types youtube,patreon,image     Filter media types
  --skip-patreon-refs               Skip Patreon links that look like references
  --quiet                           Minimal output (one line summary)
  --auto                            Skip preview, execute immediately

Note: YouTube requires cookies to bypass bot detection. Always use --browser.

Examples:
  # Quick batch with minimal output
  python md-download.py batch ./notes --auto --quiet

  # Scan single file
  python md-download.py scan "Part 5.md"

  # Batch process directory
  python md-download.py batch ./my-notes --browser chrome --skip-patreon-refs
""")
        sys.exit(1)

    command = sys.argv[1]
    options = parse_args(sys.argv[3:] if len(sys.argv) > 3 else [])

    if command == "scan":
        if len(sys.argv) < 3:
            print("Usage: python md-download.py scan <file.md> [options]")
            sys.exit(1)

        md_path = sys.argv[2]
        if not os.path.exists(md_path):
            print(f"Error: File not found: {md_path}", file=sys.stderr)
            sys.exit(1)

        plan = scan_markdown(md_path, types=options["types"], skip_patreon_refs=options["skip_patreon_refs"])

        if sys.stdout.isatty():
            print_plan(plan)
            print("Tip: To save as JSON: python md-download.py scan 'file.md' > plan.json")
        else:
            print(json.dumps(plan, indent=2, ensure_ascii=False))

    elif command == "run":
        if len(sys.argv) < 3:
            print("Usage: python md-download.py run <plan.json> [options]")
            sys.exit(1)

        plan_path = sys.argv[2]

        with open(plan_path, "r", encoding="utf-8") as f:
            plan = json.load(f)

        quiet = options["quiet"]

        if plan.get("batch"):
            if not quiet:
                print(f"\nExecuting batch plan: {plan['summary']['total_files']} files")
                if options["dry_run"]:
                    print("   (DRY RUN - no actual downloads)")

            results = execute_batch(plan, options["browser"], options["subtitles"], options["dry_run"], quiet)
            print_batch_results(results, quiet)

            results_path = plan_path.replace(".json", "-results.json")
            with open(results_path, "w", encoding="utf-8") as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            if not quiet:
                print(f"Results saved to: {results_path}")

            sys.exit(0 if results["total_failed"] == 0 else 1)
        else:
            if not quiet:
                print(f"\nExecuting plan for: {plan['file']}")
                if options["dry_run"]:
                    print("   (DRY RUN - no actual downloads)")

            results = execute_plan(plan, options["browser"], options["subtitles"], options["dry_run"], quiet)
            print_results(results)

            results_path = plan_path.replace(".json", "-results.json")
            with open(results_path, "w", encoding="utf-8") as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            print(f"Results saved to: {results_path}")

            sys.exit(0 if not results["failed"] else 1)

    elif command == "batch":
        if len(sys.argv) < 3:
            print("Usage: python md-download.py batch <directory> [options]")
            sys.exit(1)

        dir_path = sys.argv[2]
        if not os.path.isdir(dir_path):
            print(f"Error: Not a directory: {dir_path}", file=sys.stderr)
            sys.exit(1)

        quiet = options["quiet"]
        auto = options["auto"]

        if not quiet:
            print(f"\nScanning directory: {dir_path}")
        batch_plan = scan_directory(dir_path, types=options["types"], skip_patreon_refs=options["skip_patreon_refs"])

        if not batch_plan["files"]:
            print("No files with media found." if not quiet else "[OK] No media found")
            sys.exit(0)

        if not (auto and quiet):
            if quiet:
                s = batch_plan["summary"]
                print(f"Found: {s['total_files']} files, {s['total_downloads']} downloads")
            else:
                print_batch_plan(batch_plan)

        if not auto:
            plan_path = os.path.join(dir_path, "batch-plan.json")
            with open(plan_path, "w", encoding="utf-8") as f:
                json.dump(batch_plan, f, indent=2, ensure_ascii=False)
            if not quiet:
                print(f"Plan saved to: {plan_path}")

        if not quiet:
            print(f"\nExecuting batch download...")
            if options["dry_run"]:
                print("   (DRY RUN - no actual downloads)")

        results = execute_batch(batch_plan, options["browser"], options["subtitles"], options["dry_run"], quiet)
        print_batch_results(results, quiet)

        if not (auto and quiet and results["total_failed"] == 0):
            results_path = os.path.join(dir_path, "batch-results.json")
            with open(results_path, "w", encoding="utf-8") as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            if not quiet:
                print(f"Results saved to: {results_path}")

        sys.exit(0 if results["total_failed"] == 0 else 1)

    else:
        print(f"Unknown command: {command}")
        print("Use 'scan', 'run', or 'batch'")
        sys.exit(1)


if __name__ == "__main__":
    main()
