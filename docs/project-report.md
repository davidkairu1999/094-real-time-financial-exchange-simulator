# Project 094 · Real-Time Financial Exchange Simulator

The engineering problem is ordering simultaneous requests without double consumption. A single writer trades away multi-process scale for a clear ordering rule. The six-way burst in the demonstration competes for five resting units. Check that the trade quantities sum to five and exactly one incoming unit rests at that price. Arrival order among concurrent clients may vary.

The demo also uses a live HTTP stream, retries an identical command, cancels a partial order and checks an obsolete session after a real process restart. The synthetic workload measures one local run. It cannot establish real-market behavior, financial correctness, sustained throughput or production availability.

Draft résumé evidence, subject to personal explanation and practice

Built an AI-assisted Python matching simulator with integer price-time priority, request deduplication and sequenced SSE updates. Verified fill conservation under concurrent HTTP submissions and rejection of stale commands after restart.

The learner still needs to review the documentation, explain the source and implement the challenge in the [guide](learning-guide.md).
