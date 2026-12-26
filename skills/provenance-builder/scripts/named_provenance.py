"""Collect and verify live acceptance evidence for a named workflow run."""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "dag-planner" / "scripts"))
from run_context import (
    RunContext,
    StateError,
    extract_ac_ids,
    protect_legacy_override,
    read_markdown_fields,
)
from named_evidence import parse_evidence_json, read_registered_report, read_wave_changelist
from criterion_requirements import requirements_for_wave


def reject_named_evidence(record: object, path: Path) -> None:
    """Keep records with a named identity out of legacy provenance."""
    if isinstance(record, dict) and "run_id" in record:
        raise StateError(f"Named-run evidence requires its matching --run identifier: {path}")


def read_legacy_markdown(path: Path) -> str:
    """Read legacy Markdown evidence after checking its path and frontmatter."""
    protect_legacy_override(path)
    text = path.read_text()
    frontmatter = re.match(r"\A---[ \t]*\n(.*?)^---[ \t]*(?:\n|\Z)", text, re.DOTALL | re.MULTILINE)
    if frontmatter and re.search(r"^[ \t]*run_id[ \t]*:", frontmatter[1], re.MULTILINE):
        raise StateError(f"Named-run evidence requires its matching --run identifier: {path}")
    return text


def read_legacy_test_results(path: Path) -> dict:
    """Read the legacy test result if present and reject a named result."""
    protect_legacy_override(path)
    if not path.exists():
        return {}
    try:
        with path.open() as report:
            result = json.load(report)
    except (json.JSONDecodeError, OSError):
        return {}
    reject_named_evidence(result, path)
    return result


def has_approved_verdict(content: str) -> bool:
    """Require one exact verdict field in the review protocol's verdict section."""
    content = re.sub(
        r"\A---[ \t]*\n.*?^---[ \t]*(?:\n|\Z)",
        "",
        content,
        count=1,
        flags=re.MULTILINE | re.DOTALL,
    )
    fence = None
    in_comment = False
    in_preformatted_html = False
    in_verdict_section = False
    found_verdict_section = False
    verdicts = []

    for line in content.splitlines():
        if in_preformatted_html:
            in_preformatted_html = "</pre>" not in line.lower()
            continue
        fence_match = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if fence:
            if fence_match:
                marker, suffix = fence_match.groups()
                if marker.startswith(fence) and not suffix.strip():
                    fence = None
            continue
        if in_comment:
            in_comment = "-->" not in line
            continue
        if fence_match:
            fence = fence_match[1]
            continue
        if re.match(r" {0,3}<pre(?=[ \t>]|$)", line, re.IGNORECASE):
            in_preformatted_html = "</pre>" not in line.lower()
            continue
        if "<!--" in line:
            # A comment marker inside an inline code span is literal text.
            comment_source = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", line)
            _, marker, remainder = comment_source.partition("<!--")
            in_comment = bool(marker) and "-->" not in remainder
            if line.lstrip().startswith("<!--"):
                continue

        # The protocol's heading and field start at column zero. This also
        # excludes Markdown examples indented inside a list item.
        heading = re.match(r"#{1,6}(?:[ \t]+|$)", line)
        if heading:
            in_verdict_section = bool(
                re.fullmatch(r"##[ \t]+Review Verdict(?:[ \t]+#+)?[ \t]*", line)
            )
            if in_verdict_section:
                if found_verdict_section:
                    return False
                found_verdict_section = True
            continue

        if in_verdict_section:
            field = re.fullmatch(r"\*\*Verdict:\*\*(.*)", line)
            if field:
                verdicts.append(field[1].strip())

    return verdicts == ["APPROVED"]


def build_named_provenance(context: RunContext, dag: dict, digest: str) -> dict:
    """Assemble canonical named provenance from the approved plan and live evidence."""
    criteria, review_iterations = _collect_evidence(context, dag, digest, _census(context, dag))
    return {
        "project": context.project_root.name,
        "run_id": context.run_id,
        "dag_digest": digest,
        "external_dependencies": dag["external_dependencies"],
        "completed_at": (
            datetime.now(timezone.utc).isoformat()
            if criteria and all(entry["status"] == "satisfied" for entry in criteria)
            else None
        ),
        "acceptance_criteria": criteria,
        "total_waves": len(dag["waves"]),
        "total_review_iterations": review_iterations,
        "lessons_indexed": False,
        "knowledge_updated": False,
    }


