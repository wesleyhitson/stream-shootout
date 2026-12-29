import json
import os
import re
import sys
import time
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

# Avoid UnicodeEncodeError on Windows consoles (cp1252) when printing non-ASCII titles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
}

KWORB_ARTISTS_URL = "https://kworb.net/spotify/artists.html"
KWORB_ARTIST_URL = "https://kworb.net/spotify/artist/{spotify_id}_songs.html"
MAX_ARTISTS = 3000  # Full Kworb master list (~3,000 artists, ordered by total streams)
OUTPUT_FILE = "artists.json"
FRONTEND_DATA_FILE = "artists-data.js"


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def seed_artists_from_kworb() -> dict:
    """Seeds the roster from Kworb's master Spotify artist list.

    Kworb has no genre tags, so primary_genre is left as None.
    """
    print("Step 1: Seeding artists from Kworb's master Spotify artist list...")
    roster = {}

    res = requests.get(KWORB_ARTISTS_URL, headers=HEADERS, timeout=20)
    res.raise_for_status()
    res.encoding = "utf-8"  # Kworb sends no charset header; requests would otherwise decode as Latin-1

    soup = BeautifulSoup(res.text, "html.parser")
    table = soup.find("table")
    if not table or not table.find("tbody"):
        raise RuntimeError("Could not find the artist table on Kworb's artists page.")

    for row in table.find("tbody").find_all("tr"):
        link = row.find("a", href=re.compile(r"artist/([a-zA-Z0-9]{22})_songs\.html"))
        if not link:
            continue

        match = re.search(r"artist/([a-zA-Z0-9]{22})_songs\.html", link["href"])
        spotify_id = match.group(1)
        name = link.get_text(strip=True)
        norm = normalize_name(name)
        if not norm or norm in roster:
            continue

        roster[norm] = {
            "name": name,
            "primary_genre": None,
            "spotify_id": spotify_id,
            "top_tracks": [],
            "last_updated": None
        }
        if len(roster) >= MAX_ARTISTS:
            break

    print(f"  Seeded {len(roster)} artists from Kworb.")
    return roster


def scrape_top_5_tracks(spotify_id: str) -> list:
    """Scrapes an artist's top 5 tracks and exact stream counts from Kworb."""
    url = KWORB_ARTIST_URL.format(spotify_id=spotify_id)
    res = requests.get(url, headers=HEADERS, timeout=15)
    if res.status_code != 200:
        return []
    res.encoding = "utf-8"  # Kworb sends no charset header; requests would otherwise decode as Latin-1

    soup = BeautifulSoup(res.text, "html.parser")
    table = soup.find("table", class_="addpos")
    if not table or not table.find("tbody"):
        return []

    tracks = []
    for row in table.find("tbody").find_all("tr")[:5]:
        cols = [td.get_text(strip=True) for td in row.find_all("td")]
        if len(cols) >= 2:
            title = cols[0]
            # Strip non-digits from stream count string (e.g., "1,234,567,890")
            streams_str = re.sub(r"[^\d]", "", cols[1])
            if streams_str:
                tracks.append({
                    "rank": len(tracks) + 1,
                    "title": title,
                    "streams": int(streams_str)
                })
    return tracks


def save_dataset(artists_list: list):
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(artists_list, f, indent=2, ensure_ascii=False)
    # Keep the front end's data script in sync so index.html also works from file://
    with open(FRONTEND_DATA_FILE, "w", encoding="utf-8") as f:
        f.write("window.ARTISTS_DATA = ")
        json.dump(artists_list, f, ensure_ascii=False)
        f.write(";\n")


def main():
    # Always seed the full roster, then merge any previously scraped data so runs resume cleanly
    roster = seed_artists_from_kworb()
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
        for artist in existing_data:
            roster[normalize_name(artist["name"])] = artist
        print(f"  Merged {len(existing_data)} existing artists from {OUTPUT_FILE}.")

    matched_count = sum(1 for a in roster.values() if a.get("spotify_id"))
    print(f"  {matched_count}/{len(roster)} seeded artists have Spotify IDs.")

    # Scrape top 5 tracks for all matched artists
    print("\nStep 2: Scraping top 5 Spotify stream counts...")
    already_done = sum(
        1 for a in roster.values()
        if a.get("spotify_id") and len(a.get("top_tracks", [])) == 5
    )
    remaining = matched_count - already_done
    print(f"  {already_done} already complete, {remaining} to fetch.")
    processed = 0

    for norm, artist in roster.items():
        spotify_id = artist.get("spotify_id")
        if not spotify_id:
            continue
        if len(artist.get("top_tracks", [])) == 5:
            continue  # already complete from a previous run

        processed += 1
        try:
            tracks = scrape_top_5_tracks(spotify_id)
            if len(tracks) == 5:
                artist["top_tracks"] = tracks
                artist["last_updated"] = datetime.now(timezone.utc).isoformat()
                print(f"  [{processed}/{remaining}] {artist['name']} -> #1: {tracks[0]['title']} ({tracks[0]['streams']:,})")
            else:
                print(f"  [{processed}/{remaining}] {artist['name']} -> Skipped (fewer than 5 tracks found)")
        except Exception as e:
            print(f"  [{processed}/{remaining}] {artist['name']} -> Error: {e}")

        # Checkpoint save every 25 artists
        if processed % 25 == 0:
            valid_artists = [a for a in roster.values() if len(a.get("top_tracks", [])) == 5]
            save_dataset(valid_artists)

        time.sleep(1.0)  # Polite 1-second delay between requests

    # Final save containing only complete 5-track artists ready for matchups
    final_artists = sorted(
        [a for a in roster.values() if len(a.get("top_tracks", [])) == 5],
        key=lambda x: x["name"].lower()
    )
    save_dataset(final_artists)
    print(f"\nDone! Saved {len(final_artists)} complete artists to {OUTPUT_FILE}.")


if __name__ == "__main__":
    main()
