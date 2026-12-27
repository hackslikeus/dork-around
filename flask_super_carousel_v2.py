from datetime import datetime
import json
import os
import re
import socket
import subprocess
import time
import urllib.parse
import urllib.request
from flask import Flask, Response, jsonify, redirect, render_template_string, request, url_for
import requests

app = Flask(__name__)

# Name of the stored playlist currently loaded in the MPD queue by this app
loaded_playlist = None
last_selected_station = ""
CAVA_CONF = os.path.expanduser("~/.config/cava/web_vu.conf")
NUM_BARS = 16

# Simple in-memory caches so we only query external APIs once per track/station
art_cache = {}
station_logo_cache = {}

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<title>PhatBeast Super Carousel</title>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" type="image/x-icon" href="/images/favicon.ico">
<link rel="stylesheet" href="https://www.w3schools.com/w3css/6/w3.css">
<link rel="stylesheet" href="https://www.w3schools.com/lib/w3-theme-black.css">
<link href="https://fonts.googleapis.com/css?family=Bungee+Shade" rel="stylesheet">
<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Roboto">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.3.0/css/font-awesome.min.css">
<style>
  html, body {
    height: 100vh;
    max-height: 480px;
    margin: 0;
    overflow: hidden;
    background-color: #141414;
    color: #f1f1f1;
    display: flex;
    flex-direction: column;
    font-family: 'Roboto', sans-serif;
  }
  .top-bar {
    flex-shrink: 0;
    height: 40px;
    display: flex;
    align-items: center;
    padding: 0 8px;
    border-bottom: 1px solid #262626;
  }
  .top-bar .w3-button {
    padding: 4px 10px;
  }
  .brand-title {
    font-family: 'Bungee Shade', cursive;
    font-size: 1.15rem;
    letter-spacing: 1px;
    margin-left: 6px;
  }
  .jumbotron-wrap {
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 6px 8px;
    background: radial-gradient(circle at top, #262626 0%, #121212 100%);
    overflow: hidden;
  }
  .carousel-stage {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    width: 100%;
    max-width: 784px;
    margin: 0 auto;
  }
  .nav-arrow {
    background-color: #2a2a2a;
    color: #ffffff;
    border: 1px solid #444;
    border-radius: 50%;
    width: 42px;
    height: 42px;
    min-width: 42px;
    font-size: 18px;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: background-color 0.2s, opacity 0.2s, transform 0.15s;
  }
  .nav-arrow:hover:not(:disabled) {
    background-color: #444;
    transform: scale(1.06);
  }
  .nav-arrow:disabled {
    opacity: 0.25;
    cursor: not-allowed;
  }
  .phase-slide {
    display: none;
    width: 100%;
    animation: fadeIn 0.24s ease;
  }
  .phase-slide.active {
    display: block;
  }
  @keyframes fadeIn {
    from { opacity: 0; transform: translateY(3px); }
    to { opacity: 1; transform: translateY(0); }
  }
  .phase-prompt {
    text-align: center;
    color: #d0d0d0;
    font-size: 0.98rem;
    font-weight: 500;
    margin-bottom: 8px;
    letter-spacing: 0.3px;
  }
  .pair-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 12px;
    width: 100%;
  }
  .triple-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 10px;
    width: 100%;
  }
  .noir-card {
    background-color: #1e1e1e;
    border: 1px solid #333;
    border-radius: 10px;
    padding: 12px 14px;
    height: 268px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.45);
    overflow: hidden;
  }
  .weather-card {
    align-items: center;
    text-align: center;
    padding: 10px 10px;
  }
  .noir-card h4 {
    width: 100%;
    margin: 0 0 8px 0;
    font-size: 1rem;
    font-weight: 500;
    color: #e0e0e0;
    border-bottom: 1px solid #2e2e2e;
    padding-bottom: 5px;
  }
  .noir-select {
    width: 100%;
    flex: 1 1 auto;
    background-color: #141414;
    color: #f1f1f1;
    border: 1px solid #3c3c3c;
    border-radius: 6px;
    padding: 4px 6px;
    font-size: 14px;
    outline: none;
  }
  .noir-select option {
    padding: 4px 6px;
  }
  .noir-select option:checked {
    background-color: #424242;
    color: #ffffff;
  }
  .album-frame {
    width: 165px;
    height: 165px;
    margin: auto;
    border-radius: 8px;
    background-color: #141414;
    border: 1px solid #333;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
  }
  .album-frame img {
    width: 100%;
    height: 100%;
    object-fit: contain;
    background-color: #141414;
  }
  .weather-svg {
    width: 68px;
    height: 68px;
    margin: 2px auto;
  }
  .temp-readout {
    font-size: 1.65rem;
    font-weight: 700;
    color: #ffffff;
    margin: 2px 0;
  }
  .triple-grid .temp-readout {
    font-size: 1.35rem;
  }
  .condition-text {
    font-size: 0.92rem;
    color: #d0d0d0;
    text-transform: capitalize;
  }
  .meta-box {
    width: 100%;
    box-sizing: border-box;
    padding: 10px;
    background-color: #141414;
    border: 1px solid #333;
    border-radius: 8px;
    font-size: 0.9rem;
    line-height: 1.55;
    color: #bdbdbd;
  }
  .astro-row {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
    font-size: 0.78rem;
    color: #d0d0d0;
    margin-top: 4px;
  }
  .astro-item {
    display: inline-flex;
    align-items: center;
    gap: 3px;
  }
  .astro-svg {
    width: 14px;
    height: 14px;
    vertical-align: middle;
    flex-shrink: 0;
  }
  .phase-dots {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 8px;
    margin-top: 8px;
  }
  .dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background-color: #444;
    cursor: pointer;
    transition: background-color 0.2s, transform 0.15s;
  }
  .dot.active {
    background-color: #0dcaf0;
    transform: scale(1.15);
  }
  .dot.weather-dot.active {
    background-color: #ffd54f;
  }
  .dot-divider {
    width: 1px;
    height: 10px;
    background-color: #444;
    margin: 0 2px;
  }
  footer.noir-footer {
    flex-shrink: 0;
    background-color: #0d0d0d;
    border-top: 1px solid #282828;
    padding: 5px 12px;
    text-align: center;
  }
  #mpdStatus {
    font-size: 0.85rem;
    color: #d0d0d0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  #status {
    font-size: 0.78rem;
    color: #9e9e9e;
    min-height: 15px;
    margin-bottom: 2px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
