# Priya Sharma — Senior Software Engineer
Bengaluru, India · 8 years experience

## Skills
TypeScript, Node.js, Next.js, React, Python, Kafka, Redis, PostgreSQL, AWS (ECS, Lambda, SQS), Docker, Grafana

## Experience

### Senior Software Engineer — Kiranakart (quick-commerce), 2022–present
- Led a team of 5 engineers building the order-tracking service; real-time delivery updates for 1.2M daily orders.
- Moved order events from cron polling to Kafka; cut status-update latency from 45 s to under 2 s.
- Reduced p99 checkout API latency from 1.8 s to 420 ms by adding Redis caching for inventory reads and removing N+1 queries.
- Owned the Diwali-sale readiness plan: load-tested to 6x normal traffic; zero checkout downtime during a 3-day peak.
- Disagreed with product on shipping a promo engine without feature flags; proposed a phased rollout, which caught a pricing bug at 5% traffic and avoided an estimated ₹40 lakh in wrong discounts.
- Mentored 3 junior engineers; two promoted within 18 months.

### Software Engineer — FinLeaf (payments), 2019–2022
- Built the webhook delivery system for merchant payment notifications with retries and dead-letter queues (SQS); delivery success went from 97.1% to 99.95%.
- A schema migration I ran caused 40 minutes of failed refunds; wrote the postmortem, introduced expand/contract migrations and a pre-deploy checklist. No migration incidents in the following 2 years.
- Migrated the merchant dashboard from Angular to Next.js; Lighthouse performance from 38 to 91.

### Software Engineer — CodeNest (edtech), 2017–2019
- Built a code-execution sandbox in Docker for 50k students; reduced cold starts from 6 s to 1.5 s with a warm container pool.

## Education
B.Tech Computer Science, NIT Trichy, 2017
