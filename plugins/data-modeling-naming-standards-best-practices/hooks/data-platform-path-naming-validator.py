#!/usr/bin/env python3
"""
data-platform-path-naming-validator.py
Hook lifecycle : PreToolUse — Write | Edit | MultiEdit

Blocks deployment workflow file names and ADLS storage references Claude is about
to write or edit against the Enterprise Data Modeling Naming Standards, covering:
  §42  Workflow file naming    — deploy-<env>-<capability>.yml (env: dev | stage | prod-dark | prod)
  §45  Storage account naming  — <org><platform><env>sa, lowercase, max 24 characters
  §46  Container naming        — raw, curated, serving, sandbox, archive, external only
  §55  Partition naming        — yyyy/mm/dd, never 2026-02-25 / Feb2026 / date=2026-02-25

Exit codes
  0  All validations passed (or file is outside scope — skip silently)
  2  Violations found; the tool call is blocked and stderr is returned to Claude
"""
import sys, json, re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

SKIP_DIRS = {'node_modules', 'dist', 'build', 'bin', 'obj', '.git', 'coverage', '.cache', '__pycache__'}
URI_EXTENSIONS = {'.py', '.sql', '.scala', '.json', '.yml', '.yaml', '.tf', '.cs', '.ts', '.js', '.java', '.ipynb'}

# §46 — recommended containers
CONTAINERS = {'raw', 'curated', 'serving', 'sandbox', 'archive', 'external'}

# §42 — deploy-<env>-<capability>.yml
WORKFLOW_RE = re.compile(r'^deploy-(?:dev|stage|prod-dark|prod)-[a-z0-9]+(?:-[a-z0-9]+)*\.yml$')

# abfss://<container>@<account>.dfs.core.windows.net/<path>   (also abfs/wasb(s), blob endpoint)
URI_RE = re.compile(
    r'(?:abfss?|wasbs?)://([^@/\s\'"]+)@([^./\s\'"]+)\.(?:dfs|blob)\.core\.windows\.net/?([^\s\'"]*)',
    re.IGNORECASE)

PARTITION_BAD_RES = [
    (re.compile(r'(?:^|/)date=\d{4}-\d{2}-\d{2}(?:/|$)'), 'date=YYYY-MM-DD'),
    (re.compile(r'(?:^|/)\d{4}-\d{2}-\d{2}(?:/|$)'), 'YYYY-MM-DD'),
    (re.compile(r'(?:^|/)(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\d{4}(?:/|$)'), 'MonYYYY'),
]


@dataclass
class Violation:
    rule: str
    message: str
    ref: str


def is_placeholder(text: str) -> bool:
    return any(c in text for c in '${}<>%')


def validate_workflow_name(path: Path) -> List[Violation]:
    parts_lower = [p.lower() for p in path.parts]
    if '.github' not in parts_lower or 'workflows' not in parts_lower:
        return []
    if not path.name.lower().startswith('deploy'):
        return []  # only deployment workflows are in scope for §42
    if WORKFLOW_RE.match(path.name):
        return []
    return [Violation(
        'Deployment workflow file name is non-compliant',
        f"'{path.name}' — use deploy-<env>-<capability>.yml with env one of dev, stage, "
        "prod-dark, prod (e.g. deploy-prod-dark-usage.yml). Use hyphens, lowercase.",
        'Standards §42')]


LAYER_FOLDERS = ('bronze', 'silver', 'gold')
YYYY_MM_DD_RE = re.compile(r'^\d{4}/\d{2}/\d{2}$')
DATE_LIKE_RE = re.compile(
    r'^(?:\d+|\d{4}[-_]\d{2}[-_]\d{2}|(?:date|year|month|day)=.*'
    r'|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\d.*)$', re.IGNORECASE)


def validate_date_folders(path_part: str) -> List[Violation]:
    """§48–§50, §55: bronze needs <yyyy>/<mm>/<dd>/; silver/gold only if date-like folders appear."""
    segs = [s for s in path_part.split('/') if s]
    for i, seg in enumerate(segs):
        if seg.lower() in LAYER_FOLDERS:
            layer, rest = seg.lower(), segs[i + 1:]
            break
    else:
        return []
    if not rest:
        return []
    if layer != 'bronze' and not DATE_LIKE_RE.match(rest[0]):
        return []
    if len(rest) >= 3 and YYYY_MM_DD_RE.match('/'.join(rest[:3])):
        return []
    return [Violation(
        'Partition folders must use yyyy/mm/dd',
        f"path '{path_part}' — date folders after '{layer}' must be <yyyy>/<mm>/<dd>/ "
        "(e.g. 2026/02/25/).",
        'Standards §55')]


