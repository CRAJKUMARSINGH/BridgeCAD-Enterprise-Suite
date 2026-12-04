# Netlify navigation audit

Live site: https://bridge-gad.netlify.app/. The Netlify root build publishes
`frontend/dist`. The legacy `public/index.html` and `apps/web-console` are
separate entry points.

## Link and control map

| Surface | Route or action | Implementation |
| --- | --- | --- |
| Landing | Start, Catalogue, Variables, Saved Scenarios, Guided Manual, Verification, Browser & Netlify | `frontend/src/WorkflowLanding.tsx` |
| Catalogue | 15 configuration cards, search, scenario controls, CLI proposal | `frontend/src/generated/workflow.json`, `workflowScenarios.ts`, `scripts/generate_all_pwd_gads.py` |
| Saved scenarios | Save, load, compare, import, export, remove | Browser storage and scenario validation in `WorkflowLanding.tsx` and `workflowScenarios.ts` |
| Guided Manual | Fidelity guide and user manual | Vite-bundled assets from `docs/` |
| Verification | Acceptance template | Browser-generated JSON |
| Browser & Netlify | Connection check and workspace link | `netlify/functions/health.js`, `#workspace` |
| Workspace | Overview, foundation and pier/abutment | `frontend/src/sheets/registry.tsx` and the three sheet renderers |
| Workspace panels | Geometry, variants, checks, BOQ and export | `frontend/src/main.tsx`, `frontend/src/sheets/` |
| Static downloads | PDF catalogue and sample workbook | `frontend/public/` |
| Backend downloads | Health, template, predict, package and sample PDF | `netlify.toml`, `netlify/functions/`, Python gateway |

## Obstructions

- **Nested paths served HTML as JavaScript and CSS.** Live `/app/` and
  `/app/audit/deep/` returned the SPA shell, but the relative asset URLs then
  resolved below those paths and received HTML again. The local build now uses
  root-relative asset URLs. The legacy `/app` and `/app/` aliases open the
  workspace directly.
- **The template action returned HTTP 501 in demo mode.** The live health
  endpoint returned demo, and the static workbook returned HTTP 200 with the
  Excel media type. The local frontend presents the explicitly named sample
  workbook in preview mode and disables the known-unavailable live generation
  action. The template action is available after an online engine response.
- **Sheet 01 could be mislabeled.** The browser exporter selected Sheet 05 for
  every input other than Sheet 04, then named the output after the selected
  sheet. The overview now advertises preview-only availability and the local
  DXF controls are limited to Sheets 04 and 05.
- **Live generation needs an upstream.** The Netlify deployment reports demo
  mode. End-to-end workbook generation and the package, sample PDF and
  template proxies require a functioning staging or production Python service.
- **The remote drafting branch is separate.** The remote advertised `main` and
  `codex/phase-0-launch-baseline`. The draft branch at `55ba0b4e` contains a
  Drafting Studio and branch-specific proxy code. Its 27 tests passed against an
  isolated source archive. The draft is absent from the audited live landing
  and requires a separate integration and deployment decision.

The local changes were made on the existing working tree. Live observations
are from the published Netlify site and do not reflect these local fixes.
