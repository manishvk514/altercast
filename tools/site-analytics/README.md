---
title: Site Analytics
emoji: 📈
colorFrom: gray
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
hf_oauth: true
short_description: Private visit tracking for my pages
---

# Site analytics

Self-hosted visit tracking for my pages. Add one line to a page:

```html
<script defer src="https://manishvk18-site-analytics.hf.space/t.js" data-site="demo"></script>
```

- **Who:** give each person their own link, e.g. `https://…/page?for=ace`. The name sticks to that browser for later visits.
- **When / where / device:** time, city, region, country and network (from the IP, which is not stored), browser, OS, screen, language, time zone, referrer.
- **What they did:** page views, time on page (while the tab is visible), clicks, scroll depth, errors, and any custom events the page sends with `pageTracker.track(name, props)`.
- **Dashboard:** open this Space's own address (`https://manishvk18-site-analytics.hf.space/`) and sign in with Hugging Face. Only the Space owner can see it.
- **Storage:** events are saved to the private dataset `manishvk18/site-analytics-data` every few minutes. This needs a Space secret `HF_TOKEN` (a write token); without it, events are kept only until the Space restarts.

IP geolocation by [DB-IP](https://db-ip.com) (CC BY 4.0).
