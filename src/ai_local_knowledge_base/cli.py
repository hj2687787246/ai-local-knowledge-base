"""当前文件作用：提供本地工程知识库的命令行入口。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from ai_local_knowledge_base.collectors.arxiv import collect_arxiv_entries
from ai_local_knowledge_base.collectors.daily import load_source_items, write_daily_report
from ai_local_knowledge_base.collectors.github import collect_github_repositories
from ai_local_knowledge_base.collectors.hn import collect_hn_hits
from ai_local_knowledge_base.collectors.official import collect_rss_items
from ai_local_knowledge_base.collectors.pipeline import CollectorPolicy, collect_topic_sources
from ai_local_knowledge_base.config import load_config
from ai_local_knowledge_base.curators.cards import promote_sources_to_candidate_cards
from ai_local_knowledge_base.curators.research import run_research_topic
from ai_local_knowledge_base.evaluation.runner import run_evaluation, save_evaluation_report
from ai_local_knowledge_base.mcp_server.server import read_card_payload, search_kb_payload
from ai_local_knowledge_base.mcp_server.server import find_related_projects_payload, latest_daily_payload
from ai_local_knowledge_base.mcp_server.server import list_mcp_resources_payload, tool_permissions_payload
from ai_local_knowledge_base.notifications.email_summary import send_daily_email_summary
from ai_local_knowledge_base.ops.health import build_health_report, build_status_report
from ai_local_knowledge_base.ops.run_record import load_payload, write_run_record
from ai_local_knowledge_base.retrieval.search import SearchFilters
from ai_local_knowledge_base.storage.card_schema import validate_card_file
from ai_local_knowledge_base.storage.freshness_audit import build_freshness_audit
from ai_local_knowledge_base.storage.wiki_schema import is_wiki_page, lint_wiki_file, validate_wiki_file
from ai_local_knowledge_base.storage.sqlite_index import rebuild_sqlite_index
from ai_local_knowledge_base.storage.vector_index import rebuild_vector_index
from ai_local_knowledge_base.storage.manifest import (
    build_manifest_records,
    manifest_payload,
    save_manifest_records,
    scan_markdown_files,
)


def main(argv: Sequence[str] | None = None) -> int:
    """运行命令行入口。

    :param argv: 可选命令行参数，便于测试直接调用。
    :return: 进程退出码。
    """

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "manifest" and args.manifest_command == "build":
        files = scan_markdown_files(args.knowledge_root)
        records = build_manifest_records(
            files,
            args.knowledge_root,
            chunker_version=args.chunker_version,
            embedding_model=args.embedding_model,
        )
        save_manifest_records(records, args.manifest_path)
        _print_json(manifest_payload(records))
        return 0

    if args.command == "index" and args.index_command == "rebuild":
        config = load_config(args.config)
        files = scan_markdown_files(config.knowledge_root, config.exclude_patterns)
        records = build_manifest_records(
            files,
            config.knowledge_root,
            chunker_version=config.index.chunker_version,
            embedding_model=config.index.embedding_model,
        )
        manifest_path = config.index.manifest_dir / "manifest.json"
        sqlite_path = config.index.sqlite_dir / "kb.sqlite3"
        vector_path = config.index.vector_dir / "vectors.json"
        save_manifest_records(records, manifest_path)
        sqlite_stats = rebuild_sqlite_index(
            config.knowledge_root,
            sqlite_path,
            exclude_patterns=config.exclude_patterns,
        )
        vector_stats = rebuild_vector_index(
            config.knowledge_root,
            vector_path,
            embedding_provider=config.index.embedding_provider,
            embedding_model=config.index.embedding_model,
            embedding_dimension=config.index.embedding_dimension,
            embedding_api_base=config.index.embedding_api_base,
            embedding_api_key_env=config.index.embedding_api_key_env,
            embedding_batch_size=config.index.embedding_batch_size,
            embedding_fallback_provider=config.index.embedding_fallback_provider,
            exclude_patterns=config.exclude_patterns,
        )
        _print_json(
            {
                "document_count": len(records),
                "manifest_path": str(manifest_path),
                "sqlite": sqlite_stats,
                "vector": vector_stats,
            }
        )
        return 0

    if args.command == "search":
        filters = SearchFilters(
            tags=tuple(args.tag or []),
            source_types=tuple(args.source_type or []),
            min_confidence=args.min_confidence or "",
            statuses=tuple(args.status or []),
            freshness=tuple(args.freshness or []),
            path_prefixes=tuple(args.path_prefix or []),
        )
        _print_json(
            search_kb_payload(
                args.knowledge_root,
                args.query,
                top_k=args.top_k,
                filters=filters,
                query_type=args.query_type,
            )
        )
        return 0

    if args.command == "read-card":
        _print_json(read_card_payload(args.knowledge_root, args.relative_path))
        return 0

    if args.command == "latest-daily":
        _print_json(latest_daily_payload(args.knowledge_root, args.topic, days=args.days))
        return 0

    if args.command == "related-projects":
        _print_json(find_related_projects_payload(args.knowledge_root, args.topic, top_k=args.top_k))
        return 0

    if args.command == "eval" and args.eval_command == "run":
        config = load_config(args.config)
        report = run_evaluation(config.knowledge_root, args.eval_path, top_k=args.top_k or config.retrieval.top_k)
        if args.report_path:
            save_evaluation_report(report, args.report_path)
        _print_json(report)
        return 0

    if args.command == "daily" and args.daily_command == "build":
        config = load_config(args.config) if args.config else None
        knowledge_root = args.knowledge_root or (config.knowledge_root if config else None)
        if knowledge_root is None:
            parser.error("daily build requires --knowledge-root unless --config is provided")

        failed_sources: list[dict[str, str]] = []
        if args.sources_path:
            items = load_source_items(args.sources_path)
            source_payload = json.loads(args.sources_path.read_text(encoding="utf-8"))
            failed_sources = list(source_payload.get("failed_sources", []))
        else:
            policy = _collector_policy_from_args(args, config)
            report = collect_topic_sources(
                args.topic,
                policy=policy,
                collectors=_collector_mapping(_official_rss_from_args(args, config)),
            )
            items = report.items
            failed_sources = report.failed_sources
        paths = write_daily_report(
            knowledge_root,
            topic=args.topic,
            date=args.date,
            items=items,
            failed_sources=failed_sources,
        )
        _print_json(
            {
                "daily_path": str(paths.daily_path),
                "sources_path": str(paths.sources_path),
                "item_count": len(items),
                "failed_sources": failed_sources,
            }
        )
        return 0

    if args.command == "notify" and args.notify_command == "daily-email":
        config = load_config(args.config)
        result = send_daily_email_summary(
            args.sources_path,
            config.notifications,
            dry_run=args.dry_run or None,
            preview_path=args.preview_path,
        )
        _print_json(result)
        return 0 if result.get("status") in {"dry_run", "sent", "disabled"} else 1

    if args.command == "promote" and args.promote_command == "daily-to-cards":
        if not args.confirmed:
            _print_json(
                {
                    "status": "blocked",
                    "requires_confirmation": True,
                    "reason": "promote daily-to-cards writes candidate cards and requires --confirmed.",
                    "card_count": 0,
                    "cards": [],
                }
            )
            return 0
        cards = promote_sources_to_candidate_cards(
            args.knowledge_root,
            args.sources_path,
            topic=args.topic,
        )
        _print_json(
            {
                "status": "promoted",
                "requires_confirmation": False,
                "card_count": len(cards),
                "cards": [str(path) for path in cards],
            }
        )
        return 0

    if args.command == "cards" and args.cards_command == "validate":
        root = args.knowledge_root
        results = []
        for path in scan_markdown_files(root):
            if "/cards/" not in f"/{path.relative_to(root).as_posix()}":
                continue
            result = validate_card_file(path)
            results.append(
                {
                    "path": str(path),
                    "valid": result.valid,
                    "schema_version": result.schema_version,
                    "errors": result.errors,
                }
            )
        _print_json(
            {
                "card_count": len(results),
                "invalid_count": sum(1 for result in results if not result["valid"]),
                "results": results,
            }
        )
        return 0

    if args.command == "wiki" and args.wiki_command == "validate":
        results = []
        for path in scan_markdown_files(args.knowledge_root):
            if not is_wiki_page(path):
                continue
            result = validate_wiki_file(path)
            results.append(
                {
                    "path": str(path),
                    "valid": result.valid,
                    "schema_version": result.schema_version,
                    "errors": result.errors,
                }
            )
        invalid_count = sum(1 for result in results if not result["valid"])
        _print_json(
            {
                "wiki_page_count": len(results),
                "invalid_count": invalid_count,
                "results": results,
            }
        )
        return 0 if invalid_count == 0 else 1

    if args.command == "wiki" and args.wiki_command == "lint":
        findings = []
        for path in scan_markdown_files(args.knowledge_root):
            if not is_wiki_page(path):
                continue
            for finding in lint_wiki_file(path):
                findings.append({"path": str(path), "finding": finding})
        _print_json({"finding_count": len(findings), "findings": findings})
        return 0 if not findings else 1

    if args.command == "research" and args.research_command == "run":
        if not args.confirmed:
            _print_json(
                {
                    "status": "blocked",
                    "requires_confirmation": True,
                    "reason": "research run writes candidate wiki pages and requires --confirmed.",
                    "page_count": 0,
                    "pages": [],
                }
            )
            return 0
        pages = run_research_topic(args.knowledge_root, topic=args.topic, run_date=args.date)
        _print_json(
            {
                "status": "generated",
                "requires_confirmation": False,
                "page_count": len(pages),
                "pages": [str(path) for path in pages],
            }
        )
        return 0

    if args.command == "resources" and args.resources_command == "list":
        _print_json(list_mcp_resources_payload(args.knowledge_root, limit=args.limit))
        return 0

    if args.command == "mcp" and args.mcp_command == "permissions":
        _print_json(tool_permissions_payload())
        return 0

    if args.command == "ops" and args.ops_command == "write-run-record":
        payload = load_payload(args.payload_path) if args.payload_path else {"status": args.status}
        record_path = write_run_record(args.knowledge_root, date=args.date, payload=payload)
        _print_json({"status": "recorded", "record_path": str(record_path)})
        return 0

    if args.command == "ops" and args.ops_command == "health":
        config = load_config(args.config)
        report = build_health_report(
            config,
            now=args.now,
            max_run_age_hours=args.max_run_age_hours,
            scheduled_task_name=args.scheduled_task_name,
            skip_scheduled_task=args.skip_scheduled_task,
            eval_thresholds=_ops_eval_thresholds(args),
            allow_email_dry_run=args.allow_email_dry_run,
        )
        _print_json(report)
        return 0 if report["status"] == "healthy" else 1

    if args.command == "ops" and args.ops_command == "status":
        config = load_config(args.config)
        _print_json(
            build_status_report(
                config,
                now=args.now,
                max_run_age_hours=args.max_run_age_hours,
                scheduled_task_name=args.scheduled_task_name,
                skip_scheduled_task=args.skip_scheduled_task,
                eval_thresholds=_ops_eval_thresholds(args),
                allow_email_dry_run=args.allow_email_dry_run,
            )
        )
        return 0

    if args.command == "ops" and args.ops_command == "freshness-audit":
        config = load_config(args.config)
        report = build_freshness_audit(config.knowledge_root, now=args.now)
        _print_json(report)
        return 0 if report["status"] == "ok" else 1

    parser.print_help()
    return 2


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器。

    :return: argparse parser。
    """

    parser = argparse.ArgumentParser(prog="ai-local-kb")
    subparsers = parser.add_subparsers(dest="command")

    manifest_parser = subparsers.add_parser("manifest", help="Manage manifest files.")
    manifest_subparsers = manifest_parser.add_subparsers(dest="manifest_command")
    build_manifest = manifest_subparsers.add_parser("build", help="Build manifest JSON from Markdown files.")
    build_manifest.add_argument("--knowledge-root", required=True, type=Path)
    build_manifest.add_argument("--manifest-path", required=True, type=Path)
    build_manifest.add_argument("--chunker-version", required=True)
    build_manifest.add_argument("--embedding-model", required=True)

    index_parser = subparsers.add_parser("index", help="Manage derived indexes.")
    index_subparsers = index_parser.add_subparsers(dest="index_command")
    rebuild_index = index_subparsers.add_parser("rebuild", help="Rebuild manifest, SQLite, and vector indexes.")
    rebuild_index.add_argument("--config", required=True, type=Path)

    search_parser = subparsers.add_parser("search", help="Search local Markdown knowledge.")
    search_parser.add_argument("--knowledge-root", required=True, type=Path)
    search_parser.add_argument("--query", required=True)
    search_parser.add_argument("--top-k", type=int, default=5)
    search_parser.add_argument("--tag", action="append", default=[])
    search_parser.add_argument("--source-type", action="append", default=[])
    search_parser.add_argument("--status", action="append", default=[])
    search_parser.add_argument("--freshness", action="append", default=[])
    search_parser.add_argument("--path-prefix", action="append", default=[])
    search_parser.add_argument("--min-confidence", default="")
    search_parser.add_argument("--query-type", default="")

    read_card_parser = subparsers.add_parser("read-card", help="Read one knowledge card.")
    read_card_parser.add_argument("--knowledge-root", required=True, type=Path)
    read_card_parser.add_argument("--relative-path", required=True)

    latest_daily_parser = subparsers.add_parser("latest-daily", help="List recent daily reports.")
    latest_daily_parser.add_argument("--knowledge-root", required=True, type=Path)
    latest_daily_parser.add_argument("--topic", required=True)
    latest_daily_parser.add_argument("--days", type=int, default=7)

    related_projects_parser = subparsers.add_parser(
        "related-projects",
        help="Find project notes or open-source examples related to a topic.",
    )
    related_projects_parser.add_argument("--knowledge-root", required=True, type=Path)
    related_projects_parser.add_argument("--topic", required=True)
    related_projects_parser.add_argument("--top-k", type=int, default=5)

    eval_parser = subparsers.add_parser("eval", help="Run retrieval quality evaluations.")
    eval_subparsers = eval_parser.add_subparsers(dest="eval_command")
    run_eval = eval_subparsers.add_parser("run", help="Run a YAML/JSON evaluation set.")
    run_eval.add_argument("--config", required=True, type=Path)
    run_eval.add_argument("--eval-path", required=True, type=Path)
    run_eval.add_argument("--report-path", type=Path)
    run_eval.add_argument("--top-k", type=int)

    daily_parser = subparsers.add_parser("daily", help="Build topic daily reports.")
    daily_subparsers = daily_parser.add_subparsers(dest="daily_command")
    build_daily = daily_subparsers.add_parser("build", help="Build daily Markdown and sources JSON.")
    build_daily.add_argument("--config", type=Path)
    build_daily.add_argument("--knowledge-root", type=Path)
    build_daily.add_argument("--topic", required=True)
    build_daily.add_argument("--date", required=True)
    build_daily.add_argument("--sources-path", type=Path)
    build_daily.add_argument("--sources", nargs="*", default=None)
    build_daily.add_argument("--official-rss", nargs="*", default=[])

    notify_parser = subparsers.add_parser("notify", help="Send or preview notifications.")
    notify_subparsers = notify_parser.add_subparsers(dest="notify_command")
    daily_email = notify_subparsers.add_parser("daily-email", help="Send or preview a daily email summary.")
    daily_email.add_argument("--config", required=True, type=Path)
    daily_email.add_argument("--sources-path", required=True, type=Path)
    daily_email.add_argument("--dry-run", action="store_true")
    daily_email.add_argument("--preview-path", type=Path)

    promote_parser = subparsers.add_parser("promote", help="Promote source material into candidate cards.")
    promote_subparsers = promote_parser.add_subparsers(dest="promote_command")
    daily_to_cards = promote_subparsers.add_parser(
        "daily-to-cards",
        help="Promote daily sources JSON into candidate knowledge cards.",
    )
    daily_to_cards.add_argument("--knowledge-root", required=True, type=Path)
    daily_to_cards.add_argument("--sources-path", required=True, type=Path)
    daily_to_cards.add_argument("--topic", required=True)
    daily_to_cards.add_argument("--confirmed", action="store_true")

    cards_parser = subparsers.add_parser("cards", help="Validate and manage knowledge cards.")
    cards_subparsers = cards_parser.add_subparsers(dest="cards_command")
    validate_cards = cards_subparsers.add_parser("validate", help="Validate card frontmatter schema.")
    validate_cards.add_argument("--knowledge-root", required=True, type=Path)

    wiki_parser = subparsers.add_parser("wiki", help="Validate and lint LLM Wiki pages.")
    wiki_subparsers = wiki_parser.add_subparsers(dest="wiki_command")
    validate_wiki = wiki_subparsers.add_parser("validate", help="Validate llm-wiki-page-v1 frontmatter.")
    validate_wiki.add_argument("--knowledge-root", required=True, type=Path)
    lint_wiki = wiki_subparsers.add_parser("lint", help="Lint LLM Wiki governance risks.")
    lint_wiki.add_argument("--knowledge-root", required=True, type=Path)

    research_parser = subparsers.add_parser("research", help="Generate research candidate wiki pages.")
    research_subparsers = research_parser.add_subparsers(dest="research_command")
    run_research = research_subparsers.add_parser("run", help="Generate source_index and research candidate pages.")
    run_research.add_argument("--knowledge-root", required=True, type=Path)
    run_research.add_argument("--topic", required=True)
    run_research.add_argument("--date")
    run_research.add_argument("--confirmed", action="store_true")

    resources_parser = subparsers.add_parser("resources", help="Inspect MCP resource payloads.")
    resources_subparsers = resources_parser.add_subparsers(dest="resources_command")
    list_resources = resources_subparsers.add_parser("list", help="List kb:// Markdown resources.")
    list_resources.add_argument("--knowledge-root", required=True, type=Path)
    list_resources.add_argument("--limit", type=int, default=50)

    mcp_parser = subparsers.add_parser("mcp", help="Inspect MCP interface metadata.")
    mcp_subparsers = mcp_parser.add_subparsers(dest="mcp_command")
    mcp_subparsers.add_parser("permissions", help="List read-only and confirmation-required tools.")

    ops_parser = subparsers.add_parser("ops", help="Inspect and write operations records.")
    ops_subparsers = ops_parser.add_subparsers(dest="ops_command")
    write_record = ops_subparsers.add_parser("write-run-record", help="Write an ops run record JSON.")
    write_record.add_argument("--knowledge-root", required=True, type=Path)
    write_record.add_argument("--date", required=True)
    write_record.add_argument("--payload-path", type=Path)
    write_record.add_argument("--status", default="unknown")
    health = ops_subparsers.add_parser("health", help="Run machine-checkable runtime health gates.")
    _add_ops_health_args(health)
    status = ops_subparsers.add_parser("status", help="Print a human-readable runtime status payload.")
    _add_ops_health_args(status)
    freshness_audit = ops_subparsers.add_parser("freshness-audit", help="Audit knowledge freshness gates.")
    freshness_audit.add_argument("--config", required=True, type=Path)
    freshness_audit.add_argument("--now")

    return parser