</style>
</head>
<body>

<!-- Slide-in Sidebar Navigation -->
<nav class="w3-sidebar w3-bar-block w3-card w3-top w3-animate-left w3-theme-d2" style="display:none;z-index:4;width:270px;max-width:85%;" id="mySidebar">
  <button onclick="w3_close()" class="w3-bar-item w3-button w3-medium w3-theme-l1 w3-right-align" style="padding:6px 12px;">Close &times;</button>
  <div class="w3-container" style="padding:8px 14px;">
    <h5 style="margin:4px 0 8px 0;"><i class="fa fa-power-off"></i> System Power</h5>

    <!-- Hostname & IP Info Box -->
    <div style="background:#141414;border:1px solid #3c3c3c;border-radius:6px;padding:8px 10px;margin-bottom:10px;font-size:13px;line-height:1.4;color:#e0e0e0;">
      <div>My hostname is <strong style="color:#0dcaf0;">{{ hostname }}</strong></div>
      <div>My IP is <strong style="color:#0dcaf0;">{{ ip_address }}</strong></div>
    </div>
    <form action="/control/shutdown" method="post" style="margin-bottom:10px;">
      <button type="submit" class="w3-button w3-block w3-red w3-round" style="padding:7px 12px;font-weight:600;">
        <i class="fa fa-power-off"></i> Shutdown
      </button>
    </form>
    <form action="/control/reboot" method="post" style="margin-bottom:10px;">
      <button type="submit" class="w3-button w3-block w3-amber w3-round" style="padding:7px 12px;font-weight:600;">
        <i class="fa fa-refresh"></i> Reboot
      </button>
    </form>
    <button type="button" onclick="w3_close()" class="w3-button w3-block w3-grey w3-round" style="padding:7px 12px;font-weight:600;">
      Cancel
    </button>
  </div>
</nav>

<div class="w3-overlay w3-animate-opacity" onclick="w3_close()" style="cursor:pointer;display:none;" id="myOverlay"></div>

<!-- Compact Top Bar -->
<div class="w3-bar w3-theme-d4 top-bar">
  <button onclick="w3_open()" class="w3-button w3-large w3-hover-dark-grey"><i class="fa fa-bars"></i></button>
  <span class="brand-title">My Pi Cli_Mate</span>
  <span id="phaseBadge" style="margin-left:auto;font-size:0.78rem;color:#0dcaf0;padding-right:6px;">Audio 1/3</span>
</div>

