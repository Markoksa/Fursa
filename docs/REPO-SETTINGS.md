# Suggested GitHub repo settings for Fursa

## Description (About)
Internships, scholarships, hackathons, junior remote jobs and free certificates, filtered by your country. English + Arabic, dark + light, Telegram alerts bot.

## Website
Leave empty for now (not hosted yet). Add the URL when Fursa is deployed.

## Topics (add these)
internships, scholarships, hackathons, remote-jobs, opportunities, students, telegram-bot, python, vanilla-javascript, arabic, rtl, rss, job-board, free-certificates, github-actions

## Social preview
Settings > General > Social preview > upload `docs/social-preview.png` (1280x640, already the right size).

## Notes
- The repo has no LICENSE file yet. Public repos without one are "all rights reserved" by default. If you want people to reuse the code, add MIT (GitHub offers it when you add a file named LICENSE).
- `.github/workflows/refresh.yml` refreshes `site/data.json` daily on a schedule. It needs Actions enabled (free on public repos) and only commits when the data changed. Telegram alerts from the Action are optional and need TELEGRAM_BOT_TOKEN as a repo secret.