def _print_json(payload: object) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _add_ops_health_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--now")
    parser.add_argument("--max-run-age-hours", type=int, default=26)
    parser.add_argument("--scheduled-task-name", default="AI-KB-Daily-Maintenance")
    parser.add_argument("--skip-scheduled-task", action="store_true")
    parser.add_argument("--allow-email-dry-run", action="store_true")
    parser.add_argument("--min-eval-question-count", type=float, default=20)
    parser.add_argument("--min-eval-top-k-hit-rate", type=float, default=0.90)
    parser.add_argument("--min-eval-mrr", type=float, default=0.80)
    parser.add_argument("--min-eval-source-completeness", type=float, default=1.0)
    parser.add_argument("--min-eval-answer-point-coverage", type=float, default=0.90)


def _ops_eval_thresholds(args: argparse.Namespace) -> dict[str, float]:
    return {
        "question_count": args.min_eval_question_count,
        "top_k_hit_rate": args.min_eval_top_k_hit_rate,
        "mrr": args.min_eval_mrr,
        "source_completeness": args.min_eval_source_completeness,
        "answer_point_coverage": args.min_eval_answer_point_coverage,
    }


def _collector_policy_from_args(args: argparse.Namespace, config: object | None) -> CollectorPolicy:
    if config is not None:
        collector_config = config.collectors
        enabled_sources = args.sources if args.sources is not None else list(collector_config.enabled_sources)
        official_rss = _official_rss_from_args(args, config)
        default_limit = collector_config.default_limit
        timeout_seconds = collector_config.timeout_seconds
        rate_limit_seconds = collector_config.rate_limit_seconds
        continue_on_failure = collector_config.continue_on_failure
    else:
        enabled_sources = args.sources or ["github", "arxiv", "hn"]
        official_rss = tuple(args.official_rss)
        default_limit = 10
        timeout_seconds = 20
        rate_limit_seconds = 0.0
        continue_on_failure = True

    expanded_sources = _expand_collector_sources(enabled_sources, official_rss)
    return CollectorPolicy(
        enabled_sources=expanded_sources,
        default_limit=default_limit,
        timeout_seconds=timeout_seconds,
        rate_limit_seconds=rate_limit_seconds,
        continue_on_failure=continue_on_failure,
    )


