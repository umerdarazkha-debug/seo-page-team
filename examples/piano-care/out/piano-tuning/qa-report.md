# QA report

1 round. Round 1: 0 fails. Final: PASS.

## Round 1: PASS

| Check | Status | Where | Detail |
| --- | --- | --- | --- |
| buyer_read | warn | price table | Grand piano price (£105) appears only in the FAQ, not in the price table, though the buyer expects all three prices together. |
| buyer_read | warn | first screen | Service area radius (20 miles) and the free return visit are not in the first screen; only the town in the h1 is. |
| buyer_read | warn | FAQ and booking | What is not offered (digital pianos, organs, harpsichords) is only in one FAQ answer, and organs and harpsichords are not named there as the facts list them; no same-day appointments sits at the end of booking. |
| buyer_read | warn | aside CTA | 'Tamsin will come to tune your piano herself' implies a home visit, which the facts file does not state explicitly. |
| buyer_read | warn | internal links | /piano-repair/, /about/ and /faq/ are in the brief link list but not linked, so a buyer with a repair or trust question has no next step. |
| title_length | pass | page | Title is 51 characters. |
| meta_length | pass | page | Meta description is 150 characters. |
| one_h1 | pass | page | Exactly one h1. |
| primary_query_placement | pass | page | Primary query 'piano tuning' is in the title, h1 and meta description. |
| brief_headings | pass | page | All 9 brief headings are in the draft. |
| query_in_heading | pass | page | Every section heading covers its target query (9 checked). |
| answer_first | pass | page | Every h2 and FAQ h3 opens with a paragraph that answers it (12 checked). |
| orphan_opener | pass | page | No section opens with a pointing word (12 checked). |
| entity_coverage | pass | page | All 26 planned entities are covered. |
| banned_phrases | pass | page | No banned phrases or em dashes. |
| facts_lock | pass | page | All 43 number claims match the facts file. |
| img_alt | pass | page | All 0 images have alt text. |
| schema_parses | pass | page | schema.json parses, 23 nodes found. |
| schema_required | pass | page | Required properties are present on all 23 nodes. |
| schema_matches_visible | pass | page | All 20 schema values a reader could see are on the page. |
| faq_matches | pass | page | FAQPage matches the page (3 questions). |
| internal_links | pass | page | 9 internal links and 5 planned outgoing links resolve. |
| incoming_sources | pass | page | All 6 incoming link sources and sentences are findable. |
| to_check_listed | pass | page | to-check.json lists 9 claims. |
