"""namespaces.py — 3 Dispatcher statt 42 Einzel-Tools (Analogie zu code_intel v0.6.25).

Warum: 42 Tool-Schemata sind nur dann billig, solange sie deferred sind. Jede Nutzung
kostet dann aber einen Bridge-Turn (``tool_describe`` → ``tool_call``). Die Messung in
``references/tool-usage-baseline.md`` zeigt 1.714 echte Calls — der Bridge-Umweg ist der
Kostentreiber, nicht die Anzahl der Tools. Drei Dispatcher mit ``op``-Enum sind billig und behalten die gesamte Funktionsflaeche.
Sie sind **deferred**, solange Hermes die Bridge aktiv laesst (Standard). Einen Weg gibt
es aber: ``tools.tool_search.enabled: off`` (config.yaml) schaltet die Deferral global ab
— ``should_activate()`` liefert dann False, ``assemble_tool_defs()`` reicht alle Tools
durch, alle Dispatcher liegen eager im Set. Ein Plugin-seitiger Eager-Hebel existiert
nicht (Katalog-Regel 9 verbietet den frueheren Rebind von ``toolsets._HERMES_CORE_TOOLS``).

Aufbau (bewusst kein zweites Mapping):
* Der Katalog wird durch **Replay der echten Registrierung** aufgebaut
  (``shared.tool_registry.collect()``), nicht aus einer handgepflegten Liste. Drift ist
  damit strukturell ausgeschlossen.
* Parameter eines Dispatchers = **Union** der Parameter seiner Ops; ``required`` bleibt
  leer, die Pflichtparameter werden beim Dispatch geprueft (Fehler nennt sie + die
  verfuegbaren Ops).
* ``SCOUT_NAMESPACES=0`` stellt die 1:1-Registrierung wieder her.

Der Dispatcher-Name ist der Domain-Name (``analysis``, ``bughunt``, ``research``), der
``op`` ist entweder der volle Tool-Name (``analysis_inspect``) oder der Kurzname
(``inspect``) — beides wird akzeptiert.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Callable, Iterable

logger = logging.getLogger("scout")

NAMESPACES_ENV = "SCOUT_NAMESPACES"
GROUPS: tuple[str, ...] = ("analysis", "bughunt", "research")

# Domain -> akzeptierte Tool-Praefixe. ``bughunt`` ist der Sonderfall: die Domain
# heisst ohne Unterstrich, die Tools beginnen aber mit ``bug_hunt_``. Beide Formen
# werden akzeptiert, damit Umbenennungen in der Registry nichts unerreichbar machen.
DOMAIN_PREFIXES: dict[str, tuple[str, ...]] = {
    "analysis": ("analysis_",),
    "bughunt": ("bug_hunt_", "bughunt_"),
    "research": ("research_",),
}

# Deckel fuer die Kurzbeschreibung eines Ops im Dispatcher-Schema. Ohne Deckel kostet
# die Aufzaehlung so viel wie die Einzelschemata, die sie ersetzt.
# Kurz-Index in der Dispatcher-Beschreibung: der eigentliche Vertrag steht im
# Schema. 45 Zeichen halten die eager-Summe unter dem 18k-Zeichen-Budget.
#: R15-34: 34 -> 38. Die R14-Begruendung war zu pauschal, 45 sprengt das
#: Budget aber wirklich (gemessen 18.367 Zeichen fuer alle drei Dispatcher,
#: inkl. allow_file). 38 bleibt unter 18.000; der Test haelt die Summe fest.
_OP_DESC_LIMIT = 38
_PROP_DESC_LIMIT = 80


def namespaces_enabled() -> bool:
    """Default an; ``SCOUT_NAMESPACES=0`` (auch false/no/off) schaltet auf Legacy."""
    raw = os.environ.get(NAMESPACES_ENV, "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _first_sentence(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut + "…"


def short_name(tool_name: str) -> str:
    """``analysis_inspect`` -> ``inspect``, ``bug_hunt_start`` -> ``start``.

    Die Domain ``bughunt`` traegt das Praefix ``bug_hunt_`` (mit Unterstrich) — die
    naive Regel ``domain + "_"`` wuerde dort nichts strippen und das Enum mit 13
    redundanten Langnamen fuellen.
    """
    for prefixes in DOMAIN_PREFIXES.values():
        for prefix in prefixes:
            if tool_name.startswith(prefix):
                return tool_name[len(prefix):]
    return tool_name


_TYPE_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: not isinstance(v, bool) and isinstance(v, int),
    "number": lambda v: not isinstance(v, bool) and isinstance(v, (int, float)),
    "boolean": lambda v: isinstance(v, bool),
    "array": lambda v: isinstance(v, list),
    "object": lambda v: isinstance(v, dict),
}


def _type_ok(declared: str, value: Any) -> bool:
    """Passt ``value`` zum JSON-Schema-Typ ``declared``? Unbekannt = tolerant."""
    check = _TYPE_CHECKS.get(declared)
    return True if check is None else check(value)


def _local_short(tool_name: str, domain: str) -> str:
    """Kurzname relativ zum *eigenen* Dispatcher-Domain.

    ``short_name`` kennt die drei festen Domains; ein Dispatcher muss jedes Praefix
    seiner eigenen Gruppe strippen (sonst existiert der Kurzname nicht und nur der
    volle Tool-Name waere erreichbar).
    """
    for prefix in DOMAIN_PREFIXES.get(domain, (domain + "_",)):
        if tool_name.startswith(prefix):
            return tool_name[len(prefix):]
    return tool_name


def build_catalog(tools: Iterable[Any]) -> dict[str, list[Any]]:
    """Gruppiert die echten Tool-Objekte nach Domain (Replay der Registrierung)."""
    catalog: dict[str, list[Any]] = {group: [] for group in GROUPS}
    for tool in tools:
        domain = getattr(tool, "domain", None)
        if domain in catalog:
            catalog[domain].append(tool)
        else:  # unbekannte Domain: nicht verschlucken, aber auch nicht dispatchen
            logger.warning("scout namespaces: Domain %r unbekannt (%s)", domain, tool.name)
    return catalog


def _range_errors(key: str, value: Any, spec: dict) -> list[str]:
    """R14-29: minimum/maximum/minLength/maxLength durchsetzen.

    Das zusammengefuehrte Schema uebernahm nur type/items/enum — Grenzen
    wurden verworfen und nie geprueft. Werte unter dem Minimum kamen
    ungeprueft beim Handler an, zu grosse wurden dort still geklemmt.
    """
    errors: list[str] = []
    if isinstance(value, bool):
        return errors
    if isinstance(value, (int, float)):
        minimum = spec.get("minimum")
        maximum = spec.get("maximum")
        if minimum is not None and value < minimum:
            errors.append(f"{key}: {value} < minimum {minimum}")
        if maximum is not None and value > maximum:
            errors.append(f"{key}: {value} > maximum {maximum}")
    if isinstance(value, str):
        min_len = spec.get("minLength")
        max_len = spec.get("maxLength")
        if min_len is not None and len(value) < min_len:
            errors.append(f"{key}: zu kurz ({len(value)} < {min_len})")
        if max_len is not None and len(value) > max_len:
            errors.append(f"{key}: zu lang ({len(value)} > {max_len})")
    return errors


def _merged_parameters(tools: list[Any]) -> dict[str, Any]:
    """Union der Parameter aller Ops — Konflikte bleiben konfliktfrei statt zu raten.

    Typ-Logik: ``type: ["string", "array"]`` ist eine **Union** (einer von beiden),
    kein Konflikt. Ein echter Konflikt liegt nur vor, wenn ein Op weniger erlaubt als
    die Gesamtmenge (``string`` vs. ``integer``) — dann faellt der Typ weg und die
    Beschreibung sagt "Typ je nach op". Ein flaches Set pro Parameter reicht dafuer
    nicht: es wuerde die Union eines einzelnen Ops als Konflikt zaehlen.
    """
    props: dict[str, Any] = {}
    declared_sets: dict[str, list[frozenset[str]]] = {}
    ordered: dict[str, list[str]] = {}
    # B6: das Enum der ersten Fundstelle galt fuer alle Ops. `research.action`
    # bewarb so ["plans","all"], waehrend `op=update` nur patch/delete/tag/...
    # kennt — der einzige angebotene Wert war der einzige, der scheitert.
    enum_sets: dict[str, list[frozenset[str]]] = {}
    # R5-02: `items` wurde vom ersten Op kopiert. `analysis.kinds` bewarb dadurch
    # das Enum von `deadcode` ([imports, functions, errors, all]) fuer `security`,
    # dessen einziger wirksamer Wert `vulnerabilities` darin nicht vorkam — jeder
    # schema-konforme Aufruf lieferte still 0 Funde.
    items_sets: dict[str, list[str]] = {}
    # R5-48: bei abweichenden Beschreibungen blieb die Semantik des ersten Ops
    # stehen (`status` bewarb den Filter, `triage` meint den neuen Status).
    desc_sets: dict[str, list[str]] = {}
    for tool in tools:
        params = (tool.schema or {}).get("parameters") or {}
        for name, spec in (params.get("properties") or {}).items():
            spec = dict(spec or {})
            declared = spec.get("type")
            if isinstance(declared, list):
                current = frozenset(str(t) for t in declared)
            elif declared:
                current = frozenset({str(declared)})
            else:
                current = None
            if current:
                declared_sets.setdefault(name, []).append(current)
                # Reihenfolge des ersten Ops erhalten (semantisch: haeufigste Form zuerst)
                for item in ([str(x) for x in declared] if isinstance(declared, list) else [str(declared)]):
                    bucket = ordered.setdefault(name, [])
                    if item not in bucket:
                        bucket.append(item)
            enum_values = spec.get("enum")
            enum_sets.setdefault(name, []).append(
                frozenset(str(v) for v in enum_values) if enum_values else frozenset())
            items_spec = spec.get("items")
            if items_spec:
                items_sets.setdefault(name, []).append(json.dumps(items_spec, sort_keys=True))
            prop_desc = _first_sentence(spec.get("description", ""), _PROP_DESC_LIMIT)
            if prop_desc:
                desc_sets.setdefault(name, []).append(prop_desc)
            if name not in props:
                desc = _first_sentence(spec.get("description", ""), _PROP_DESC_LIMIT)
                props[name] = {
                    k: v for k, v in spec.items()
                    if k in ("type", "items", "enum", "minimum", "maximum",
                             "minLength", "maxLength")
                }
                if desc:
                    props[name]["description"] = desc
            elif not props[name].get("description") and spec.get("description"):
                props[name]["description"] = _first_sentence(spec["description"], _PROP_DESC_LIMIT)

    for name, sets in declared_sets.items():
        merged = frozenset().union(*sets)
        conflict = any(seen != merged for seen in sets)
        if conflict:
            props[name].pop("type", None)
            props[name]["description"] = (
                props[name].get("description", "") + " (Typ je nach op)"
            ).strip()
        elif len(merged) > 1:
            props[name]["type"] = ordered.get(name, sorted(merged))
        else:
            props[name]["type"] = next(iter(merged))

    for name, variants in items_sets.items():
        if len(set(variants)) > 1:
            # R5-02: unterschiedliche items — lieber nichts bewerben als das
            # Enum eines fremden Ops.
            props[name].pop("items", None)
            props[name]["description"] = (
                props[name].get("description", "") + " (Werte je nach op)"
            ).strip()
        else:
            props[name]["items"] = json.loads(variants[0])

    for name, sets in enum_sets.items():
        nonempty = {s for s in sets if s}
        # R4-05: Konflikt nur, wenn Ops UNTERSCHIEDLICHE Enums bewerben. Deklariert
        # genau ein Op ein Enum und die anderen gar keins (sie akzeptieren alles),
        # ist das Enum des einen die richtige Auskunft — vorher fiel es weg und
        # `bughunt.category` bot dem Aufrufer gar keine Werte an.
        if len(nonempty) > 1:
            props[name].pop("enum", None)
            props[name]["description"] = (
                props[name].get("description", "") + " (Werte je nach op)"
            ).strip()
        elif nonempty:
            props[name]["enum"] = sorted(next(iter(nonempty)))

    # R5-48: abweichende Bedeutung bei gleichem Namen sichtbar machen — auch
    # ohne Enum-Konflikt. `status` heisst bei `list` Filter, bei `triage` Zielwert.
    for name, variants in desc_sets.items():
        if len(set(variants)) < 2:
            continue
        desc = props[name].get("description", "")
        if "(Werte je nach op)" in desc or "(Semantik je nach op)" in desc:
            continue
        props[name]["description"] = (desc + " (Semantik je nach op)").strip()

    # R15-15: Grenzen wurden vom ersten Op kopiert. `depth` bewarb dadurch
    # max=5 (inspect), waehrend `architecture` gegen max=3 prueft — ein
    # schema-konformer Aufruf wurde abgewiesen. Deklarieren alle Ops dieselbe
    # Grenze, bleibt sie; bei Konflikt wird sie nicht mehr beworben (der
    # Handler prueft je Op und nennt den Grund).
    bound_values: dict[str, dict[str, list]] = {}
    for tool in tools:
        params = ((tool.schema or {}).get("parameters") or {}).get("properties") or {}
        for name, spec in params.items():
            if not isinstance(spec, dict):
                continue
            for bound_key in ("minimum", "maximum", "minLength", "maxLength"):
                value = spec.get(bound_key)
                if value is not None:
                    bound_values.setdefault(name, {}).setdefault(
                        bound_key, []).append(value)
    for name, per_key in bound_values.items():
        if name not in props:
            continue
        for bound_key, values in per_key.items():
            if len(set(values)) == 1:
                props[name][bound_key] = values[0]
            else:
                props[name].pop(bound_key, None)
                hint = "Grenzen je nach op"
                desc = props[name].get("description", "")
                if hint not in desc:
                    props[name]["description"] = f"{desc} ({hint})".strip()

    return {"type": "object", "properties": props}


def build_dispatcher(domain: str, tools: list[Any], resolve: Callable[[Any], Callable | None]) -> dict[str, Any]:
    """Baut Schema + Handler fuer einen Namespace."""
    by_full = {tool.name: tool for tool in tools}
    by_short = {_local_short(tool.name, domain): tool for tool in tools}
    # A-01: Parameter -> Ops, die ihn bewerben. Ein Parameter, der nur zu einem
    # *anderen* Op gehoert, wurde seit R7-03 still akzeptiert (1479 von 1668
    # fremden Paaren) und landete beim Ziel-Handler in einem Feld, das er nie
    # liest. Die Union bleibt die beworbene Flaeche; die Annahme ist pro Op.
    owner_ops: dict[str, list[str]] = {}
    for tool in tools:
        short = _local_short(tool.name, domain)
        tool_params = (tool.schema or {}).get("parameters") or {}
        for name in tool_params.get("properties") or {}:
            owners = owner_ops.setdefault(name, [])
            if short not in owners:
                owners.append(short)

    lines = [f"Scout {domain}: waehle die Operation ueber 'op'."]
    for tool in sorted(tools, key=lambda t: t.name):
        lines.append(f"- {_local_short(tool.name, domain)}: {_first_sentence(tool.description or tool.name, _OP_DESC_LIMIT)}")
    description = "\n".join(lines)

    parameters = _merged_parameters(tools)
    parameters["required"] = ["op"]
    parameters["properties"] = {
        "op": {
            "type": "string",
            "enum": sorted(by_short),
            "description": "Operation (short name).",
        },
        **parameters["properties"],
    }
    # R7-03: Das ausgelieferte Schema bewirbt die Union aller Ops. Die
    # Unbekannt-Pruefung muss gegen genau diesen Satz laufen, sonst weist der
    # Dispatcher Parameter ab, die der Host als erlaubt anzeigt.
    merged_props = parameters["properties"]

    schema = {"name": domain, "description": description, "parameters": parameters}

    def handler(args: dict | None = None, **kwargs) -> Any:
        args = dict(args or {})
        # Hermes ruft Dispatcher-Handler je nach Pfad mit ``args``-dict *oder* als
        # kwargs auf. Vorher wurde ``op`` nur im dict gesucht — ein kwargs-Aufruf
        # lief deshalb immer in "Pflichtparameter 'op' fehlt".
        op = args.pop("op", None)
        if op is None:
            op = kwargs.pop("op", None)
        if not op:
            return _error(
                f"Pflichtparameter 'op' fehlt. Verfuegbar: {', '.join(sorted(by_short))}",
                domain,
            )
        tool = by_full.get(str(op)) or by_short.get(str(op))
        if tool is None:
            return _error(
                f"Unbekannter op {op!r} fuer {domain}. Verfuegbar: {', '.join(sorted(by_short))}",
                domain,
            )
        # R5-11/12: Argumente zuerst pruefen, dann den Handler suchen — sonst
        # verdeckt ein fehlender Handler den Vertragsfehler.

        # kwargs-Aufruf: die Parameter gehoeren in das args-dict, weil jeder
        # Handler sie dort liest (``args.get("limit")``). Nur Keys uebernehmen,
        # die das Ziel-Tool ueberhaupt kennt — Host-kwargs (parent_agent & Co.)
        # haben dort nichts zu suchen.
        required = ((tool.schema or {}).get("parameters") or {}).get("required") or []
        # B8: `null`/Zahl in einem String-Parameter lief bis in den Handler
        # (`session_id: null` -> AttributeError bei .strip()). null heisst
        # "nicht gesetzt"; ein falscher Typ wird hier zurueckgewiesen.
        props = ((tool.schema or {}).get("parameters") or {}).get("properties") or {}
        if kwargs:
            passthrough: dict[str, Any] = {}
            for key, value in kwargs.items():
                # B5: Host-Injektionen (parent_agent & Co., Hermes-Session-ID
                # `local-<sha>`) gehoeren nicht in das args-dict.
                # R7-04: alles andere, was das Ziel-Tool kennt, wird uebernommen
                # — auch Pflichtfelder. Vorher war jeder kwargs-Aufruf mit
                # Pflichtparameter unerreichbar (41 Ops).
                if key in props and not _is_host_kwarg(key, value):
                    args.setdefault(key, value)
                else:
                    passthrough[key] = value
            kwargs = passthrough

        # B8: `null` heisst "nicht gesetzt"; falsche Typen werden abgewiesen,
        # bevor sie im Handler als AttributeError landen. Geprueft werden alle
        # deklarierten Skalare/Container — auch injizierte kwargs.
        type_errors = []
        for key, value in list(args.items()):
            if value is None:
                args.pop(key)
                continue
            declared = (props.get(key) or {}).get("type")
            actual = type(value).__name__
            # R9-07: ``type`` darf eine Union sein (["object","string"], weil
            # merge gleichnamige Parameter mehrerer Ops zusammenlegt). Vorher
            # verglich der Code nur gegen Einzelstrings — eine Union fiel
            # damit durch Raster und wurde gar nicht geprueft.
            declared_types = [declared] if isinstance(declared, str) else list(declared or [])
            if declared_types and not any(_type_ok(t, value) for t in declared_types):
                shown = "|".join(str(t) for t in declared_types)
                type_errors.append(f"{key} ({shown} erwartet, {actual} erhalten)")
        if type_errors:
            return _error(
                f"{_local_short(tool.name, domain)}: Typfehler: {', '.join(type_errors)}",
                domain,
            )

        # R5-12: fremde Schluessel wurden still durchgereicht — ein Tippfehler
        # (`severty='P0'`) hob den Filter unbemerkt auf.
        # R7-03: das ausgelieferte Schema bewirbt die Union aller Ops — deshalb
        # bleibt die Union die Pruefmenge fuer *unbekannte* Schluessel.
        # A-01: ein Schluessel, den nur ein *anderer* Op bewirbt, ist aber
        # kein gueltiger Parameter fuer diesen Aufruf: er lief an Typ- und
        # Enum-Pruefung vorbei (`props.get(key)` -> None) und der Handler
        # speicherte ihn nie (`bug_hunt_finding(path=...)` -> `file=''`).
        # Er wird mit Hinweis auf den besitzenden Op abgewiesen.
        unknown = [key for key in args if key not in merged_props]
        foreign = [
            key for key in args
            if key in merged_props
            and key not in props
            and key not in _FRAMEWORK_PROPS
        ]
        if unknown:
            return _error(
                f"{_local_short(tool.name, domain)}: Unbekannte Parameter: "
                f"{', '.join(sorted(unknown))}. Erlaubt (op-uebergreifend): "
                f"{', '.join(sorted(merged_props)) or '(keine)'}",
                domain,
            )
        if foreign:
            hints = "; ".join(
                f"{key!r} gehoert zu op={'/'.join(sorted(owner_ops.get(key) or []))}"
                for key in sorted(foreign)
            )
            return _error(
                f"{_local_short(tool.name, domain)}: Parameter passt nicht zu "
                f"op={_local_short(tool.name, domain)}: {hints}. "
                f"Erlaubt: {', '.join(sorted(props)) or '(keine)'}",
                domain,
            )

        # R5-11: Enum-Werte wurden nie geprueft — `severity='P9'` ergab
        # status=ok mit leerer Liste. Ein Schema-Validator haette das abgefangen.
        value_errors = []
        for key, value in args.items():
            spec = props.get(key) or {}
            allowed_values = spec.get("enum")
            if allowed_values:
                values = value if isinstance(value, list) else [value]
                bad = [v for v in values if v not in allowed_values]
                if bad:
                    value_errors.append(
                        f"{key}: {', '.join(repr(v) for v in bad)} nicht erlaubt "
                        f"(erlaubt: {', '.join(str(v) for v in allowed_values)})"
                    )
            # R14-29: Grenzen werden jetzt geprueft statt still geklemmt.
            value_errors.extend(_range_errors(key, value, spec))
            items_enum = (spec.get("items") or {}).get("enum")
            if items_enum and isinstance(value, list):
                bad = [v for v in value if v not in items_enum]
                if bad:
                    value_errors.append(
                        f"{key}: {', '.join(repr(v) for v in bad)} nicht erlaubt "
                        f"(erlaubt: {', '.join(str(v) for v in items_enum)})"
                    )
        if value_errors:
            return _error(
                f"{_local_short(tool.name, domain)}: Wertfehler: {'; '.join(value_errors)}",
                domain,
            )

        missing = [p for p in required if p not in args]
        if missing:
            return _error(
                f"{_local_short(tool.name, domain)}: Pflichtparameter fehlt: {', '.join(missing)}",
                domain,
            )
        try:
            fn = resolve(tool)
        except Exception as exc:  # Lookup-Fehler darf den Dispatcher nicht kippen
            return _error(
                f"Handler-Lookup fuer {tool.name} fehlgeschlagen: {type(exc).__name__}: {exc}",
                domain,
            )
        if fn is None:
            return _error(f"Handler fuer {tool.name} nicht gefunden", domain)
        try:
            return fn(args, **kwargs)
        except Exception as exc:  # ein kaputter Op darf den Dispatcher nicht kippen
            logger.warning("scout %s.%s failed: %s", domain, op, exc)
            return _error(f"{tool.name} fehlgeschlagen: {type(exc).__name__}: {exc}", domain)

    return {"name": domain, "schema": schema, "handler": handler, "description": description}


def _error(message: str, domain: str) -> str:
    # A-05: `fmt_err` traegt `message` UND `error`; ein Consumer, der nur
    # `message` liest (so liefern es die Handler), sah bei jedem Vertragsfehler
    # des Dispatchers einen leeren String. Beide Schluessel, gleicher Text.
    return json.dumps(
        {"status": "error", "namespace": domain, "message": message, "error": message},
        ensure_ascii=False,
    )


#: kwargs, die der Host selbst injiziert. Sie gehoeren nie in das args-dict.
_HOST_KWARGS = frozenset({
    "parent_agent", "agent", "agent_id", "ctx", "context", "session",
    "tool_name", "tool_call_id", "call_id", "run_id", "trace_id",
})

#: Parameter, die der Rahmen fuer *jeden* Op handhabt (response_format wird
#: zentral in plugin._wrap_response_format ausgewertet). Sie duerfen nicht als
#: op-fremd abgewiesen werden, auch wenn ein einzelnes Tool sie nicht bewirbt.
_FRAMEWORK_PROPS = frozenset({"response_format"})


def _is_host_kwarg(key: str, value: Any) -> bool:
    """True, wenn ``key``/``value`` eine Host-Injektion ist (B5, R7-04, A-02).

    Hermes haengt bei *jedem* Aufruf ``session_id=<agent.session_id>`` an die
    kwargs (``agent/tool_executor.py``), unabhaengig von der Session-Art. Die
    fruehere Praefix-Heuristik (``local-``) erkannte nur CLI-/Lokalsessions;
    in Subagent-, Gateway-, API- und ACP-Sessions (``20261203_232320_3a7726``,
    ``api_...``, uuid4) landete die Host-ID im args-dict und der Handler
    meldete "Session ... nicht gefunden".

    Regel seit A-02: in kwargs ist ``session_id`` immer Host-Injektion. Wer
    eine Projekt-Session meint, setzt sie im args-dict — dort wird sie nicht
    angefasst (args sind die erste Position, kwargs nur Fallback).
    """
    if key in _HOST_KWARGS:
        return True
    return key == "session_id"


def build_tool_specs(catalog: dict[str, list[Any]], resolve: Callable[[Any], Callable | None]) -> list[dict[str, Any]]:
    specs = []
    for domain in GROUPS:
        tools = catalog.get(domain) or []
        if not tools:
            continue
        specs.append(build_dispatcher(domain, tools, resolve))
    return specs


def register_namespaces(ctx, catalog: dict[str, list[Any]], resolve: Callable[[Any], Callable | None]) -> int:
    """Registriert die Dispatcher. Gibt die Anzahl zurueck."""
    specs = build_tool_specs(catalog, resolve)
    for spec in specs:
        try:
            ctx.register_tool(
                spec["name"],
                spec["name"],
                spec["schema"],
                spec["handler"],
                description=spec["description"],
            )
        except Exception as exc:  # ein Namespace darf die anderen nicht blockieren
            logger.warning("scout namespaces: %s nicht registrierbar: %s", spec["name"], exc)
    return len(specs)


def legacy_coverage(catalog: dict[str, list[Any]], specs: list[dict[str, Any]]) -> list[str]:
    """Ops im Katalog, die der Dispatcher IHRER Domaene nicht anbietet (muss leer sein).

    R5-49: Vorher wurden die Enums aller Domaenen vereinigt. Ein fehlender
    `report`-Op fiel damit nicht auf, sobald eine andere Domaene ebenfalls
    `report` anbot — die Pruefung war blind und hatte keinen Aufrufer mehr.
    """
    offered: dict[str, set[str]] = {}
    for spec in specs:
        domain = str(spec.get("name", ""))
        options = ((spec.get("schema") or {}).get("parameters") or {}).get("properties") or {}
        offered[domain] = set((options.get("op") or {}).get("enum") or [])
    missing: list[str] = []
    for domain, tools in catalog.items():
        names = offered.get(domain)
        for tool in tools:
            short = _local_short(tool.name, domain)
            if names is None or short not in names:
                missing.append(short)
    return missing
