"""Versioned eval runs: config.json, scores.jsonl and summary.json (text-free, committable)
plus outputs.jsonl (model answers quoting contract text; git-ignored)."""
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path

from clausetrace.harness import qa, providers, scorers

ROOT = Path(__file__).resolve().parents[3]
CACHE_DIR = ROOT / ".runtime" / "eval-cache"
RUNS_DIR = ROOT / "eval" / "runs"
RESERVED_LOG = ROOT / "eval" / "reserved-runs.jsonl"


class BudgetExceeded(RuntimeError):
    pass


def select_cases(manifest, cases, split, case_ids=None, limit=None):
    split_name = {"dev": "development", "reserved": "evaluation"}[split]
    families = {f["id"] for f in manifest["families"] if f["split"] == split_name}
    chosen = [c for c in cases if c["family_id"] in families]
    if case_ids:
        unknown = set(case_ids) - {c["id"] for c in chosen}
        if unknown:
            raise ValueError(f"Cases not in the {split} split: {sorted(unknown)}")
        chosen = [c for c in chosen if c["id"] in case_ids]
    return chosen[:limit] if limit else chosen


def run_eval(manifest, cases, texts, provider, *, split="dev", case_ids=None, limit=None, max_usd=1.0,
             record_cache=True, cache_dir=CACHE_DIR, runs_dir=RUNS_DIR, reserved_log=RESERVED_LOG,
             corpus_version=None, label=None, log=print):
    chosen = select_cases(manifest, cases, split, case_ids, limit)
    if not chosen:
        raise ValueError("No cases selected.")
    documents = {d["id"]: d for d in manifest["documents"]}
    if isinstance(provider, providers.ReplayProvider):
        # A replay with the wrong model or settings would score every case as invalid; refuse instead.
        missing = [c["id"] for c in chosen if not (Path(provider.cache_dir) / f"""{qa.request_key(
            provider.name, provider.model, provider.settings, qa.build_request(c, documents, texts))}.json""").exists()]
        if missing:
            raise ValueError(f"Replay cache has no recorded response for {len(missing)} of {len(chosen)} cases "
                             f"(first: {missing[0]}) with settings {provider.settings}; check --model and --effort "
                             "match the recorded run.")
    started = datetime.now(timezone.utc)
    config = {"provider": provider.name, "model": provider.model, "settings": provider.settings,
              "prompt_version": qa.PROMPT_VERSION, "prompt_hash": qa.digest(qa.INSTRUCTIONS),
              "scorer_version": scorers.SCORER_VERSION, "split": split,
              "corpus_version": corpus_version or manifest.get("version"),
              "case_ids": [c["id"] for c in chosen], "max_usd": max_usd, "pricing_date": providers.PRICING_DATE}
    config_hash = qa.digest(json.dumps({k: v for k, v in config.items() if k != "max_usd"}, sort_keys=True))[:10]
    run_id = f'{started.strftime("%Y%m%dT%H%M%SZ")}-{label or provider.model}-{config_hash}'
    out = Path(runs_dir) / run_id
    out.mkdir(parents=True)
    (out / "config.json").write_text(json.dumps({**config, "run_id": run_id, "config_hash": config_hash,
                                                 "started_at": started.isoformat()}, indent=2) + "\n")
    if split == "reserved":
        Path(reserved_log).parent.mkdir(parents=True, exist_ok=True)
        with open(reserved_log, "a") as f:
            f.write(json.dumps({"run_id": run_id, "config_hash": config_hash, "at": started.isoformat()}) + "\n")

    spent, rows, stopped = 0.0, [], None
    with open(out / "outputs.jsonl", "w") as outputs, open(out / "scores.jsonl", "w") as scores:
        for case in chosen:
            request = qa.build_request(case, documents, texts)
            key = qa.request_key(provider.name, provider.model, provider.settings, request)
            replaying = isinstance(provider, providers.ReplayProvider)
            bound = 0 if replaying else providers.max_cost(provider.model, request)
            if bound is None:
                raise BudgetExceeded(f"No price for {provider.model}; refusing to run without a cost bound.")
            if spent + bound > max_usd:
                stopped = f"Stopped before {case['id']}: ${spent:.4f} spent + ${bound:.4f} bound > ${max_usd} cap."
                log(stopped)
                break
            completion = provider.complete(request, key=key)
            if record_cache and not replaying:
                providers.record(Path(cache_dir), key, completion)
            spent += 0 if completion.cached else (completion.cost_usd if completion.cost_usd is not None else bound)
            parsed, error = None, completion.error
            if completion.output is not None:
                try:
                    parsed = qa.parse_answer(completion.output, case, texts)
                except qa.ParseError as exc:
                    error = str(exc)
            row = {**scorers.score_case(case, parsed, error), "cost_usd": completion.cost_usd,
                   "latency_ms": completion.latency_ms, "usage": completion.usage, "cached": completion.cached}
            rows.append(row)
            scores.write(json.dumps(row) + "\n")
            outputs.write(json.dumps({"case_id": case["id"], "request_key": key, "parsed": parsed,
                                      "completion": asdict(completion)}) + "\n")
            scores.flush(); outputs.flush()
            log(f'{case["id"]}: {row["outcome"]} answerability={row["pred_answerability"]} '
                f'evidence_recall={_fmt(row["evidence_recall"])} cost=${_fmt(completion.cost_usd)}')

    summary = {**scorers.summarize(rows), "run_id": run_id, "config_hash": config_hash,
               "provider": provider.name, "model": provider.model, "split": split,
               "planned_cases": len(chosen), "stopped": stopped,
               "cost_usd": round(sum(r["cost_usd"] or 0 for r in rows), 6),
               "unknown_cost_cases": sum(r["cost_usd"] is None for r in rows),
               "mean_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows)) if rows else None,
               "labels": "agent_reviewed_draft; not human-adjudicated. Not a legal accuracy claim.",
               "finished_at": datetime.now(timezone.utc).isoformat()}
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return out, summary


def _fmt(v):
    return "n/a" if v is None else f"{v:.4f}" if isinstance(v, float) else str(v)
