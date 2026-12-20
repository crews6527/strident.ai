# Design and speed checklist

Two checklists from source videos (December 2026). Apply them to every screen and every request path Strident adds and changes. A screen or flow that fails a rule is not finished.

## A. Interface rules ("20 tips to unslop AI designs")

1. Delete filler badges. No decorative pills, status chips or "beta" tags unless the label carries a real state.
2. Drop redundant labels. Say a thing once. Do not repeat "checkout", "download" or "here" under every item.
3. No random italic words in a heading.
4. Mono type only for code, IDs, tokens and numbers in columns.
5. Use one design system: colour, spacing, radius and type come from tokens, not from local values.
6. Show the actual product or screen, not a placeholder graphic.
7. Make the main feature the largest object on the screen.
8. Group related items with spacing. Use dividers only to separate groups.
9. Put a concrete fact in the headline. No vague slogans.
10. Make the main action the strongest element. One primary button per view.
11. Use one accent colour, and use it for meaning only.
12. Keep icons from one set, with one stroke width.
13. Remove decoration that carries no meaning: rings, glows, gradients behind text.
14. Inner corner radius equals outer radius minus padding.
15. Meet contrast: 4.5:1 for body text, 3:1 for large text and controls.
16. Wrap headlines well: `text-wrap: balance` on headings, `pretty` on paragraphs.
17. Align by eye, not only by pixel size. Optical alignment wins.
18. Use tabular numbers for prices, counters, timers and table columns.
19. Every slow action shows a state: loading, empty, error and retry.
20. Animate only useful feedback, and honour reduced motion.

## B. Speed rules ("31 fixes for a slow app")

1. Show a skeleton screen while data loads.
2. Serve images as WebP or AVIF, with a legacy fallback.
3. Stop the same API call from firing twice. Set one owner and one in-flight guard per request.
4. Debounce search and autocomplete, about 250 ms.
5. Page big API results. Never render an unbounded list.
6. Put static files on a CDN.
7. Move slow work to a background queue.
8. Fix N plus one queries. Load relations in one query.
9. Turn on Brotli or gzip compression.
10. Cache the data you read most in Redis.
11. Delete unused dependencies.
12. Give every outside API call a timeout and a retry with a cap.
13. Stream AI answers token by token.
14. Update the screen before the server answers, then reconcile.
15. Lazy load images below the fold.
16. Fire independent requests at the same time.
17. Index the columns your queries hit most.
18. Trace slow back-end requests with OpenTelemetry.
19. Keep servers close to the database.
20. Render pages on the server or at build time when the content allows it.
21. Load third-party scripts after the page.
22. Split JavaScript per page.
23. Virtualize long lists.
24. Select only the columns you need.
25. Pool database connections.
26. Cut unnecessary re-renders. Keep state local and stable.
27. Let the browser cache static files for a year with immutable headers.
28. Balance traffic across several app instances.
29. Self-host fonts and use few weights.
30. Measure real user speed with a monitoring tool.
31. Test on slow phones and slow networks.

## C. How to apply this in Strident

- Qt work stays on the Qt thread. Long work goes to a worker and reports by signal. Never block the UI to wait on a model, a file or the network.
- A request that is already running must not start a second copy. Keep one guard per source.
- Any external call has a timeout, and the timeout failure is shown to the user with a retry.
- Model output streams into the view. Do not wait for the full answer before showing text.
- Every idle, loading and error state has a visible message.
- Before release, run the repository tests and `python verify_idle.py`.

## D. AI tells to remove, and a premium hero ("20 tells" reel)

Remove these tells from any page or screen Strident ships:
1. An arrow in every button.
2. Little dots between words.
3. An eyebrow label above every heading.
4. Cream or beige backgrounds by default.
5. One italic word in the headline.
6. Sparkle icons.
7. Everything inside a card.
8. The word "quiet".
9. Numbered section labels ("01 / Choose").
10. Pulsing green dots.
11. Blurry glows behind the hero.
12. Instrument Serif, or a serif picked as a shortcut.
13. Coloured left borders on blocks.
14. Three icon cards in a row.
15. Pills above the headline.
16. The word "real".
17. Made-up statistics.
18. Two-word sentences used as a slogan.
19. Sections that fade in on scroll.
20. Dithering and grain overlays.

Build the main screen in six steps:
1. One bold typeface, scaled large. No second display face.
2. Put the actual product in the centre, overlapping the headline for depth.
3. Light it with one directional key light and one grounded shadow.
4. Pin real facts in the corners. Leave about 60 percent empty space.
5. Use one frosted dock or bar for controls. No extra clutter.
6. Keep motion to one subtle float and one light sweep across the product. Do not animate on scroll. Both stop under reduced motion.

Every fact on the screen must be true and checkable. No invented numbers, users or ratings.

## E. What a real site has ("20 things a vibe-coded site is missing")

Source reel: "Your vibe coded site is fake. It's missing 20 things that make it real." The clip shows items 1 to 19. Item 20 is cut off at the bottom of the frame, so it is not in this list.

A site, a web app or a public help page is not finished until each one of these is present or has a stated reason it is not needed:
1. A custom 404 page. It tells the person the page is missing and links back to the main content. Set `ErrorDocument 404` to it.
2. A clear call to action above the fold. One main action, visible without scrolling.
3. A unique meta title on every page.
4. A unique meta description on every page.
5. An Open Graph image, with `og:title`, `og:description` and `og:url`, so shared links show a preview.
6. A favicon set: `favicon.ico`, `favicon.svg`, a 32 px PNG and an apple-touch-icon PNG.
7. A `robots.txt` file that points to the sitemap.
8. A `sitemap.xml` file that lists the public pages. Keep thank-you and error pages out of it.
9. Alt text on every image that carries meaning. Leave alt empty only for decoration.
10. Mobile breakpoints that are tested at a phone width, with no sideways scroll.
11. A sticky call to action on mobile that stays visible while the person scrolls.
12. Loading states: every slow action shows progress.
13. Form error states: every field error says what is wrong and how to fix it.
14. A thank-you page after a purchase or a form submit, with the next steps.
15. A privacy policy page.
16. A terms page.
17. A cookie notice when the site stores data in the browser or uses cookies. A site with no tracking cookies still says so, or states that none are used.
18. Analytics installed, so the owner can see what people use. Keep the privacy policy, cookie policy and cookie notice in line with it. With Google Analytics 4, allow `https://www.googletagmanager.com` in the Content-Security-Policy `script-src` and the Google Analytics hosts in `connect-src` and `img-src`. Load the tag only after the visitor clicks Accept in the cookie notice. Give a Decline button that loads nothing, and do not set `_ga` cookies before consent. On Decline, remove any `_ga` cookies for the site. Add a Cookie settings link in the footer so a visitor can reopen the notice and change the choice.
19. Real contact details that a person can use: an email address that someone reads and answers.

How to apply this in Strident:
- Dialog and page errors use plain words and a retry path. Never show a raw stack trace.
- Any screen that can be empty, loading or failed shows that state.
- Help, privacy and terms text in the app or on its site must match the current release.
- The public page states one working contact address.
- A link that leaves the app, such as the website or a shop, opens the real destination. Do not link to a placeholder page.
- Before release, click every link in the About, Help and footer areas and check that each one loads.