def _expand_collector_sources(enabled_sources: Sequence[str], official_rss: Sequence[str]) -> tuple[str, ...]:
    official_sources = [f"official:{rss_url}" for rss_url in official_rss]
    expanded: list[str] = []
    for source in enabled_sources:
        if source == "official" and official_sources:
            expanded.extend(official_sources)
            continue
        expanded.append(source)
    if "official" not in enabled_sources:
        expanded.extend(official_sources)
    return tuple(dict.fromkeys(expanded))


def _official_rss_from_args(args: argparse.Namespace, config: object | None) -> tuple[str, ...]:
    if args.official_rss:
        return tuple(args.official_rss)
    if config is not None:
        return tuple(config.collectors.official_rss)
    return ()


def _collector_mapping(official_rss: Sequence[str]) -> dict[str, object]:
    collectors: dict[str, object] = {
        "github": collect_github_repositories,
        "arxiv": collect_arxiv_entries,
        "hn": collect_hn_hits,
    }
    for rss_url in official_rss:
        collectors[f"official:{rss_url}"] = _official_rss_collector(rss_url)
    return collectors


def _official_rss_collector(rss_url: str) -> object:
    def collect(topic: str, *, limit: int = 10, timeout: int = 20) -> list[object]:
        return collect_rss_items(rss_url, topic=topic, timeout=timeout)[:limit]

    return collect


if __name__ == "__main__":
    raise SystemExit(main())
