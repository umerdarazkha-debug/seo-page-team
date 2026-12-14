# Check before publishing

## Claims left out (not in the facts file)

- **How long to wait after a house move before tuning (settling period)**: brand-facts.md gives no settling period. Where: Does a piano need tuning after moving house?.
- **How far below pitch a piano must be to need a pitch raise**: brand-facts.md has no threshold for when a pitch raise is needed. Where: What is a pitch raise on a piano?.
- **Travel or call-out charges within the 20-mile area**: brand-facts.md lists no travel charges, and does not say there are none. Where: How much does piano tuning cost?.
- **How long a grand piano tuning takes, and why it costs more than a standard tuning**: brand-facts.md gives only the grand piano price (£105). Where: Piano tuning questions: How much does grand piano tuning cost?.
- **Whether 'standard tuning' means an upright piano**: brand-facts.md does not say which piano types the standard tuning covers. Where: What does a piano tuning include? / How much does piano tuning cost?.
- **Digital pianos do not need tuning**: General claim about how digital pianos work; brand-facts.md only says Cadencewell does not work on them. Where: Piano tuning questions: Do digital pianos need tuning?.
- **New pianos need more tunings in the first year**: Not in brand-facts.md. Where: How often should a piano be tuned?.
- **Tamsin's training, qualifications or trade body membership (for example the Pianoforte Tuners' Association)**: brand-facts.md has none; the Do not claim list forbids certified, accredited or qualified-by claims. Where: How do you find a qualified piano tuner?.
- **What the humidity control system does for the piano**: brand-facts.md gives only the price (£240 plus parts), not what the system does. Where: How often should a piano be tuned?.

## QA warnings

- `buyer_read` (price table): Grand piano price (£105) appears only in the FAQ, not in the price table, though the buyer expects all three prices together.
- `buyer_read` (first screen): Service area radius (20 miles) and the free return visit are not in the first screen; only the town in the h1 is.
- `buyer_read` (FAQ and booking): What is not offered (digital pianos, organs, harpsichords) is only in one FAQ answer, and organs and harpsichords are not named there as the facts list them; no same-day appointments sits at the end of booking.
- `buyer_read` (aside CTA): 'Tamsin will come to tune your piano herself' implies a home visit, which the facts file does not state explicitly.
- `buyer_read` (internal links): /piano-repair/, /about/ and /faq/ are in the brief link list but not linked, so a buyer with a repair or trust question has no next step.

## Research limits

- No search volume, difficulty or traffic data: gsc_file is null and no keyword tool was available. All impressions are null.
- No People Also Ask box or AI answer engine could be queried. Questions are drawn from page headings and result titles I saw, or inferred from the topic. None is confirmed as a PAA question.
- Only 4 competitor pages were read in full (pianotuner.org.uk, Rimmers Music blog, Steinway UK, Ben Wheeler Pianos). The Bechstein UK tuning page returned 404. Other results were seen as titles and search summaries only, so entity counts are out of 4 pages read, not out of 10.
- The pianotuner.org.uk cost page returned mostly navigation and association text, with no usable price content. Price ranges quoted by search summaries (about 70 to 120 pounds for a standard tuning) come from third-party snippets I did not verify on the pages. Do not use them on the page. Use only prices from the facts file.
- Competitor mix is skewed to large brands, retailers and a trade association. Few small one-person local tuner pages were read, so local-service patterns (area lists, booking steps) are under-sampled.
- Cannibalisation risk: no page is dedicated to piano tuning, but three existing pages already target it. The home page title and intro say piano tuning, /pricing/ holds the tuning price list and what it includes, and /faq/ answers cost, duration and frequency of a tuning. /blog/what-is-a-pitch-raise/ covers pitch raise. The new page should link to these rather than duplicate their answers, and the home page should stay the broad brand page.
- The existing site has no content on tuning process steps, what a tuner does during a visit, or preparing for a visit. Any such claims about the business need facts from the facts file.
- Tools used: WebSearch, WebFetch, Bash (links.py pages), Read

## Edits to make on other pages

- On `/` (anchor: piano tuning):
  - Change: A piano tuning fixes that in about 90 minutes.
  - To: A <a href="/piano-tuning/">piano tuning</a> fixes that in about 90 minutes.
- On `/blog/buying-a-second-hand-piano/` (anchor: piano tuning):
  - Change: A standard tuning costs £85 and a grand piano tuning costs £105.
  - To: A standard tuning costs £85 and a grand <a href="/piano-tuning/">piano tuning</a> costs £105.
- On `/blog/how-humidity-affects-your-piano/` (anchor: Twice a year):
  - Change: Twice a year is the rhythm we recommend for a home piano.
  - To: <a href="/piano-tuning/">Twice a year</a> is the rhythm we recommend for a home piano.
- On `/blog/what-is-a-pitch-raise/` (anchor: twice a year):
  - Change: Tuning twice a year is the rhythm we recommend for a home piano, and that rhythm helps you avoid a pitch raise in the first place.
  - To: Tuning <a href="/piano-tuning/">twice a year</a> is the rhythm we recommend for a home piano, and that rhythm helps you avoid a pitch raise in the first place.
- On `/humidity-control/` (anchor: piano tuning):
  - Change: A piano tuning twice a year is the rhythm we recommend for a home piano, and a system helps each tuning hold for longer.
  - To: A <a href="/piano-tuning/">piano tuning</a> twice a year is the rhythm we recommend for a home piano, and a system helps each tuning hold for longer.
- On `/piano-repair/` (anchor: piano tuning):
  - Change: Many repairs end with a piano tuning, because moving hammers and strings shifts the pitch.
  - To: Many repairs end with a <a href="/piano-tuning/">piano tuning</a>, because moving hammers and strings shifts the pitch.

## Before you publish

- Check every price and date on the page against the live site.
- View the page on a phone.
- Test the JSON-LD in a rich results tester.
- If you publish the .md twin, serve it with a canonical Link header that points to the HTML page.
