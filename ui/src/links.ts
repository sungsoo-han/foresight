// Cited sources: a readable publisher name for every link, and a way to open it.
// In the Mac app a link opens in its own ForeSight window (WebKit ignores target=_blank there); on the website it
// opens a normal new tab.

const NAMES: Record<string, string> = {
  "wikipedia.org": "Wikipedia", "kalshi.com": "Kalshi", "polymarket.com": "Polymarket", "congress.gov": "Congress.gov",
  "senate.gov": "Senate.gov", "house.gov": "House.gov", "whitehouse.gov": "White House", "state.gov": "State Dept.",
  "fec.gov": "FEC", "govtrack.us": "GovTrack", "voteview.com": "Voteview", "ballotpedia.org": "Ballotpedia",
  "c-span.org": "C-SPAN", "apnews.com": "AP News", "reuters.com": "Reuters", "nytimes.com": "New York Times",
  "washingtonpost.com": "Washington Post", "wsj.com": "Wall Street Journal", "politico.com": "Politico", "axios.com": "Axios",
  "cnn.com": "CNN", "foxnews.com": "Fox News", "nbcnews.com": "NBC News", "cbsnews.com": "CBS News", "abcnews.go.com": "ABC News",
  "abcnews.com": "ABC News", "npr.org": "NPR", "pbs.org": "PBS", "theguardian.com": "The Guardian", "bloomberg.com": "Bloomberg",
  "thehill.com": "The Hill", "newsweek.com": "Newsweek", "time.com": "TIME", "theatlantic.com": "The Atlantic",
  "usatoday.com": "USA Today", "latimes.com": "LA Times", "ajc.com": "AJC", "nypost.com": "NY Post", "vox.com": "Vox",
  "yougov.com": "YouGov", "pewresearch.org": "Pew Research", "gallup.com": "Gallup", "news.gallup.com": "Gallup",
  "youtube.com": "YouTube", "x.com": "X", "twitter.com": "X", "substack.com": "Substack", "medium.com": "Medium",
  "brookings.edu": "Brookings", "heritage.org": "Heritage", "cnbc.com": "CNBC", "msnbc.com": "MSNBC", "semafor.com": "Semafor",
  "washingtonexaminer.com": "Washington Examiner", "nationalreview.com": "National Review", "dailywire.com": "Daily Wire",
  "texastribune.org": "Texas Tribune", "calmatters.org": "CalMatters", "gov.ca.gov": "Governor of California",
  // more publishers that appear in the stance and endorsement links (call letters and two-word names read badly when
  // derived from the domain)
  "politifact.com": "PolitiFact", "factcheck.org": "FactCheck.org", "bbc.com": "BBC", "bbc.co.uk": "BBC", "yahoo.com": "Yahoo News",
  "huffpost.com": "HuffPost", "huffingtonpost.com": "HuffPost", "whyy.org": "WHYY", "opb.org": "OPB", "wusf.org": "WUSF",
  "wbur.org": "WBUR", "gpb.org": "GPB", "witf.org": "WITF", "wvxu.org": "WVXU", "kff.org": "KFF", "kffhealthnews.org": "KFF Health News",
  "inquirer.com": "Philadelphia Inquirer", "spotlightpa.org": "Spotlight PA", "rollcall.com": "Roll Call",
  "taxfoundation.org": "Tax Foundation", "taxpolicycenter.org": "Tax Policy Center", "marylandmatters.org": "Maryland Matters",
  "washingtontimes.com": "Washington Times", "nymag.com": "New York Magazine", "bostonglobe.com": "Boston Globe",
  "chicagotribune.com": "Chicago Tribune", "tampabay.com": "Tampa Bay Times", "insideclimatenews.org": "Inside Climate News",
  "timesofisrael.com": "Times of Israel", "aljazeera.com": "Al Jazeera", "csmonitor.com": "Christian Science Monitor",
  "theintercept.com": "The Intercept", "kyivindependent.com": "Kyiv Independent", "militarytimes.com": "Military Times",
  "insidehighered.com": "Inside Higher Ed", "documentcloud.org": "DocumentCloud", "aflcio.org": "AFL-CIO",
  "wharton.upenn.edu": "Penn Wharton", "presidency.ucsb.edu": "American Presidency Project", "archives.gov": "National Archives",
  "foxbusiness.com": "Fox Business", "jewishinsider.com": "Jewish Insider", "virginiamercury.com": "Virginia Mercury",
  "ohiocapitaljournal.com": "Ohio Capital Journal", "canarymedia.com": "Canary Media", "dailysignal.com": "Daily Signal",
  "marijuanamoment.net": "Marijuana Moment", "miaminewtimes.com": "Miami New Times", "goodmorningamerica.com": "Good Morning America",
};

/** "https://www.ossoff.senate.gov/press/…" → "Senate.gov"; unknown hosts → their main name, capitalised. */
export function siteName(url: string): string {
  let host = "";
  try { host = new URL(url).hostname.toLowerCase().replace(/^www\./, ""); } catch { return "Source"; }
  if (NAMES[host]) return NAMES[host];
  const parts = host.split(".");
  for (let i = 1; i < parts.length - 1; i++) {        // match on any parent domain: en.wikipedia.org → wikipedia.org
    const parent = parts.slice(i).join(".");
    if (NAMES[parent]) return NAMES[parent];
  }
  if (host.endsWith(".gov")) return parts.slice(-2).join(".");
  const main = parts.length >= 2 ? parts[parts.length - 2] : host;
  return main.charAt(0).toUpperCase() + main.slice(1);
}

/** Labels for a list of links: publisher names, numbered only when the same publisher repeats. */
export function linkLabels(urls: string[]): string[] {
  const names = urls.map(siteName);
  const total: Record<string, number> = {};
  names.forEach((n) => { total[n] = (total[n] ?? 0) + 1; });
  const seen: Record<string, number> = {};
  return names.map((n) => (total[n] > 1 ? `${n} ${(seen[n] = (seen[n] ?? 0) + 1)}` : n));
}

/** Open a source: its own window in the Mac app, a new tab on the web. */
export async function openSource(url: string, title?: string): Promise<void> {
  if (typeof window !== "undefined" && "__TAURI_INTERNALS__" in window) {
    const { invoke } = await import("@tauri-apps/api/core");
    try {
      await invoke("open_source", { url, title: title ?? siteName(url) });
      return;
    } catch {
      /* fall through to the browser behaviour */
    }
  }
  window.open(url, "_blank", "noopener,noreferrer");
}

/** onClick handler for <a href> source links: keeps the real href (copyable, accessible) but opens via openSource. */
export function sourceClick(url: string, title?: string) {
  return (e: { preventDefault: () => void; metaKey?: boolean; ctrlKey?: boolean }) => {
    // On the website, let the browser handle the link normally (⌘-click → background tab, etc.).
    if (!(typeof window !== "undefined" && "__TAURI_INTERNALS__" in window)) return;
    e.preventDefault();
    void openSource(url, title);
  };
}
