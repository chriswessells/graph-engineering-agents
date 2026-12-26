"""Canonical paths, artifact scope, and identity for named workflow runs."""

import hashlib
import json
import re
import sys
from importlib import import_module
from pathlib import Path, PurePosixPath

from dag_state import (
    APPROVED_PHASES,
    StateError,
    _reject_nonfinite,
    _unique_object,
    dag_digest,
    dag_shape_errors,
    has_approval,
    protect_legacy_override,
    read_object,
    read_wave_status,
)
from dag_validation import check_wave_ordering, detect_cycles
from criterion_requirements import check_declared_observations, parse_criterion_requirements

RUN_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
ARTIFACT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
DIGEST = re.compile(r"[0-9a-f]{64}")
PHASES = APPROVED_PHASES | {"draft", "in-review", "complete"}
ARCHITECT_REVIEW_PROTOCOL = 1
ARTIFACT_APPROVAL_PROTOCOL = 1
ARTIFACT_REVIEW_ROLES = {
    "spec": ("adversarial-reviewer",),
    "design": ("adversarial-pe", "adversarial-architect"),
}
EXTERNAL_WAIT = "external-wait"


def external_wait_reason(record: dict | None) -> str | None:
    """Describe the current unresolved external wait, if any."""
    if record is None or record["status"] != "blocked":
        return None
    blockers = record.get("blockers", [])
    if not isinstance(blockers, list) or (blockers and not isinstance(blockers[-1], dict)):
        raise StateError(f"Invalid blocker history for wave-{record['wave']}")
    if not blockers:
        return None
    blocker = blockers[-1]
    if blocker.get("type") != EXTERNAL_WAIT or blocker.get("resolved_at") is not None:
        return None
    description = blocker.get("description")
    if not isinstance(description, str) or not description.strip():
        raise StateError(f"Missing external wait description for wave-{record['wave']}")
    return f"External wait: {description}"


def approval_review_details(dag: dict, digest: str) -> dict:
    """Describe approval after the named plan and its binding have been verified."""
    review = dag.get("approval_review")
    if not has_approval(dag, digest, allow_complete=True):
        status = "not_approved"
    elif review is None:
        status = "historical_unbound"
    else:
        status = "bound"
    return {"approval_review_status": status, "approval_review": review}


def named_provenance_module():
    scripts = Path(__file__).resolve().parents[2] / "provenance-builder" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    return import_module("named_provenance")


def read_markdown_fields(text: str, label: str) -> dict[str, str]:
    """Read unique scalar keys from the workflow's Markdown frontmatter."""
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise StateError(f"{label} has no Markdown frontmatter")
    fields = {}
    for line in lines[1:lines.index("---", 1)]:
        match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)", line)
        if not match:
            continue
        key, value = match.groups()
        if key in fields:
            raise StateError(f"{label} has duplicate frontmatter field {key!r}")
        value = value.strip()
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        fields[key] = value
    return fields


def extract_ac_ids(text: str) -> list[str]:
    """Read criterion IDs from the spec's acceptance criteria section."""
    found = False
    in_criteria = False
    criteria = []
    for line in _top_level_markdown(text):
        heading = re.fullmatch(r"(#{1,2})(?:[ \t]+(.*))?", line)
        if heading:
            title = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2] or "").strip()
            in_criteria = heading[1] == "##" and title == "Acceptance Criteria"
            if in_criteria:
                if found:
                    raise StateError("Spec has multiple Acceptance Criteria sections")
                found = True
        elif in_criteria:
            match = re.match(r"- \[[ x]\] (AC-[1-9][0-9]*):", line)
            if match:
                criteria.append(match[1])
    return criteria