# Databricks mount paths: /mnt/<mount>/<rest>, dbfs:/mnt/<mount>/<rest>, /dbfs/mnt/<mount>/<rest>
MOUNT_RE = re.compile(r'(?<![\w.])(?:dbfs:|/dbfs)?/mnt/([^/\s\'"]+)/?([^\s\'"]*)')


def validate_mounts(content: str) -> List[Violation]:
    """§55: apply the date-folder rules to the part of a mount path after the mount name."""
    out: List[Violation] = []
    for m in MOUNT_RE.finditer(content):
        path_part = m.group(2)
        if is_placeholder(path_part):
            continue
        flagged = False
        for rx, label in PARTITION_BAD_RES:
            if rx.search(path_part):
                out.append(Violation(
                    'Partition folders must use yyyy/mm/dd',
                    f"mount path '{m.group(0)}' uses {label} — use <yyyy>/<mm>/<dd>/ folders "
                    "(e.g. 2026/02/25/).",
                    'Standards §55'))
                flagged = True
                break
        if not flagged:
            out += validate_date_folders(path_part)
    return out


# §43 release tags: release_<yyyy>_<mm>_<dd>_<capability>_<purpose>
RELEASE_TAG_RE = re.compile(r'^release_\d{4}_\d{2}_\d{2}_[a-z0-9]+(?:_[a-z0-9]+)+$')
# Release tag names given to git: shell-style text (flags may come first, optionally with a
# quoted message) and the list form used by subprocess-style calls.
GIT_TAG_RE = re.compile(
    r'\bgit\s+tag\s+((?:-[A-Za-z-]+(?:\s+(?:"[^"]*"|\'[^\']*\'))?\s+)*)(?!-)([^\s\'";&|]+)')
GIT_TAG_LIST_RE = re.compile(
    r'["\']git["\']\s*,\s*["\']tag["\']\s*,\s*((?:["\']-[A-Za-z-]+["\']\s*,\s*)*)["\'](?!-)([^"\']+)["\']')
# Shell and batch scripts: only the release tag check is applied to these.
SCRIPT_EXTENSIONS = {'.sh', '.bash', '.ps1', '.bat', '.cmd'}
TAG_NAME_KEY_RE = re.compile(r'(?m)^\s*(?:-\s*)?tag_name\s*:\s*[\'"]?([^\s\'"#]+)')
# §38–§41 pipeline names: deploy_<env>_<capability>, env = dev | stage | prod_dark | prod
PIPELINE_RE = re.compile(r'^deploy_(?:dev|stage|prod_dark|prod)_[a-z0-9]+(?:_[a-z0-9]+)*$')
# Only names whose second word looks like an environment are treated as pipeline names,
# so unrelated names (a deploy key, a deploy script) are left alone.
PIPELINE_ENV_WORDS = {'dev', 'development', 'stage', 'staging', 'stg', 'prod', 'production', 'prd',
                      'qa', 'uat', 'preprod'}
PIPELINE_QUOTED_RE = re.compile(r'[\'"](deploy_[A-Za-z0-9_]*)[\'"]')
PIPELINE_KEY_RE = re.compile(
    r'(?m)^\s*(?:-\s*)?(?:name|pipeline|pipeline_name|job_name)\s*:\s*[\'"]?(deploy_[A-Za-z0-9_]*)[\'"]?\s*$')


def validate_git_names(content: str, check_pipelines: bool = True) -> List[Violation]:
    """§38–§41 pipeline names and §43 release tags written in code, YAML or scripts."""
    out: List[Violation] = []
    tags = []
    for rx in (GIT_TAG_RE, GIT_TAG_LIST_RE):
        for m in rx.finditer(content):
            if re.search(r'-(?:d|l|v|-delete|-list)\b', m.group(1)):
                continue  # deleting or listing tags, not naming one
            tags.append(m.group(2))
    tags += [m.group(1) for m in TAG_NAME_KEY_RE.finditer(content)]
    for tag in tags:
        if not is_placeholder(tag) and not RELEASE_TAG_RE.match(tag):
            out.append(Violation(
                'Release tag does not follow release_<yyyy>_<mm>_<dd>_<capability>_<purpose>',
                f"'{tag}' — e.g. release_2026_03_18_billing_aggregation_fix (lowercase, underscores).",
                'Standards §43'))
    if not check_pipelines:
        return out
    names = [m.group(1) for m in PIPELINE_QUOTED_RE.finditer(content)]
    names += [m.group(1) for m in PIPELINE_KEY_RE.finditer(content)]
    for name in dict.fromkeys(names):
        second_word = name.split('_')[1].lower() if name.count('_') >= 1 else ''
        if second_word in PIPELINE_ENV_WORDS and not PIPELINE_RE.match(name):
            out.append(Violation(
                'Deployment pipeline name does not follow deploy_<env>_<capability>',
                f"'{name}' — use deploy_dev_<capability>, deploy_stage_<capability>, "
                "deploy_prod_dark_<capability> or deploy_prod_<capability> "
                "(e.g. deploy_dev_usage_processing).",
                'Standards §38–§41'))
    return out