def validate_named_provenance(
    context: RunContext, dag: dict, digest: str, *, wave_number: int | None = None
) -> dict:
    """Compare stored provenance to live evidence after the caller acquires the lock."""
    if wave_number is not None and not 1 <= wave_number <= len(dag["waves"]):
        raise StateError(f"Run {context.run_id} has no wave-{wave_number}")

    census = _census(context, dag)
    selected, _ = _collect_evidence(context, dag, digest, census, wave_number=wave_number)
    stored = context.read_state(
        context.provenance_file, "provenance", allow_missing=True
    )
    if stored is None:
        return _summarize(
            _details(selected), [f"Provenance file not found: {context.provenance_file}"]
        )
    if stored.get("run_id") != context.run_id:
        raise StateError(f"Provenance run mismatch for {context.run_id}: {context.provenance_file}")
    if stored.get("dag_digest") != digest:
        raise StateError(f"Provenance DAG digest mismatch for {context.run_id}: {context.provenance_file}")
    if stored.get("external_dependencies") != dag["external_dependencies"]:
        raise StateError(f"Provenance prerequisites mismatch for run {context.run_id}")
    try:
        recorded = _check_census(stored.get("acceptance_criteria"), census)
    except StateError as error:
        return _summarize(_details(selected), [str(error)])

    details = _details(selected)
    for entry, detail in zip(selected, details, strict=True):
        if recorded[entry["id"]] != entry:
            detail["status"] = "partial"
            detail["gaps"].append("stored provenance differs from live evidence; rebuild provenance")
    return _summarize(details)


def summarize_named_evidence(context: RunContext, dag: dict, digest: str) -> dict[int, dict]:
    """Report the selected run's current wave evidence without relying on stored provenance."""
    criteria, _ = _collect_evidence(context, dag, digest, _census(context, dag))
    return {
        number: _summarize(_details(_wave_entries(criteria, number)))
        for number in range(1, len(dag["waves"]) + 1)
    }


def _wave_entries(criteria: list[dict], wave_number: int | None) -> list[dict]:
    if wave_number is None:
        return criteria
    return [entry for entry in criteria if entry["implementation"]["wave"] == f"wave-{wave_number}"]


def _details(criteria: list[dict]) -> list[dict]:
    details = []
    for entry in criteria:
        detail = {"id": entry["id"], "status": entry["status"], "gaps": entry["gaps"].copy()}
        if "required_evidence" in entry:
            detail["required_evidence"] = entry["required_evidence"]
        details.append(detail)
    return details


def _summarize(details: list[dict], errors: list[str] | None = None) -> dict:
    satisfied = sum(detail["status"] == "satisfied" for detail in details)
    summary = {
        "verdict": "COMPLETE" if details and not errors and satisfied == len(details) else "INCOMPLETE",
        "total_acs": len(details),
        "fully_traced": satisfied,
        "partial": sum(detail["status"] == "partial" for detail in details),
        "unsatisfied": sum(detail["status"] == "unsatisfied" for detail in details),
        "details": details,
    }
    for category in ("implementation", "test", "review"):
        key = "missing_implementation" if category == "implementation" else f"missing_{category}s"
        summary[key] = [
            detail["id"] for detail in details if any(category in gap for gap in detail["gaps"])
        ]
    if errors:
        summary["errors"] = errors
    return summary


