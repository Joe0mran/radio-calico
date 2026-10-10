(function (root, factory) {
  if (typeof module !== "undefined" && module.exports) {
    module.exports = factory();
  } else {
    root.RatingLogic = factory();
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  function makeRatingQuery(artist, title) {
    return new URLSearchParams({ artist: artist, title: title }).toString();
  }

  function shouldSubmitRating(currentTitle, rating, currentUserRating) {
    return Boolean(currentTitle) && rating !== currentUserRating;
  }

  function buildRatingPayload(artist, title, rating) {
    return { artist: artist, title: title, rating: rating };
  }

  function deriveRatingUI(counts, userRating) {
    var normalized = userRating || null;
    return {
      up: counts.up,
      down: counts.down,
      userRating: normalized,
      upPressed: normalized === "up",
      downPressed: normalized === "down",
    };
  }

  function getTrackKey(artist, title) {
    return (artist || "") + "|" + (title || "");
  }

  function formatQualityLabel(bitDepth, sampleRate) {
    if (!bitDepth || !sampleRate) return "";
    var khz = (Number(sampleRate) / 1000).toFixed(1).replace(/\.0$/, "");
    return bitDepth + "-bit / " + khz + " kHz";
  }

  function formatAlbumLine(album, date) {
    return [album, date].filter(Boolean).join(" · ");
  }

  return {
    makeRatingQuery: makeRatingQuery,
    shouldSubmitRating: shouldSubmitRating,
    buildRatingPayload: buildRatingPayload,
    deriveRatingUI: deriveRatingUI,
    getTrackKey: getTrackKey,
    formatQualityLabel: formatQualityLabel,
    formatAlbumLine: formatAlbumLine,
  };
});
