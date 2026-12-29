(() => {
  'use strict';

  const MAX_SUGGESTIONS = 12;
  const numberFormatter = new Intl.NumberFormat('en-US');
  const artistData = Array.isArray(window.ARTISTS_DATA) ? window.ARTISTS_DATA : [];

  // Fold accents/case so searches like "anavitoria" match "ANAVITÓRIA".
  const normalize = (value) =>
    value
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .trim();

  const artistIndex = artistData
    .filter((artist) => artist && typeof artist.name === 'string' && Array.isArray(artist.top_tracks))
    .map((artist) => ({ artist, norm: normalize(artist.name) }))
    .sort((a, b) => a.artist.name.localeCompare(b.artist.name, 'en', { sensitivity: 'base' }));

  function findArtistByName(name) {
    const target = normalize(name);
    return artistIndex.find((entry) => entry.norm === target)?.artist || null;
  }

  function sortTracks(artist) {
    return [...artist.top_tracks]
      .sort((a, b) => b.streams - a.streams)
      .slice(0, 5);
  }

  function findMatches(query) {
    const q = normalize(query);
    if (!q) return artistIndex.slice(0, MAX_SUGGESTIONS);

    const prefixMatches = [];
    const containsMatches = [];
    for (const entry of artistIndex) {
      const position = entry.norm.indexOf(q);
      if (position === 0) prefixMatches.push(entry);
      else if (position > 0) containsMatches.push(entry);
    }
    return prefixMatches.concat(containsMatches).slice(0, MAX_SUGGESTIONS);
  }

  function createSide(side) {
    const id = (prefix) => `${prefix}-${side}`;
    const state = {
      side,
      input: document.getElementById(id('search')),
      listbox: document.getElementById(id('listbox')),
      card: document.getElementById(id('card')),
      nameEl: document.getElementById(id('name')),
      emptyEl: document.getElementById(id('empty')),
      listEl: document.getElementById(id('tracks')),
      artist: null,
      matches: [],
      activeIndex: -1,
      rows: [],
      selectOnMouseUp: false,
    };

    state.input.addEventListener('focus', () => {
      state.input.select();
      state.selectOnMouseUp = true;
      openSuggestions(state, '');
    });

    state.input.addEventListener('mouseup', (event) => {
      if (state.selectOnMouseUp) {
        event.preventDefault();
        state.input.select();
        state.selectOnMouseUp = false;
      }
    });

    state.input.addEventListener('input', () => {
      openSuggestions(state, state.input.value);
    });

    state.input.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        if (state.listbox.hidden) openSuggestions(state, state.input.value);
        moveActive(state, 1);
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        if (state.listbox.hidden) openSuggestions(state, state.input.value);
        moveActive(state, -1);
      } else if (event.key === 'Enter') {
        if (!state.listbox.hidden && state.activeIndex >= 0 && state.matches[state.activeIndex]) {
          event.preventDefault();
          selectArtist(state, state.matches[state.activeIndex].artist);
        }
      } else if (event.key === 'Escape') {
        if (!state.listbox.hidden) {
          event.preventDefault();
          closeSuggestions(state);
        }
      } else if (event.key === 'Tab') {
        closeSuggestions(state);
      }
    });

    state.input.addEventListener('blur', () => {
      state.selectOnMouseUp = false;
      closeSuggestions(state);
      state.input.value = state.artist ? state.artist.name : '';
    });

    return state;
  }

  function openSuggestions(state, query) {
    state.matches = findMatches(query);
    state.activeIndex = query.trim() !== '' && state.matches.length > 0 ? 0 : -1;

    if (state.matches.length === 0) {
      const empty = document.createElement('li');
      empty.className = 'suggestion suggestion-empty';
      empty.setAttribute('role', 'presentation');
      empty.textContent = 'No artists found';
      state.listbox.replaceChildren(empty);
    } else {
      const options = state.matches.map((entry, index) => {
        const option = document.createElement('li');
        option.className = 'suggestion';
        option.id = `suggestion-${state.side}-${index}`;
        option.setAttribute('role', 'option');
        option.setAttribute('aria-selected', String(index === state.activeIndex));
        if (index === state.activeIndex) option.classList.add('is-active');
        if (state.artist && entry.artist === state.artist) option.classList.add('is-current');
        option.textContent = entry.artist.name;

        // Prevent the input from losing focus before the click handler runs.
        option.addEventListener('mousedown', (event) => event.preventDefault());
        option.addEventListener('click', () => selectArtist(state, entry.artist));
        option.addEventListener('mouseenter', () => {
          if (state.activeIndex !== index) setActive(state, index, false);
        });
        return option;
      });
      state.listbox.replaceChildren(...options);
    }

    state.listbox.hidden = false;
    state.input.setAttribute('aria-expanded', 'true');
    syncActiveDescendant(state);
  }

  function setActive(state, index, shouldScroll = true) {
    if (state.matches.length === 0) {
      state.activeIndex = -1;
      syncActiveDescendant(state);
      return;
    }
    const count = state.matches.length;
    state.activeIndex = ((index % count) + count) % count;

    const options = state.listbox.querySelectorAll('[role="option"]');
    options.forEach((option, i) => {
      const isActive = i === state.activeIndex;
      option.classList.toggle('is-active', isActive);
      option.setAttribute('aria-selected', String(isActive));
    });

    syncActiveDescendant(state);

    if (shouldScroll) {
      const activeOption = options[state.activeIndex];
      if (activeOption) activeOption.scrollIntoView({ block: 'nearest' });
    }
  }

  function moveActive(state, delta) {
    if (state.matches.length === 0) return;
    if (state.activeIndex < 0) {
      setActive(state, delta > 0 ? 0 : state.matches.length - 1);
    } else {
      setActive(state, state.activeIndex + delta);
    }
  }

  function syncActiveDescendant(state) {
    if (state.activeIndex >= 0 && !state.listbox.hidden) {
      state.input.setAttribute('aria-activedescendant', `suggestion-${state.side}-${state.activeIndex}`);
    } else {
      state.input.removeAttribute('aria-activedescendant');
    }
  }

  function closeSuggestions(state) {
    state.listbox.hidden = true;
    state.matches = [];
    state.activeIndex = -1;
    state.input.setAttribute('aria-expanded', 'false');
    state.input.removeAttribute('aria-activedescendant');
  }

  function selectArtist(state, artist) {
    state.artist = artist;
    state.input.value = artist.name;
    closeSuggestions(state);
    renderAll();
  }

  function renderSide(state) {
    const { artist, card, nameEl, emptyEl, listEl } = state;
    state.rows = [];
    listEl.replaceChildren();

    if (!artist) {
      card.classList.add('is-empty');
      card.classList.remove('winner');
      nameEl.textContent = 'No artist selected';
      emptyEl.hidden = false;
      return;
    }

    card.classList.remove('is-empty');
    emptyEl.hidden = true;
    nameEl.textContent = artist.name;

    const tracks = sortTracks(artist);
    tracks.forEach((track, index) => {
      const row = document.createElement('li');
      row.className = 'track-row';

      const rank = document.createElement('span');
      rank.className = 'track-rank';
      rank.textContent = String(index + 1);

      const title = document.createElement('span');
      title.className = 'track-title';
      title.textContent = track.title;

      const streams = document.createElement('span');
      streams.className = 'track-streams';
      const value = document.createElement('strong');
      value.textContent = numberFormatter.format(track.streams);
      const unit = document.createElement('small');
      unit.textContent = 'streams';
      streams.append(value, unit);

      row.append(rank, title, streams);
      listEl.append(row);
      state.rows.push(row);
    });
  }

  function updateComparison() {
    const left = sides.left;
    const right = sides.right;

    left.card.classList.remove('winner');
    right.card.classList.remove('winner');

    if (!left.artist || !right.artist) return;

    const leftTracks = sortTracks(left.artist);
    const rightTracks = sortTracks(right.artist);
    const rowCount = Math.max(leftTracks.length, rightTracks.length);
    let leftWins = 0;
    let rightWins = 0;
    let leftTotal = 0;
    let rightTotal = 0;

    for (let i = 0; i < rowCount; i += 1) {
      const leftTrack = leftTracks[i];
      const rightTrack = rightTracks[i];
      if (!leftTrack || !rightTrack) continue;

      leftTotal += leftTrack.streams;
      rightTotal += rightTrack.streams;

      if (leftTrack.streams === rightTrack.streams) continue;

      if (leftTrack.streams > rightTrack.streams) {
        leftWins += 1;
        left.rows[i].classList.add('is-winning');
      } else {
        rightWins += 1;
        right.rows[i].classList.add('is-winning');
      }
    }

    // Match wins decide the duel; total streams break a tie if one row was level.
    let winner = null;
    if (leftWins !== rightWins) {
      winner = leftWins > rightWins ? 'left' : 'right';
    } else if (leftTotal !== rightTotal) {
      winner = leftTotal > rightTotal ? 'left' : 'right';
    }

    if (winner === 'left') left.card.classList.add('winner');
    if (winner === 'right') right.card.classList.add('winner');
  }

  function renderAll() {
    renderSide(sides.left);
    renderSide(sides.right);
    updateComparison();
  }

  const sides = {
    left: createSide('left'),
    right: createSide('right'),
  };

  function init() {
    const countEl = document.getElementById('artist-count');
    if (countEl && artistIndex.length > 0) {
      countEl.textContent = `Snapshot of ${artistIndex.length.toLocaleString('en-US')} artists.`;
    }

    if (artistIndex.length === 0) {
      const errorEl = document.getElementById('data-error');
      if (errorEl) {
        errorEl.hidden = false;
        errorEl.textContent =
          'Could not load the artist dataset. Make sure artists-data.js is in the same folder as index.html.';
      }
      renderAll();
      return;
    }

    const leftDefault = findArtistByName('Drake') || artistIndex[0].artist;
    const rightDefault =
      findArtistByName('Taylor Swift') ||
      (artistIndex.find((entry) => entry.artist !== leftDefault)?.artist ?? null);

    sides.left.artist = leftDefault;
    sides.right.artist = rightDefault;
    sides.left.input.value = leftDefault ? leftDefault.name : '';
    sides.right.input.value = rightDefault ? rightDefault.name : '';

    renderAll();
  }

  init();
})();
