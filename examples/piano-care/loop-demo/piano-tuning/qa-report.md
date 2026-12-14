# QA report

2 rounds. Round 1: 7 fails. Round 2: 0 fails. Final: PASS.

## Round 1: FAIL

| Check | Status | Where | Detail |
| --- | --- | --- | --- |
| answer_first | fail | h2: How much does piano tuning cost? | First paragraph starts with a filler opener: 'when it comes to' |
| banned_phrases | fail | visible text | Banned phrase found: 'game-changer' |
| banned_phrases | fail | visible text | Banned phrase found: 'seamless' |
| banned_phrases | fail | visible text | Banned phrase found: 'look no further' |
| banned_phrases | fail | visible text | An em dash is in the text. |
| facts_lock | fail | visible text | Claim '£99' is not in the facts file. Context: "but most people pay £99 and we can usually" |
| facts_lock | fail | meta description | Claim '60 minutes' is not in the facts file. Context: "Standard tuning £85, about 60 minutes, with a free" |
| buyer_read | warn | intro paragraph 1 | Opening line is filler and promises a seamless, game-changer service the facts file does not support; it delays the intent answer. |
| buyer_read | warn | cost section paragraph 1 | Claims most people pay 99 pounds, which contradicts the 85 pound standard price and is not in the facts file. |
| buyer_read | warn | cost section paragraph 1 | Says same-day visits are usually available, even at weekends. This contradicts the no same-day appointments rule and Sunday closed hours in the booking section. |
| buyer_read | warn | meta description | Meta says about 60 minutes but the body and facts say about 90 minutes, so a searcher sees conflicting duration. |
| buyer_read | warn | first screen | Free return visit within 14 days and the not-offered items (no same-day, no digital pianos) appear only lower down; a buyer cannot see the guarantee or limits early. |
| title_length | pass | page | Title is 51 characters. |
| meta_length | pass | page | Meta description is 150 characters. |
| one_h1 | pass | page | Exactly one h1. |
| primary_query_placement | pass | page | Primary query 'piano tuning' is in the title, h1 and meta description. |
| brief_headings | pass | page | All 9 brief headings are in the draft. |
| query_in_heading | pass | page | Every section heading covers its target query (9 checked). |
| orphan_opener | pass | page | No section opens with a pointing word (12 checked). |
| entity_coverage | pass | page | All 26 planned entities are covered. |
| img_alt | pass | page | All 0 images have alt text. |
| schema_parses | pass | page | schema.json parses, 23 nodes found. |
| schema_required | pass | page | Required properties are present on all 23 nodes. |
| schema_matches_visible | pass | page | All 20 schema values a reader could see are on the page. |
| faq_matches | pass | page | FAQPage matches the page (3 questions). |
| internal_links | pass | page | 9 internal links and 5 planned outgoing links resolve. |
| incoming_sources | pass | page | All 6 incoming link sources and sentences are findable. |
| to_check_listed | pass | page | to-check.json lists 9 claims. |

## Round 2: PASS

| Check | Status | Where | Detail |
| --- | --- | --- | --- |
| buyer_read | warn | intro (first screen) | First screen gives price and contact but not the area served, the 90-minute duration or the free 14-day return visit; area first appears in the near-me section far down the page. |
| buyer_read | warn | How much does piano tuning cost? | Grand piano price (GBP 105) appears only in the last FAQ, so a buyer with a grand scanning the price section and table will not see it. |
| buyer_read | warn | How to book a piano tuning | Not-offered items (no same-day appointments, no digital pianos, organs or harpsichords) are stated honestly but sit near the end of the page. |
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
| facts_lock | pass | page | All 44 number claims match the facts file. |
| img_alt | pass | page | All 0 images have alt text. |
| schema_parses | pass | page | schema.json parses, 23 nodes found. |
| schema_required | pass | page | Required properties are present on all 23 nodes. |
| schema_matches_visible | pass | page | All 20 schema values a reader could see are on the page. |
| faq_matches | pass | page | FAQPage matches the page (3 questions). |
| internal_links | pass | page | 9 internal links and 5 planned outgoing links resolve. |
| incoming_sources | pass | page | All 6 incoming link sources and sentences are findable. |
| to_check_listed | pass | page | to-check.json lists 9 claims. |