<!-- Maximized 6-Phase Jumbotron Carousel -->
<main class="jumbotron-wrap">
  <div class="carousel-stage">
    <!-- Left Navigation Arrow -->
    <button id="prevSlideBtn" class="nav-arrow" onclick="turnCarousel(-1)" aria-label="Previous Phase">&#10094;</button>

    <!-- PHASE 1: Audio Selection Pair -->
    <section id="phase1" class="phase-slide active">
      <div class="phase-prompt">What do you feel like listening to?</div>
      <div class="pair-grid">
        <div class="noir-card">
          <h4>1. Choose a Genre</h4>
          <select id="playlistBox" class="noir-select" size="7" onchange="loadPlaylistItems(this.value)" onclick="loadPlaylistItems(this.value)">
            {% for pl in playlists %}
            <option value="{{ pl }}">{{ pl }}</option>
            {% endfor %}
          </select>
        </div>

        <div class="noir-card">
          <h4>2. Pick a Station or Track</h4>
          <select id="itemBox" class="noir-select" size="5"></select>
          <button class="w3-button w3-block w3-info w3-hover-cyan w3-round-large" onclick="playSelection()" style="margin-top:8px;padding:7px;font-weight:700;letter-spacing:0.5px;">
            &#9654; PLAY SELECTION
          </button>
        </div>
      </div>
    </section>

    <!-- PHASE 2: Audio Controls Pair -->
    <section id="phase2" class="phase-slide">
      <div class="phase-prompt">Your selection is playing &mdash; control playback &amp; volume</div>
      <div class="pair-grid">
        <div class="noir-card w3-center">
          <h4>Player Controls</h4>
          <div>
            <i class="fa fa-desktop w3-text-light-grey" style="font-size:56px;"></i>
          </div>
          <div>
            <button class="w3-button w3-small w3-dark-grey w3-hover-light-grey w3-round" onclick="control('prev')">&#9194; PREV</button>
            <button class="w3-button w3-small w3-info w3-hover-cyan w3-round" onclick="control('toggle')" style="font-weight:700;">PLAY &#9199; PAUSE</button>
            <button class="w3-button w3-small w3-dark-grey w3-hover-light-grey w3-round" onclick="control('next')">&#9193; NEXT</button>
          </div>
        </div>

        <div class="noir-card w3-center">
          <h4>Volume Controls</h4>
          <div>
            <i class="fa fa-volume-up w3-text-light-grey" style="font-size:56px;"></i>
          </div>
          <div>
            <button class="w3-button w3-small w3-dark-grey w3-hover-black w3-round" onclick="control('vol_down')">&#128265; Volume -10</button>
            <button class="w3-button w3-small w3-dark-grey w3-hover-light-grey w3-round" onclick="control('vol_up')">&#128266; Volume +10</button>
          </div>
        </div>
      </div>
    </section>

    <!-- PHASE 3: Audio Visuals Pair -->
    <section id="phase3" class="phase-slide">
      <div class="phase-prompt">Sit back and enjoy the visuals</div>
      <div class="pair-grid">
        <div class="noir-card w3-center">
          <h4>Audio Visualizer</h4>
          <div style="margin:auto;width:100%;">
            <canvas id="cavaCanvas" width="300" height="165" style="width:100%;max-width:310px;height:165px;background:#111;border:1px solid #333;border-radius:8px;"></canvas>
          </div>
        </div>

        <div class="noir-card w3-center">
          <h4 id="artCardTitle">Album Art</h4>
          <div class="album-frame" id="albumArtBox">
            <i class="fa fa-music" style="font-size:56px;color:#444;"></i>
          </div>
        </div>
      </div>
    </section>

    <!-- PHASE 4: Weather Current Conditions -->
    <section id="phase4" class="phase-slide">
      <div class="phase-prompt">Current Conditions &mdash; <span id="clock"></span> <span id="locInline" style="color:#9e9e9e;font-size:0.86rem;"></span></div>
      <div class="pair-grid">
        <div class="noir-card weather-card">
          <h4>Right Now</h4>
          <div id="curIcon" class="weather-svg"></div>
          <div id="curTemp" class="temp-readout">--&deg;F</div>
          <div id="curCond" class="condition-text">Loading...</div>
        </div>

        <div class="noir-card weather-card">
          <h4>Atmospheric Details</h4>
          <div class="meta-box" id="curDetails">
            Feels Like: --&deg;F<br>
            Humidity: --%<br>
            Wind: -- mph
          </div>
          <div id="lastRefresh" style="font-size:0.75rem;color:#888;">Fetching weather...</div>
        </div>
      </div>
    </section>

    <!-- PHASE 5: Weather Next 24 Hours (Two 12-Hour Increments) -->
    <section id="phase5" class="phase-slide">
      <div class="phase-prompt">Next 24 Hours (12-Hour Outlook)</div>
      <div class="pair-grid">
        <div class="noir-card weather-card">
          <h4>Tonight (Next 12 Hours)</h4>
          <div id="h12Icon" class="weather-svg"></div>
          <div id="h12Temp" class="temp-readout">--&deg; / --&deg;</div>
          <div id="h12Cond" class="condition-text">Loading...</div>
          <div id="h12Rain" style="font-size:0.82rem;color:#9e9e9e;">--</div>
        </div>

        <div class="noir-card weather-card">
          <h4>Tomorrow (12 &ndash; 24 Hours)</h4>
          <div id="h24Icon" class="weather-svg"></div>
          <div id="h24Temp" class="temp-readout">--&deg; / --&deg;</div>
          <div id="h24Cond" class="condition-text">Loading...</div>
          <div id="h24Rain" style="font-size:0.82rem;color:#9e9e9e;">--</div>
        </div>
      </div>
    </section>

    <!-- PHASE 6: Weather 3-Day Forecast -->
    <section id="phase6" class="phase-slide">
      <div class="phase-prompt">3-Day Forecast</div>
      <div class="triple-grid">
        <div class="noir-card weather-card">
          <h4 id="day1Name">Day 1</h4>
          <div id="day1Icon" class="weather-svg"></div>
          <div id="day1Temp" class="temp-readout">--&deg; / --&deg;</div>
          <div id="day1Cond" class="condition-text">Loading...</div>
          <div id="day1Astro" class="astro-row">--</div>
        </div>

        <div class="noir-card weather-card">
          <h4 id="day2Name">Day 2</h4>
          <div id="day2Icon" class="weather-svg"></div>
          <div id="day2Temp" class="temp-readout">--&deg; / --&deg;</div>
          <div id="day2Cond" class="condition-text">Loading...</div>
          <div id="day2Astro" class="astro-row">--</div>
        </div>

        <div class="noir-card weather-card">
          <h4 id="day3Name">Day 3</h4>
          <div id="day3Icon" class="weather-svg"></div>
          <div id="day3Temp" class="temp-readout">--&deg; / --&deg;</div>
          <div id="day3Cond" class="condition-text">Loading...</div>
          <div id="day3Astro" class="astro-row">--</div>
        </div>
      </div>
    </section>

    <!-- Right Navigation Arrow -->
    <button id="nextSlideBtn" class="nav-arrow" onclick="turnCarousel(1)" aria-label="Next Phase">&#10095;</button>
  </div>

  <!-- 6-Phase Indicator Dots (Audio 1-3 | Weather 4-6) -->
  <div class="phase-dots">
    <span id="dot1" class="dot active" onclick="goToPhase(1)" title="Audio: Select"></span>
    <span id="dot2" class="dot" onclick="goToPhase(2)" title="Audio: Controls"></span>
    <span id="dot3" class="dot" onclick="goToPhase(3)" title="Audio: Visuals"></span>
    <span class="dot-divider"></span>
    <span id="dot4" class="dot weather-dot" onclick="goToPhase(4)" title="Weather: Current"></span>
    <span id="dot5" class="dot weather-dot" onclick="goToPhase(5)" title="Weather: 24-Hour"></span>
    <span id="dot6" class="dot weather-dot" onclick="goToPhase(6)" title="Weather: 3-Day"></span>
  </div>
</main>

<!-- Compact Metadata Footer -->
<footer class="noir-footer">
  <div id="status"></div>
  <div id="mpdStatus">Checking MPD status...</div>
</footer>

