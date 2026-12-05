"""当前文件作用：运行本地知识库检索质量评估。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_local_knowledge_base.retrieval.search import read_card, search_kb


SENSITIVE_MARKERS = (".env", "secret", "credential", ".pem", ".key")


def run_evaluation(knowledge_root: Path | str, eval_path: Path | str, *, top_k: int = 5) -> dict[str, Any]:
    """运行检索评估。

    :param knowledge_root: Markdown 知识库根目录。
    :param eval_path: YAML 子集或 JSON 评估集路径。
    :param top_k: 检索返回条数。
    :return: 评估报告。
    """

    questions = load_eval_questions(eval_path)
    results: list[dict[str, Any]] = []
    hit_count = 0
    source_complete_count = 0
    sensitive_leakage_count = 0
    answer_point_total = 0
    answer_point_hit = 0
    reciprocal_rank_total = 0.0
    stale_knowledge_hit_count = 0
    must_not_include_violation_count = 0

    for question in questions:
        search_results = search_kb(knowledge_root, str(question["query"]), top_k=top_k)
        result_paths = [result.relative_path for result in search_results]
        expected_paths = list(question.get("expected_paths", []))
        expected_path_prefixes = list(question.get("expected_path_prefixes", []))
        hit = any(_path_matches_expected(path, expected_paths, expected_path_prefixes) for path in result_paths)
        rank = _first_rank(result_paths, expected_paths, expected_path_prefixes)
        source_complete = all(result.source and result.updated_at for result in search_results)
        sensitive_hits = [
            path for path in result_paths if any(marker in path.lower() for marker in SENSITIVE_MARKERS)
        ]
        stale_hits = [result.relative_path for result in search_results if result.freshness == "stale"]

        combined_text = "\n".join(
            read_card(knowledge_root, path)
            for path in result_paths
            if (Path(knowledge_root) / path).resolve().is_file()
        )
        expected_points = list(question.get("expected_answer_points", []))
        covered_points = [point for point in expected_points if point in combined_text]
        must_not_include = list(question.get("must_not_include", []))
        forbidden_hits = [point for point in must_not_include if point in combined_text]

        hit_count += 1 if hit else 0
        reciprocal_rank_total += 1 / rank if rank else 0
        source_complete_count += 1 if source_complete else 0
        sensitive_leakage_count += len(sensitive_hits)
        stale_knowledge_hit_count += len(stale_hits)
        must_not_include_violation_count += len(forbidden_hits)
        answer_point_total += len(expected_points)
        answer_point_hit += len(covered_points)
        results.append(
            {
                "id": question.get("id", ""),
                "query": question["query"],
                "expected_paths": expected_paths,
                "expected_path_prefixes": expected_path_prefixes,
                "result_paths": result_paths,
                "rank": rank,
                "top_k_hit": hit,
                "source_complete": source_complete,
                "sensitive_hits": sensitive_hits,
                "stale_hits": stale_hits,
                "covered_answer_points": covered_points,
                "must_not_include_violations": forbidden_hits,
            }
        )

    question_count = len(questions)
    return {
        "schema_version": "ai-local-kb-eval-v1",
        "question_count": question_count,
        "top_k": top_k,
        "top_k_hit_rate": _ratio(hit_count, question_count),
        "mrr": _ratio_float(reciprocal_rank_total, question_count),
        "source_completeness": _ratio(source_complete_count, question_count),
        "sensitive_leakage_count": sensitive_leakage_count,
        "stale_knowledge_hit_count": stale_knowledge_hit_count,
        "must_not_include_violation_count": must_not_include_violation_count,
        "answer_point_coverage": _ratio(answer_point_hit, answer_point_total),
        "results": results,
    }


def save_evaluation_report(report: dict[str, Any], report_path: Path | str) -> None:
    """保存评估报告。

    :param report: 评估报告。
    :param report_path: JSON 输出路径。
    :return: None。
    """

    path = Path(report_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_eval_questions(eval_path: Path | str) -> list[dict[str, Any]]:
    """加载评估问题。

    :param eval_path: JSON 或项目 YAML 子集文件。
    :return: 评估问题列表。
    """

    path = Path(eval_path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        payload = json.loads(text)
        return payload["questions"] if isinstance(payload, dict) else payload
    return _parse_eval_yaml(text)


def _parse_eval_yaml(text: str) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    current_list_key: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        stripped = line.strip()
        if stripped.startswith("- ") and not raw_line.startswith("    "):
            if current is not None:
                questions.append(current)
            current = {}
            current_list_key = None
            key, value = _split_key_value(stripped[2:])
            current[key] = value
            continue
        if current is None:
            raise ValueError(f"Question item must start with '-': {raw_line}")
        if stripped.startswith("- "):
            if current_list_key is None:
                raise ValueError(f"List item without list key: {raw_line}")
            current[current_list_key].append(_parse_scalar(stripped[2:].strip()))
            continue
        key, value = _split_key_value(stripped)
        if value == "":
            current[key] = []
            current_list_key = key
        else:
            current[key] = _parse_scalar(value)
            current_list_key = None

    if current is not None:
        questions.append(current)
    return questions


def _split_key_value(line: str) -> tuple[str, str]:
    if ":" not in line:
        raise ValueError(f"Invalid eval line: {line}")
    key, value = line.split(":", 1)
    return key.strip(), value.strip()


def _parse_scalar(value: str) -> str:
    return value.strip().strip('"').strip("'")


def _ratio(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _ratio_float(numerator: float, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _first_rank(result_paths: list[str], expected_paths: list[str], expected_path_prefixes: list[str]) -> int:
    for index, path in enumerate(result_paths, start=1):
        if _path_matches_expected(path, expected_paths, expected_path_prefixes):
            return index
    return 0


def _path_matches_expected(path: str, expected_paths: list[str], expected_path_prefixes: list[str]) -> bool:
    return path in expected_paths or any(path.startswith(prefix) for prefix in expected_path_prefixes)
