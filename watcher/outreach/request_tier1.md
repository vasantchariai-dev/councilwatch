# Request to allow automated access to committee papers (tier 1)

Send to the democratic services team. Fill in the `[brackets]`. For bodies on `*.moderngov.co.uk`, the block may sit with the hosting provider (Civica) rather than the authority. Asking the authority to raise it with Civica is the quickest route.

---

**Subject:** Request to allow a low-volume automated reader for public committee papers

Dear Democratic Services team,

I lead the Local Growth team at Connected Places Catapult. We follow the published decisions and reports of [body name] closely, because they shape our work on innovation, transport and growth in [region].

To keep up with papers across the ten regions we work with, we've built a small tool that reads public committee papers once a day. It reads published papers only: agendas, reports, minutes and decision notices. It never tries to reach restricted or exempt items.

At the moment your site refuses the tool's requests for documents with an HTTP 403 error, though meeting listings work. [For moderngov.co.uk sites: Meeting details come through the ModernGov web service, but every PDF returns 403.] We don't want to get round that. Instead, we're asking whether you'd be willing to allow it.

Here's exactly how the tool behaves:

- **Identity:** it identifies itself honestly with the User-Agent `CPC-council-watcher/0.1 (Connected Places Catapult; public committee papers; contact [email])`.
- **Volume:** it runs once a day, early in the morning. It sends at most one request every 2 seconds, and only downloads documents that are new or changed. It uses conditional requests, so unchanged files aren't downloaded again. We expect [a few dozen] requests a day for your site.
- **Rules:** it follows your `robots.txt`.
- **Use of the text:** documents are summarised for an internal weekly briefing, and every point links back to your published paper. Some summarising is done by an AI model (Anthropic's Claude), using the text of the papers. Papers are **not** used to train any AI model.
- **Contact:** [your name and phone number]. If you'd like us to change anything or stop, we will straight away.

If it would help, we're also happy to:

- run the tool at a time that suits you;
- come from a fixed IP address: [IP address, if you have a static one];
- use a different route you'd prefer, such as an RSS or document feed.

Thank you for considering this.

Kind regards,
[Name]
Director of Local Growth, Connected Places Catapult
[email] · [phone]
