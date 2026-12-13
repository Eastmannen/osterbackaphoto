"""Logiken bakom Bilduppladdaren: poster, filnamn, R2 och git. Inget fönster här."""

from __future__ import annotations

import datetime as dt
import mimetypes
import os
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

SITE = Path(__file__).resolve().parent.parent
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SPORTS = ["fotboll", "futsal", "innebandy", "basket", "tennis", "annat"]
CLUBS = ["Ulricehamns IFK", "Alingsås IF", "Borås AIK", "Fristad GoIF", "IBK Alingsås", "annan"]
ALIASES = {"UIFK": "Ulricehamns IFK"}
EXPORT_FOLDERS = {"webb", "web", "instagram"}

FRONT_MATTER = re.compile(r"\A(---[ \t]*\r?\n)(.*?\r?\n)(---[ \t]*(?:\r?\n|\Z))", re.DOTALL)


class AppError(Exception):
    """Fel med ett meddelande som kan visas direkt för användaren."""


@dataclass
class Post:
    path: Path
    title: str
    date: str
    slug: str
    images: list = field(default_factory=list)


def posts_dir(site: Path = SITE) -> Path:
    return site / "content" / "posts"


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower().strip()
    for src, dst in {"å": "a", "ä": "a", "ö": "o", "é": "e"}.items():
        text = text.replace(src, dst)
    text = re.sub(r"[:'’`]", "", text)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def safe_name(name: str) -> str:
    stem, suffix = os.path.splitext(unicodedata.normalize("NFC", name))
    for src, dst in {"å": "a", "ä": "a", "ö": "o", "Å": "A", "Ä": "A", "Ö": "O"}.items():
        stem = stem.replace(src, dst)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip("-") or "bild"
    return stem + suffix


def collect_photos(paths) -> list:
    found = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            inside = _images_in(path)
            if not inside:
                for sub in sorted(path.iterdir()):
                    if sub.is_dir() and sub.name.lower() in ("webb", "web"):
                        inside = _images_in(sub)
                        break
            found.extend(inside)
        elif _is_image(path):
            found.append(path)
    return list(dict.fromkeys(found))


def _is_image(path: Path) -> bool:
    return path.is_file() and not path.name.startswith(".") and path.suffix.lower() in IMAGE_EXTENSIONS


def _images_in(folder: Path) -> list:
    return sorted((p for p in folder.iterdir() if _is_image(p)), key=lambda p: p.name.lower())


def guess_from_folder(folder: Path) -> dict:
    """'.../Ulricehamns IFK/2026/20260725 Örgryte IS - UIFK/Webb' -> förifyllda fält."""
    folder = Path(folder)
    if folder.name.lower() in EXPORT_FOLDERS:
        folder = folder.parent
    name = unicodedata.normalize("NFC", folder.name)
    guess = {}
    match = re.match(r"(\d{4})-?(\d{2})-?(\d{2})[\s_-]*(.*)", name)
    if match:
        year, month, day, name = match.groups()
        try:
            guess["date"] = dt.date(int(year), int(month), int(day))
        except ValueError:
            pass
    for short, full in ALIASES.items():
        name = re.sub(rf"\b{short}\b", full, name)
    if name:
        guess["title"] = name
    teams = name.split(" - ")
    if len(teams) == 2:
        guess["home_team"], guess["away_team"] = teams[0].strip(), teams[1].strip()
    parts = [unicodedata.normalize("NFC", p) for p in folder.parts]
    for club in CLUBS[:-1]:
        if club in parts or club in name:
            guess["club"] = club
            break
    return guess


def split_post(text: str):
    match = FRONT_MATTER.match(text)
    if not match:
        raise AppError("Posten saknar ett giltigt sidhuvud (---).")
    return match.group(1), match.group(2), match.group(3), text[match.end():]


def read_post(path: Path) -> Post:
    with open(path, encoding="utf-8", newline="") as handle:
        _, head, _, _ = split_post(handle.read())
    data = yaml.safe_load(head) or {}
    date = data.get("date", "")
    date = date.isoformat() if hasattr(date, "isoformat") else str(date).replace(" ", "T")
    return Post(path=path, title=str(data.get("title") or path.stem), date=date,
                slug=str(data.get("slug") or path.stem), images=list(data.get("images") or []))


def list_posts(site: Path = SITE):
    """Returnerar (poster med senaste först, filer som inte gick att läsa)."""
    posts, broken = [], []
    for path in posts_dir(site).glob("*.md"):
        try:
            posts.append(read_post(path))
        except (AppError, yaml.YAMLError, UnicodeDecodeError):
            broken.append(path.name)
    posts.sort(key=lambda p: p.date, reverse=True)
    return posts, broken


def plan_uploads(photos, slug: str, date: str, public_url: str, existing=()):
    """Vilka filer ska upp och var? Returnerar (plan, namn på redan inlagda)."""
    year_month = f"{date[:4]}/{date[5:7]}"
    present = {str(url).rsplit("/", 1)[-1].lower() for url in existing}
    plan, skipped, used = [], [], set()
    for photo in photos:
        name = safe_name(photo.name)
        if name.lower() in present or f"{slug}-{name}".lower() in present:
            skipped.append(photo.name)
            continue
        stem, suffix = os.path.splitext(name)
        number = 2
        while name.lower() in used:
            name = f"{stem}-{number}{suffix}"
            number += 1
        used.add(name.lower())
        key = f"wp-content/uploads/{year_month}/{slug}-{name}"
        plan.append((photo, key, f"{public_url}/{key}"))
    return plan, skipped


