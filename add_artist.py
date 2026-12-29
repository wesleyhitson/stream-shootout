import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

import build_artist_dataset as dataset


def fold_name(name: str) -> str:
    """Case- and accent-insensitive key used for matching artist names."""
    decomposed = unicodedata.normalize("NFD", name)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", stripped).strip().lower()


def fetch_kworb_master_list() -> list:
    """Returns every artist on Kworb's master list (~3,000) as {name, spotify_id}."""
    res = requests.get(dataset.KWORB_ARTISTS_URL, headers=dataset.HEADERS, timeout=20)
    res.raise_for_status()
    res.encoding = "utf-8"

    soup = BeautifulSoup(res.text, "html.parser")
    table = soup.find("table")
    if not table or not table.find("tbody"):
        raise RuntimeError("Could not find the artist table on Kworb's artists page.")

    entries = []
    for row in table.find("tbody").find_all("tr"):
        link = row.find("a", href=re.compile(r"artist/([a-zA-Z0-9]{22})_songs\.html"))
        if not link:
            continue
        match = re.search(r"artist/([a-zA-Z0-9]{22})_songs\.html", link["href"])
        name = link.get_text(strip=True)
        if name and match:
            entries.append({"name": name, "spotify_id": match.group(1)})
    return entries


def lookup_artist(name: str) -> dict:
    """Finds an artist on Kworb's master list by name, with close-match suggestions on failure."""
    entries = fetch_kworb_master_list()
    target = fold_name(name)

    for entry in entries:
        if fold_name(entry["name"]) == target:
            return entry

    suggestions = [entry["name"] for entry in entries if target in fold_name(entry["name"])][:8]
    message = f'No exact match for "{name}" in Kworb\'s master artist list (top ~3,000 by streams).'
    if suggestions:
        message += "\nDid you mean one of these?\n" + "\n".join(f"  - {s}" for s in suggestions)
    message += (
        "\nIf the artist is outside Kworb's master list, pass their 22-character Spotify artist ID with --id."
    )
    raise LookupError(message)


def parse_spotify_id(value: str) -> str:
    """Accepts a bare Spotify artist ID or a Kworb artist URL."""
    match = re.search(r"([a-zA-Z0-9]{22})", value)
    if not match:
        raise ValueError("Spotify artist ID must be a 22-character alphanumeric ID (or a Kworb artist URL).")
    return match.group(1)


def fetch_top_tracks(spotify_id: str, name: str) -> list:
    """Scrapes the artist's top 5 tracks and stream counts from their Kworb page."""
    url = dataset.KWORB_ARTIST_URL.format(spotify_id=spotify_id)
    res = requests.get(url, headers=dataset.HEADERS, timeout=15)
    if res.status_code == 404:
        raise RuntimeError(f'No Kworb artist page found for "{name}" (Spotify ID {spotify_id}).')
    res.raise_for_status()
    res.encoding = "utf-8"

    soup = BeautifulSoup(res.text, "html.parser")
    table = soup.find("table", class_="addpos")
    if not table or not table.find("tbody"):
        raise RuntimeError(f'No track table found on the Kworb page for "{name}" ({url}).')

    tracks = []
    for row in table.find("tbody").find_all("tr")[:5]:
        cols = [td.get_text(strip=True) for td in row.find_all("td")]
        if len(cols) < 2:
            continue
        title = cols[0]
        streams_str = re.sub(r"[^\d]", "", cols[1])
        if streams_str:
            tracks.append({
                "rank": len(tracks) + 1,
                "title": title,
                "streams": int(streams_str)
            })

    if len(tracks) < 5:
        raise RuntimeError(f'Only found {len(tracks)} track(s) for "{name}" on Kworb; need 5 complete tracks.')
    return tracks


def load_dataset() -> list:
    if not os.path.exists(dataset.OUTPUT_FILE):
        return []
    with open(dataset.OUTPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def upsert_artist(records: list, name: str, spotify_id: str, tracks: list) -> str:
    """Adds the artist or refreshes an existing entry. Returns 'added' or 'updated'."""
    now = datetime.now(timezone.utc).isoformat()
    target = fold_name(name)

    for artist in records:
        if fold_name(artist.get("name", "")) == target or artist.get("spotify_id") == spotify_id:
            artist["name"] = name
            artist["spotify_id"] = spotify_id
            artist["top_tracks"] = tracks
            artist["last_updated"] = now
            artist.setdefault("primary_genre", None)
            return "updated"

    records.append({
        "name": name,
        "primary_genre": None,
        "spotify_id": spotify_id,
        "top_tracks": tracks,
        "last_updated": now
    })
    return "added"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Add (or refresh) a single artist's top 5 tracks in artists.json and artists-data.js."
    )
    parser.add_argument("artist", help='Artist name to look up, e.g. "Paul Simon"')
    parser.add_argument(
        "--id",
        dest="spotify_id",
        metavar="SPOTIFY_ID",
        help="22-character Spotify artist ID or Kworb artist URL, bypassing the Kworb master-list lookup",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    requested_name = re.sub(r"\s+", " ", args.artist).strip()
    if not requested_name:
        print("Error: artist name cannot be empty.", file=sys.stderr)
        return 1

    try:
        if args.spotify_id:
            spotify_id = parse_spotify_id(args.spotify_id)
            name = requested_name
        else:
            print(f'Looking up "{requested_name}" in the Kworb master artist list...')
            match = lookup_artist(requested_name)
            name = match["name"]
            spotify_id = match["spotify_id"]

        print(f"  Found: {name} (Spotify ID {spotify_id})")
        print("Scraping top 5 tracks from Kworb...")
        tracks = fetch_top_tracks(spotify_id, name)

        records = load_dataset()
        action = upsert_artist(records, name, spotify_id, tracks)
        records.sort(key=lambda artist: artist["name"].lower())
        dataset.save_dataset(records)
    except (LookupError, ValueError, RuntimeError, requests.RequestException) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"  {action.capitalize()} {name}:")
    for track in tracks:
        print(f"    {track['rank']}. {track['title']} — {track['streams']:,} streams")
    print(f"Saved {len(records)} artists to {dataset.OUTPUT_FILE} and {dataset.FRONTEND_DATA_FILE}.")
    print("Reload index.html to see the updated roster.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
