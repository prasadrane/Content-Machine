"""Content Machine CLI — python -m content_machine <subcommand>

Subcommands
-----------
oracle      Pull connectors, score ideas, print ranked candidates.
council     Run Writer's Council on a draft file.
transcribe  Batch-transcribe an audio file with faster-whisper.
lessons     Manage the governed lessons store.
imageprompts  Generate per-post §28 image prompts for the Windmill Idea Bank.

Examples
--------
    python -m content_machine oracle --rss https://example.com/feed
    python -m content_machine oracle --github org/repo
    python -m content_machine council projects/2026-09-04_ai-ops/iterations/draft_v1.md
    python -m content_machine transcribe recordings/interview.wav --model small
    python -m content_machine lessons diff draft_v1.md published_final.md
    python -m content_machine lessons list
    python -m content_machine lessons approve 12
    python -m content_machine lessons reject 12
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# ---- subsystem imports (each imported at top so patch() works in tests) ----
from content_machine.asr.batch import BatchTranscriber
from content_machine.connectors.github import GitHubConnector
from content_machine.connectors.idea_bank import IdeaBankConnector
from content_machine.connectors.linkedin import LinkedInConnector
from content_machine.connectors.rss import RSSConnector
from content_machine.council.loop import run_council
from content_machine.distribution.engine import DistributionEngine
from content_machine.humanize.transformer import HumanizeTransformer
from content_machine.imaging.prompt_gen import (
    ImagePromptGenerator,
    export_markdown,
    load_posts,
)
from content_machine.lessons.differ import LessonsDiffer
from content_machine.lessons.store import LessonsStore
from content_machine.oracle.oracle import OracleOrchestrator
from content_machine.oracle.scorer import IdeaScorer
from content_machine.schemas import HumanizeChannel, HumanizeTone



# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _make_router():
    """Build a ModelRouter from config.json / environment."""
    from content_machine.bootstrap import make_router
    from content_machine.config import load_config

    return make_router(load_config())


def _make_db():
    """Open the live SQLite database."""
    from content_machine.bootstrap import make_db

    return make_db()


def _build_oracle_components(*, cfg, router, db_conn, connectors):
    """Assemble IdeaScorer + OracleOrchestrator via the shared bootstrap.

    Passes this module's top-level IdeaScorer / OracleOrchestrator names at
    call time — tests monkeypatch those exact names.
    """
    from content_machine.bootstrap import build_oracle_components

    return build_oracle_components(
        cfg=cfg,
        router=router,
        db_conn=db_conn,
        connectors=connectors,
        scorer_cls=IdeaScorer,
        orchestrator_cls=OracleOrchestrator,
    )


# ---------------------------------------------------------------------------
# oracle
# ---------------------------------------------------------------------------

def _print_progress(ev: dict) -> None:
    """Render one orchestrator progress event as a flushed CLI line."""
    kind = ev.get("event")
    if kind == "fetch_start":
        print(f"[feed {ev['index']}/{ev['total']}] fetching {ev['label']} ...", flush=True)
    elif kind == "fetch_done":
        if ev.get("error"):
            print(f"[feed] FAILED {ev['label']}: {ev['error'][:120]}", flush=True)
        else:
            print(f"[feed] done {ev['label']}: {ev['items']} items", flush=True)
    elif kind == "dedup":
        print(f"[dedup] kept {ev['kept']}, dropped {ev['dropped']}", flush=True)
    elif kind == "score_progress":
        median = ev.get("median")
        med = f" {median:.2f}" if isinstance(median, (int, float)) else ""
        print(f"[score {ev['index']}/{ev['total']}] {ev['status']}{med} — {ev['title']}", flush=True)
    elif kind == "done":
        print(f"[done] {ev['results']} result(s)", flush=True)


def _cmd_oracle(args: argparse.Namespace) -> int:
    from content_machine.config import load_config
    cfg = load_config()

    db_conn = None if getattr(args, "no_persist", False) else _make_db()
    connectors = []
    max_age_days = getattr(args, "max_age_days", None)
    max_items_per_feed = getattr(args, "max_items_per_feed", 25)

    if args.rss:
        for url in args.rss:
            connectors.append(
                RSSConnector(
                    url=url,
                    db_conn=db_conn,
                    max_age_days=max_age_days,
                    max_items=max_items_per_feed,
                )
            )
    if args.github:
        pat = os.environ.get("GITHUB_PAT", "")
        for repo in args.github:
            connectors.append(GitHubConnector(repo=repo, pat=pat))
    if getattr(args, "linkedin", None):
        li_cookie = getattr(args, "li_at", None) or os.environ.get("LINKEDIN_LI_AT", "")
        for target in args.linkedin:
            profile = None if target.lower() in ("feed", "home", "me") else target
            # Restores the append dropped in 7791294; same wiring as the API route.
            try:
                connectors.append(LinkedInConnector(li_at=li_cookie or None, profile=profile, db_conn=db_conn))
            except ValueError as e:
                print(f"error: {e}", file=sys.stderr)
                return 1
    if getattr(args, "idea_bank", None):
        for path in args.idea_bank:
            connectors.append(IdeaBankConnector(file_path=path))
    if getattr(args, "from_config", False):
        from content_machine.config import get_category_default_max_age_days
        for f in getattr(cfg, "rss_feeds", []):
            if getattr(f, "enabled", True):
                feed_max_age = f.max_age_days if getattr(f, "max_age_days", None) is not None else max_age_days
                if feed_max_age is None:
                    feed_max_age = get_category_default_max_age_days(getattr(f, "category", ""))
                feed_max_items = f.max_items if getattr(f, "max_items", None) is not None else max_items_per_feed
                connectors.append(
                    RSSConnector(
                        url=f.url,
                        source_name=getattr(f, "name", None),
                        db_conn=db_conn,
                        max_age_days=feed_max_age,
                        max_items=feed_max_items,
                    )
                )


    if not connectors:
        print("error: provide at least one source: --rss <url>, --github <owner/repo>, --linkedin <profile/feed>, --idea-bank <path>, or --from-config",
              file=sys.stderr)
        return 1

    if getattr(args, "fetch_only", False):
        all_items = []
        for c in connectors:
            res = c.fetch()
            for it in res.items:
                all_items.append(it)
        if not all_items:
            print("No items fetched.")
            return 0
        print(f"\n{'#':>3}  {'Source':14}  Title")
        print("-" * 80)
        for i, it in enumerate(all_items, 1):
            print(f"{i:>3}  {it.source[:14]:14}  {it.title[:58]}")
        print(f"\nTotal ingested items: {len(all_items)}\n")
        return 0

    router = _make_router()
    db_conn = _make_db() if not args.no_persist else None
    orch, _scorer = _build_oracle_components(
        cfg=cfg, router=router, db_conn=db_conn, connectors=connectors,
    )

    include_rejected = getattr(args, "all", False)
    limit = getattr(args, "limit", None)
    from content_machine.router.base import AllRoutesFailed
    from content_machine.router.diagnose import explain
    try:
        results = orch.run(include_rejected=include_rejected, max_items=limit,
                           progress_cb=_print_progress)
    except AllRoutesFailed as e:
        print(f"error: {explain(e)[1]}", file=sys.stderr)
        return 1

    if not results:
        print("No candidates found (all rejected or no items fetched).")
        return 0

    width = 60
    print(f"\n{'#':>3}  {'Score':>6}  {'Verdict':8}  Title")
    print("-" * (width + 24))
    for i, r in enumerate(results, 1):
        title = r.item.title[:width]
        print(f"{i:>3}  {r.median_composite:>6.2f}  {r.verdict:8}  {title}")
    print()
    return 0


# ---------------------------------------------------------------------------
# council
# ---------------------------------------------------------------------------

def _cmd_council(args: argparse.Namespace) -> int:
    draft_path = Path(args.draft)
    if not draft_path.exists():
        print(f"error: file not found: {draft_path}", file=sys.stderr)
        return 1

    draft_text = draft_path.read_text(encoding="utf-8")

    from content_machine.config import load_config

    cfg = load_config()
    router = _make_router()
    db_conn = _make_db()

    result = run_council(
        draft=draft_text,
        router=router,
        cfg=cfg,
        db_conn=db_conn,
        spike_id=getattr(args, "spike_id", None) or "cli-session",
    )

    print(f"\nCouncil result — iteration {result.iteration}")
    print(f"  Verdict  : {result.verdict}")
    if result.composite_normalized is not None:
        print(f"  Score    : {result.composite_normalized:.3f} (normalized)")
    else:
        print(f"  Score    : {result.composite_raw:.2f} (raw)")
    if result.required_actions:
        print("  Actions  :")
        for action in result.required_actions:
            print(f"    • {action}")
    print()
    return 0


# ---------------------------------------------------------------------------
# transcribe
# ---------------------------------------------------------------------------

def _cmd_transcribe(args: argparse.Namespace) -> int:
    bt = BatchTranscriber(model=args.model)
    try:
        transcript = bt.transcribe(args.audio)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    print(f"\nTranscript ({transcript.model}, {transcript.word_count} words)")
    print("-" * 60)
    print(transcript.text)
    print()

    if args.save:
        out = Path(args.save)
        transcript.save(out)
        print(f"Saved to: {out}")
    return 0


# ---------------------------------------------------------------------------
# lessons
# ---------------------------------------------------------------------------

def _cmd_lessons(args: argparse.Namespace) -> int:
    action = args.lessons_action

    rule_id = None
    if action in ("approve", "reject"):
        try:
            rule_id = int(args.rule_id)
        except (TypeError, ValueError):
            print(f"error: rule ID must be an integer, got {args.rule_id!r}", file=sys.stderr)
            return 2

    db_conn = _make_db()
    store = LessonsStore(db_conn=db_conn)

    if action == "list":
        rules = store.active_rules()
        if not rules:
            print("No active lessons yet.")
            return 0
        print(f"\n{'ID':>4}  Rule")
        print("-" * 70)
        for row in rules:
            print(f"{row['id']:>4}  {row['rule_text']}")
        print()

    elif action == "approve":
        try:
            store.approve(rule_id)
        except (LookupError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"Rule {args.rule_id} approved (status → active).")

    elif action == "reject":
        try:
            store.reject(rule_id)
        except (LookupError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
        print(f"Rule {args.rule_id} rejected.")

    elif action == "diff":
        draft_path = Path(args.draft_file)
        pub_path = Path(args.published_file)
        if not draft_path.exists():
            print(f"error: file not found: {draft_path}", file=sys.stderr)
            return 1
        if not pub_path.exists():
            print(f"error: file not found: {pub_path}", file=sys.stderr)
            return 1

        draft_text = draft_path.read_text(encoding="utf-8")
        pub_text = pub_path.read_text(encoding="utf-8")
        project_id = getattr(args, "project_id", None) or draft_path.stem

        router = _make_router()
        from content_machine.config import load_config
        cfg = load_config()
        differ = LessonsDiffer(router=router, model=cfg.models.scanner)

        rules = differ.extract(draft=draft_text, published=pub_text,
                               project_id=project_id)

        print(f"\nExtracted {len(rules)} rule(s):\n")
        for i, rule in enumerate(rules, 1):
            result = store.propose(rule=rule, project_id=project_id)
            status = f"[id={result.rule_id}]"
            if result.merge_required:
                status += " ⚠ MERGE REQUIRED (cap reached)"
            elif result.is_conflict:
                status += f" ⚠ CONFLICT with rule #{result.conflict_rule_id}"
                print(f"  {i}. {rule}  {status}  — conflict")
                continue
            print(f"  {i}. {rule}  {status}")

        print("\nRun `lessons approve <id>` or `lessons reject <id>` to review pending rules.")

    return 0


# ---------------------------------------------------------------------------
# distribute
# ---------------------------------------------------------------------------

def _cmd_distribute(args: argparse.Namespace) -> int:
    post_path = Path(args.post_file)
    if not post_path.exists():
        print(f"error: file not found: {post_path}", file=sys.stderr)
        return 1

    anchor_text = post_path.read_text(encoding="utf-8")
    slug = args.slug or post_path.stem

    from content_machine.config import load_config
    cfg = load_config()
    router = _make_router()
    engine = DistributionEngine(router=router, model=cfg.models.scanner)

    print(f"\nTransforming anchor post '{slug}' into derivative formats...")
    bundle = engine.generate_all(anchor_text)

    if args.save:
        out_dir = engine.save_bundle(project_slug=slug, bundle=bundle)
        print(f"Saved platform assets to: {out_dir}\n")

    print("=== 1. X (Twitter) Thread ===")
    print(bundle["x_thread"][:300] + ("...\n" if len(bundle["x_thread"]) > 300 else "\n"))
    print("=== 2. Short-Form Video Script ===")
    print(bundle["video_script"][:300] + ("...\n" if len(bundle["video_script"]) > 300 else "\n"))
    print("=== 3. Executive Newsletter Digest ===")
    print(bundle["newsletter"][:300] + ("...\n" if len(bundle["newsletter"]) > 300 else "\n"))

    return 0


# ---------------------------------------------------------------------------
# serve
# ---------------------------------------------------------------------------

def _cmd_doctor(args: argparse.Namespace) -> int:
    """Print setup checks; exit 1 if something needs fixing."""
    from content_machine.diagnostics import checks

    failed = False
    print("Content Machine setup check")
    for label, ok, detail in checks():
        failed |= not ok
        print(f"  [{'ok' if ok else '!!'}] {label}: {detail}")
    if getattr(args, "check_keys", False):
        from content_machine.diagnostics import check_keys

        rows = check_keys()
        print("Live key check (one tiny request per provider):")
        if not rows:
            print("  [!!] no free provider key is set")
            failed = True
        for name, ok, detail in rows:
            failed |= not ok
            print(f"  [{'ok' if ok else '!!'}] {name}: {detail}")
    elif not failed:
        print("Tip: `doctor --check-keys` makes one tiny request per provider to confirm the keys work.")
    print("All set. Start with: python -m content_machine serve" if not failed
          else "Fix the [!!] items above, then run this again.")
    return 1 if failed else 0


def _cmd_serve(args: argparse.Namespace) -> int:
    """Launch the FastAPI backend with uvicorn."""
    import uvicorn
    from content_machine.diagnostics import ai_status, apply_local_defaults, describe_ai

    apply_local_defaults()  # Workflow tab works locally without extra env setup
    status = ai_status()
    print(describe_ai(status))
    if not status["ready"]:
        print("The UI will open, but AI features will fail until a key is set. "
              "Run: python -m content_machine doctor")
    print(f"Content Machine: http://{args.host}:{args.port}")
    uvicorn.run(
        "content_machine.api.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _cmd_humanize(args: argparse.Namespace) -> int:
    path_or_text = getattr(args, "path", None) or getattr(args, "text", "")
    if not path_or_text:
        print("error: text or file path is required", file=sys.stderr)
        return 1

    content = path_or_text
    try:
        p = Path(path_or_text)
        if p.is_file():
            content = p.read_text(encoding="utf-8")
    except Exception:
        pass

    channel_raw = getattr(args, "channel", "general")
    try:
        channel = HumanizeChannel(channel_raw.lower())
    except (ValueError, AttributeError):
        channel = HumanizeChannel.GENERAL

    tone_raw = getattr(args, "tone", "pragmatic_architect")
    try:
        tone = HumanizeTone(tone_raw.lower())
    except (ValueError, AttributeError):
        tone = HumanizeTone.PRAGMATIC_ARCHITECT

    router = _make_router()
    transformer = HumanizeTransformer(router=router)
    result = transformer.transform(
        text=content,
        channel=channel,
        tone=tone,
    )

    print("\n" + "=" * 60)
    print(f"Humanized Output ({result.channel.value} / {result.tone.value})")
    print("=" * 60)
    print(result.humanized_text)
    print("=" * 60)
    print(f"Burstiness Score: {result.burstiness_score:.2f}")
    purged = ", ".join(result.banned_words_purged) if result.banned_words_purged else "None"
    print(f"Purged Words: {purged}")
    print(f"Sentence Count: {result.sentence_count}")
    print()
    return 0



def _cmd_idea_bank(args: argparse.Namespace) -> int:
    action = getattr(args, "idea_bank_action", None)
    if not action:
        print("Usage: python -m content_machine idea-bank <list|add|pack> ...", file=sys.stderr)
        return 1

    connector = IdeaBankConnector(file_path=args.file)
    if action == "list":
        try:
            res = connector.fetch()
        except Exception as e:
            print(f"Error reading Idea Bank: {e}", file=sys.stderr)
            return 1
        if not res.items:
            print("No ideas found in sheet 'IDEAS'.")
            return 0
        print(f"\n{'#':>3}  {'Title':35}  Brainstorm / Notes")
        print("-" * 80)
        for i, it in enumerate(res.items, 1):
            print(f"{i:>3}  {it.title[:35]:35}  {it.body[:40]}")
        print(f"\nTotal ideas: {len(res.items)}\n")
        return 0

    elif action == "add":
        try:
            row = connector.append_idea(title=args.title, brainstorm=getattr(args, "brainstorm", "") or "")
            print(f"Added idea to row {row}: '{args.title}'")
            return 0
        except Exception as e:
            print(f"Error appending idea: {e}", file=sys.stderr)
            return 1

    elif action == "pack":
        try:
            row = connector.append_packaging(
                final_title=args.title,
                brainstorm=getattr(args, "brainstorm", "") or "",
                template_inspiration=getattr(args, "template", "") or "",
                thumbnail_rec=getattr(args, "thumb", "") or "",
            )
            print(f"Added packaging entry to row {row}: '{args.title}'")
            return 0
        except Exception as e:
            print(f"Error appending packaging: {e}", file=sys.stderr)
            return 1

    return 0



def _cmd_imageprompts(args: argparse.Namespace) -> int:
    """Generate per-post §28 image prompts for the Windmill Idea Bank."""
    xlsx_path = Path(args.file)
    if not xlsx_path.exists():
        print(f"error: file not found: {xlsx_path}", file=sys.stderr)
        return 1

    first_row, last_row = 2, None
    rows_spec = getattr(args, "rows", None)
    if rows_spec:
        try:
            if "-" in rows_spec:
                a, b = rows_spec.split("-", 1)
                first_row, last_row = int(a), int(b)
            else:
                first_row = last_row = int(rows_spec)
        except ValueError:
            print(f"error: --rows must be N or N-M, got: {rows_spec}", file=sys.stderr)
            return 1

    try:
        posts = load_posts(xlsx_path, first_row=first_row, last_row=last_row)
    except Exception as e:
        print(f"error reading workbook: {e}", file=sys.stderr)
        return 1
    if not posts:
        print("No posts found in the given row range.")
        return 1

    from content_machine.config import load_config
    cfg = load_config()
    router = _make_router()
    gen = ImagePromptGenerator(
        router=router, model=cfg.models.writer, max_workers=args.max_workers
    )

    print(f"Generating §28 image prompts for {len(posts)} post(s) with {cfg.models.writer}...")
    try:
        results = gen.generate_all(posts)
    except Exception as e:
        print(f"error: generation failed: {e}", file=sys.stderr)
        return 1

    warn_count = sum(1 for r in results if r.warnings)

    if args.dry_run:
        for r in results:
            print("\n" + "=" * 70)
            print(f"Row {r.row} — {r.final_title}")
            if r.warnings:
                print("WARNINGS: " + "; ".join(r.warnings))
            print("=" * 70)
            print(r.text)
        print(f"\nDry run: {len(results)} prompt(s), {warn_count} with warnings. Nothing written.")
        return 0

    connector = IdeaBankConnector(file_path=xlsx_path)
    backup_path = connector.write_image_prompts({r.row: r.text for r in results})
    print(f"Wrote {len(results)} prompt(s) to PACKAGING column F.")
    if backup_path:
        print(f"Backup: {backup_path}")

    if not args.no_export:
        export_path = Path(args.export) if args.export else (
            xlsx_path.parent.parent / "image-prompts" / "all_image_prompts.md"
        )
        export_markdown(results, export_path)
        print(f"Export: {export_path}")

    if warn_count:
        print(f"\n⚠ {warn_count} prompt(s) carry fabrication-review warnings:")
        for r in results:
            for w in r.warnings:
                print(f"  Row {r.row}: {w}")
    return 0


def _cmd_mcp(args) -> int:
    """Serve Content Machine's MCP tools over stdio. Logs go to stderr; stdout is the protocol."""
    from urllib.parse import urlsplit

    host = urlsplit(args.api).hostname or ""
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("error: --api must be the local server (127.0.0.1 or localhost); the API only "
              "trusts loopback requests.", file=sys.stderr)
        return 2
    try:
        import mcp.server.fastmcp  # noqa: F401
        from content_machine.mcp_server import main as serve_mcp
    except ImportError:
        print("error: the MCP server needs the `mcp` package: pip install -r requirements.txt", file=sys.stderr)
        return 1
    serve_mcp(api=args.api)
    return 0


