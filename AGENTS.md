# Struk — agent entrypoint

Before doing anything: read `internal/README.md` and follow its read order. The strict rules live in `internal/agents/claude.md`.

Hard rules (summary):
- Read everything in `internal/` before working; update `internal/todo.md`, `internal/handoff.md`, `internal/buildplan.md` (and `internal/decisions.md` when decisions change) after every work block.
- The only author/contributor is `Solution <solutionkanu206128@gmail.com>` (GitHub `solutiono1`). Never add AI co-author trailers, never change commit author/committer, never add a second contributor.
- Work on phase branches; after a successful phase commit, push, open a PR. Never merge — wait for user's explicit go. No secrets in git.
- Every claim needs evidence. PQC scope is limited (hybrid Ed25519 + ML-DSA-65 over SHA-256 Merkle root, JCS, manifest, offline verify, OpenSSL cross-check). No "quantum-safe AI"/PQ transport/PQ-chain claims.
