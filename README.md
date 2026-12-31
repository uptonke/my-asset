# Portfolio Terminal (my-asset)

Portfolio accounting, market data, performance attribution, risk and research dashboard. The quantitative engines and approved policies remain authoritative; AI explanations and research candidates are not execution authority.

## Start here

- [文件索引 · Portfolio and research](docs/README.md)
- [開發文件 · AOS, HQ, UI and development](docs/development/README.md)
- [AI and contributor instructions](AGENTS.md)
- [Architecture and module entry points](docs/development/ARCHITECTURE.md)
- [Domain glossary](GLOSSARY.md)
- [Architecture decision records](docs/adr/README.md)
- [Security policy](SECURITY.md)

### Development workflow

- [DEV foundation and follow-on roadmap](docs/development/DEV_V101_V102.md)
- [Requirements and financial TDD](docs/development/DEV_V103_V104.md)
- [Debugging and verification](docs/development/DEV_V105_V106.md)
- [Security and release governance](docs/development/DEV_V107.md)
- [Development memory and handoff](docs/development/DEVELOPMENT_MEMORY.md)
- [Skill enforcement](docs/development/DEV_V108_V109.md)
- [Architecture and technical debt](docs/development/DEV_V110.md)
- [DEV 1.0 release checklist](docs/development/DEV_V100_RELEASE.md)

## Repository layout

| Path | Purpose |
| --- | --- |
| [index.html](index.html) | GitHub Pages browser entry |
| [hq.html](hq.html) | [AOS Headquarters 0.5.48](docs/development/HQ_V0548.md) · 單層經典辦公室平面精修（左後雙開電梯門廳、中後董事長室、中右後無樓梯會議室、靠左牆接待處、精細男女洗手間與休息區自動訪客）、原生深色模式、連線真實優先模式、共用營運區 13 條排程健康看板、獨立稽核部 AI 影子研究投影、風險部 CRO 交易觀察與反事實研究、總經部晨報＋每週景氣羅盤、工程部 GitHub PR／CI 與資安閘門、Q-6～Q-15／R-1 雲端研究與 3D 桌邊交接演出 |
| [Canonical frontend source](assets/js/src/app.bundle.source.js) | Editable main JS bundle source |
| [Runtime bundle](assets/js/app.bundle.js) | Generated/published JS; keep source and runtime synchronized |
| [main.py](main.py) | Daily quantitative pipeline entry |
| [scripts](scripts/) | Quantitative engines, report publication, diagnostics, builders |
| [sql](sql/) | Reviewed database migrations and contracts |
| [supabase/functions](supabase/functions/) | Edge Functions |
| [tests](tests/) | Python, Node, SQL and browser acceptance |
| [Workflows](.github/workflows/) | CI and separately authorized operational jobs |

## Local checks

Run from the repository root with Python 3.11 and Node 24 (matching the current CI baseline). These are offline checks, not production deployment commands.

```sh
python scripts/build_frontend_bundle.py --check
python scripts/validate_repo_integrity.py
node tests/test_cro_evidence_v190.mjs
node tests/test_dev_financial_tdd.mjs
node tests/test_dev_verification_v106.mjs
python -m unittest discover -s tests -p test_dev_report_publish_v107.py
python scripts/dev_governance_v109.py
python -m unittest discover -s tests -p test_dev_governance_v109.py
python scripts/dev_architecture_v110.py --check
python -m unittest discover -s tests -p test_dev_architecture_v110.py
```

The integrity validator writes local generated audit output; review the diff and do not commit unrelated generated changes. Use the relevant workflow's dependency versions and test commands for module-specific testing. See [UI acceptance setup](tests/ui/README.md). Do not run all operational scripts blindly: some publish data, call providers or write to Supabase.

## Governance and privacy

Read the [AGENT release policy](docs/AGENT_V200_CONDITIONAL_RELEASE.md), [ECON prospective protocol](docs/ECON_PROSPECTIVE_REGISTRY_V1713.md), and [PRICE demand cutover](docs/price-demand-only-v113.md) before touching those areas. Merged code is not proof of migration, deployment, statistical validity or trading authorization.

This repository is public. Existing owner-selected public portfolio backups are governed separately; do not expand that projection or publish private receipts, credentials, personal conversations or transaction exports. Changes to backup policy require explicit owner approval.