def _top_level_markdown(text: str):
    lines = text.splitlines()
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1:]
    fence = None
    html_end = None
    for line in lines:
        if html_end is not None:
            if html_end.search(line):
                html_end = None
            continue
        marker = re.fullmatch(r" {0,3}(`{3,}|~{3,})(.*)", line)
        if fence is not None:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker and (marker[1][0] == "~" or "`" not in marker[2]):
            fence = marker[1]
            continue
        if line.startswith(("    ", "\t")) or line.lstrip(" \t").startswith(">"):
            continue
        raw_block = re.match(r" {0,3}<(pre|script|style|textarea)(?=[ \t>/]|$)", line, re.IGNORECASE)
        if raw_block:
            close = re.compile(rf"</{raw_block[1]}[ \t]*>", re.IGNORECASE)
            if not close.search(line, raw_block.end()):
                html_end = close
            continue
        if "<!--" in line:
            is_comment_block = line.lstrip(" \t").startswith("<!--")
            line, open_comment = _strip_html_comments(line)
            if open_comment:
                html_end = re.compile("-->")
            if is_comment_block:
                continue
        if line and not line.startswith((" ", "\t", ">")):
            yield line


def _strip_html_comments(line: str) -> tuple[str, bool]:
    # Mask inline code with equal-width spaces so comment indexes refer to the
    # original line, including when the heading or criterion contains code.
    source = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", lambda match: " " * len(match[0]), line)
    result = []
    cursor = 0
    while (start := source.find("<!--", cursor)) >= 0:
        result.append(line[cursor:start])
        end = line.find("-->", start + 4)
        if end < 0:
            return "".join(result), True
        cursor = end + 3
    result.append(line[cursor:])
    return "".join(result), False


