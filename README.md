# Stream Shootout

A vanilla HTML/CSS/JS front end for comparing two artists' top five tracks by Spotify stream count, backed by a dataset scraped from [Kworb](https://kworb.net/spotify/).

**Live site:** https://wesleyhitson.github.io/stream-shootout/

## Features

- Search two artists side by side with autocomplete (case- and accent-insensitive).
- Artist name centered above their top 5 tracks, each showing its exact stream count.
- The higher-streaming track in each row is highlighted in light green.
- The overall winning artist (most row wins; total streams breaks ties) gets a green card border.
- Fully static — no frameworks, build step, or server required.

## Files

| File | Purpose |
| --- | --- |
| `index.html`, `styles.css`, `app.js` | The static front end |
| `artists-data.js` | Generated `window.ARTISTS_DATA = [...]` consumed by the page |
| `artists.json` | The dataset (source of truth for tooling) |
| `build_artist_dataset.py` | Seeds the full ~3,000 artist Kworb list and scrapes top 5 tracks with stream counts |
| `add_artist.py` | Adds or refreshes a single artist by name |

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install requests beautifulsoup4
```

## Updating the data

The dataset covers Kworb's full master artist list (~3,000 entries, deduplicated by name).

Scrape or resume the full dataset (existing complete artists are reused):

```powershell
.\.venv\Scripts\python.exe build_artist_dataset.py
```

Add or refresh a single artist (looks them up in Kworb's master list):

```powershell
.\.venv\Scripts\python.exe add_artist.py "Paul Simon"
```

If an artist isn't in Kworb's master list, pass their Spotify artist ID or Kworb artist URL:

```powershell
.\.venv\Scripts\python.exe add_artist.py "Some Artist" --id 22CHARACTERSPOTIFYID
```

Both scripts write `artists.json` and regenerate `artists-data.js`, so reloading `index.html` picks up the changes.

## Viewing locally

Open `index.html` directly in a browser, or serve the folder:

```powershell
.\.venv\Scripts\python.exe -m http.server 8000
```

Then visit http://localhost:8000.