<script>
    function w3_open() {
        document.getElementById("mySidebar").style.display = "block";
        document.getElementById("myOverlay").style.display = "block";
    }

    function w3_close() {
        document.getElementById("mySidebar").style.display = "none";
        document.getElementById("myOverlay").style.display = "none";
    }

    // --- 6-Phase Super Carousel Logic ---
    var TOTAL_PHASES = 6;
    var currentPhase = 1;
    var hasPlayedSelection = false;

    function updateCarouselUI() {
        for (var p = 1; p <= TOTAL_PHASES; p++) {
            document.getElementById('phase' + p).classList.toggle('active', p === currentPhase);
            document.getElementById('dot' + p).classList.toggle('active', p === currentPhase);
        }
        var badge = document.getElementById('phaseBadge');
        if (badge) {
            if (currentPhase <= 3) {
                badge.textContent = 'Audio ' + currentPhase + '/3';
                badge.style.color = '#0dcaf0';
            } else {
                badge.textContent = 'Weather ' + (currentPhase - 3) + '/3';
                badge.style.color = '#ffd54f';
            }
        }
    }

    function turnCarousel(delta) {
        var next = currentPhase + delta;
        if (next > TOTAL_PHASES) { next = 1; }
        if (next < 1) { next = TOTAL_PHASES; }

        // Skip locked audio playback/visual slides (2 & 3) if nothing has been played yet
        if (!hasPlayedSelection && (next === 2 || next === 3)) {
            next = (delta > 0) ? 4 : 1;
        }

        currentPhase = next;
        updateCarouselUI();
    }

    function goToPhase(phaseNum) {
        if (!hasPlayedSelection && (phaseNum === 2 || phaseNum === 3)) {
            setStatus('Select a track and press PLAY SELECTION first.');
            return;
        }
        currentPhase = phaseNum;
        updateCarouselUI();
    }

    // --- Audio / MPD Controls ---
    var playlistBox = document.getElementById('playlistBox');
    var itemBox = document.getElementById('itemBox');
    var statusLine = document.getElementById('status');
    var lastLoadedGenre = "";
    var activeFetchController = null;

    function setStatus(msg) { statusLine.textContent = msg; }

    function post(url, body) {
        return fetch(url, {
            method: 'POST',
            headers: {'Content-Type': 'application/json', 'X-Requested-With': 'fetch'},
            body: JSON.stringify(body || {})
        }).then(function(r) { return r.json(); });
    }

    function control(action) {
        post('/control/' + action).then(function(d) {
            setStatus(d.ok ? '' : d.message);
            refreshStatusSoon();
        }).catch(function() { setStatus('Could not reach the server.'); });
    }

    function loadPlaylistItems(name, forceReload) {
        if (!name) { return; }
        if (!forceReload && name === lastLoadedGenre && itemBox.options.length > 0) {
            return;
        }
        lastLoadedGenre = name;

        if (activeFetchController) {
            activeFetchController.abort();
        }
        activeFetchController = new AbortController();

        itemBox.innerHTML = '';
        setStatus('Loading "' + name + '"...');

        fetch('/api/playlist_items?name=' + encodeURIComponent(name), {
            signal: activeFetchController.signal
        })
            .then(function(r) { return r.json(); })
            .then(function(d) {
                if (!d.ok) { setStatus(d.message); return; }
                itemBox.innerHTML = '';
                d.items.forEach(function(entry) {
                    var opt = document.createElement('option');
                    opt.value = entry.pos;
                    opt.textContent = entry.label;
                    itemBox.appendChild(opt);
                });
                if (itemBox.options.length > 0) { itemBox.selectedIndex = 0; }
                setStatus(d.items.length + ' station(s) in "' + name + '"');
            })
            .catch(function(err) {
                if (err.name !== 'AbortError') {
                    setStatus('Could not read playlist items.');
                }
            });
    }

    playlistBox.addEventListener('change', function() {
        loadPlaylistItems(playlistBox.value, false);
    });

    function playSelection() {
        if (!playlistBox.value) { setStatus('Select a genre first.'); return; }
        if (!itemBox.value) { setStatus('Select a station or track first.'); return; }
        var selectedOpt = itemBox.options[itemBox.selectedIndex];
        var stationLabel = selectedOpt ? selectedOpt.textContent : '';
        post('/control/play', {
            playlist: playlistBox.value,
            position: itemBox.value,
            station_label: stationLabel
        }).then(function(d) {
            setStatus(d.message);
            if (d.ok) {
                hasPlayedSelection = true;
                currentPhase = 2;
                updateCarouselUI();
            }
            refreshStatusSoon();
        }).catch(function() { setStatus('Could not reach the server.'); });
    }

    // --- Metadata Footer & Album Art / Station Logo ---
    var mpdStatusBox = document.getElementById('mpdStatus');
    var albumArtBox = document.getElementById('albumArtBox');
    var artCardTitle = document.getElementById('artCardTitle');
    var currentArtKey = '';
    var statusTimer = null;

    function showPlaceholderIcon() {
        albumArtBox.innerHTML = '';
        var icon = document.createElement('i');
        icon.className = 'fa fa-music';
        icon.style.fontSize = '56px';
        icon.style.color = '#444';
        albumArtBox.appendChild(icon);
    }

    function updateAlbumArt(artUrl, fallbackUrl, artType) {
        var key = (artUrl || '') + '|' + (fallbackUrl || '') + '|' + (artType || '');
        if (key === currentArtKey) { return; }
        currentArtKey = key;

        artCardTitle.textContent = (artType === 'logo') ? 'Station Logo' : 'Album Art';

        if (!artUrl && !fallbackUrl) {
            showPlaceholderIcon();
            return;
        }

        var primary = artUrl || fallbackUrl;
        albumArtBox.innerHTML = '';
        var img = document.createElement('img');
        img.alt = artCardTitle.textContent;
        img.src = primary;
        img.onerror = function() {
            if (fallbackUrl && img.src !== fallbackUrl) {
                artCardTitle.textContent = 'Station Logo';
                img.src = fallbackUrl;
            } else {
                showPlaceholderIcon();
            }
        };
        albumArtBox.appendChild(img);
    }

    function refreshStatus() {
        clearTimeout(statusTimer);
        fetch('/api/status')
            .then(function(r) { return r.json(); })
            .then(function(d) {
                mpdStatusBox.textContent = d.display;
                if (d.is_playing && !hasPlayedSelection) {
                    hasPlayedSelection = true;
                    updateCarouselUI();
                }
                updateAlbumArt(d.art_url, d.fallback_url, d.art_type);
            })
            .catch(function() { mpdStatusBox.textContent = 'Could not reach the server.'; })
            .finally(function() { statusTimer = setTimeout(refreshStatus, 10000); });
    }

    function refreshStatusSoon() {
        clearTimeout(statusTimer);
        statusTimer = setTimeout(refreshStatus, 800);
    }

    // --- Live Cava Spectrum Visualizer ---
    var canvas = document.getElementById('cavaCanvas');
    var ctx = canvas.getContext('2d');
    var grad = ctx.createLinearGradient(0, canvas.height, 0, 0);
    grad.addColorStop(0.0, '#00e676');
    grad.addColorStop(0.65, '#ffea00');
    grad.addColorStop(1.0, '#ff1744');

    function drawBars(levels) {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        var count = levels.length;
        var gap = 4;
        var barWidth = (canvas.width - gap * (count + 1)) / count;

        ctx.fillStyle = grad;
        for (var i = 0; i < count; i++) {
            var val = levels[i] / 255.0;
            var barHeight = Math.max(2, val * (canvas.height - 10));
            var x = gap + i * (barWidth + gap);
            var y = canvas.height - barHeight;
            ctx.fillRect(x, y, barWidth, barHeight);
        }
    }

    drawBars(new Array(16).fill(0));

    function startCavaStream() {
        var evtSource = new EventSource('/api/cava_stream');
        evtSource.onmessage = function(e) {
            var levels = e.data.split(',').map(Number);
            drawBars(levels);
        };
        evtSource.onerror = function() {
            drawBars(new Array(16).fill(0));
        };
    }

    // --- Weather Forecast Logic (Phases 4, 5, 6) ---
    var SUNRISE_SVG = '<svg class="astro-svg" viewBox="0 0 24 24" aria-hidden="true">' +
      '<path d="M12 4v3M5.6 7.6l2.1 2.1M18.4 7.6l-2.1 2.1M4 15h3M17 15h3" fill="none" stroke="#fff59d" stroke-width="2" stroke-linecap="round"/>' +
      '<path d="M7 15a5 5 0 0 1 10 0z" fill="#fff59d"/>' +
      '<line x1="3" y1="19" x2="21" y2="19" stroke="#fff59d" stroke-width="2" stroke-linecap="round"/>' +
      '</svg>';

    var SUNSET_SVG = '<svg class="astro-svg" viewBox="0 0 24 24" aria-hidden="true">' +
      '<path d="M7 15a5 5 0 0 1 10 0z" fill="#d84315"/>' +
      '<path d="M7 15a5 5 0 0 1 10 0" fill="none" stroke="#ff7043" stroke-width="2" stroke-linecap="round"/>' +
      '<line x1="3" y1="19" x2="21" y2="19" stroke="#d84315" stroke-width="2" stroke-linecap="round"/>' +
      '</svg>';

    function updateClock() {
        var el = document.getElementById('clock');
        if (el) {
            el.textContent = new Date().toLocaleTimeString('en-US', {
                hour: '2-digit', minute: '2-digit', hour12: true
            });
        }
    }
    setInterval(updateClock, 1000);
    updateClock();

    function getWeatherSVG(conditionText) {
        var c = (conditionText || '').toLowerCase();
        if (c.includes('thunder') || c.includes('storm')) {
            return '<svg viewBox="0 0 64 64" width="68" height="68"><path d="M18 42h28a10 10 0 0 0 1-19.9A14 14 0 0 0 20 18a11 11 0 0 0-2 24z" fill="#78909c"/><polygon points="34,36 25,50 32,50 28,62 41,46 34,46" fill="#ffd54f"/></svg>';
        }
        if (c.includes('snow') || c.includes('flurr') || c.includes('sleet') || c.includes('ice')) {
            return '<svg viewBox="0 0 64 64" width="68" height="68"><path d="M18 38h28a10 10 0 0 0 1-19.9A14 14 0 0 0 20 14a11 11 0 0 0-2 24z" fill="#90a4ae"/><circle cx="24" cy="48" r="2.5" fill="#e1f5fe"/><circle cx="32" cy="54" r="2.5" fill="#e1f5fe"/><circle cx="40" cy="48" r="2.5" fill="#e1f5fe"/></svg>';
        }
        if (c.includes('rain') || c.includes('shower') || c.includes('drizzle')) {
            return '<svg viewBox="0 0 64 64" width="68" height="68"><path d="M18 38h28a10 10 0 0 0 1-19.9A14 14 0 0 0 20 14a11 11 0 0 0-2 24z" fill="#78909c"/><line x1="24" y1="43" x2="21" y2="54" stroke="#4fc3f7" stroke-width="3" stroke-linecap="round"/><line x1="33" y1="43" x2="30" y2="54" stroke="#4fc3f7" stroke-width="3" stroke-linecap="round"/><line x1="42" y1="43" x2="39" y2="54" stroke="#4fc3f7" stroke-width="3" stroke-linecap="round"/></svg>';
        }
        if (c.includes('fog') || c.includes('mist') || c.includes('haze')) {
            return '<svg viewBox="0 0 64 64" width="68" height="68"><line x1="14" y1="26" x2="50" y2="26" stroke="#b0bec5" stroke-width="4" stroke-linecap="round"/><line x1="18" y1="35" x2="46" y2="35" stroke="#90a4ae" stroke-width="4" stroke-linecap="round"/><line x1="14" y1="44" x2="50" y2="44" stroke="#78909c" stroke-width="4" stroke-linecap="round"/></svg>';
        }
        if (c.includes('partly') || c.includes('few') || c.includes('scattered')) {
            return '<svg viewBox="0 0 64 64" width="68" height="68"><circle cx="24" cy="24" r="10" fill="#ffca28"/><path d="M22 46h24a9 9 0 0 0 1-17.9A12 12 0 0 0 24 24a10 10 0 0 0-2 22z" fill="#cfd8dc"/></svg>';
        }
        if (c.includes('cloud') || c.includes('overcast')) {
            return '<svg viewBox="0 0 64 64" width="68" height="68"><path d="M18 44h28a10 10 0 0 0 1-19.9A14 14 0 0 0 20 20a11 11 0 0 0-2 24z" fill="#b0bec5"/></svg>';
        }
        return '<svg viewBox="0 0 64 64" width="68" height="68"><circle cx="32" cy="32" r="14" fill="#ffca28"/><g stroke="#ffca28" stroke-width="3" stroke-linecap="round"><line x1="32" y1="8" x2="32" y2="13"/><line x1="32" y1="51" x2="32" y2="56"/><line x1="8" y1="32" x2="13" y2="32"/><line x1="51" y1="32" x2="56" y2="32"/><line x1="15" y1="15" x2="19" y2="19"/><line x1="45" y1="45" x2="49" y2="49"/><line x1="49" y1="15" x2="45" y2="19"/><line x1="19" y1="45" x2="15" y2="49"/></g></svg>';
    }

    function applyWeatherData(data) {
        if (data.location && data.location.display_name) {
            document.getElementById('locInline').textContent = '(' + data.location.display_name + ')';
        }

        if (data.current) {
            document.getElementById('curTemp').textContent = data.current.temp + '\u00B0F';
            document.getElementById('curCond').textContent = data.current.desc;
            document.getElementById('curIcon').innerHTML = getWeatherSVG(data.current.desc);
            document.getElementById('curDetails').innerHTML =
                'Feels Like: ' + data.current.feels_like + '\u00B0F<br>' +
                'Humidity: ' + data.current.humidity + '%<br>' +
                'Wind: ' + data.current.wind + ' mph ' + data.current.wind_dir;
            document.getElementById('lastRefresh').textContent = 'Refreshed: ' + data.last_refresh;
        }

        if (data.tonight) {
            document.getElementById('h12Temp').textContent = data.tonight.hi + '\u00B0 / ' + data.tonight.lo + '\u00B0';
            document.getElementById('h12Cond').textContent = data.tonight.desc;
            document.getElementById('h12Rain').textContent = data.tonight.summary;
            document.getElementById('h12Icon').innerHTML = getWeatherSVG(data.tonight.desc);
        }

        if (data.tomorrow) {
            document.getElementById('h24Temp').textContent = data.tomorrow.hi + '\u00B0 / ' + data.tomorrow.lo + '\u00B0';
            document.getElementById('h24Cond').textContent = data.tomorrow.desc;
            document.getElementById('h24Rain').textContent = data.tomorrow.summary;
            document.getElementById('h24Icon').innerHTML = getWeatherSVG(data.tomorrow.desc);
        }

        if (data.days && data.days.length >= 3) {
            for (var i = 0; i < 3; i++) {
                var idx = i + 1;
                document.getElementById('day' + idx + 'Name').textContent = data.days[i].date;
                document.getElementById('day' + idx + 'Temp').textContent = data.days[i].max_temp + '\u00B0 / ' + data.days[i].min_temp + '\u00B0';
                document.getElementById('day' + idx + 'Cond').textContent = data.days[i].desc;
                document.getElementById('day' + idx + 'Astro').innerHTML =
                    '<span class="astro-item">' + SUNRISE_SVG + ' ' + data.days[i].sunrise + '</span>' +
                    '<span style="color:#666;">&bull;</span>' +
                    '<span class="astro-item">' + SUNSET_SVG + ' ' + data.days[i].sunset + '</span>';
                document.getElementById('day' + idx + 'Icon').innerHTML = getWeatherSVG(data.days[i].desc);
            }
        }
    }

    function refreshWeather() {
        fetch('/api/weather')
            .then(function(r) { return r.json(); })
            .then(function(data) {
                if (data.ok) {
                    applyWeatherData(data);
                } else {
                    document.getElementById('lastRefresh').textContent = data.message || 'Weather fetch error.';
                }
            })
            .catch(function() {
                document.getElementById('lastRefresh').textContent = 'Could not reach weather API.';
            });
    }

    // --- Boot Initialization ---
    updateCarouselUI();
    if (playlistBox.options.length > 0) {
        playlistBox.selectedIndex = 0;
        loadPlaylistItems(playlistBox.value, true);
    }
    refreshStatus();
    refreshWeather();
    setInterval(refreshWeather, 300000);
    setTimeout(startCavaStream, 500);