def _cmd_eval(args) -> int:
    """Run the agent eval suite (offline replay by default) or judge calibration."""
    import json as _json
    import subprocess

    if getattr(args, "calibrate", None):
        from content_machine.agent.calibration import calibrate, load_labels, score_with_council
        from content_machine.council.loop import DEFAULT_RUBRIC
        from content_machine.workflow.runtime import _router_and_config

        rows = load_labels(args.calibrate)
        router, cfg = _router_and_config()
        scores = score_with_council([r["text"] for r in rows], cfg, router,
                                    DEFAULT_RUBRIC.read_text(encoding="utf-8"))
        report = calibrate(scores, [r["accepted"] for r in rows])
        print(_json.dumps(report, indent=2))
        return 0

    from content_machine.agent.evals import DEFAULT_CASES, append_history, run_suite

    report = run_suite(args.cases or DEFAULT_CASES, live=args.live)
    for result in report["results"]:
        mark = "PASS" if result["passed"] else "FAIL"
        failed = [c["check"] + (f" ({c['detail']})" if c["detail"] else "")
                  for c in result["checks"] if not c["passed"]]
        print(f"{mark}  {result['id']}" + (f"  -> {'; '.join(failed)}" if failed else ""))
    print(f"\n{report['passed']}/{report['cases']} cases passed ({report['mode']}),"
          f" mean grounded rate {report['mean_grounded_rate']}")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(_json.dumps(report, indent=2), encoding="utf-8")
    if args.record:
        try:
            commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                    text=True, check=False).stdout.strip() or None
        except OSError:
            commit = None
        append_history(report, commit=commit)
    return 0 if report["passed"] == report["cases"] else 1


