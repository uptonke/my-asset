"""AOS Runtime Research Skill Catalog V1 — static, read-only, offline loader.

Strictly separate from developer skills under `.agents/skills/`. This manifest
is descriptive only and NEVER grants tool, provider, execution, ledger-write,
or promotion authority. No dynamic imports, remote loading, shell, or SQL.
"""
from copy import deepcopy
from pathlib import Path
import re

from .provider_contract import PROVIDERS, parse_json
from .quant_tool_registry import catalog as tool_catalog
from .safe_function_calling import SHA, digest, exact, require, uint

CATALOG_VERSION = "AOS_SKILL_CATALOG_V1"
RECEIPT_VERSION = "AOS_SKILL_RECEIPT_V1"
REPO_ROOT = Path(__file__).resolve().parents[1]
_CATALOG_PATH = Path(__file__).with_name("research_skill_catalog_v1.json")

ROLES = ("CIO", "CRO", "AUDITOR", "SINGLE", "PUBLIC_MONITOR")
DATA_CLASSIFICATIONS = ("PUBLIC", "SYNTHETIC", "PRIVATE_RESEARCH")
ADMISSION_DECISIONS = ("ADMITTED", "DENIED")
COST_BASES = ("UNKNOWN", "ESTIMATED", "REPORTED")
RECEIPT_STATUSES = ("COMPLETE", "ABSTAIN", "BLOCKED", "DENIED", "FAILED")
USAGE_KEYS = ("input_tokens", "output_tokens", "reasoning_tokens", "cached_input_tokens", "total_tokens")

_SKILL_ID = re.compile(r"[a-z][a-z0-9_]{0,63}")
_SEMVER = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
_SCHEMA_REF = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,127}")
_REASON_CODE = re.compile(r"[A-Z_]{1,64}")
_NON_EMPTY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")

_TOP_FIELDS = (
    "version mode execution_permission ledger_write_permission "
    "live_call_authorized remote_loading_allowed skills"
)
_SKILL_FIELDS = (
    "skill_id version digest description owner permitted_roles allowed_tools "
    "depends_on input_schema_ref output_schema_ref data_classification "
    "required_evidence resource_limits prompt_template_sha256"
)
_LIMIT_FIELDS = "max_calls max_rows max_worker_ms max_provider_usd_micros"
_RECEIPT_FIELDS = (
    "schema_version task_id run_id role_id skill_id skill_version skill_sha256 "
    "catalog_sha256 tool_receipt_sha256 input_manifest_sha256 provider_model "
    "request_sha256 payload_sha256 usage cost_basis cost_usd_micros "
    "admission_decision policy_sha256 status reason_code research_only "
    "execution_permission ledger_write_permission receipt_sha256"
)


