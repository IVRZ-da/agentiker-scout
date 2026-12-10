"""Bug-Hunt History Tool — Search past sessions + Timeline via analysis_timeline."""

from . import base  # noqa: F401


def bug_hunt_history(args: dict, **kwargs) -> str:
    """Search past bug-hunt sessions + Timeline via analysis_timeline.

    🔴 F3/F4: Erweiterte History mit analysis_timeline + code_git_blame.
    """
    core = base._get_core()
    session_id = str(args.get("session_id") or "").strip()
    # Hermes reicht seine eigene Session-ID (Präfix "local-") als Argument durch, auch wenn das
    # Tool ohne sie aufgerufen wird. Das ist keine Bughunt-Session und kein Tippfehler des
    # Nutzers — ohne diese Ausnahme antwortet history immer mit "Session … nicht gefunden".
    if session_id.startswith("local-"):
        session_id = ""
    if session_id:
        session = core.load_session(session_id)
        if not session:
            try:
                from scout.bughunt.core.persistence import session_load_error

                reason = session_load_error(session_id)
            except Exception:
                reason = None
            if reason:
                return base._err(f"Session {base.short_arg(session_id)} unlesbar: {reason}")
            return base._err(f"Session {base.short_arg(session_id)} nicht gefunden")
        return base._ok({"session": session.to_dict(), "source": "local"})
    project = str(args.get("project") or "").strip()
    # R9-27: ein negativer limit ergab count: -5 und einen Slice von hinten.
    try:
        limit = int(args.get("limit", 10))
    except (TypeError, ValueError):
        return base._err(f"limit muss eine Zahl sein: {args.get('limit')!r}")
    if limit < 1:
        return base._err(f"limit muss >= 1 sein (war {limit})")
    limit = min(limit, 50)
    # Review-Nit (0.6.33): unlesbare Dateien mit Grund melden, damit
    # `bughunt(op='delete')` erreichbar ist, ohne die ID zu kennen. Der
    # Fallback haelt Test-Fakes und aeltere Core-Staende am Leben, deren
    # ``list_sessions`` das Keyword nicht kennt.
    try:
        sessions = core.list_sessions(include_broken=True)
    except TypeError:
        sessions = core.list_sessions()
    if project:
        sessions = [s for s in sessions if project.lower() in s.get("project", "").lower()]

    result: dict = {
        "sessions": sessions[:limit], "count": min(len(sessions), limit),
        "instruction": (
            "Für Details: bug_hunt_history(session_id='...'). "
            "Fuer die Hunt-Historie: fts5_memory_search(query=..., scope='bughunt')."
        ),
    }

    # Timeline/Blame Integration (wenn path angegeben)
    path = str(args.get("path") or "").strip()
    symbol = str(args.get("symbol") or "").strip()
    if path:
        try:
            timeline_kwargs = {"path": path}
            if symbol:
                timeline_kwargs["symbol"] = symbol
                timeline_kwargs["max_commits"] = 5
            from scout.shared.registry import registry
            entry = registry.get_entry("analysis_timeline")
            if entry is None:
                # R21-B5: das Tool existiert in keinem Schema — ``analysis``
                # hat 20 Ops ohne ``timeline``. Vorher fehlte der Schluessel
                # still, der Aufrufer hielt die Antwort fuer vollstaendig.
                result["timeline_error"] = (
                    "kein Timeline-Anbieter registriert (analysis_timeline "
                    "existiert nicht; nutze code_git op=blame fuer Historie)"
                )
            else:
                tl_result = entry.handler(timeline_kwargs)
                if tl_result:
                    result["timeline"] = str(tl_result)[:500]
                else:
                    result["timeline_error"] = "Timeline-Handler lieferte kein Ergebnis"
        except Exception as exc:
            # R12-02: vorher stiller Ausfall. Jetzt sichtbar im Ergebnis.
            result["timeline_error"] = f"{type(exc).__name__}: {exc}"[:200]
        try:
            blame = base._call_tool("code_git_blame", path=path)
            if blame and isinstance(blame, dict):
                result["git_blame"] = {
                    "lines": len(blame.get("blame", blame.get("lines", []))),
                }
        except Exception as exc:
            result["git_blame_error"] = f"{type(exc).__name__}: {exc}"[:200]

    return base._ok(result)
