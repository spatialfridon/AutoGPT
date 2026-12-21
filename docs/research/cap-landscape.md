# CAP landscape: what exists and what we reuse

Research for Jira AGPT-29, 19 December 2026. Goal: build the CAP alert map on an
existing source list and parser instead of writing our own.

| Project | What it does | Licence / terms | Maintained | Usable for us? |
| --- | --- | --- | --- | --- |
| [Alert-Hub.org](https://www.alert-hub.org/) and its [Filtered Alert Hub](https://www.alert-hub.org/fah) | Non-profit that aggregates official CAP feeds worldwide. Publishes its source list as JSON at [alert-hub-sources.s3.amazonaws.com/json](https://alert-hub-sources.s3.amazonaws.com/json) (233 sources, 158 countries, 226 marked official, each linked to its WMO register entry) and mirrors many feeds at `cap-sources.s3.amazonaws.com`. | Site content declared "public domain without restriction". No software licence published. | Yes. Feeds and mirrors update continuously; Alert-Hub is part of the UN Early Warnings for All plan. | **Yes: source list and feed mirrors.** We read the list at build time and never republish its contact fields (names, e-mails). |
| [WMO Severe Weather Information Centre](https://severeweather.wmo.int/sources.html) | WMO's public alert map. Its [sources.json](https://severeweather.wmo.int/json/sources.json) has the same structure and IDs as the Alert-Hub list (it is built from it). Backed by the [WMO Register of Alerting Authorities](https://alertingauthority.wmo.int/), whose [RSS](https://alertingauthority.wmo.int/rss.xml) lists each official authority and its CAP feed. | [WMO copyright](https://wmo.int/copyright): personal, non-commercial use; no redistribution or derivative works without permission. | Yes. | **Reference only.** We link to the WMO register as the authority for "official", but do not copy WMO site data. |
| [IFRC Alert Hub](https://preparecenter.org/initiative/the-ifrc-alert-hub/) ([backend](https://github.com/IFRCGo/alert-hub-backend), [web app](https://github.com/IFRCGo/alert-hub-web-app)) | Django + PostgreSQL aggregator and map of CAP alerts for Red Cross / Red Crescent use. Feeds are added by admins in a database. | No licence file found in the backend repository; no documented public API. | Yes (800+ commits, open issues and PRs). | **No.** Needs a server and database, and we cannot confirm reuse rights. Good model for the UI. |
| [KDE public alert server](https://alerts.kde.org/) ([server](https://invent.kde.org/webapps/foss-public-alert-server), [KDE app](https://invent.kde.org/utilities/kpublicalerts), with [FOSS Warn](https://github.com/nucleus-ffm/foss_warn)) | Django + PostGIS aggregator that polls 200+ feeds from about 100 countries (from the Alert-Hub, IFRC and WMO lists), resolves geocodes to shapes and pushes alerts to subscribed apps. | Open source KDE project (NLnet funded); licence not confirmed from here. | Yes, active in 2025-2026. | **No, not now.** It is a push service for an area, not a 24-hour world dump, and it needs a server. Its idea of resolving geocodes to polygons is a good next step for us. |
| [capparselib](https://pypi.org/project/capparselib/) (Python) | Parses CAP 1.1 / 1.2, Atom and EDXL-DE into Python dicts, with XSD validation. | MPL 1.1 (file-level copyleft; fine as an unmodified dependency of our MIT code). | Yes, 0.6.9 released 28 Nov 2026. | **Yes: our CAP parser.** |
| [feedparser](https://pypi.org/project/feedparser/) (Python) | Robust RSS / Atom reader. | BSD-2-Clause. | Yes. | **Yes: reads the feed indexes** (item links and dates) before each CAP file is parsed. |

## Decision

1. **Source list:** the Alert-Hub.org source list
   (`https://alert-hub-sources.s3.amazonaws.com/json`), read at every build.
   Only entries marked `sourceIsOfficial` and `operating` are used. It is public
   domain, it is the list behind WMO's own map, and every entry links to the WMO
   Register of Alerting Authorities.
2. **Parser:** `capparselib` for CAP messages and `feedparser` for the RSS/Atom
   feed indexes. We write only the glue: fetch, filter to the last 24 hours,
   convert to GeoJSON.
3. **Map:** Leaflet (BSD-2-Clause) with OpenStreetMap tiles under the
   [OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/)
   (attribution shown, light use).
4. **Not reused:** IFRC Alert Hub and the KDE server (both need a server and a
   database), WMO site data (licence does not allow redistribution).

## Terms we follow

- Every alert on the map names its issuing authority and links to the original
  CAP message. Alert text is shown unchanged.
- The page says it is not an official warning service and links to the
  Alert-Hub.org source list and the WMO register.
- Contact names and e-mails in the source list are never stored or published.
- Limits: countries with no CAP feed in the list, or whose feed is down, show
  no alerts. Alerts that only give area codes (no polygon or circle) are shown
  as a marker at the country's label point until geocode-to-shape resolution
  is added.

## Feed problems and what we do (checked 20 Dec 2026)

The fetcher retries a feed twice (pauses of 2 s and 4 s) on connection errors,
timeouts, server errors and HTTP 429, with 45 s for a feed and 30 s for one
CAP message. Broken feeds are repaired (characters XML forbids, bare `&`,
mismatched tags) and, if needed, rebuilt from their items. Feeds that put whole
CAP messages inside their entries are read in place. `data/status.json` shows
per feed how many items were listed, how many were older than the window and
how many alerts were read.

Priority feeds, measured on the pull request build of 20 Dec 2026 19:55 UTC
(GitHub-hosted runner):

| Feed | Result | Reason |
|---|---|---|
| Brazil, civil protection (br-sedec-pt) | Fixed: 98 alerts read, 0 unreadable (was 93 unreadable) | Entries carry the whole CAP message; the entry id was being fetched as a link and gave 404. |
| Brazil, INMET (br-inmet-pt) | Working: 83 items, 75 older than 24 h, 5 read | Nothing to fix. |
| India, NDMA (in-ndma-xx) | Not fixed from GitHub | The feed loads in a normal browser, but the GitHub runner gets no feed items (an XML error at line 11 before). The build now reports this as a failure ("web page instead of a feed") instead of an empty feed. Likely the server answers cloud addresses differently. |
| Philippines, PAGASA (ph-pagasa-en) | Not fixed from GitHub | Connection times out from the runner on every retry. Likely blocked for addresses outside the country or for cloud providers. |
| Viet Nam, NCHMF (vn-nchmf-xx) | Not fixed from GitHub | Connection times out from the runner on every retry, same pattern as the Philippines. |

The three feeds that GitHub cannot reach need a fetch from another network.
That would mean a server or a paid proxy, which the product rules exclude. Re-check
them when GitHub's runner addresses or the authorities' firewalls change.

Other failing feeds in the same build: ag-ms-en (HTTP 500 from the server),
br-obsis-pt, ls-lms-en and to-tms-xx (TLS certificate not trusted; we do not
turn off certificate checks), ws-smd-en (connection timeout).