def _is_sha(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def _allowed_tool_metrics():
    tools = tool_catalog()["tools"]
    return {
        t["name"]: {m["id"] for m in t["metrics"]}
        for t in tools
        if t["state"] == "PROPOSED_RECEIPT_READ"
    }


def _validate_schema_ref(ref, root):
    require(
        type(ref) is str
        and _SCHEMA_REF.fullmatch(ref) is not None
        and "://" not in ref
        and "\\" not in ref
        and not ref.startswith("/")
        and ".." not in Path(ref).parts,
        "SKILL_SCHEMA_REF",
    )
    if root is not None:
        base = Path(root).resolve(strict=True)
        candidate = base / ref
        # Reject symlinks anywhere at the target path and require containment.
        require(not candidate.is_symlink(), "SKILL_SCHEMA_REF")
        resolved = candidate.resolve(strict=False)
        require(resolved.is_relative_to(base) and resolved.is_file(), "SKILL_SCHEMA_REF")


def _validate_skill(skill, allowed_tools, root):
    require(exact(skill, _SKILL_FIELDS), "SKILL_FIELDS")
    require(type(skill["skill_id"]) is str and _SKILL_ID.fullmatch(skill["skill_id"]) is not None, "SKILL_ID")
    require(type(skill["version"]) is str and _SEMVER.fullmatch(skill["version"]) is not None, "SKILL_VERSION")
    require(type(skill["description"]) is str and 0 < len(skill["description"].strip()) <= 240, "SKILL_DESCRIPTION")
    require(type(skill["owner"]) is str and 0 < len(skill["owner"].strip()) <= 64, "SKILL_OWNER")

    roles = skill["permitted_roles"]
    require(
        type(roles) is list and bool(roles)
        and all(type(r) is str and r in ROLES for r in roles)
        and len(set(roles)) == len(roles),
        "SKILL_ROLES",
    )

    tools = skill["allowed_tools"]
    require(
        type(tools) is list
        and all(type(t) is str and t in allowed_tools for t in tools)
        and len(set(tools)) == len(tools),
        "SKILL_TOOL_NOT_ALLOWED",
    )

    deps = skill["depends_on"]
    require(
        type(deps) is list
        and all(type(d) is str and _SKILL_ID.fullmatch(d) is not None for d in deps)
        and len(set(deps)) == len(deps),
        "SKILL_DEPENDENCY",
    )

    _validate_schema_ref(skill["input_schema_ref"], root)
    _validate_schema_ref(skill["output_schema_ref"], root)
    require(skill["data_classification"] in DATA_CLASSIFICATIONS, "SKILL_DATA_CLASSIFICATION")

    evidence = skill["required_evidence"]
    require(type(evidence) is list and len(evidence) <= 50, "SKILL_REQUIRED_EVIDENCE")
    seen_pairs = set()
    for pair in evidence:
        require(
            type(pair) is list and len(pair) == 2 and all(type(v) is str for v in pair),
            "SKILL_REQUIRED_EVIDENCE",
        )
        tool, metric = pair
        require(tool in tools and metric in allowed_tools[tool], "SKILL_REQUIRED_EVIDENCE")
        key = (tool, metric)
        require(key not in seen_pairs, "SKILL_REQUIRED_EVIDENCE")
        seen_pairs.add(key)

    limits = skill["resource_limits"]
    require(
        exact(limits, _LIMIT_FIELDS)
        and uint(limits["max_calls"], 32)
        and uint(limits["max_rows"], 320)
        and uint(limits["max_worker_ms"], 320000)
        and type(limits["max_provider_usd_micros"]) is int
        and limits["max_provider_usd_micros"] == 0,
        "SKILL_RESOURCE_LIMIT",
    )

    prompt_pin = skill["prompt_template_sha256"]
    require(prompt_pin is None or _is_sha(prompt_pin), "SKILL_PROMPT_DIGEST")

    expected_digest = skill["digest"]
    body = {k: v for k, v in skill.items() if k != "digest"}
    require(_is_sha(expected_digest) and digest(body) == expected_digest, "SKILL_DIGEST_MISMATCH")


def _topological_order(by_id):
    pending = set(by_id)
    order = []
    while pending:
        ready = sorted(sid for sid in pending if all(dep in order for dep in by_id[sid]["depends_on"]))
        require(bool(ready), "SKILL_CYCLE")
        order.extend(ready)
        pending.difference_update(ready)
    return order


def validate_catalog(data, *, root=REPO_ROOT):
    """Validate structure, digests, tool allowlist, schema refs, and DAG acyclicity."""
    require(exact(data, _TOP_FIELDS), "SKILL_CATALOG_FIELDS")
    require(data["version"] == CATALOG_VERSION and data["mode"] == "OFFLINE_READ_ONLY", "SKILL_CATALOG_VERSION")
    for flag in (
        "execution_permission",
        "ledger_write_permission",
        "live_call_authorized",
        "remote_loading_allowed",
    ):
        require(data[flag] is False, "SKILL_AUTHORITY_FLAG")
    skills = data["skills"]
    require(type(skills) is list and 0 < len(skills) <= 64, "SKILL_CATALOG_EMPTY")
    allowed_tools = _allowed_tool_metrics()
    by_id = {}
    for skill in skills:
        _validate_skill(skill, allowed_tools, root)
        sid = skill["skill_id"]
        require(sid not in by_id, "SKILL_DUPLICATE")
        by_id[sid] = skill
    for sid, skill in by_id.items():
        require(sid not in skill["depends_on"], "SKILL_CYCLE")
        require(all(dep in by_id for dep in skill["depends_on"]), "SKILL_DEPENDENCY")
    _topological_order(by_id)
    return by_id


def load_catalog(*, root=REPO_ROOT):
    """Load and validate the bundled static catalog, returning a detached copy."""
    data = parse_json(_CATALOG_PATH.read_text(encoding="utf-8"))
    validate_catalog(data, root=root)
    return deepcopy(data)


def catalog_digest(*, data=None, root=REPO_ROOT):
    payload = load_catalog(root=root) if data is None else data
    validate_catalog(payload, root=root)
    return digest(payload)


def resolve_skill(
    skill_id,
    *,
    role,
    expected_catalog_sha256=None,
    expected_skill_sha256=None,
    data=None,
    root=REPO_ROOT,
):
    """Resolve a skill and its transitive dependencies with fail-closed role & pin checks."""
    require(type(role) is str and role in ROLES, "ROLE_INVALID")
    require(type(skill_id) is str and _SKILL_ID.fullmatch(skill_id) is not None, "SKILL_NOT_REGISTERED")
    payload = load_catalog(root=root) if data is None else deepcopy(data)
    by_id = validate_catalog(payload, root=root)
    cat_pin = digest(payload)
    if expected_catalog_sha256 is not None:
        require(_is_sha(expected_catalog_sha256) and cat_pin == expected_catalog_sha256, "CATALOG_DIGEST_MISMATCH")
    require(skill_id in by_id, "SKILL_NOT_REGISTERED")
    target = by_id[skill_id]
    if expected_skill_sha256 is not None:
        require(_is_sha(expected_skill_sha256) and target["digest"] == expected_skill_sha256, "SKILL_DIGEST_MISMATCH")

    # Collect transitive closure and enforce role scope on EVERY dependency.
    closure = {}
    stack = [skill_id]
    while stack:
        current = stack.pop()
        if current in closure:
            continue
        item = by_id[current]
        require(role in item["permitted_roles"], "CROSS_ROLE_DENIED")
        closure[current] = item
        stack.extend(item["depends_on"])
    order = _topological_order(closure)
    return {
        "catalog_version": CATALOG_VERSION,
        "catalog_sha256": cat_pin,
        "role": role,
        "skill": deepcopy(target),
        "resolution_order": order,
        "dependencies": [deepcopy(closure[sid]) for sid in order[:-1]],
        "manifest_grants_authority": False,
        "execution_permission": False,
        "ledger_write_permission": False,
        "live_call_authorized": False,
    }


def check_baseline_role_compatibility(data=None, *, root=REPO_ROOT):
    """Verify catalog CIO/CRO grants do not widen existing dual_research_agent.ROLE_TOOLS."""
    from .dual_research_agent import ROLE_TOOLS

    payload = load_catalog(root=root) if data is None else data
    validate_catalog(payload, root=root)
    checked = []
    for skill in payload["skills"]:
        for role in skill["permitted_roles"]:
            if role in ROLE_TOOLS:
                require(set(skill["allowed_tools"]) <= set(ROLE_TOOLS[role]), "BASELINE_ROLE_WIDENED")
                checked.append((role, skill["skill_id"]))
    return {"status": "COMPATIBLE", "checked_bindings": checked}


def _validate_receipt_body(body):
    require(body["schema_version"] == RECEIPT_VERSION, "RECEIPT_VERSION")
    for key in ("task_id", "run_id"):
        require(type(body[key]) is str and _NON_EMPTY_ID.fullmatch(body[key]) is not None, "RECEIPT_ID")
    require(body["role_id"] in ROLES, "RECEIPT_ROLE")
    require(type(body["skill_id"]) is str and _SKILL_ID.fullmatch(body["skill_id"]) is not None, "RECEIPT_SKILL")
    require(type(body["skill_version"]) is str and _SEMVER.fullmatch(body["skill_version"]) is not None, "RECEIPT_SKILL")
    for key in ("skill_sha256", "catalog_sha256", "input_manifest_sha256", "policy_sha256"):
        require(_is_sha(body[key]), "RECEIPT_DIGEST")
    tool_receipts = body["tool_receipt_sha256"]
    require(type(tool_receipts) is list and all(_is_sha(r) for r in tool_receipts), "RECEIPT_TOOL_DIGEST")

    model = body["provider_model"]
    if model is None:
        require(body["request_sha256"] is None and body["payload_sha256"] is None, "RECEIPT_PROVIDER_BINDING")
    else:
        require(
            exact(model, "provider id version")
            and model["provider"] in PROVIDERS
            and type(model["id"]) is str and bool(model["id"].strip())
            and (model["version"] is None or (type(model["version"]) is str and bool(model["version"].strip())))
            and _is_sha(body["request_sha256"])
            and _is_sha(body["payload_sha256"]),
            "RECEIPT_PROVIDER_BINDING",
        )

    usage = body["usage"]
    require(
        exact(usage, " ".join(USAGE_KEYS))
        and all(usage[k] is None or uint(usage[k], 2**53 - 1) for k in USAGE_KEYS),
        "RECEIPT_ACCOUNTING",
    )
    basis = body["cost_basis"]
    require(basis in COST_BASES, "RECEIPT_ACCOUNTING")
    if basis == "UNKNOWN":
        require(body["cost_usd_micros"] is None, "RECEIPT_ACCOUNTING")
    else:
        require(uint(body["cost_usd_micros"], 2**53 - 1), "RECEIPT_ACCOUNTING")

    require(body["admission_decision"] in ADMISSION_DECISIONS, "RECEIPT_ADMISSION")
    require(body["status"] in RECEIPT_STATUSES, "RECEIPT_STATUS")
    reason = body["reason_code"]
    require(reason is None or (type(reason) is str and _REASON_CODE.fullmatch(reason) is not None), "RECEIPT_REASON")
    require(
        body["research_only"] is True
        and body["execution_permission"] is False
        and body["ledger_write_permission"] is False,
        "RECEIPT_AUTHORITY",
    )


def build_skill_receipt(
    *,
    task_id,
    run_id,
    role_id,
    resolved,
    tool_receipt_sha256,
    input_manifest_sha256,
    policy_sha256,
    admission_decision,
    status,
    reason_code,
    provider_model=None,
    request_sha256=None,
    payload_sha256=None,
    usage=None,
    cost_basis="UNKNOWN",
    cost_usd_micros=None,
):
    """Build a digest-bound AOS_SKILL_RECEIPT_V1 record matching ADR 0016."""
    require(type(resolved) is dict and resolved.get("role") == role_id, "RECEIPT_ROLE_MISMATCH")
    skill = resolved["skill"]
    body = {
        "schema_version": RECEIPT_VERSION,
        "task_id": task_id,
        "run_id": run_id,
        "role_id": role_id,
        "skill_id": skill["skill_id"],
        "skill_version": skill["version"],
        "skill_sha256": skill["digest"],
        "catalog_sha256": resolved["catalog_sha256"],
        "tool_receipt_sha256": list(tool_receipt_sha256),
        "input_manifest_sha256": input_manifest_sha256,
        "provider_model": deepcopy(provider_model),
        "request_sha256": request_sha256,
        "payload_sha256": payload_sha256,
        "usage": dict.fromkeys(USAGE_KEYS) if usage is None else deepcopy(usage),
        "cost_basis": cost_basis,
        "cost_usd_micros": cost_usd_micros,
        "admission_decision": admission_decision,
        "policy_sha256": policy_sha256,
        "status": status,
        "reason_code": reason_code,
        "research_only": True,
        "execution_permission": False,
        "ledger_write_permission": False,
    }
    _validate_receipt_body(body)
    body["receipt_sha256"] = digest(body)
    return body


def validate_skill_receipt(receipt, *, expected_receipt_sha256=None):
    """Validate an AOS_SKILL_RECEIPT_V1 record and verify its canonical digest."""
    require(exact(receipt, _RECEIPT_FIELDS), "RECEIPT_FIELDS")
    body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
    _validate_receipt_body(body)
    actual = receipt["receipt_sha256"]
    require(_is_sha(actual) and digest(body) == actual, "RECEIPT_DIGEST_MISMATCH")
    if expected_receipt_sha256 is not None:
        require(_is_sha(expected_receipt_sha256) and actual == expected_receipt_sha256, "RECEIPT_DIGEST_MISMATCH")
    return deepcopy(receipt)
