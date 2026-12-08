#!/usr/bin/env python3
"""Offline CRO static baseline. Reports aggregate source indicators only."""
import argparse
import json
import re
from pathlib import Path


def inspect(source: str, bundle: str) -> dict:
    start = source.find("async function generateQuantInsight()")
    end = source.find("function generateAutoViews()", start + 1)
    if start < 0 or end <= start:
        raise ValueError("CRO function boundaries changed; update audit explicitly")
    cro = source[start:end]
    helper_start = source.find("// BEGIN CRO reliability helpers v1.1.0")
    helper_end = source.find("// END CRO reliability helpers v1.1.0")
    helper = source[helper_start:helper_end] if 0 <= helper_start < helper_end else ""
    pipeline = re.search(r"const model_pipeline\s*=\s*(\[[^\]]*\])", cro)
    if not pipeline:
        raise ValueError("Model pipeline declaration changed; update audit explicitly")
    models = json.loads(pipeline.group(1))
    if not isinstance(models, list) or not models or not all(isinstance(x, str) and x for x in models):
        raise ValueError("Unexpected model pipeline shape")
    prompt_start = cro.find("const promptText = `")
    prompt_end = cro.find("[INPUT_DATA]", prompt_start + 1)
    system = re.search(r"const systemInstruction=(\"[^\n]*\");", cro)
    system_chars = len(json.loads(system.group(1))) if system else 0
    if prompt_start < 0 or prompt_end <= prompt_start:
        raise ValueError("Prompt boundaries changed; update audit explicitly")
    return {
        "scope": "STATIC_SOURCE_ONLY",
        "source_bundle_equal": source == bundle,
        "configured_model_count": len(models),
        "fixed_prompt_characters": len(cro[prompt_start + len("const promptText = `"):prompt_end]) + system_chars,
        "separate_system_instruction_marker": "const systemInstruction=" in cro,
        "grounded_selection_marker": "croGroundedResult(" in cro or "croValidateSelection(" in cro,
        "optional_rule_ranking_marker": "croRankRules(" in cro,
        "legacy_key_read_marker": "localStorage.getItem(\'GEMINI_API_KEY\')" in cro,
        "browser_key_storage_marker": "localStorage.setItem('GEMINI_API_KEY'" in cro,
        "key_query_parameter_marker": "?key=${apiKey}" in cro,
        "explicit_timeout_marker": bool(re.search(r"AbortController|AbortSignal\.timeout", cro + helper)),
        "structured_response_schema_marker": bool(re.search(r"responseSchema|responseJsonSchema", cro)),
        "usage_console_marker": bool(re.search(r"console\.info[^\n]*(?:usageMetadata|result\.usage)", cro)),
        "cro_persistence_marker": bool(re.search(r"\.update\(\{\s*cro_insight:", cro)),
        "live_api_calls": 0,
        "runtime_benchmark": None,
        "limitations": "Static markers are not proof of behavior, security, or performance.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    source = (args.root / "assets/js/src/app.bundle.source.js").read_text(encoding="utf-8")
    bundle = (args.root / "assets/js/app.bundle.js").read_text(encoding="utf-8")
    result = inspect(source, bundle)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    if not result["source_bundle_equal"]:
        raise SystemExit("Source/bundle mismatch")


if __name__ == "__main__":
    main()
