const RatingLogic = require("../../static/rating.js");

describe("makeRatingQuery", () => {
  test("url-encodes artist and title into a query string", () => {
    expect(RatingLogic.makeRatingQuery("Daft Punk", "One More Time")).toBe(
      "artist=Daft+Punk&title=One+More+Time"
    );
  });
});

describe("shouldSubmitRating", () => {
  test("blocks submission when there is no current title", () => {
    expect(RatingLogic.shouldSubmitRating("", "up", null)).toBe(false);
  });

  test("blocks submission when the rating repeats the current vote", () => {
    expect(RatingLogic.shouldSubmitRating("One More Time", "up", "up")).toBe(false);
  });

  test("allows submission when voting for the first time", () => {
    expect(RatingLogic.shouldSubmitRating("One More Time", "up", null)).toBe(true);
  });

  test("allows submission when flipping an existing vote", () => {
    expect(RatingLogic.shouldSubmitRating("One More Time", "down", "up")).toBe(true);
  });
});

describe("buildRatingPayload", () => {
  test("builds the JSON body sent to the ratings API", () => {
    expect(RatingLogic.buildRatingPayload("Daft Punk", "One More Time", "up")).toEqual({
      artist: "Daft Punk",
      title: "One More Time",
      rating: "up",
    });
  });
});

describe("deriveRatingUI", () => {
  test("marks the up button pressed when the user rated up", () => {
    expect(RatingLogic.deriveRatingUI({ up: 3, down: 1 }, "up")).toEqual({
      up: 3,
      down: 1,
      userRating: "up",
      upPressed: true,
      downPressed: false,
    });
  });

  test("marks the down button pressed when the user rated down", () => {
    expect(RatingLogic.deriveRatingUI({ up: 3, down: 1 }, "down")).toEqual({
      up: 3,
      down: 1,
      userRating: "down",
      upPressed: false,
      downPressed: true,
    });
  });

  test("normalizes a missing/falsy user rating to null", () => {
    expect(RatingLogic.deriveRatingUI({ up: 0, down: 0 }, undefined)).toEqual({
      up: 0,
      down: 0,
      userRating: null,
      upPressed: false,
      downPressed: false,
    });
  });
});

describe("getTrackKey", () => {
  test("joins artist and title so a track change can be detected", () => {
    expect(RatingLogic.getTrackKey("Daft Punk", "One More Time")).toBe("Daft Punk|One More Time");
  });

  test("tolerates missing artist/title", () => {
    expect(RatingLogic.getTrackKey(undefined, undefined)).toBe("|");
  });
});

describe("formatQualityLabel", () => {
  test("formats whole-number sample rates without a trailing .0", () => {
    expect(RatingLogic.formatQualityLabel(24, 48000)).toBe("24-bit / 48 kHz");
  });

  test("keeps a fractional kHz value", () => {
    expect(RatingLogic.formatQualityLabel(16, 44100)).toBe("16-bit / 44.1 kHz");
  });

  test("returns an empty string when either value is missing", () => {
    expect(RatingLogic.formatQualityLabel(null, 48000)).toBe("");
    expect(RatingLogic.formatQualityLabel(24, null)).toBe("");
  });
});

describe("formatAlbumLine", () => {
  test("joins album and date with a middle dot", () => {
    expect(RatingLogic.formatAlbumLine("Discovery", "2001")).toBe("Discovery · 2001");
  });

  test("drops missing pieces instead of leaving a stray separator", () => {
    expect(RatingLogic.formatAlbumLine("Discovery", "")).toBe("Discovery");
    expect(RatingLogic.formatAlbumLine("", "2001")).toBe("2001");
    expect(RatingLogic.formatAlbumLine("", "")).toBe("");
  });
});