</script>
</body>
</html>
"""

SIMPLE_COMMANDS = {
    "prev": ["mpc", "prev"],
    "next": ["mpc", "next"],
    "toggle": ["mpc", "toggle"],
    "vol_up": ["mpc", "volume", "+10"],
    "vol_down": ["mpc", "volume", "-10"],
    "shutdown": ["sudo", "shutdown", "-h", "now"],
    "reboot": ["sudo", "reboot", "now"],
}


def run_mpc(args):
    """Run an mpc command and return its stdout as text."""
    result = subprocess.run(["mpc"] + args, check=True, capture_output=True, text=True)
    return result.stdout


def get_playlists():
    """Returns the list of stored playlists from 'mpc lsplaylists'."""
    try:
        out = run_mpc(["lsplaylists"])
    except Exception as e:
        print(f"Error listing playlists: {e}")
        return []
    return [line.rstrip("\r") for line in out.splitlines() if line.strip()]


def clear_and_load(name):
    """Clears the current MPD queue and loads the named stored playlist."""
    global loaded_playlist
    if name not in get_playlists():
        raise ValueError(f"Unknown playlist: {name}")
    run_mpc(["clear"])
    run_mpc(["load", name])
    loaded_playlist = name


def clean_stream_title(raw_title):
    """Strip leading [Station Tag] prefixes like '[SomaFM] Artist - Title'."""
    return re.sub(r"^\[[^\]]+\]\s*", "", raw_title).strip()


def query_itunes_art(query):
    """Helper to query iTunes Search API for a single search string."""
    encoded = urllib.parse.quote(query)
    url = f"https://itunes.apple.com/search?term={encoded}&entity=song&limit=1"
    req = urllib.request.Request(url, headers={"User-Agent": "PhatBeastPlayer/1.0"})
    with urllib.request.urlopen(req, timeout=2.5) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
        results = payload.get("results", [])
        if results and results[0].get("artworkUrl100"):
            return results[0]["artworkUrl100"].replace("100x100bb", "400x400bb")
    return ""


def fetch_album_art(artist, title):
    """Fetch album artwork URL via iTunes Search API with in-memory caching."""
    artist = artist.strip()
    title = clean_stream_title(title)
    if not artist and not title:
        return ""

    cache_key = f"{artist.lower()}|{title.lower()}"
    if cache_key in art_cache:
        return art_cache[cache_key]

    art_url = ""
    try:
        query = f"{artist} {title}".strip() if artist else title
        art_url = query_itunes_art(query)
        if not art_url and " - " in title:
            parts = [p.strip() for p in title.split(" - ", 1)]
            art_url = query_itunes_art(f"{parts[0]} {parts[1]}")
    except Exception:
        art_url = ""

    if art_url:
        art_cache[cache_key] = art_url
    return art_url


def query_radio_browser(name):
    """Query Radio-Browser API for a station favicon."""
    encoded = urllib.parse.quote(name)
    url = f"https://all.api.radio-browser.info/json/stations/search?name={encoded}&limit=5&order=clickcount&reverse=true"
    req = urllib.request.Request(url, headers={"User-Agent": "PhatBeastPlayer/1.0"})
    with urllib.request.urlopen(req, timeout=2.5) as resp:
        stations = json.loads(resp.read().decode("utf-8"))
        for st in stations:
            favicon = (st.get("favicon") or "").strip()
            if favicon.startswith("http"):
                return favicon
    return ""


def fetch_station_logo(station_name):
    """Fetch station logo URL via Radio-Browser API when track art is unavailable."""
    clean_name = re.sub(r"\s*\([^)]*\)", "", station_name or "").strip()
    clean_name = re.sub(r"\bsoma\s*fm\b", "SomaFM", clean_name, flags=re.IGNORECASE)
    if not clean_name or len(clean_name) < 2:
        return ""

    cache_key = clean_name.lower()
    if cache_key in station_logo_cache:
        return station_logo_cache[cache_key]

    logo_url = ""
    try:
        logo_url = query_radio_browser(clean_name)
        if not logo_url:
            for sep in [" - ", " – ", " — ", ":"]:
                if sep in clean_name:
                    short_name = clean_name.split(sep, 1)[0].strip()
                    if len(short_name) >= 2:
                        logo_url = query_radio_browser(short_name)
                        if logo_url:
                            break
    except Exception:
        logo_url = ""

    if logo_url:
        station_logo_cache[cache_key] = logo_url
    return logo_url


def get_network_info():
    """Return the Pi's hostname and primary LAN IP address."""
    hostname = socket.gethostname()
    ip_address = "Unavailable"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip_address = s.getsockname()[0]
    except Exception:
        try:
            out = subprocess.check_output(["hostname", "-I"], text=True).strip()
            if out:
                ip_address = out.split()[0]
        except Exception:
            pass
    return hostname, ip_address