class RunContext:
    """Resolve workflow state under one checkout and optional named run."""

    def __init__(self, project_root: Path, run_id: str | None):
        if run_id is not None and not RUN_ID.fullmatch(run_id):
            raise StateError(f"Invalid run ID: {run_id!r}")
        self.project_root = project_root.resolve()
        self.run_id = run_id
        self.state_dir = self.project_root / ".state"
        self.reviews_dir = self.project_root / "docs" / "reviews"
        if run_id is not None:
            self.state_dir = self.state_dir / "runs" / run_id
            self.reviews_dir = self.state_dir / "reviews"
        self.dag_file = self.state_dir / "dag.json"
        self.provenance_file = self.state_dir / "provenance.json"

    def wave_file(self, wave_number: int, filename: str) -> Path:
        if type(wave_number) is not int or wave_number < 1:
            raise StateError(f"Invalid wave number: {wave_number!r}")
        return self.state_dir / "waves" / str(wave_number) / filename

    def check_state_path(self, path: Path, *, directory: bool = False) -> Path:
        if self.run_id is None:
            return path
        if not path.is_relative_to(self.state_dir) or ".." in path.parts:
            raise StateError(f"Path is outside run {self.run_id!r}: {path}")
        current = self.project_root
        parts = path.relative_to(current).parts
        for index, part in enumerate(parts):
            current /= part
            if current.is_symlink():
                raise StateError(f"Symlink in run {self.run_id!r} state path: {current}")
            if (directory or index < len(parts) - 1) and current.exists() and not current.is_dir():
                raise StateError(f"Run {self.run_id!r} state directory is invalid: {current}")
        return path

    def confined_artifact(self, relative: str, *, must_exist: bool = True) -> Path:
        if not isinstance(relative, str) or not relative or "\0" in relative:
            raise StateError(f"Invalid checkout artifact path: {relative!r}")
        item = PurePosixPath(relative)
        if item.is_absolute() or not item.parts or ".." in item.parts or item.as_posix() != relative:
            raise StateError(f"Invalid checkout-relative artifact path: {relative}")
        try:
            path = (self.project_root / item).resolve()
        except (OSError, RuntimeError) as error:
            raise StateError(f"Cannot resolve checkout artifact {relative}: {error}") from error
        if not path.is_relative_to(self.project_root):
            raise StateError(f"Artifact resolves outside checkout: {relative}")
        if any(
            parts and parts[0].casefold() in {".state", ".git"}
            for parts in (item.parts, path.relative_to(self.project_root).parts)
        ):
            raise StateError(f"Artifact points to workflow state: {relative}")
        if (must_exist or path.exists()) and not path.is_file():
            raise StateError(f"Artifact is missing or not a regular file: {relative}")
        return path

    def read_state(
        self, path: Path, label: str, *, allow_missing: bool = False
    ) -> dict | None:
        path = self.check_state_path(path)
        if self.run_id is not None and path.exists() and not path.is_file():
            raise StateError(f"{label} is not a regular file: {path}")
        return read_object(path, label, allow_missing=allow_missing)

    def require_binding(
        self, record: dict, wave_number: int, digest: str, label: str, *, markdown: bool = False
    ) -> None:
        wave = record.get("wave")
        valid_wave = wave == str(wave_number) if markdown else type(wave) is int and wave == wave_number
        if record.get("run_id") != self.run_id or not valid_wave or record.get("dag_digest") != digest:
            raise StateError(
                f"{label} has a run, wave, or DAG digest mismatch (expected {self.run_id}:wave-{wave_number})"
            )

    def read_artifact(self, kind: str, artifact_id: str) -> tuple[str, dict, str]:
        if kind not in ARTIFACT_REVIEW_ROLES:
            raise StateError(f"Invalid artifact kind: {kind!r}")
        if not isinstance(artifact_id, str) or not ARTIFACT_ID.fullmatch(artifact_id):
            raise StateError(f"Invalid {kind} ID: {artifact_id!r}")
        directory = "specs" if kind == "spec" else "design"
        relative = f"{directory}/{artifact_id}.md"
        path = self.confined_artifact(relative)
        try:
            text = path.read_bytes().decode("utf-8")
        except (OSError, UnicodeError) as error:
            raise StateError(f"Cannot read {kind} {relative}: {error}") from error
        fields = read_markdown_fields(text, relative)
        if fields.get("id") != artifact_id:
            raise StateError(f"{relative} must have ID {artifact_id!r}")
        return relative, fields, text

    def artifact_record(self, kind: str, artifact_id: str) -> tuple[dict, dict, str]:
        relative, fields, text = self.read_artifact(kind, artifact_id)
        if fields.get("status") != "approved":
            raise StateError(f"{relative} must have ID {artifact_id!r} and status approved")
        record = {"path": relative, "digest": hashlib.sha256(text.encode("utf-8")).hexdigest()}
        if kind == "design":
            record["spec"] = fields.get("spec")
        else:
            criteria = extract_ac_ids(text)
            if not criteria or len(set(criteria)) != len(criteria):
                raise StateError(f"{relative} must have nonempty, unique acceptance criterion IDs")
            declared_count = fields.get("acceptance_criteria_count")
            if declared_count is not None and (
                not re.fullmatch(r"[0-9]+", declared_count)
                or declared_count.lstrip("0") != str(len(criteria))
            ):
                raise StateError(f"{relative} acceptance_criteria_count does not match its criteria")
            parse_criterion_requirements(fields, criteria, relative)
        return record, fields, text

    def artifact_review_info(self, kind: str, artifact_id: str, text: str) -> dict:
        """Return the review fingerprint and canonical role paths for an artifact."""
        if self.run_id is None:
            raise StateError("Artifact review evidence requires a named run")
        lines = text.splitlines(keepends=True)
        end = text.splitlines().index("---", 1)
        for index in range(1, end):
            if lines[index].startswith("status:"):
                lines[index] = re.sub(r"^status:[^\r\n]*", "status: <reviewed>", lines[index])
                break
        digest = hashlib.sha256("".join(lines).encode("utf-8")).hexdigest()
        directory = self.reviews_dir / "artifact-approvals" / kind / artifact_id
        return {
            "run_id": self.run_id,
            "artifact_kind": kind,
            "artifact_id": artifact_id,
            "artifact_digest": digest,
            "review_paths": {
                role: (directory / f"{role}-{digest}.md").relative_to(self.project_root).as_posix()
                for role in ARTIFACT_REVIEW_ROLES[kind]
            },
        }

    def artifact_review_bindings(self, kind: str, artifact_id: str, text: str) -> dict:
        review = self.artifact_review_info(kind, artifact_id, text)
        paths = review.pop("review_paths")
        bindings = {}
        for role, relative in paths.items():
            label = f"{kind} {artifact_id!r} review by {role}"
            try:
                path = self.check_state_path(self.project_root / relative)
                if not path.is_file():
                    raise StateError(f"Missing or stale approval; expected current digest report at {relative}")
                raw = path.read_bytes()
                report = raw.decode("utf-8")
                fields = read_markdown_fields(report, relative)
                identity = {**review, "review_role": role}
                for key, expected in identity.items():
                    if fields.get(key) != expected:
                        raise StateError(f"{key} mismatch in {relative} (expected {expected!r})")
                body = report.splitlines()
                visible = [line.rstrip(" \t") for line in body[body.index("---", 1) + 1:] if line.strip()]
                if (
                    visible[:2] != ["## Review Verdict", "**Verdict:** APPROVED"]
                    or not named_provenance_module().has_approved_verdict(report)
                ):
                    raise StateError(f"Expected exact structured APPROVED verdict in {relative}")
            except (StateError, OSError, UnicodeError) as error:
                raise StateError(f"{label}: {error}") from error
            bindings[role] = {"path": relative, "sha256": hashlib.sha256(raw).hexdigest()}
        return bindings

    def check_artifact_review_bindings(
        self, dag: dict, kind: str, artifact_id: str, text: str,
    ) -> None:
        expected = self.artifact_review_bindings(kind, artifact_id, text)
        by_id = dag["artifact_approval_reviews"].get(kind)
        saved = by_id.get(artifact_id) if isinstance(by_id, dict) else None
        for role, binding in expected.items():
            if not isinstance(saved, dict) or saved.get(role) != binding:
                raise StateError(f"{kind} {artifact_id!r} review by {role}: saved report binding mismatch")
        if saved != expected:
            raise StateError(f"{kind} {artifact_id!r} review bindings contain unexpected reviewer roles")

    def check_plan(self, dag: dict) -> None:
        if self.run_id is None or dag.get("run_id") != self.run_id:
            raise StateError(f"DAG run identity mismatch (expected {self.run_id!r})")
        if "approval_protocol" in dag and (
            type(dag["approval_protocol"]) is not int or dag["approval_protocol"] != ARCHITECT_REVIEW_PROTOCOL
        ):
            raise StateError("Invalid named DAG approval protocol")
        uses_artifact_reviews = "artifact_approval_protocol" in dag
        if uses_artifact_reviews and (
            type(dag["artifact_approval_protocol"]) is not int
            or dag["artifact_approval_protocol"] != ARTIFACT_APPROVAL_PROTOCOL
            or dag.get("approval_protocol") != ARCHITECT_REVIEW_PROTOCOL
            or not isinstance(dag.get("artifact_approval_reviews"), dict)
        ):
            raise StateError("Invalid named DAG artifact approval protocol or bindings")
        if not uses_artifact_reviews and "artifact_approval_reviews" in dag:
            raise StateError("Named DAG has artifact approval bindings without their protocol")
        errors = dag_shape_errors(dag, self.state_dir.relative_to(self.project_root).as_posix())
        if not errors:
            errors = detect_cycles(dag["waves"]) + check_wave_ordering(dag["waves"])
        if errors:
            raise StateError("Invalid DAG: " + "; ".join(errors))
        scope = dag.get("scope")
        if not isinstance(scope, dict):
            raise StateError("Named DAG has no scope object")
        specs, designs, deliverables = (scope.get(key) for key in ("specs", "designs", "deliverables"))
        if not isinstance(specs, dict) or not specs or not isinstance(designs, dict) or not designs:
            raise StateError("Named DAG needs explicit spec and design scope")
        if not isinstance(deliverables, dict) or not deliverables.keys() <= designs.keys():
            raise StateError("Invalid named DAG deliverable scope")

        requirements_by_spec = {}
        for spec_id, saved in specs.items():
            current, fields, content = self.artifact_record("spec", spec_id)
            if uses_artifact_reviews:
                self.check_artifact_review_bindings(dag, "spec", spec_id, content)
            if current != saved:
                raise StateError(f"Spec {spec_id!r} no longer matches the reviewed scope")
            if "evidence_requirements" in fields:
                requirements_by_spec[spec_id] = parse_criterion_requirements(
                    fields, extract_ac_ids(content), current["path"],
                )
        design_specs = []
        for design_id, saved in designs.items():
            current, _, content = self.artifact_record("design", design_id)
            if uses_artifact_reviews:
                self.check_artifact_review_bindings(dag, "design", design_id, content)
            if current != saved:
                raise StateError(f"Design {design_id!r} no longer matches the reviewed scope")
            design_specs.append(current["spec"])
        if uses_artifact_reviews:
            reviews = dag["artifact_approval_reviews"]
            if set(reviews) != {"spec", "design"} or set(reviews["spec"]) != set(specs) or set(reviews["design"]) != set(designs):
                raise StateError("Named DAG artifact approval bindings do not match the selected scope")
        if len(design_specs) != len(specs) or set(design_specs) != specs.keys():
            raise StateError("Named DAG requires one selected design per selected spec")
        planned = [design for wave in dag["waves"] for design in wave["designs"]]
        if len(planned) != len(designs) or set(planned) != designs.keys():
            raise StateError("Named DAG waves must cover exactly the selected designs")
        for design_id, paths in deliverables.items():
            if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
                raise StateError(f"Invalid deliverables for design {design_id!r}")
            if len(set(paths)) != len(paths):
                raise StateError(f"Duplicate deliverables for design {design_id!r}")
            # Delivery files can be created or linked after approval. Check their
            # current filesystem confinement when collecting implementation evidence.
            for path in paths:
                item = PurePosixPath(path)
                if item.is_absolute() or not item.parts or ".." in item.parts or item.as_posix() != path:
                    raise StateError(f"Invalid checkout-relative deliverable path: {path}")
        if requirements_by_spec:
            check_declared_observations(self, dag, requirements_by_spec)

        if "require_current_prerequisites" in dag and dag["require_current_prerequisites"] is not True:
            raise StateError("Named DAG require_current_prerequisites must be true when specified")
        references = dag.get("external_dependencies")
        if not isinstance(references, list):
            raise StateError("Invalid cross-run prerequisites")
        seen = set()
        for reference in references:
            if not isinstance(reference, dict) or set(reference) != {"run_id", "wave", "dag_digest"}:
                raise StateError("Invalid cross-run prerequisite record")
            run_id, number, digest = (reference[key] for key in ("run_id", "wave", "dag_digest"))
            if (
                not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or run_id == self.run_id
                or type(number) is not int or number < 1
                or not isinstance(digest, str) or not DIGEST.fullmatch(digest)
                or (run_id, number) in seen
            ):
                raise StateError(f"Invalid cross-run prerequisite: {run_id!r}, wave {number!r}")
            seen.add((run_id, number))

    def load_plan(
        self, *, require_approval: bool = False, allow_complete: bool = False
    ) -> tuple[dict, str]:
        dag = self.read_state(self.dag_file, f"DAG for run {self.run_id!r}")
        self.check_plan(dag)
        digest = dag_digest(dag)
        phase = dag.get("status")
        if not isinstance(phase, str) or phase not in PHASES:
            raise StateError(f"Invalid DAG phase for run {self.run_id!r}: {phase!r}")
        sealed = has_approval(dag, digest, allow_complete=True)
        if not sealed and (
            phase in APPROVED_PHASES or phase == "complete"
            or dag.get("approved_at") is not None or dag.get("approval_digest") is not None
        ):
            raise StateError(f"DAG approval digest mismatch for run {self.run_id!r}")
        if sealed:
            self.check_approval_review(dag, digest)
        elif "approval_review" in dag:
            raise StateError(f"Unapproved DAG for run {self.run_id!r} cannot carry a review binding")
        if require_approval and not has_approval(dag, digest, allow_complete=allow_complete):
            raise StateError(f"Run {self.run_id!r} has no approved DAG in a usable phase")
        return dag, digest

    def architect_review_binding(self, digest: str) -> dict:
        """Read the canonical architect verdict and return a binding to its exact bytes."""
        path = self.check_state_path(self.reviews_dir / f"dag-arch-{digest}.md")
        if not path.is_file():
            raise StateError(f"Canonical architect DAG review is missing or not a regular file: {path}")
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeError) as error:
            raise StateError(f"Cannot read architect DAG review {path}: {error}") from error
        fields = read_markdown_fields(text, str(path))
        if fields.get("review_role") != "adversarial-architect":
            raise StateError(f"DAG review must have review_role adversarial-architect: {path}")
        if fields.get("run_id") != self.run_id:
            raise StateError(f"Architect DAG review run mismatch (expected {self.run_id!r}): {path}")
        if fields.get("dag_digest") != digest:
            raise StateError(f"Architect DAG review digest does not match the reviewed DAG: {path}")
        # Require the verdict at the ordinary Markdown body start. No hidden
        # container or example can precede and wrap the canonical heading.
        lines = text.splitlines()
        body = (line.rstrip(" \t") for line in lines[lines.index("---", 1) + 1:] if line.strip())
        if (
            next(body, None) != "## Review Verdict"
            or next(body, None) != "**Verdict:** APPROVED"
            or not named_provenance_module().has_approved_verdict(text)
        ):
            raise StateError(
                f"Architect DAG review must begin with the exact structured APPROVED verdict: {path}"
            )
        return {
            "path": path.relative_to(self.project_root).as_posix(),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    def check_approval_review(self, dag: dict, digest: str) -> None:
        """Verify the sealed review binding or recognize an older historical seal."""
        if "approval_protocol" not in dag:
            if "approval_review" in dag:
                raise StateError(f"Run {self.run_id!r} has a review binding without its approval protocol")
            return
        binding = dag.get("approval_review")
        if (
            not isinstance(binding, dict) or set(binding) != {"path", "sha256"}
            or not isinstance(binding["path"], str) or not isinstance(binding["sha256"], str)
            or not DIGEST.fullmatch(binding["sha256"])
        ):
            raise StateError(f"Run {self.run_id!r} has no valid architect DAG review binding")
        if self.architect_review_binding(digest) != binding:
            raise StateError(f"Architect DAG review binding mismatch for run {self.run_id!r}")

    def wave_status(self, wave_number: int, digest: str | None, *, allow_missing: bool = False):
        path = self.check_state_path(self.wave_file(wave_number, "status.json"))
        if path.exists() and not path.is_file():
            raise StateError(f"Wave status is not a regular file: {path}")
        record = read_wave_status(path, wave_number, allow_missing=allow_missing)
        if record is not None:
            if record["status"] == "pending":
                if record.get("run_id") != self.run_id or "dag_digest" not in record or record["dag_digest"] is not None:
                    raise StateError(f"Pending wave status has a run mismatch or non-null DAG digest: {path}")
                return record
            if digest is None:
                recorded_digest = record.get("dag_digest")
                if not isinstance(recorded_digest, str) or not DIGEST.fullmatch(recorded_digest):
                    raise StateError(f"Wave status has no valid DAG digest: {path}")
                digest = recorded_digest
            self.require_binding(record, wave_number, digest, str(path))
            if record["status"] == "complete" and record.get("provenance_verified") is not True:
                raise StateError(f"Wave status is complete without verified provenance: {path}")
        return record

    def require_current_initiation(self, wave_number: int, digest: str) -> None:
        path = self.check_state_path(self.wave_file(wave_number, "initiation.md"))
        if not path.exists():
            return
        try:
            if not path.is_file():
                raise StateError(f"Initiation is not a regular file: {path}")
            fields = read_markdown_fields(path.read_text(encoding="utf-8"), str(path))
            self.require_binding(fields, wave_number, digest, str(path), markdown=True)
        except (StateError, OSError, UnicodeError) as error:
            raise StateError(f"{error}; run generate-wave-initiation.py again") from error

    def progressed(self, digest: str | None = None) -> list[dict]:
        directory = self.check_state_path(self.state_dir / "waves", directory=True)
        if not directory.exists():
            return []
        records = []
        for child in sorted(directory.iterdir()):
            self.check_state_path(child)
            status_path = self.check_state_path(child / "status.json")
            if not status_path.exists():
                continue
            if not re.fullmatch(r"[1-9][0-9]*", child.name):
                raise StateError(f"Invalid named wave status path: {status_path}")
            status = self.wave_status(int(child.name), digest)
            if status["status"] != "pending":
                records.append(status)
        return records

    def read_review_log(self, wave_number: int, digest: str) -> list[dict]:
        path = self.check_state_path(self.wave_file(wave_number, "review-log.jsonl"))
        if not path.exists():
            return []
        if not path.is_file():
            raise StateError(f"Review log is not a regular file: {path}")
        records = []
        try:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                record = json.loads(line, object_pairs_hook=_unique_object, parse_constant=_reject_nonfinite)
                if not isinstance(record, dict):
                    raise StateError("review-log entry must be an object")
                self.require_binding(record, wave_number, digest, f"{path}:{number}")
                records.append(record)
        except (ValueError, OSError, RecursionError) as error:
            raise StateError(f"Invalid review log {path}: {error}") from error
        return records

    def inspect_external_prerequisites(self, dag: dict, *, check_current: bool = True) -> list[dict]:
        """Report pinned historical completion and, separately, current proof."""
        return [
            self._inspect_external_prerequisite(reference, check_current=check_current)
            for reference in dag["external_dependencies"]
        ]

    def _inspect_external_prerequisite(self, reference: dict, *, check_current: bool) -> dict:
        report = {
            **reference, "historical_status": "invalid", "evidence_status": "not_checked",
            "reason": None,
        }
        number = reference["wave"]
        try:
            source = RunContext(self.project_root, reference["run_id"])
            prior_plan, prior_digest = source.load_plan(require_approval=True, allow_complete=True)
            if prior_digest != reference["dag_digest"]:
                raise StateError("approved DAG digest does not match the reference")
            source.wave(prior_plan, number)
            status = source.wave_status(number, prior_digest, allow_missing=True)
            if status is None or status["status"] != "complete":
                raise StateError("wave is not complete")
        except (StateError, OSError, RuntimeError) as error:
            return {**report, "reason": str(error)}

        report["historical_status"] = "accepted"
        if not check_current:
            return report
        try:
            verdict = named_provenance_module().validate_named_provenance(
                source, prior_plan, prior_digest, wave_number=number,
            )
        except (ValueError, OSError, RuntimeError) as error:
            return {**report, "evidence_status": "not_current", "reason": str(error)}
        if verdict["verdict"] == "COMPLETE":
            return {**report, "evidence_status": "current"}

        gaps = verdict.get("errors") or [
            gap for detail in verdict.get("details", []) for gap in detail["gaps"]
        ]
        reason = gaps[0] if gaps else "canonical wave provenance is incomplete"
        return {**report, "evidence_status": "not_current", "reason": reason}

    def check_prerequisites(
        self, dag: dict, digest: str, wave_number: int, *, external_statuses: list[dict] | None = None,
    ) -> None:
        for predecessor in self.wave(dag, wave_number)["depends_on"]:
            number = int(predecessor.removeprefix("wave-"))
            previous = self.wave_status(number, digest, allow_missing=True)
            if previous is None or previous["status"] != "complete":
                raise StateError(f"Prerequisite {self.run_id}:{predecessor} is not complete")
        strict = dag.get("require_current_prerequisites", False)
        if external_statuses is None:
            external_statuses = self.inspect_external_prerequisites(dag, check_current=strict)
        for report in external_statuses:
            label = f"External prerequisite {report['run_id']}:wave-{report['wave']}"
            if report["historical_status"] != "accepted":
                raise StateError(f"{label}: {report['reason']}")
            if strict and report["evidence_status"] != "current":
                raise StateError(f"{label} requires current evidence: {report['reason']}")

    @staticmethod
    def wave(dag: dict, number: int) -> dict:
        if type(number) is not int or not 1 <= number <= len(dag["waves"]):
            raise StateError(f"wave-{number} not found in DAG")
        return dag["waves"][number - 1]
