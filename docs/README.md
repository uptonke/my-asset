# 文件索引

[專案首頁](../README.md) · [名詞表](../GLOSSARY.md) · [開發文件](development/README.md) · [架構決策](adr/README.md)

| 想查的問題 | 從這裡開始 |
| --- | --- |
| 模組由哪個工作流程執行？ | [架構與程式入口](development/ARCHITECTURE.md) |
| 績效數字怎麼來？ | [NAV 採集](NAV_VERIFIED_CAPTURE_V241.md) → [績效歸因](PERFORMANCE_ATTRIBUTION.md) |
| 研究結果能用到哪一步？ | [前瞻研究登錄](ECON_PROSPECTIVE_REGISTRY_V1713.md) · [AGENT 條件式發布](AGENT_V200_CONDITIONAL_RELEASE.md) · [交易草稿界線](EXECUTION_READY_DRAFT_BOUNDARY.md) |
| 如何查閱 AOS 與 HQ？ | [個人日常操作](development/AOS_PERSONAL_DAILY.zh-TW.md) · [HQ 版本紀錄](development/README.md#hq) |
| 哪裡可以看產出的摘要？ | [Alpha](../data/alpha/) · [最佳化](../data/optimizer/) · [架構稽核](../data/repo_architecture/) |

以下按主題列出本層文件。版本紀錄和產出摘要反映當時的狀態，實際部署與授權請查對應的驗收紀錄。

[持倉與績效](#持倉與績效) · [風險與政策](#風險與政策) · [計量與樣本驗證](#計量與樣本驗證) · [模擬與最佳化](#模擬與最佳化) · [草稿與人工審核](#草稿與人工審核) · [AGENT 發布](#agent-發布) · [AGENT 研究](#agent-研究) · [AGENT 功能與稽核](#agent-功能與稽核) · [資料庫與報告](#資料庫與報告) · [報價](#報價) · [稽核與維運](#稽核與維運) · [程式架構與發布](#程式架構與發布)

## 持倉與績效

- [Actual Portfolio Management v4.1.1–4](ACTUAL_PERFORMANCE_RECONCILIATION_V414.md)
- [Actual Portfolio Management v4.0 — Data & Attribution Audit](ACTUAL_PORTFOLIO_AUDIT_V40.md)
- [Actual Portfolio Management v4.2 / v4.3](BENCHMARK_GOVERNANCE_ACTIVE_RISK_V43.md)
- [Actual Portfolio Management v4.5.1–3](DECISION_ATTRIBUTION_V45.md)
- [v3.8.4 / v3.8.5](HOLDINGS_QUALITY_ISSUER_V385.md)
- [NAV 2.4.1 — retire v1 writer, retain manual capture](NAV_VERIFIED_CAPTURE_V241.md)
- [Private performance attribution v1.0](PERFORMANCE_ATTRIBUTION.md)
- [Actual Portfolio Management v4.1.5 — Performance Source Integrity](PERFORMANCE_SOURCE_INTEGRITY_V415.md)
- [PERF v4.7.5 — snapshot to current browser NAV (PR B)](PERF_LIVE_NAV_V475.md)
- [PERF v4.7.6–8 (PR C)](PERF_NAV_CHANGE_UI_V4768.md)
- [PERF NAV Change v4.7.1–4 (PR A)](PERF_NAV_CHANGE_V47.md)

## 風險與政策

- [Actual Portfolio Management v4.3.1 and v4.4](ALIGNMENT_POLICY_MONITORING_V44.md)
- [v3.9.9 + v3.10.1–3](MATCHED_POLICY_CALENDAR_RISK_V3103.md)
- [v4.7 Policy Management Console](POLICY_CONSOLE_V47.md)
- [v0.7 Risk Attribution Diagnostics](RISK_ATTRIBUTION_DIAGNOSTICS.md)
- [Risk Dashboard Deep Integration v1.2](RISK_DASHBOARD_DEEP_INTEGRATION.md)
- [v1.0 Risk Dashboard Release Guard](RISK_DASHBOARD_V1.md)
- [v1.1.2 Risk / Optimizer Boundary Cleanup](RISK_OPTIMIZER_BOUNDARY_CLEANUP.md)
- [Risk / Optimizer Card Layout v1](RISK_OPTIMIZER_CARD_LAYOUT.md)

## 計量與樣本驗證

- [ECON 1.7.12.1–1.7.12.7 — calendar and short-rate proxy integration](ECON_CALENDAR_ALIGNMENT_V1712.md)
- [ECON 1.7.12.8–1.7.12.11](ECON_CALENDAR_REMEDIATION_V171211.md)
- [Offline ECON estimators](ECON_OFFLINE_ESTIMATORS.md)
- [ECON 1.7.13.1–1.7.13.7](ECON_PROSPECTIVE_REGISTRY_V1713.md)
- [ECON 1.7.11.1–1.7.11.7 — research dashboard & capacity governance](ECON_RESEARCH_DASHBOARD_V1711.md)
- [ECON 1.7.9.1–1.7.9.6 — Deflated Sharpe Ratio readiness](ECON_RESEARCH_DSR_V179.md)
- [ECON 1.7.0–1.7.4: research data foundation (phase A)](ECON_RESEARCH_GOVERNANCE_V174.md)
- [ECON 1.7.4.1–1.7.4.5 — incremental archive and additional evidence](ECON_RESEARCH_GOVERNANCE_V1745.md)
- [ECON 1.7.10.1–1.7.10.6 — PBO / CSCV readiness](ECON_RESEARCH_PBO_V1710.md)
- [ECON 1.7.8.1–1.7.8.5 — fixed placebo-factor negative controls](ECON_RESEARCH_PLACEBO_V178.md)
- [ECON 1.7.5.1–1.7.7 — Bootstrap, White RC and Hansen SPA](ECON_RESEARCH_ROBUSTNESS_V177.md)
- [Financial Econometrics Research Framework — 1.0 / 1.1](FINANCIAL_ECONOMETRICS_1_1.md)
- [v3.10.4–6](OBJECTIVE_MATCHED_STATISTICAL_V3106.md)
- [v3.9.8a — October 23 emergency closure](OOS_CLOSURE_HOTFIX_V398A.md)
- [v3.9.8b](OOS_CLOSURE_SOURCE_V398B.md)
- [v3.9.4 / v3.9.6](OOS_COVERAGE_EXTENDED_V396.md)
- [v3.9.3 / v3.9.5](OOS_EXECUTION_PROJECTION_V395.md)
- [v3.9.7 / v3.9.8](OOS_FUND_DYNAMIC_V398.md)
- [v3.9.1 / v3.9.2](OOS_UNIVERSE_ROBUSTNESS_V392.md)
- [v3.10.6a Sample Integrity & Diagnostics](SAMPLE_INTEGRITY_V3106A.md)

## 模擬與最佳化

- [v10.5 Daily Quant + Monte Carlo Reference Layer](DAILY_QUANT_MONTE_CARLO_REFERENCE_LAYER.md)
- [MC Innovation Distribution Diagnostics & OFAT Comparison (RESEARCH_ONLY)](MC_INNOVATION_DIAGNOSTICS_RESEARCH.md)
- [MC OPT 2.0.1–2.0.5 — parallel allocation research](MC_OPTIMIZER_RESEARCH_V205.md)
- [MC 2.0–2.4 | isolated path simulation (RESEARCH_ONLY)](MONTE_CARLO_RESEARCH_V2.md)
- [Optimizer phase 1 — common comparison basis and funding](OPTIMIZER_PHASE1_COMPARABILITY.md)
- [Phase 2 — constrained risk sandbox](OPTIMIZER_PHASE2_CONSTRAINED.md)
- [Optimizer Phase 3: conditional BL scenarios and cost-aware optimization](OPTIMIZER_PHASE3_COST_AWARE.md)

## 草稿與人工審核

- [v5.0–v5.1 Forecast / Alpha Research Boundary](ALPHA_RESEARCH_SANDBOX.md)
- [v10.5.1 Dual Target Blend Delegated Engine](DELEGATED_TARGET_WEIGHT_DRAFT_GENERATOR.md)
- [v6-v8 Alpha Validation / Manual Proposal / Execution-Ready Draft Boundary](EXECUTION_READY_DRAFT_BOUNDARY.md)
- [Formal Draft Pass Conditions](FORMAL_DRAFT_PASS_CONDITIONS.md)
- [v8.1 Formal Rebalance Draft Gate](FORMAL_REBALANCE_DRAFT_GATE.md)
- [v10.0 Human-Confirmed Trade Ticket](HUMAN_CONFIRMED_TRADE_TICKET.md)
- [v9.4 Manual Approval Console](MANUAL_APPROVAL_CONSOLE.md)
- [Manual Approval Input Layer](MANUAL_APPROVAL_INPUT_LAYER.md)
- [v9.0 Manual Trade Ticket Generator](MANUAL_TRADE_TICKET_GENERATOR.md)
- [v10.5.3 Target Weight Origin Thesis Aggregator](NATIVE_TARGET_THESIS_AGGREGATOR.md)
- [v9.5 Paper Trade Performance Evaluator](PAPER_TRADE_PERFORMANCE_EVALUATOR.md)
- [Paper Trade Tracker](PAPER_TRADE_TRACKER.md)
- [v5.2 Rebalance Candidate Ranking Engine](REBALANCE_CANDIDATE_RANKING.md)
- [v9.3 Gate Failure & Trade Sizing Diagnostics](TRADE_SIZING_DIAGNOSTICS.md)
- [v9.6 Trade Ticket Explainability](TRADE_TICKET_EXPLAINABILITY.md)
- [Trading Constraints Snapshot](TRADING_CONSTRAINTS_SNAPSHOT.md)

## AGENT 發布

- [AGENT 1.6.5 main integration and holdings publish recovery](AGENT_V165_MAIN_HOLDINGS_RECOVERY.md)
- [AGENT 2.0.0 Research Only — conditional release decision](AGENT_V200_CONDITIONAL_RELEASE.md)
- [AGENT 2.0.0 RC2 — final safety certification](AGENT_V200_RC2.md)
- [AGENT 2.0.0 release gate (research only)](AGENT_V2_RELEASE_GATE.md)
- [AI Agent Architecture audit · AGENT v1.0.0](AI_AGENT_ARCHITECTURE_AUDIT.md)

## AGENT 研究

- [AGENT 1.7.10.1–1.7.10.2](AI_AGENT_COUNTERFACTUAL_DRIFT_CASH_V17102.md)
- [AGENT 1.7.6–1.7.10 private archived-proxy research](AI_AGENT_COUNTERFACTUAL_EVIDENCE_V1710.md)
- [AGENT 1.7.5.1](AI_AGENT_COUNTERFACTUAL_UI_V1751.md)
- [AGENT 1.7.0–1.7.5 — prospective hypothetical scenarios (research only)](AI_AGENT_COUNTERFACTUAL_V175.md)
- [AGENT 1.9.0a — Unified Evidence Registry foundation](AI_AGENT_CROSS_MODULE_V190.md)
- [AGENT 1.8.3.4–1.8.3.12 — shared CRO core, phase A](AI_AGENT_CRO_PARITY_V183.md)
- [AGENT 1.8.3 phase B — source-receipted risk integration](AI_AGENT_CRO_RISK_PARITY_V183.md)
- [AGENT 1.5.0 — Serial dependence-adjusted Sharpe inference (research core)](AI_AGENT_SHARPE_HAC_V150.md)
- [AGENT 1.8.5.4–6 (draft)](AI_AGENT_TRADE_RESEARCH_PHASE_B_V1856.md)
- [AGENT 1.8.5 phase A — draft](AI_AGENT_TRADE_RESEARCH_V185.md)
- [1.8.5.3a–e: pre-trade archived research (draft)](AI_AGENT_TRADE_RISK_V1853.md)
- [AGENT 1.8.6.2 — Unified Gemini Model Configuration](AI_AGENT_UNIFIED_MODEL_V1862.md)
- [AGENT 1.8.0 Preview — unified interactive research](AI_AGENT_UNIFIED_RESEARCH_V180.md)
- [AGENT 1.5.1–1.5.3 (research only)](AI_AGENT_WEEKLY_HAC_V153.md)
- [AGENT 1.4.1–1.4.4 — Weekly Dietz and risk metrics](AI_AGENT_WEEKLY_V144.md)

## AGENT 功能與稽核

- [AGENT 1.6.4–1.6.5](AI_AGENT_DECISION_AUDIT_V165.md)
- [AGENT 1.6.0 — historical decision outcome research core](AI_AGENT_DECISION_OUTCOME_V160.md)
- [AGENT 1.6.1–1.6.3](AI_AGENT_DECISION_UI_V163.md)
- [AGENT 1.8.0.2–1.8.0.5: server-side Gemini](AI_AGENT_GEMINI_PROXY_V1805.md)
- [AGENT 1.2.0 — Grounded CRO Evidence Selection](AI_AGENT_GROUNDED_V120.md)
- [AGENT 1.4.0 — Historical CRO review tracking](AI_AGENT_HISTORY_V140.md)
- [AI Inference Audit Trail 1.8.0.7–1.8.0.12](AI_AGENT_INFERENCE_AUDIT_V1812.md)
- [AGENT 1.5.4–1.5.6 — research evidence dashboard](AI_AGENT_INFERENCE_V156.md)
- [AGENT 1.3.0 — Optional ranking, provenance and telemetry](AI_AGENT_RANKING_V130.md)
- [AGENT 1.0.1 / 1.1.0 — Evaluation and reliability](AI_AGENT_RELIABILITY_V110.md)
- [AGENT 1.3.1–1.3.5 — review audit](AI_AGENT_REVIEW_V135.md)
- [AGENT 1.4.5–1.4.7](AI_AGENT_REVIEW_V147.md)
- [AGENT 1.8 weekly AI shadow preview](AI_AGENT_SHADOW_V18.md)

## 資料庫與報告

- [PUB 1.3.4–1.3.6 / MC OPT 2.0.5a](PRIVATE_REPORT_PUBLISH_V135.md)
- [Private report storage v1.3.2](REPORT_STORAGE_V132.md)
- [Report Storage v1.3.3 (chunked publishing)](REPORT_STORAGE_V133.md)
- [Schema Registry v4.5](SCHEMA_REGISTRY.md)
- [DB 1.1 / 1.4 — Private archive and retention pilot](db-archive-retention-v110-v140.md)
- [DB 1.4 — staged archive retention and capacity control](db-archive-retention-v140.md)
- [DB 1.3.3b — production API acceptance](db-digest-api-acceptance-v133b.md)
- [DB 1.3.2 / 1.3.3b — authenticated memory reuse and bounded publication verification](db-egress-browser-digest-v132-v133b.md)
- [DB 1.3.5 — Egress measurement and Free Plan budget](db-egress-budget-v135.md)
- [DB 1.3.1 / 1.3.3a — egress baseline and conservative projections](db-egress-projection-v131-v133a.md)
- [DB 1.4.5/6 retention policy and shared-source acceptance](db-retention-source-v145-v146.md)
- [DB 1.4.2 / 1.4.3 — reviewed one-report release and reclaim evidence](db-reviewed-release-v142-v143.md)
- [DB 1.3.3c — one-process shared-source acceptance](db-shared-private-source-v133c.md)
- [DB 1.3.4 — atomic source identity and bounded consistency recheck](db-source-identity-v134.md)
- [DB 1.0 / DB 1.2 — Read-only storage and egress audit](db-storage-egress-audit-v10-v12.md)
- [DB 1.4.3a/b — exact TOAST space and rewrite decision gate](db-toast-rewrite-v143a-v143b.md)

## 報價

- [PRICE 1.2.0 — Background Sync & Frontend Integration (candidate)](price-background-sync-v120.md)
- [PRICE 1.1.3 — browser demand-only sync](price-demand-only-v113.md)
- [PRICE 1.0.5 — owner-bound read-only display overlay](price-live-overlay-v105.md)
- [PRICE 1.0 — isolated Google Sheet price sync pilot](price-sync-v100.md)

## 稽核與維運

- [AUDT UI v4.9.18a](AUDT_UI_V4918A.md)
- [AUDT UI v4.9.18b](AUDT_UI_V4918B.md)
- [AUDT 4.9.1–4.9.4](AUDT_V49.md)
- [AUDT 4.9.11–13](AUDT_V4911_4913.md)
- [AUDT 4.9.14–18 closeout](AUDT_V4914_4918.md)
- [AUDT 4.9.5–4.9.8](AUDT_V495_498.md)
- [AUDT 4.9.9–4.9.10](AUDT_V499_4910.md)
- [OPS 1.0.1–1.0.8 — private research workflow routing](OPS_WORKFLOW_ROUTING_V108.md)

## 程式架構與發布

- [Backend Script Split v4.4](BACKEND_SCRIPT_SPLIT.md)
- [Dead File Cleanup v4.7](DEAD_FILE_CLEANUP_PLAN.md)
- [v4.1 Frontend Source of Truth](FRONTEND_SOURCE_OF_TRUTH.md)
- [v1.9.1 Workflow Consolidation Map](TECHNICAL_DEBT_MAP.md)
- [UI Component Split v4.3](UI_COMPONENT_SPLIT.md)
- [Full Consolidated Release v4.8](V4_CONSOLIDATED_RELEASE.md)
