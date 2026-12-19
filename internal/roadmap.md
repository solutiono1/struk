# Roadmap

## Now (Hackathon #5 — to 2026-12-19)

- Ship Struk v0.1: two tenants, OpenMinion runtime, approval-gated refund, claim grounding, persistent cache, runtime-derived hybrid-signed receipts, offline verifier, cost ledger, compliant auth + policies.
- Publish measured OpenMinion findings and upstream identity/signing issue + small PR.
- 3-minute real-model demo + README/Building Blocks/What We Learned.

## Next (post-hackathon, 2–6 weeks)

- **Upstream:** land signed-artifact helper PR in OpenMinion; propose typed run-state/usage-stats contract if our Day 1 inspection shows gaps.
- **Receipts SDK:** package `struk` receipt schema + verify CLI as a small library others can use with any agent runtime; publish test vectors (JCS + Merkle + hybrid signature) so independent implementations can check compatibility.
- **Key management:** real rotation workflow, per-account signing keys, hardware/KMS option, transparency log / public key directory.
- **More runtimes:** adapter for other agent runtimes; optional EVM anchor service (ordering only, clearly not PQC).
- **Grounding:** pluggable verifiers (LLM-as-judge with evidence, deterministic checkers for structured tools); evaluation set of hallucinated claims.
- **Cost:** provider pricing registry; exact billing import where providers expose usage; routing policy optimizer that accounts for fixed prompt overhead.

## Later (product direction — "receipts for the agent economy")

- **Beachhead:** support desks / ops teams running tool-using agents where a human approves money-moving actions and someone needs an audit trail.
- **Expansion:** agent vendors publishing verifiable run receipts to customers; procurement/security review of AI workflows; hackathon/grant/bounty verification (claim + evidence bundles).
- **Moat to build towards:** the receipt format + verifier + evidence standard that buyers ask vendors for, not just a UI label. Trust comes from third-party verifiability, not from our claims.
- **Non-goals kept out:** "quantum-safe AI" marketing, PQ transport/chain cosplay, becoming a model provider or gateway.

## Milestones / metrics to watch

- Time-to-verify a receipt offline (< 1 s expected), verifier cross-impl agreement (OpenSSL vs dilithium-py), approval false-allow rate (must be 0 in tests), cache hit rate and $ saved, measured total cost per answered question vs single strong call, percentage of claims grounded, Portal reliability trend if/when access is available.