def _check_census(stored: object, census: dict[str, list[dict]]) -> dict[str, dict]:
    if not isinstance(stored, list):
        raise StateError("Provenance acceptance criteria must be a list")
    by_id = {}
    for entry in stored:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise StateError("Invalid provenance acceptance criterion")
        identifier = entry["id"]
        if identifier in by_id:
            raise StateError(f"Duplicate provenance acceptance criterion: {identifier}")
        by_id[identifier] = entry

    entries = [entry for design in census.values() for entry in design]
    expected = {entry["id"] for entry in entries}
    if set(by_id) != expected:
        unexpected = sorted(set(by_id) - expected)
        missing = sorted(expected - set(by_id))
        raise StateError(
            f"Provenance criteria differ from the approved run; missing: {missing}; unexpected: {unexpected}"
        )
    for entry in entries:
        recorded = by_id[entry["id"]]
        implementation = recorded.get("implementation")
        if (
            recorded.get("spec") != entry["spec"]
            or recorded.get("design") != entry["design"]
            or not isinstance(implementation, dict)
            or implementation.get("wave") != entry["implementation"]["wave"]
        ):
            raise StateError(f"Provenance scope mismatch for {entry['id']}")
    return by_id


def _census(context: RunContext, dag: dict) -> dict[str, list[dict]]:
    """Index every approved criterion and its expected wave independently of evidence."""
    scope = dag["scope"]
    census = {}
    for wave in dag["waves"]:
        for design_id in wave["designs"]:
            design = scope["designs"][design_id]
            spec_id = design["spec"]
            spec = scope["specs"][spec_id]
            current, _, content = context.artifact_record("spec", spec_id)
            if current != spec:
                raise StateError(f"Spec {spec_id!r} no longer matches the reviewed scope")
            census[design_id] = [
                {
                    "id": f"{spec_id}/{criterion}",
                    "spec": spec["path"],
                    "design": design["path"],
                    "implementation": {"wave": wave["id"]},
                }
                for criterion in extract_ac_ids(content)
            ]
    return census


def _collect_evidence(
    context: RunContext, dag: dict, digest: str, census: dict[str, list[dict]],
    *, wave_number: int | None = None,
) -> tuple[list[dict], int]:
    criteria = []
    review_iterations = 0
    for number, wave in enumerate(dag["waves"], start=1):
        if wave_number is not None and number != wave_number:
            continue
        status = context.wave_status(number, digest, allow_missing=True)
        state = status["status"] if status is not None else "pending"
        changed_paths, source_paths = read_wave_changelist(context, dag, digest, number)
        tests, test_gaps, test_paths, test_binding = _read_tests(context, dag, number, digest)
        reviews, review_gaps, evidence = _read_reviews(context, dag, number, digest, test_paths)
        if test_binding is not None:
            evidence["tests"] = test_binding
        review_iterations += len(context.read_review_log(number, digest))
        wave_gaps = test_gaps.copy()
        if state == "pending":
            wave_gaps.append(f"wave-{number} execution has not started")
        if not any(reviews.values()):
            wave_gaps.extend(review_gaps)
            wave_gaps.append("no review approvals recorded")

        requirements = requirements_for_wave(context, dag, number)
        base_paths = source_paths | set(test_paths)
        for design_id in wave["designs"]:
            base_paths.update(dag["scope"]["deliverables"].get(design_id, []))
        for design_id in wave["designs"]:
            deliverables = dag["scope"]["deliverables"].get(design_id, [])
            files, implementation_gaps = _implementation(
                context, source_paths, changed_paths, deliverables
            )
            gaps = implementation_gaps + wave_gaps
            for entry in census[design_id]:
                row = {
                    **entry,
                    "implementation": {"wave": wave["id"], "files": files, "commit": None},
                    "tests": tests,
                    "reviews": reviews,
                    "evidence": evidence,
                    "status": "partial" if gaps else "satisfied",
                    "gaps": gaps,
                }
                items = requirements.get(entry["id"])
                if items:
                    _add_required_evidence(context, dag, digest, number, row, items, base_paths)
                criteria.append(row)
    return criteria, review_iterations


def _add_required_evidence(
    context: RunContext, dag: dict, digest: str, number: int, row: dict,
    items: dict, base_paths: set[str],
) -> None:
    from criterion_evidence import read_item

    results = []
    gaps = row["gaps"].copy()
    for item_id, requirement in sorted(items.items()):
        result, diagnostics = read_item(
            context, dag, digest, number, row["id"], item_id, requirement,
            base_paths=base_paths, review_approved=has_approved_verdict,
        )
        results.append(result)
        gaps.extend(diagnostics)
    row["required_evidence"] = results
    row["gaps"] = gaps
    row["status"] = "partial" if gaps else "satisfied"