def _build_parser() -> argparse.ArgumentParser:

    parser = argparse.ArgumentParser(
        prog="content_machine",
        description="Content Machine — AI-augmented content pipeline.",
    )
    sub = parser.add_subparsers(dest="command")

    # oracle
    p_oracle = sub.add_parser("oracle", help="Pull connectors, score ideas.")
    p_oracle.add_argument("--rss", metavar="URL", action="append",
                          help="RSS/Atom feed URL (repeatable).")
    p_oracle.add_argument("--github", metavar="OWNER/REPO", action="append",
                          help="GitHub repo slug (repeatable). Reads GITHUB_PAT from env.")
    p_oracle.add_argument("--linkedin", metavar="PROFILE_OR_FEED", action="append",
                          help="LinkedIn profile slug (e.g. 'jane-founder') or 'feed' (repeatable). Reads LINKEDIN_LI_AT.")
    p_oracle.add_argument("--li-at", metavar="COOKIE",
                          help="LinkedIn li_at session cookie value (or set LINKEDIN_LI_AT env var).")
    p_oracle.add_argument("--all", action="store_true",
                          help="Include rejected ideas in output.")
    p_oracle.add_argument("--no-persist", action="store_true",
                          help="Skip DB persistence (dry-run).")
    p_oracle.add_argument("--from-config", action="store_true",
                          help="Pull from all enabled RSS and LinkedIn proxy feeds configured in config.json.")
    p_oracle.add_argument("--fetch-only", action="store_true",
                          help="Fetch and display raw items without running LLM scoring.")
    p_oracle.add_argument("--limit", type=int, default=None,
                          help="Maximum number of items to score.")
    p_oracle.add_argument("--max-age-days", type=int, default=None,
                          help="Filter out items older than this many days (default: category-aware).")
    p_oracle.add_argument("--max-items-per-feed", type=int, default=25,
                          help="Maximum items to ingest per RSS feed source (default: 25).")
    p_oracle.add_argument("--idea-bank", metavar="XLSX_PATH", action="append",
                          help="Path to Windmill Idea Bank Excel workbook (repeatable). Reads rows from IDEAS sheet.")




    # council
    p_council = sub.add_parser("council", help="Run Writer's Council on a draft.")
    p_council.add_argument("draft", metavar="DRAFT_FILE",
                           help="Path to the draft Markdown file.")
    p_council.add_argument("--spike-id", metavar="ID",
                           help="Associate with an existing spike (default: cli-session).")

    # transcribe
    p_tx = sub.add_parser("transcribe", help="Batch-transcribe audio with faster-whisper.")
    p_tx.add_argument("audio", metavar="AUDIO_FILE",
                      help="Path to audio file (WAV/MP3/M4A).")
    p_tx.add_argument("--model", default="small",
                      choices=["tiny", "base", "small", "medium", "large-v3"],
                      help="Whisper model size (default: small).")
    p_tx.add_argument("--save", metavar="PATH",
                      help="Save transcript to this path as Markdown.")

    # lessons
    p_lessons = sub.add_parser("lessons", help="Manage the governed lessons store.")
    lessons_sub = p_lessons.add_subparsers(dest="lessons_action")

    lessons_sub.add_parser("list", help="List active lessons.")

    p_approve = lessons_sub.add_parser("approve", help="Approve a pending rule.")
    p_approve.add_argument("rule_id", metavar="ID", help="Lesson rule ID.")

    p_reject = lessons_sub.add_parser("reject", help="Reject a pending rule.")
    p_reject.add_argument("rule_id", metavar="ID", help="Lesson rule ID.")

    p_diff = lessons_sub.add_parser("diff",
                                    help="Extract lessons from draft vs published diff.")
    p_diff.add_argument("draft_file", metavar="DRAFT_FILE")
    p_diff.add_argument("published_file", metavar="PUBLISHED_FILE")
    p_diff.add_argument("--project-id", metavar="ID",
                        help="Project slug for provenance (default: draft filename stem).")

    # distribute
    p_dist = sub.add_parser("distribute", help="Transform anchor post into X thread, video script, and newsletter.")
    p_dist.add_argument("post_file", metavar="POST_FILE", help="Path to published anchor post markdown.")
    p_dist.add_argument("--slug", metavar="SLUG", help="Project slug to save output under (default: post file stem).")
    p_dist.add_argument("--no-save", action="store_true", help="Skip saving files to disk.")

    # serve
    p_serve = sub.add_parser("serve", help="Run the FastAPI backend and UI server.")
    p_serve.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    p_serve.add_argument("--port", type=int, default=8080,
                         help="Port to bind (default: 8080, where the Vite dev proxy expects it)")
    p_serve.add_argument("--reload", action="store_true", help="Enable auto-reload for dev.")

    # doctor
    p_doctor = sub.add_parser("doctor", help="Check Python, .env, AI provider keys and the UI build.")
    p_doctor.add_argument("--check-keys", action="store_true",
                          help="Also make one tiny live request per free provider to confirm each key works.")

    p_eval = sub.add_parser("eval", help="Run the agent eval suite (offline replay, or --live).")
    p_eval.add_argument("--live", action="store_true", help="Call the configured AI providers instead of replaying cassettes.")
    p_eval.add_argument("--cases", default=None, help="Directory of case JSON files (default evals/cases).")
    p_eval.add_argument("--out", default=None, help="Write the full JSON report here.")
    p_eval.add_argument("--record", action="store_true", help="Append the score to evals/history.jsonl.")
    p_eval.add_argument("--calibrate", default=None, metavar="LABELS_CSV",
                        help="Calibrate Council judges against your accept/reject labels (live, spends quota).")

    p_mcp = sub.add_parser("mcp", help="Run the MCP server (stdio) so Claude Desktop or another MCP client can drive the agent.")
    p_mcp.add_argument("--api", default="http://127.0.0.1:8080",
                       help="Address of the running local API from `serve` (default: http://127.0.0.1:8080).")

    # humanize
    p_humanize = sub.add_parser("humanize", help="Humanize draft text, stripping AI tells and increasing burstiness.")
    p_humanize.add_argument("path", metavar="PATH_OR_TEXT", help="Draft text or path to markdown file.")
    p_humanize.add_argument("--channel", default="general",
                            choices=["linkedin_post", "x_thread", "video_script", "general"],
                            help="Target channel: linkedin_post, x_thread, video_script, general (default: general).")
    p_humanize.add_argument("--tone", default="pragmatic_architect",
                            choices=["punchy_direct", "pragmatic_architect", "conversational_peer"],
                            help="Target tone: punchy_direct, pragmatic_architect, conversational_peer (default: pragmatic_architect).")

    # idea-bank
    p_ib = sub.add_parser("idea-bank", help="Interact with Prasad Windmill Idea Bank Excel.")
    p_ib.add_argument("file", metavar="XLSX_PATH", help="Path to Windmill Idea Bank Excel workbook.")
    ib_sub = p_ib.add_subparsers(dest="idea_bank_action")

    ib_sub.add_parser("list", help="List all planned ideas from sheet IDEAS.")

    p_ib_add = ib_sub.add_parser("add", help="Append a new idea to sheet IDEAS.")
    p_ib_add.add_argument("--title", required=True, help="Idea title.")
    p_ib_add.add_argument("--brainstorm", default="", help="Brainstorming notes or outline.")

    p_ib_pack = ib_sub.add_parser("pack", help="Append a packaging entry to sheet PACKAGING.")
    p_ib_pack.add_argument("--title", required=True, help="Final packaging title.")
    p_ib_pack.add_argument("--brainstorm", default="", help="Brainstorming context.")
    p_ib_pack.add_argument("--template", default="", help="Title template inspiration.")
    p_ib_pack.add_argument("--thumb", default="", help="Thumbnail recommendation.")

    # imageprompts
    p_img = sub.add_parser("imageprompts",
                           help="Generate per-post §28 image prompts for the Windmill Idea Bank.")
    p_img.add_argument("file", metavar="XLSX_PATH",
                       help="Path to Windmill Idea Bank Excel workbook.")
    p_img.add_argument("--rows", metavar="N-M", default=None,
                       help="Row range in the sheets (default: all rows from 2).")
    p_img.add_argument("--dry-run", action="store_true",
                       help="Print prompts; write nothing to xlsx or disk.")
    p_img.add_argument("--no-export", action="store_true",
                       help="Skip the consolidated markdown export.")
    p_img.add_argument("--export", metavar="PATH", default=None,
                       help="Export markdown path (default: <xlsx>/../image-prompts/all_image_prompts.md).")
    p_img.add_argument("--max-workers", type=int, default=4,
                       help="Parallel LLM calls (default: 4).")

    return parser


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = _build_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    # Resolve save flag for distribute
    if hasattr(args, "no_save"):
        args.save = not args.no_save

    dispatch = {
        "oracle": _cmd_oracle,
        "council": _cmd_council,
        "transcribe": _cmd_transcribe,
        "lessons": _cmd_lessons,
        "distribute": _cmd_distribute,
        "serve": _cmd_serve,
        "doctor": _cmd_doctor,
        "eval": _cmd_eval,
        "mcp": _cmd_mcp,
        "humanize": _cmd_humanize,
        "idea-bank": _cmd_idea_bank,
        "imageprompts": _cmd_imageprompts,
    }

    handler = dispatch.get(args.command)
    if handler is None:
        parser.print_help()
        sys.exit(1)

    sys.exit(handler(args))



if __name__ == "__main__":
    main()
