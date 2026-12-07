<picture><source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg"><img src="assets/banner-light.svg" alt="Fursa: a live board of internships, scholarships, hackathons, junior remote jobs and free certificates, filtered by your country" width="100%"></picture>

<p align="center">
<a href="#02--at-a-glance"><img src="https://img.shields.io/badge/open_opportunities-923-c6ff3d?style=flat-square&labelColor=0b0f0c" alt="923 open opportunities"></a>
<a href="#06--sources"><img src="https://img.shields.io/badge/open_sources-13-5eead4?style=flat-square&labelColor=0b0f0c" alt="13 open sources"></a>
<a href="#06--sources"><img src="https://img.shields.io/badge/countries-14-fb923c?style=flat-square&labelColor=0b0f0c" alt="14 countries"></a>
<a href="#08--testing"><img src="https://img.shields.io/badge/tests-200%2B-8b5cf6?style=flat-square&labelColor=0b0f0c" alt="200+ tests"></a>
</p>

<p align="center">
<b>The opportunity board that only shows you what you can actually apply to.</b><br>
Internships, scholarships, hackathons, junior remote jobs and free certificates, filtered by your country's eligibility rules.<br>
English + Arabic (full RTL) · dark + light · Telegram alerts · real accounts<br>
<a href="#07--run-it">Run it</a> · <a href="DEPLOY-ar.md">Deploy guide (Arabic)</a> · <a href="#06--sources">Sources</a> · <a href="#09--status">Status</a>
</p>

---

## 01 · Watch it work

<p align="center"><i>Real screens, no mockups: the English board, Arabic RTL, light mode, and mobile.</i></p>
<p align="center"><img src="assets/demo.gif" alt="Fursa demo: English dark board, Arabic RTL, light mode, mobile view" width="880"></p>

## 02 · At a glance

<p align="center"><i>Snapshot of <code>site/data.json</code>, refreshed December 7, 2026.</i></p>
<table align="center">
<tr>
<td align="center"><b>923</b><br>open opportunities</td>
<td align="center"><b>$1.5M</b><br>hackathon prizes tracked</td>
<td align="center"><b>13</b><br>open sources, APIs + RSS only</td>
<td align="center"><b>14</b><br>countries with eligibility rules</td>
</tr>
</table>

654 internships · 142 hackathons · 86 junior remote jobs · 29 scholarships · 12 free certificates.

## 03 · How it works

<picture><source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg"><img src="assets/architecture-light.svg" alt="Architecture: 13 open sources feed fursa.pipeline, which writes site/data.json, served to the web app, the accounts API and the Telegram bot by one process" width="100%"></picture>

## 04 · What it does

<table>
<tr>
<td width="50%"><b>Country eligibility engine</b><br>Every listing carries the countries that can apply: remote jobs use the board's location restriction, on-site roles use their city, scholarships use the nationality wording. Anything undetermined gets a "Check eligibility" badge and is never claimed as open to you.</td>
<td width="50%"><b>Two languages, two themes</b><br>Full English and Arabic (RTL) interface, dark and light mode, responsive down to phones. One toggle each.</td>
</tr>
<tr>
<td><b>Telegram alerts bot</b><br>Inline-button menus: country picker, type toggles, remote-only, instant alerts or a daily digest. Every alert card has Open and Save buttons. Saved items get a deadline reminder 3 days before they close.</td>
<td><b>Real accounts</b><br>Signup and login with email verification, password reset, change password, delete-my-account. Link Telegram with a one-time code from the site; one Telegram account per site account, enforced both ways.</td>
</tr>
<tr>
<td><b>Security built in</b><br>scrypt with a per-user salt, session tokens stored hashed in an HttpOnly SameSite cookie, custom-header CSRF check on writes, throttled auth endpoints, identical errors for unknown email and wrong password, HSTS + CSP on HTTPS.</td>
<td><b>Self-refreshing</b><br>One process (<code>python -m fursa.run</code>) serves the site, runs the bot and re-fetches every source every 6 hours. A daily-refresh GitHub Action is included. Privacy and terms pages ship in Arabic and English.</td>
</tr>
</table>

## 05 · See it

<picture><source media="(prefers-color-scheme: dark)" srcset="assets/shots/hero-dark.png"><img src="assets/shots/hero-light.png" alt="Fursa home page" width="100%"></picture>

<table><tr><td width="62%"><img src="assets/shots/arabic-dark.png" alt="Fursa in Arabic, full RTL" width="100%"></td><td><img src="assets/shots/mobile-light.png" alt="Fursa on mobile" width="100%"></td></tr></table>

## 06 · Sources

Official public APIs and RSS only, no scraping: Remotive (listings delayed 24h by their terms), Himalayas, Arbeitnow, Remote OK (link back required by their terms), Jobicy, Working Nomads, We Work Remotely RSS, Greenhouse and Lever public job boards (26 + 3 companies), the SimplifyJobs internship list (MIT-licensed repo), Devpost, Opportunities for Africans, Opportunity Desk, Scholars4Dev, Opportunities for Youth, Chevening RSS, plus a hand-picked list of free certificates.

Countries: Egypt, Saudi Arabia, UAE, Morocco, Nigeria, Kenya, South Africa, India, Pakistan, Turkey, Germany, UK, USA, Canada. See `fursa/countries.py` and `tests/test_countries.py`.

## 07 · Run it

```bash
python3 -m fursa.pipeline            # fetch all sources -> site/data.json
python3 -m http.server -d site       # static site on http://localhost:8000

# everything (site + accounts API + bot + scheduled refresh), on an always-on machine:
TELEGRAM_BOT_TOKEN=... FURSA_BOT=<bot username> python -m fursa.run 8080
```

`DEPLOY-ar.md` is a full Arabic deployment guide: PowerShell start script, ngrok HTTPS, every environment variable, a 5-minute test checklist.

## 08 · Testing

```bash
python3 -m unittest discover -s tests
```

**200+ tests** — source parsers against saved fixtures, country eligibility, accounts and sessions, email verification and reset, the Telegram link gate, the bot against a fake Telegram API, integration, load and race tests (300 concurrent users, 0 errors), and the page itself in headless Chrome.

## 09 · Status

> Working software, not yet publicly hosted. The static site (`site/`) runs anywhere, including GitHub Pages. Accounts, email and the Telegram bot need the Python process on an always-on machine. Everything above is in the repo and tested today.