def validate_uris(content: str) -> List[Violation]:
    out: List[Violation] = []
    for m in URI_RE.finditer(content):
        container, account, path_part = m.group(1), m.group(2), m.group(3)
        if not is_placeholder(account):
            if account != account.lower() or not re.fullmatch(r'[a-z0-9]+', account):
                out.append(Violation(
                    'Storage account name must be lowercase alphanumeric',
                    f"'{account}' — lowercase only, no special characters.",
                    'Standards §45'))
            elif len(account) > 24:
                out.append(Violation(
                    'Storage account name exceeds 24 characters',
                    f"'{account}' is {len(account)} characters (Azure limit is 24).",
                    'Standards §45'))
            elif not account.endswith('sa'):
                out.append(Violation(
                    'Storage account name does not follow <org><platform><env>sa',
                    f"'{account}' — expected a name ending in 'sa' (e.g. coglakeprodsa).",
                    'Standards §45'))
        if not is_placeholder(container) and container.lower() not in CONTAINERS:
            out.append(Violation(
                'Container name is not a standard data zone',
                f"'{container}' — containers represent lifecycle zones: raw, curated, "
                "serving, sandbox, archive, external (not entities, domains or projects).",
                'Standards §46'))
        elif not is_placeholder(container) and container != container.lower():
            out.append(Violation(
                'Container name must be lowercase',
                f"'{container}' — use '{container.lower()}' (container names are lowercase).",
                'Standards §46'))
        partition_flagged = False
        for rx, label in PARTITION_BAD_RES:
            if rx.search(path_part):
                out.append(Violation(
                    'Partition folders must use yyyy/mm/dd',
                    f"path '{path_part}' uses {label} — use <yyyy>/<mm>/<dd>/ folders "
                    "(e.g. 2026/02/25/).",
                    'Standards §55'))
                partition_flagged = True
                break
        if not partition_flagged and not is_placeholder(path_part):
            out += validate_date_folders(path_part)
    return out


def incoming_content(tool_name: str, tool_input: dict) -> str:
    """Text the tool call is ABOUT to write (PreToolUse: nothing is on disk yet)."""
    if tool_name == 'Write':
        return tool_input.get('content', '') or ''
    if tool_name == 'Edit':
        return tool_input.get('new_string', '') or ''
    if tool_name == 'MultiEdit':
        return ' '.join((e.get('new_string', '') or '') for e in tool_input.get('edits', []))
    return ''


def run(payload: dict) -> Tuple[List[Violation], str]:
    tool_input = payload.get('tool_input', {})
    file_path_str = tool_input.get('file_path') or tool_input.get('path', '')
    if not file_path_str:
        return [], ''
    path = Path(file_path_str)
    if any(part in SKIP_DIRS for part in path.parts):
        return [], file_path_str

    violations: List[Violation] = validate_workflow_name(path)

    if path.suffix.lower() in URI_EXTENSIONS:
        content = incoming_content(payload.get('tool_name', ''), tool_input)
        violations += validate_uris(content)
        violations += validate_mounts(content)
        violations += validate_git_names(content)
    elif path.suffix.lower() in SCRIPT_EXTENSIONS:
        content = incoming_content(payload.get('tool_name', ''), tool_input)
        violations += validate_git_names(content, check_pipelines=False)
    return violations, file_path_str


def main() -> None:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)
    violations, file_path = run(payload)
    if not violations:
        sys.exit(0)
    lines = ['', f'BLOCKED — data-platform path naming violation(s) in proposed change to: {file_path}', '-' * 70, '']
    for i, v in enumerate(violations, 1):
        lines += [f'  [{i}] {v.rule}', f'      Ref: {v.ref}', f'      {v.message}', '']
    lines += ['This operation was blocked before it ran. Fix the name(s) and retry.', '']
    report = '\n'.join(lines)
    print(report, file=sys.stderr)
    sys.exit(2)


if __name__ == '__main__':
    main()