def summarize_slots(slots):
    if not slots:
        return {"desc": "No Data", "hi": "--", "lo": "--", "summary": "No forecast data available."}
    descs = [s[1]["weatherDesc"][0]["value"] for s in slots]
    temps = [int(s[1]["tempF"]) for s in slots]
    rain = [int(s[1]["chanceofrain"]) for s in slots]
    max_rain = max(rain)
    hi, lo = max(temps), min(temps)
    main_desc = descs[len(descs) // 2]
    precip_note = f"Precip up to {max_rain}%" if max_rain > 20 else "Low precip chance"
    return {
        "desc": main_desc,
        "hi": hi,
        "lo": lo,
        "summary": precip_note,
    }


@app.route("/")
def index():
    hostname, ip_address = get_network_info()
    return render_template_string(
        HTML_PAGE,
        playlists=get_playlists(),
        hostname=hostname,
        ip_address=ip_address,
    )


@app.route("/api/cava_stream")
def cava_stream():
    """Streams 16-band cava levels via Server-Sent Events while the client is connected."""
    def generate():
        proc = subprocess.Popen(
            ["cava", "-p", CAVA_CONF],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0
        )
        try:
            while True:
                data = proc.stdout.read(NUM_BARS)
                if not data or len(data) < NUM_BARS:
                    time.sleep(0.02)
                    continue
                payload = ",".join(str(b) for b in data)
                yield f"data: {payload}\n\n"
        except GeneratorExit:
            pass
        finally:
            proc.terminate()
            proc.wait()

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@app.route("/api/playlist_items")
def playlist_items():
    name = request.args.get("name", "")
    try:
        if name not in get_playlists():
            return jsonify(ok=False, message="Unknown playlist.", items=[])
        out = run_mpc(["playlist", name])
        seen = set()
        items = []
        for idx, line in enumerate(out.splitlines(), start=1):
            label = line.rstrip("\r").strip()
            if label and label not in seen:
                seen.add(label)
                items.append({"pos": idx, "label": label})
        return jsonify(ok=True, items=items)
    except Exception as e:
        print(f"Error reading playlist {name}: {e}")
        return jsonify(ok=False, message="Could not read playlist items.", items=[])


@app.route("/api/status")
def mpd_status():
    """Returns track metadata if available, falling back to 'mpc status'."""
    null_status = "mpc not playing - null status"
    try:
        raw_status = run_mpc(["status"]).strip()
    except Exception as e:
        print(f"Error reading mpc status: {e}")
        return jsonify(display=null_status, is_playing=False, art_url="", fallback_url="", art_type="none")

    is_playing = ("[playing]" in raw_status or "[paused]" in raw_status)
    if not is_playing:
        return jsonify(display=null_status, is_playing=False, art_url="", fallback_url="", art_type="none")

    artist = ""
    title = ""
    album = ""
    station = ""

    try:
        meta_line = run_mpc(["current", "-f", "%artist%|||%title%|||%album%|||%name%"]).rstrip("\r\n")
        parts = meta_line.split("|||")
        if len(parts) == 4:
            artist, title, album, station = [p.strip() for p in parts]
    except Exception:
        pass

    status_lines = raw_status.splitlines()
    if status_lines and not ("[playing]" in status_lines[0] or "[paused]" in status_lines[0]):
        header_line = status_lines[0].strip()
        if ": " in header_line:
            st_part, tr_part = header_line.split(": ", 1)
            if not station:
                station = st_part.strip()
            if not title:
                title = tr_part.strip()
        elif not station:
            station = header_line

    if not station and last_selected_station:
        station = last_selected_station

    title = clean_stream_title(title)

    if not artist and " - " in title:
        split_parts = title.split(" - ", 1)
        artist = split_parts[0].strip()
        title = split_parts[1].strip()

    if artist or title:
        display = f"{artist} — {title}" if (artist and title) else (title or artist)
        if album:
            display += f" ({album})"
        elif station and station.lower() not in display.lower():
            display += f" | {station}"
    else:
        display = raw_status

    art_url = fetch_album_art(artist, title)
    fallback_url = fetch_station_logo(station) if station else ""
    art_type = "album" if art_url else ("logo" if fallback_url else "none")

    return jsonify(
        display=display,
        is_playing=True,
        art_url=art_url,
        fallback_url=fallback_url,
        art_type=art_type
    )


@app.route("/api/weather")
def api_weather():
    try:
        r = requests.get("https://wttr.in/?format=j1", timeout=8)
        data = r.json()
        raw_cur = data["current_condition"][0]
        last_refresh = datetime.now().strftime("%Y-%m-%d %I:%M:%S %p")

        area = data.get("nearest_area", [{}])[0]
        city = area.get("areaName", [{}])[0].get("value", "")
        region = area.get("region", [{}])[0].get("value", "")
        country = area.get("country", [{}])[0].get("value", "")
        lat = area.get("latitude", "")
        lon = area.get("longitude", "")

        loc_parts = [p for p in [city, region, country] if p]
        display_name = ", ".join(loc_parts) if loc_parts else "Unknown Location"
        coords = f"Lat: {lat}°, Lon: {lon}°" if lat and lon else ""

        location = {
            "display_name": display_name,
            "coords": coords,
        }

        current = {
            "temp": raw_cur["temp_F"],
            "feels_like": raw_cur["FeelsLikeF"],
            "humidity": raw_cur["humidity"],
            "wind": raw_cur["windspeedMiles"],
            "wind_dir": raw_cur["winddir16Point"],
            "desc": raw_cur["weatherDesc"][0]["value"],
        }

        now = datetime.now()
        current_hour = now.hour
        entries = []
        for i, day in enumerate(data["weather"][:2]):
            for h in day["hourly"]:
                slot_hour = int(h["time"]) // 100
                if i == 0:
                    hours_from_now = slot_hour - current_hour
                    if hours_from_now < 0:
                        continue
                else:
                    hours_from_now = 24 - current_hour + slot_hour
                if 0 <= hours_from_now < 24:
                    entries.append((hours_from_now, h))

        tonight = summarize_slots([e for e in entries if e[0] < 12])
        tomorrow = summarize_slots([e for e in entries if 12 <= e[0] < 24])

        days = []
        for day in data["weather"][:3]:
            astro = day["astronomy"][0]
            desc = day["hourly"][4]["weatherDesc"][0]["value"]
            days.append({
                "date": day["date"],
                "desc": desc,
                "max_temp": day["maxtempF"],
                "min_temp": day["mintempF"],
                "sunrise": astro["sunrise"],
                "sunset": astro["sunset"],
            })

        return jsonify(
            ok=True,
            location=location,
            current=current,
            tonight=tonight,
            tomorrow=tomorrow,
            days=days,
            last_refresh=last_refresh,
        )
    except Exception as e:
        return jsonify(ok=False, message=f"Weather fetch failed: {e}")


@app.route("/control/<action>", methods=["POST"])
def control(action):
    global loaded_playlist, last_selected_station
    wants_json = request.headers.get("X-Requested-With") == "fetch"
    data = request.get_json(silent=True) or {}
    ok = True
    message = ""

    try:
        if action in SIMPLE_COMMANDS:
            subprocess.run(SIMPLE_COMMANDS[action], check=True)

        elif action == "load":
            name = data.get("playlist", "")
            clear_and_load(name)
            message = f'Loaded playlist "{name}".'

        elif action == "play":
            name = data.get("playlist", "")
            position = int(data.get("position", 1))
            station_label = (data.get("station_label") or "").strip()
            if position < 1:
                raise ValueError("Invalid position")
            if name != loaded_playlist:
                clear_and_load(name)
            last_selected_station = station_label
            run_mpc(["play", str(position)])
            message = f'Playing "{station_label}"' if station_label else f'Playing item {position} of "{name}".'

        else:
            ok = False
            message = f"Unknown action: {action}"
    except Exception as e:
        print(f"Error executing command {action}: {e}")
        ok = False
        message = f"Error executing {action}."

    if wants_json:
        return jsonify(ok=ok, message=message)
    return redirect(url_for("index"))


@app.route('/control/shutdown', methods=['POST'])
def shutdown_pi():
    subprocess.Popen(['sudo', '/sbin/shutdown', '-h', 'now'])
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Shutting Down...</title>
      <style>
        * { cursor: none !important; }
        body {
          background-color: #141414;
          color: #f1f1f1;
          font-family: 'Roboto', sans-serif;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          height: 100vh;
          margin: 0;
          text-align: center;
        }
      </style>
    </head>
    <body>
      <h2 id="title">Shutting down Raspberry Pi...</h2>
      <p id="msg" style="color:#9e9e9e;">Parting is such sweet sorrow....</p>
      <script>
        setTimeout(() => {
          document.getElementById("title").textContent = "Shutdown Complete";
          document.getElementById("msg").textContent = "It is now safe to unplug power.";
        }, 10000);
      </script>
    </body>
    </html>
    """


@app.route('/control/reboot', methods=['POST'])
def reboot_pi():
    subprocess.Popen(['sudo', '/sbin/reboot', 'now'])
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Rebooting...</title>
      <style>
        * { cursor: none !important; }
        body {
          background-color: #141414;
          color: #f1f1f1;
          font-family: 'Roboto', sans-serif;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          height: 100vh;
          margin: 0;
          text-align: center;
        }
      </style>
    </head>
    <body>
      <h2>Rebooting Raspberry Pi...</h2>
      <p id="msg" style="color:#9e9e9e;">Waiting for system to restart...really!</p>
      <script>
        setTimeout(() => {
          document.getElementById("msg").textContent = "Reconnecting to PhatBeast...";
          setInterval(() => {
            fetch("/", { cache: "no-store" })
              .then(res => {
                if (res.ok) window.location.href = "/";
              })
              .catch(() => {});
          }, 2000);
        }, 10000);
      </script>
    </body>
    </html>
    """


if __name__ == "__main__":
    print("Server started. Access via http://<dietpi-ip>:5000")
    app.run(host="0.0.0.0", port=5000, threaded=True)
