# Expanse Navigator starter kit

Build your own version of the Expanse Navigator research tool: a tested Python engine for the **quality framework**
(9 factors) and the **DCF framework** (your 30-year model, a CIO view and an independent engine), an interactive local
dashboard, and a team of AI research agents (analyst, red team, bull advocate, modeler, monitor, CIO) that run inside
[OpenCode](https://opencode.ai).

- **Start here:** [`GETTING_STARTED.md`](GETTING_STARTED.md) (install, first company, dashboard, costs, known issues)
- Rules every agent follows: `AGENTS.md` · your investor profile: `profile.yaml` · your settings: `settings.yaml`
- Frameworks: `frameworks/` (quality, DCF, conventions, investing framework)
- Demo company: `companies/GOOGL` (Alphabet, **illustrative inputs from public filings; not a recommendation**)
- Engine CLI: `uv run expanse --help` · tests: `uv run pytest`

> **Not investment advice.** The tool supports your own research. Every model can be wrong. See `LICENSE.md`
> (personal use only, no redistribution).
