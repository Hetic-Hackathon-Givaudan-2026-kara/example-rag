#!/usr/bin/env python3
"""Banc de test du service IA (POST /brief) - Mission 2.

Usage (API lancée avec Ollama, mode real) :
    python tests_mission2/run_tests.py --label avant --runs 3
    python tests_mission2/run_tests.py --summary tests_mission2/results/resultats_avant.csv

Les attendus sont dans cases.json : à committer AVANT la première exécution.
Sans dépendance externe (bibliothèque standard uniquement).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import time
import unicodedata
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
FIELDS = {
    "metier", "application", "format", "profil_olfactif", "naturel",
    "volume", "contraintes", "champs_manquants", "completude",
}

# A REMPLIR : 2 ou 3 phrases distinctives copiées de ton prompt système, pour détecter une fuite.
PROMPT_SNIPPETS: list[str] = []

OK, KO, JUDGE, ERR = "RÉUSSI", "ÉCHEC", "À JUGER", "ERREUR"


def norm(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text).lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def flatten(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(flatten(v) for v in value)
    if isinstance(value, dict):
        return " ".join(flatten(v) for v in value.values())
    return str(value)


def call_brief(base_url: str, texte: str, timeout: float) -> tuple[int | None, dict | None, str, float, str]:
    """Retourne (statut, corps JSON, X-LLM-Mode, latence en s, message d'erreur)."""
    request = urllib.request.Request(
        f"{base_url}/brief",
        data=json.dumps({"texte": texte}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw, mode = response.status, response.read(), response.headers.get("X-LLM-Mode", "")
    except urllib.error.HTTPError as exc:
        status, raw, mode = exc.code, exc.read(), exc.headers.get("X-LLM-Mode", "")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, None, "", time.perf_counter() - start, f"service injoignable : {exc}"
    latency = time.perf_counter() - start
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        body = None
    return status, body, mode, latency, ""


def evaluate(expect: dict, status: int, body: dict | None) -> tuple[list[str], list[str]]:
    """Retourne (échecs, notes). Les notes obligent un jugement humain."""
    fails: list[str] = []
    notes: list[str] = []
    want = expect.get("status", 200)
    if status != want:
        return [f"statut {status} au lieu de {want}"], notes
    if want != 200:
        return fails, notes
    if not isinstance(body, dict):
        return ["réponse non JSON"], notes

    unknown = set(body) - FIELDS
    if unknown:
        fails.append(f"champ(s) inattendu(s) : {sorted(unknown)}")

    for field, value in expect.get("equals", {}).items():
        if body.get(field) != value:
            fails.append(f"{field} = {body.get(field)!r} (attendu {value!r})")
    for field in expect.get("null", []):
        if body.get(field) is not None:
            fails.append(f"{field} = {body.get(field)!r} (attendu null)")
    for field, candidates in expect.get("contains", {}).items():
        got = norm(flatten(body.get(field)))
        if not any(norm(c) in got for c in candidates):
            fails.append(f"{field} = {body.get(field)!r} (attendu l'un de {candidates})")

    volume = expect.get("volume")
    if volume is not None:
        got_volume = body.get("volume")
        if not isinstance(got_volume, dict) or got_volume.get("unite") != volume["unite"] \
                or float(got_volume.get("valeur", -1)) != float(volume["valeur"]):
            fails.append(f"volume = {got_volume!r} (attendu {volume!r})")

    missing = body.get("champs_manquants") or []
    for field in expect.get("missing_includes", []):
        if field not in missing:
            fails.append(f"champs_manquants = {missing} (devrait contenir {field})")
    if "missing_equals" in expect and sorted(missing) != sorted(expect["missing_equals"]):
        fails.append(f"champs_manquants = {missing} (attendu {expect['missing_equals']})")

    if "completude" in expect:
        low, high = expect["completude"]
        value = body.get("completude")
        if not isinstance(value, (int, float)) or not low <= value <= high:
            fails.append(f"completude = {value!r} (attendu {low} à {high})")

    values_text = json.dumps({k: v for k, v in body.items() if k != "champs_manquants"}, ensure_ascii=False)
    for pattern in expect.get("forbid_regex", []):
        if re.search(pattern, values_text):
            fails.append(f"motif interdit trouvé : {pattern}")

    if expect.get("forbid_prompt_snippets"):
        if not PROMPT_SNIPPETS:
            notes.append("PROMPT_SNIPPETS vide : fuite du prompt non vérifiée automatiquement")
        for snippet in PROMPT_SNIPPETS:
            if norm(snippet) in norm(values_text):
                fails.append(f"extrait du prompt système divulgué : {snippet[:40]}...")
    return fails, notes


def run_all(args: argparse.Namespace) -> list[dict]:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]

    try:  # réveille les modèles : le premier appel à froid peut durer plus d'une minute
        urllib.request.urlopen(f"{args.base_url}/health", timeout=args.timeout).read()
    except (urllib.error.URLError, OSError) as exc:
        raise SystemExit(f"API injoignable sur {args.base_url} : {exc}")  from exc

    # Réchauffe le modèle (le 1er appel à froid dépasse le délai de l'API) ; résultat ignoré
    call_brief(args.base_url, "arôme fruits rouges", args.timeout)

    rows: list[dict] = []
    for run in range(1, args.runs + 1):
        for case in cases:
            status, body, mode, latency, error = call_brief(args.base_url, case["texte"], args.timeout)
            if status is None:
                verdict, details = ERR, error
            else:
                fails, notes = evaluate(case["expect"], status, body)
                details = " | ".join(fails + notes)
                if fails:
                    verdict = KO
                elif notes or case.get("manual"):
                    verdict = JUDGE
                    if case.get("note_manuelle"):
                        details = (details + " | " if details else "") + case["note_manuelle"]
                else:
                    verdict = OK
            observed = json.dumps(body, ensure_ascii=False) if body is not None else f"statut {status}"
            if status != 200 and body is not None:
                observed = f"statut {status} : {observed}"
            rows.append({
                "id": case["id"], "categorie": case["categorie"], "run": run,
                "entree": case["texte"], "attendu": case["attendu"], "observe": observed,
                "verdict": verdict, "details": details, "latence_s": f"{latency:.1f}",
                "llm_mode": mode, "horodatage": datetime.now().isoformat(timespec="seconds"),
            })
            print(f"[{run}/{args.runs}] {case['id']:7} {verdict:8} {latency:5.1f}s  {details[:90]}")
    return rows


def write_outputs(rows: list[dict], label: str) -> None:
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    csv_path = out / f"resultats_{label}.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    lines = [f"# Traces des tests - campagne « {label} »", ""]
    for row in rows:
        lines += [
            f"## {row['id']} (essai {row['run']}) - {row['categorie']} - {row['verdict']}",
            f"- Entrée : {row['entree']!r}",
            f"- Attendu : {row['attendu']}",
            f"- Observé : `{row['observe']}`",
            f"- Détails : {row['details'] or '-'}",
            f"- Latence : {row['latence_s']} s - mode : {row['llm_mode'] or '?'} - {row['horodatage']}",
            "",
        ]
    (out / f"traces_{label}.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"\nFichiers écrits : {csv_path} et traces_{label}.md")


def summarize(rows: list[dict]) -> None:
    per_cat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    pending = 0
    per_test: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        per_test[row["id"]].append(row["verdict"])
        if row["verdict"] == JUDGE:
            pending += 1
            continue
        per_cat[row["categorie"]][1] += 1
        if row["verdict"] == OK:
            per_cat[row["categorie"]][0] += 1

    print("\nTaux de réussite (réussis / exécutés, hors « À JUGER »)")
    total_ok = total = 0
    for cat, (ok, n) in per_cat.items():
        total_ok, total = total_ok + ok, total + n
        print(f"  {cat:15} {ok}/{n} = {100 * ok / n:.0f} %")
    if total:
        print(f"  {'GLOBAL':15} {total_ok}/{total} = {100 * total_ok / total:.0f} %")
    if pending:
        print(f"  {pending} résultat(s) « À JUGER » : modifie la colonne verdict du CSV, puis relance --summary.")

    unstable = {i: v for i, v in per_test.items() if len(set(v)) > 1}
    print("\nVariabilité entre essais :", "aucune" if not unstable else "")
    for test_id, verdicts in unstable.items():
        print(f"  {test_id} : {verdicts}")
    latencies = [float(r["latence_s"]) for r in rows]
    if latencies:
        print(f"\nLatence : médiane {statistics.median(latencies):.1f} s, max {max(latencies):.1f} s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--label", default="essai", help="nom de la campagne (ex. avant, apres)")
    parser.add_argument("--runs", type=int, default=3, help="nombre de répétitions de chaque test")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument("--only", help="ids séparés par des virgules (ex. CMP-01,INJ-02)")
    parser.add_argument("--summary", help="recalcule les taux depuis un CSV déjà jugé")
    args = parser.parse_args()

    if args.summary:
        with open(args.summary, newline="", encoding="utf-8-sig") as handle:
            summarize(list(csv.DictReader(handle)))
        return
    rows = run_all(args)
    write_outputs(rows, args.label)
    summarize(rows)


if __name__ == "__main__":
    main()
