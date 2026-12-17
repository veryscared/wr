const { execSync } = require("child_process");

function formatShortDate(date, timeZone = "America/Los_Angeles") {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "2-digit",
    month: "numeric",
    day: "numeric"
  }).formatToParts(date);

  const month = parts.find((p) => p.type === "month")?.value;
  const day = parts.find((p) => p.type === "day")?.value;
  const year = parts.find((p) => p.type === "year")?.value;
  return month && day && year ? `${month}/${day}/${year}` : null;
}

module.exports = function () {
  try {
    const isoDate = execSync("git log -1 --format=%cI -- _data/wr.csv", {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"]
    }).trim();

    if (isoDate) {
      const formatted = formatShortDate(new Date(isoDate));
      if (formatted) {
        return { lastUpdated: formatted };
      }
    }
  } catch (_) {
    // Fallback if git history isn't available
  }

  return { lastUpdated: "12/17/26" };
};