def _read_report_bytes(context: RunContext, path: Path) -> bytes | None:
    path = context.check_state_path(path)
    if path.exists() and not path.is_file():
        raise StateError(f"Evidence is not a regular file: {path}")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _read_reviews(
    context: RunContext, dag: dict, number: int, digest: str, test_paths: list[str]
) -> tuple[dict[str, str | None], list[str], dict[str, dict]]:
    approvals = {"pe_approved": None, "arch_approved": None}
    gaps = []
    bindings = {}
    reviews_dir = context.reviews_dir
    context.check_state_path(reviews_dir, directory=True)
    for role in ("pe", "arch"):
        latest = None
        pattern = re.compile(rf"wave-{number}-{role}-([1-9][0-9]*)\.md")
        for path in sorted(reviews_dir.glob(f"wave-{number}-{role}-*.md")):
            match = pattern.fullmatch(path.name)
            if match is None:
                continue
            report_bytes = _read_report_bytes(context, path)
            if report_bytes is None:
                continue
            try:
                text = report_bytes.decode("utf-8")
            except UnicodeError as error:
                raise StateError(f"Invalid text in {path}: {error}") from error
            fields = read_markdown_fields(text, str(path))
            context.require_binding(fields, number, digest, str(path), markdown=True)
            iteration = int(match[1])
            if latest is None or iteration > latest[0]:
                latest = (iteration, path, text, report_bytes)
        if latest is None:
            continue
        iteration, path, text, report_bytes = latest
        if not has_approved_verdict(text):
            gaps.append(f"wave-{number} {role} review iteration {iteration} has no APPROVED verdict")
            continue
        binding, diagnostics = read_registered_report(
            context, dag, digest, number, path, report_bytes,
            test_paths=test_paths, role=role, iteration=iteration,
        )
        gaps.extend(diagnostics)
        if binding is not None:
            approvals[f"{role}_approved"] = path.relative_to(context.project_root).as_posix()
            bindings[role] = binding
    return approvals, gaps, bindings


def _read_tests(
    context: RunContext, dag: dict, number: int, digest: str
) -> tuple[dict, list[str], list[str], dict | None]:
    path = context.wave_file(number, "test-results.json")
    report_bytes = _read_report_bytes(context, path)
    report = {}
    if report_bytes is not None:
        report = parse_evidence_json(report_bytes, str(path))
        context.require_binding(report, number, digest, str(path))
    raw_paths = report.get("test_files", [])
    result = report.get("result", "pending")
    if not isinstance(raw_paths, list) or not all(isinstance(value, str) for value in raw_paths):
        raise StateError(f"test_files must be a list of artifact paths in {path}")
    if not isinstance(result, str) or result not in {"pass", "fail", "pending"}:
        raise StateError(f"Invalid test result in {path}: {result!r}")
    files, gaps = _check_artifacts(context, sorted(set(raw_paths)), "test file")
    if not files:
        gaps.append("no test files listed")
    if result != "pass":
        gaps.append(f"tests not passing (result: {result})")
    binding = None
    if report_bytes is not None and result == "pass":
        binding, diagnostics = read_registered_report(
            context, dag, digest, number, path, report_bytes, test_paths=raw_paths,
        )
        gaps.extend(diagnostics)
    return {"files": files, "result": result, "coverage": None}, gaps, raw_paths, binding


def _implementation(
    context: RunContext, source_paths: set[str], changed_paths: set[str], deliverables: list[str]
) -> tuple[list[str], list[str]]:
    declared = set(deliverables)
    files, gaps = _check_artifacts(context, sorted(source_paths | declared), "implementation file")
    files = [path for path in files if path in changed_paths]
    for path in sorted(declared - changed_paths):
        gaps.append(f"declared implementation file missing from changelist: {path}")
    if not files:
        gaps.append("no implementation files listed")
    return files, gaps


def _check_artifacts(
    context: RunContext, paths: list[str], label: str
) -> tuple[list[str], list[str]]:
    files, gaps = [], []
    for path in paths:
        try:
            context.confined_artifact(path)
        except StateError as error:
            gaps.append(f"invalid {label} {path}: {error}")
        else:
            files.append(path)
    return files, gaps
