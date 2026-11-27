# Request to allow automated access to committee pages (tier 2)

Shorter version for local councils. Use the paragraph that matches the council's status in [tracker.md](tracker.md). Fill in the `[brackets]`.

---

**Subject:** Request to allow a low-volume automated reader for public committee agendas

Dear Democratic Services team,

I lead the Local Growth team at Connected Places Catapult. We follow the public agendas of councils in [region] so we can keep up with decisions on economic growth, regeneration and transport.

We use a small tool that reads the **titles of agenda items** for a few committees: full council, cabinet, and the economy and transport committees. It opens a paper in full only when the item matches those themes.

*If the council's site is blocked (403 or a bot check):* Your website currently refuses the tool's requests. We don't want to get round that. Instead, we're asking whether you'd be willing to allow it.

*If the council's robots.txt restricts it:* Your site's `robots.txt` asks automated tools not to visit, and we've respected that. We're asking whether you'd be willing to allow this one tool, either by permitting the User-Agent below in `robots.txt` or by replying to confirm.

How the tool behaves:

- **Identity:** it identifies itself as `CPC-council-watcher/0.1 (Connected Places Catapult; public committee papers; contact [email])`.
- **Volume:** it runs once a day, sends at most one request every 2 seconds, and only fetches pages that are new or changed. We expect only a handful of requests a day.
- **Scope:** it reads public papers only, never restricted items.
- **Use of the text:** the text is summarised for an internal briefing, partly using an AI model (Anthropic's Claude). It is not used to train any AI model.

If you'd prefer us not to do this, that's fine too. Just let us know.

Kind regards,
[Name]
Director of Local Growth, Connected Places Catapult
[email] · [phone]