def r2_client():
    """Returnerar (klient, bucket, publik adress)."""
    if str(SITE) not in sys.path:
        sys.path.insert(0, str(SITE))
    from r2_config import load_r2_config
    try:
        config = load_r2_config()
    except SystemExit:
        raise AppError(f"R2-nycklarna saknas. Kontrollera filen {SITE / '.env'}.") from None
    import boto3
    from botocore.config import Config
    client = boto3.client(
        "s3", endpoint_url=config["R2_ENDPOINT"],
        aws_access_key_id=config["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=config["R2_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4"), region_name="auto")
    return client, config["R2_BUCKET"], config["R2_PUBLIC_URL"].rstrip("/")


def upload(plan, client, bucket: str, progress=lambda done, total, name: None):
    """Laddar upp. Returnerar ({fil: url} för de lyckade, lista med fel)."""
    done, failed = {}, []
    for number, (photo, key, url) in enumerate(plan, start=1):
        try:
            with open(photo, "rb") as handle:
                client.put_object(Bucket=bucket, Key=key, Body=handle.read(),
                                  ContentType=mimetypes.guess_type(photo.name)[0] or "image/jpeg")
            done[photo] = url
        except Exception as error:
            failed.append(f"{photo.name}: {error}")
        progress(number, len(plan), photo.name)
    return done, failed


def check_new_post(meta: dict, site: Path = SITE, today=None) -> str:
    """Kontrollerar fälten före uppladdning och returnerar postens slug."""
    title = meta.get("title", "").strip()
    slug = slugify(title)
    if not slug:
        raise AppError("Skriv en rubrik.")
    if meta["date"] > (today or dt.date.today()):
        raise AppError("Datumet ligger i framtiden. Då visar sajten inte posten.")
    if not meta.get("sports"):
        raise AppError("Välj sport.")
    posts, _ = list_posts(site)
    if (posts_dir(site) / f"{slug}.md").exists() or any(p.slug == slug for p in posts):
        raise AppError(f"Det finns redan en post som heter så ({slug}). Ändra rubriken, "
                       "eller använd Lägg till bilder.")
    return slug


def create_post(meta: dict, urls: list, cover: str, site: Path = SITE) -> Path:
    slug = slugify(meta["title"])
    sports = list(meta["sports"])
    match = sports != ["annat"]
    data = {"slug": slug, "post_type": "match" if match else "other"}
    if match:
        data["sport"] = sports[0]
    data["sports"] = sports
    for key in ("club", "series", "home_team", "away_team", "home_score", "away_score",
                "venue", "excerpt"):
        value = meta.get(key)
        if value not in (None, ""):
            data[key] = value
    data["featured_image"] = cover
    data["images"] = list(urls)
    dump = lambda value: yaml.safe_dump(value, allow_unicode=True, sort_keys=False, width=10**9)
    text = ("---\n" + dump({"title": meta["title"].strip()})
            + f"date: {meta['date'].isoformat()}T00:00:00\n" + dump(data) + "---\n")
    if meta.get("excerpt"):
        text += f"\n{meta['excerpt']}\n"
    path = posts_dir(site) / f"{slug}.md"
    with open(path, "x", encoding="utf-8") as handle:
        handle.write(text)
    return path


def add_images_to_text(text: str, urls: list) -> str:
    """Lägger bilder sist i images-listan och rör inget annat."""
    start, head, end, body = split_post(text)
    newline = "\r\n" if "\r\n" in head else "\n"
    lines = head.splitlines(keepends=True)
    index = next((i for i, line in enumerate(lines) if line.startswith("images:")), None)
    indent = "  "
    if index is None:
        lines.append("images:" + newline)
        insert_at = len(lines)
    else:
        if lines[index].split(":", 1)[1].strip() not in ("", "[]"):
            raise AppError("Bildlistan i posten har ett format som appen inte klarar.")
        lines[index] = "images:" + newline
        insert_at = index + 1
        while insert_at < len(lines) and lines[insert_at].startswith((" ", "-")):
            found = re.match(r"(\s*)-\s", lines[insert_at])
            if found:
                indent = found.group(1)
            insert_at += 1
    lines[insert_at:insert_at] = [f'{indent}- "{url}"{newline}' for url in urls]
    new_head = "".join(lines)

    before, after = yaml.safe_load(head) or {}, yaml.safe_load(new_head) or {}
    expected = dict(before, images=list(before.get("images") or []) + list(urls))
    if after != expected:
        raise AppError("Kunde inte lägga till bilderna säkert. Posten är oförändrad.")
    return start + new_head + end + body


def add_images(path: Path, urls: list) -> None:
    with open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    updated = add_images_to_text(text, urls)
    temporary = path.with_suffix(".tmp")
    with open(temporary, "w", encoding="utf-8", newline="") as handle:
        handle.write(updated)
    os.replace(temporary, path)


def git_pull(site: Path = SITE):
    """Hämtar senaste versionen. Returnerar (lyckades, meddelande)."""
    try:
        result = subprocess.run(
            ["git", "-C", str(site), "pull", "--ff-only"], capture_output=True, text=True,
            timeout=60, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    return result.returncode == 0, (result.stderr or result.stdout).strip()
