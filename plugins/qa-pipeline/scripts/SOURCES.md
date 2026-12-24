# Remote sources, sign-in, freshness, several inputs and conflicts

Read this only when an input is a remote link (Jira, Confluence, Azure DevOps, Figma, SharePoint, OneDrive, a website), when a sign-in wall or a failed retrieval is involved, when inputs are added/removed/replaced, or when a potential conflict between inputs is reported.

## 1. Remote sources, sign-in and freshness
**The plugin holds no credential.** It reads no token, password or API key, and never asks for one. Two kinds of link exist:
- **Public page or direct file link:** downloaded and parsed by the same adapters as a local file.
- **Anything that needs a sign-in** (Jira, Confluence, Azure DevOps, Figma, SharePoint, OneDrive, an internal site): read in the user's own **signed-in Claude-in-Chrome session** (`UI-AND-URLS.md`, section 1 for pages and mockups, section 4 for tickets and wiki pages). When a sign-in or permission wall appears, ask the user (one question) to sign in in the Claude in Chrome tab and reload; never type or request credentials, never bypass access, never claim the page was read.

**Failures are different things and are reported as such:** `AUTH_REQUIRED` (a sign-in wall; content not reachable), `PERMISSION_DENIED` (signed in but not allowed), `INACCESSIBLE` (not found, unreachable, blocked, too large, rate-limited), `PARTIAL` (read, but something was not: an attachment, a comment page, a linked item), `METADATA_ONLY` and `BROWSER_REQUIRED`. A URL, a title or metadata alone is never reported as content.

**Freshness.** There is no extraction cache: every call reads the recorded source again, so what is read is current. A changed local file is refused by its hash (`workflow input --action replace`). A source that cannot be reached is reported as such; nothing is served from an earlier copy. `--fresh` and `--allow-stale` are still accepted but change nothing: there is no cache to re-check and no earlier copy to use.

## 2. Several inputs, editing them, and conflicts between them
Every input of a run has an id (`IN-001`...), a source identity, a retrieval status and a freshness stamp in `run.json`. The same source given twice is flagged `duplicateOf` and is neither fetched twice nor counted twice. To change inputs while no skill is running: `qa_core.py workflow input --file <wf> --action add|remove|replace|authority|clear-authority [--input <x>] [--id IN-001]`. A removed input stays in the record (history is kept); phases that already finished are not re-run, the run only warns that inputs changed after them.

Duplicates and conflicts are different. A **duplicate** is the same statement in two inputs (the existing deduplication finds it). A **potential conflict** is two statements that may contradict each other; the plugin only flags candidates, with both references (`left`/`right`: input id, source, reference, text) and `status: unresolved`. When one exists between different inputs, **do not choose**: ask the user which input is authoritative (a normal `workflow ask`, options = the input names), then record it with `workflow input --action authority --id <that input>`; a later `discover`/`analyze` with `--file <wf>` marks the conflict `authority-chosen-by-user`. Say "potential conflict", never "contradiction", and never claim the list is complete (the check is textual).
