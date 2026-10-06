(function () {
  var STREAM_URL = "https://d3d4yli4hf5bmh.cloudfront.net/hls/live.m3u8";
  var METADATA_URL = "https://d3d4yli4hf5bmh.cloudfront.net/metadatav2.json";
  var COVER_URL = "https://d3d4yli4hf5bmh.cloudfront.net/cover.jpg";
  var FALLBACK_COVER = document.getElementById("np-cover")
    ? document.getElementById("np-cover").getAttribute("src")
    : "";
  var METADATA_POLL_MS = 15000;

  var audio = document.getElementById("audio");
  var toggleButton = document.getElementById("play-toggle");
  var iconPlay = document.getElementById("icon-play");
  var iconPause = document.getElementById("icon-pause");
  var statusText = document.getElementById("status-text");
  var liveIndicator = document.getElementById("live-indicator");
  var volumeSlider = document.getElementById("volume");

  audio.volume = Number(volumeSlider.value) / 100;

  var hls = null;
  var started = false;

  function setStatus(text) {
    statusText.textContent = text;
  }

  function setPlayingUI(isPlaying) {
    iconPlay.hidden = isPlaying;
    iconPause.hidden = !isPlaying;
    toggleButton.setAttribute("aria-label", isPlaying ? "Pause" : "Play");
    liveIndicator.hidden = !isPlaying;
  }

  function startStream() {
    if (started) return;
    started = true;
    setStatus("Connecting…");

    if (window.Hls && window.Hls.isSupported()) {
      hls = new window.Hls();
      hls.loadSource(STREAM_URL);
      hls.attachMedia(audio);
      hls.on(window.Hls.Events.ERROR, function (event, data) {
        if (data.fatal) {
          setStatus("Playback error — retrying…");
          switch (data.type) {
            case window.Hls.ErrorTypes.NETWORK_ERROR:
              hls.startLoad();
              break;
            case window.Hls.ErrorTypes.MEDIA_ERROR:
              hls.recoverMediaError();
              break;
            default:
              started = false;
              hls.destroy();
              hls = null;
          }
        }
      });
    } else if (audio.canPlayType("application/vnd.apple.mpegurl")) {
      audio.src = STREAM_URL;
    } else {
      setStatus("Your browser does not support HLS playback.");
      started = false;
      return;
    }

    audio.play().catch(function () {
      setStatus("Select play to start streaming");
      setPlayingUI(false);
    });
  }

  toggleButton.addEventListener("click", function () {
    if (audio.paused) {
      startStream();
      audio.play().catch(function () {
        setStatus("Select play to start streaming");
        setPlayingUI(false);
      });
    } else {
      audio.pause();
    }
  });

  audio.addEventListener("playing", function () {
    setStatus("Streaming lossless audio");
    setPlayingUI(true);
  });

  audio.addEventListener("waiting", function () {
    setStatus("Buffering…");
  });

  audio.addEventListener("pause", function () {
    setPlayingUI(false);
    if (statusText.textContent !== "Your browser does not support HLS playback.") {
      setStatus("Paused");
    }
  });

  audio.addEventListener("error", function () {
    setStatus("Stream unavailable — please try again");
    setPlayingUI(false);
  });

  volumeSlider.addEventListener("input", function () {
    audio.volume = Number(volumeSlider.value) / 100;
  });

  // Now playing / recently played

  var npTitle = document.getElementById("np-title");
  var npArtist = document.getElementById("np-artist");
  var npAlbum = document.getElementById("np-album");
  var npQuality = document.getElementById("np-quality");
  var npCover = document.getElementById("np-cover");
  var recentList = document.getElementById("recently-played__list");
  var rateUpButton = document.getElementById("rate-up");
  var rateDownButton = document.getElementById("rate-down");
  var rateUpCount = document.getElementById("rate-up-count");
  var rateDownCount = document.getElementById("rate-down-count");
  var currentTrackKey = "";
  var currentArtist = "";
  var currentTitle = "";
  var currentUserRating = null;

  function setRatingUI(counts, userRating) {
    rateUpCount.textContent = counts.up;
    rateDownCount.textContent = counts.down;
    currentUserRating = userRating || null;
    rateUpButton.setAttribute("aria-pressed", userRating === "up" ? "true" : "false");
    rateDownButton.setAttribute("aria-pressed", userRating === "down" ? "true" : "false");
    rateUpButton.disabled = false;
    rateDownButton.disabled = false;
  }

  function fetchRatings(artist, title) {
    var params = new URLSearchParams({ artist: artist, title: title });
    fetch("/api/ratings?" + params.toString())
      .then(function (response) {
        if (!response.ok) throw new Error("ratings request failed");
        return response.json();
      })
      .then(function (data) {
        setRatingUI({ up: data.up, down: data.down }, data.user_rating);
      })
      .catch(function () {
        rateUpButton.disabled = true;
        rateDownButton.disabled = true;
      });
  }

  function submitRating(rating) {
    if (!currentTitle || rating === currentUserRating) return;
    var previousRating = currentUserRating;
    rateUpButton.disabled = true;
    rateDownButton.disabled = true;

    fetch("/api/ratings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ artist: currentArtist, title: currentTitle, rating: rating }),
    })
      .then(function (response) {
        if (!response.ok) throw new Error("rating request failed");
        return response.json();
      })
      .then(function (data) {
        setRatingUI({ up: data.up, down: data.down }, data.user_rating);
      })
      .catch(function () {
        setRatingUI({ up: rateUpCount.textContent, down: rateDownCount.textContent }, previousRating);
      });
  }

  rateUpButton.addEventListener("click", function () {
    submitRating("up");
  });

  rateDownButton.addEventListener("click", function () {
    submitRating("down");
  });

  npCover.addEventListener("error", function () {
    npCover.src = FALLBACK_COVER;
  });

  function updateMetadata() {
    fetch(METADATA_URL, { cache: "no-store" })
      .then(function (response) {
        if (!response.ok) throw new Error("metadata request failed");
        return response.json();
      })
      .then(function (data) {
        npTitle.textContent = data.title || "—";
        npArtist.textContent = data.artist || "—";
        npAlbum.textContent = [data.album, data.date].filter(Boolean).join(" · ");

        var trackKey = (data.artist || "") + "|" + (data.title || "");
        if (trackKey !== currentTrackKey) {
          currentTrackKey = trackKey;
          currentArtist = data.artist || "";
          currentTitle = data.title || "";
          npCover.src = COVER_URL + "?t=" + Date.now();
          fetchRatings(currentArtist, currentTitle);
        }

        if (data.bit_depth && data.sample_rate) {
          var khz = (Number(data.sample_rate) / 1000).toFixed(1).replace(/\.0$/, "");
          npQuality.textContent = data.bit_depth + "-bit / " + khz + " kHz";
        } else {
          npQuality.textContent = "";
        }

        recentList.innerHTML = "";
        for (var i = 1; i <= 5; i++) {
          var title = data["prev_title_" + i];
          var artist = data["prev_artist_" + i];
          if (!title && !artist) continue;

          var item = document.createElement("li");

          var titleSpan = document.createElement("span");
          titleSpan.className = "track-title";
          titleSpan.textContent = title || "Unknown title";
          item.appendChild(titleSpan);

          item.appendChild(document.createTextNode(" — "));

          var artistSpan = document.createElement("span");
          artistSpan.className = "track-artist";
          artistSpan.textContent = artist || "Unknown artist";
          item.appendChild(artistSpan);

          recentList.appendChild(item);
        }
      })
      .catch(function () {
        // Leave last-known metadata in place on transient failure.
      });
  }

  updateMetadata();
  setInterval(updateMetadata, METADATA_POLL_MS);
})();
