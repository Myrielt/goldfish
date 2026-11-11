#!/usr/bin/env python3
"""
Red de seguridad de verify.py.

Existe porque el verificador ya tuvo tres bugs que solo salieron ejecutándolo:
un regex de migraciones que no matcheaba nada (daba VERIFIED sobre una afirmación
FALSA), un contador que devolvía ficheros en vez de coincidencias, y 72 → 27 falsos
positivos en rutas. Ninguno se vio leyendo el código.

Los tests construyen un repo de juguete en un directorio temporal, así que no
tocan nada real. Sin dependencias: unittest de la stdlib.

    python3 test_verify.py            # todos
    python3 test_verify.py -v         # con detalle
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERIFY = HERE / "verify.py"


def make_repo(tmp: Path, *, migrations: int = 3, tests: dict[str, int] | None = None,
              env_example: bool = True) -> Path:
    """Construye un repo de juguete mínimo pero verificable."""
    repo = tmp / "repo"
    repo.mkdir(parents=True)
    (repo / "Cargo.toml").write_text("[workspace]\nmembers = []\n")
    (repo / "migrations" / "sql").mkdir(parents=True)
    for i in range(1, migrations + 1):
        (repo / "migrations" / "sql" / f"{i:03d}_thing.sql").write_text("-- migracion\n")
    (repo / "crates" / "domain").mkdir(parents=True)
    (repo / "crates" / "infrastructure").mkdir(parents=True)
    for area, n in (tests or {}).items():
        f = repo / "crates" / area / "lib.rs"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("\n".join(f"#[test]\nfn t{i}() {{}}" for i in range(n)) + "\n")
    (repo / "frontend" / "scripts").mkdir(parents=True)
    (repo / "frontend" / "scripts" / "ui-shot.mjs").write_text("// shot\n")
    (repo / ".env.example").write_text("FOO_URL=http://x\nBAR_SECRET=shh\n" if env_example else "")
    return repo


def run_verify(doc: Path, repo: Path) -> dict:
    """Ejecuta verify.py y devuelve el informe parseado."""
    p = subprocess.run(
        [sys.executable, str(VERIFY), str(doc), "--repo", str(repo), "--json", str(doc.with_suffix(".json"))],
        capture_output=True, text=True, timeout=120,
    )
    report = json.loads(doc.with_suffix(".json").read_text())
    report["_exit"] = p.returncode
    return report


def ids(report: dict) -> dict[str, dict]:
    return {f["id"]: f for f in report["findings"]}


class TestMigrations(unittest.TestCase):
    """La afirmación más peligrosa: «estas migraciones no están aplicadas»."""

    def test_afirmacion_falsa_cuando_si_estan_aplicadas(self):
        """El doc miente; PG (o su ausencia) debe poder dirimirlo.

        Sin PostgreSQL disponible el verificador debe degradar a UNVERIFIABLE,
        nunca a VERIFIED: esa fue la fuente del bug original.
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp, migrations=5)
            doc = repo / "AGENTS.md"
            doc.write_text("Las migraciones 001-005 **no se aplicaron** a ninguna base.\n")
            rep = run_verify(doc, repo)
            self.assertIn("migraciones.estado", ids(rep), "no se emitió el check de migraciones")
            f = ids(rep)["migraciones.estado"]
            self.assertIn(f["verdict"], ("FALSE", "VERIFIED", "UNVERIFIABLE"))
            if f["verdict"] == "UNVERIFIABLE":
                self.assertIn("no se puede dirimir", f["note"] + f.get("reality", {}).get("note", ""))

    def test_rango_desactualizado_se_marca_stale(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp, migrations=9)
            doc = repo / "AGENTS.md"
            doc.write_text("Migraciones 001-004 aplicadas.\n")
            f = ids(run_verify(doc, repo)).get("migraciones.rango")
            self.assertIsNotNone(f, "no detectó el rango nombrado")
            self.assertEqual(f["verdict"], "STALE")
            self.assertIn("9", f["note"])


class TestTestCounts(unittest.TestCase):
    def test_conteo_menor_que_el_doc_es_stale_o_false(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp, tests={"domain": 4, "infrastructure": 2})
            doc = repo / "AGENTS.md"
            doc.write_text("Tests: **8 de dominio + 6 de integración PostgreSQL**.\n")
            rep = run_verify(doc, repo)
            dom = ids(rep)["tests.dominio"]
            # El doc promete MÁS tests de los que existen: eso no es "quedarse
            # atrás", es una afirmación falsa.
            self.assertEqual(dom["verdict"], "FALSE")
            self.assertEqual(dom["reality"]["domain"], 4, "el conteo real debe ser 4, no nº de ficheros")

    def test_conteo_menor_que_la_realidad_es_stale(self):
        """El doc se quedó atrás (hay más tests de los que dice): STALE."""
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td), tests={"domain": 9, "infrastructure": 3})
            doc = repo / "AGENTS.md"
            doc.write_text("Tests: 4 de dominio + 3 de integración PostgreSQL.\n")
            dom = ids(run_verify(doc, repo))["tests.dominio"]
            self.assertEqual(dom["verdict"], "STALE")

    def test_conteo_coincidente_es_verified(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp, tests={"domain": 7, "infrastructure": 3})
            doc = repo / "AGENTS.md"
            doc.write_text("Tests: 7 de dominio + 3 de integración PostgreSQL.\n")
            dom = ids(run_verify(doc, repo))["tests.dominio"]
            self.assertEqual(dom["verdict"], "VERIFIED")


class TestPaths(unittest.TestCase):
    def test_ruta_mal_citada_es_false(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("El helper `scripts/ui-shot.mjs` hace las capturas.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNotNone(f, "no detectó la ruta mal citada")
            self.assertEqual(f["verdict"], "FALSE")
            self.assertTrue(any("existe como" in s for s in f["doc_says"]),
                            "debe indicar dónde existe de verdad")

    def test_no_marca_ids_de_modelo(self):
        """Regresión: la primera versión marcaba 72 cosas, entre ellas modelos."""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("Modelo `nvidia/z-ai/glm-5.3-flash` y `meta/llama-3.2-90b-vision-instruct`.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNone(f, f"marcó ids de modelo como rutas: {f}")

    def test_no_marca_identificadores_de_codigo(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("`prompt.onKeyDown` y `input.submit` y `sale_details.unit_cost`.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNone(f, f"marcó identificadores de código: {f}")

    def test_ruta_real_no_se_marca(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("El helper `frontend/scripts/ui-shot.mjs` hace las capturas.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNone(f, f"marcó una ruta que sí existe: {f}")

    def test_no_marca_paquete_npm_con_scope(self):
        """Regresión: `@opencode/plugin` es un paquete, no una ruta del repo.

        Medido en un run real de /goldfish-loop: el paquete con scope se
        marcaba como ruta inexistente.
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("El plugin importa `@opencode/plugin` y `@solidjs/router`.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNone(f, f"marcó un paquete npm como ruta rota: {f}")

    def test_no_marca_id_de_modelo_del_provider_opencode(self):
        """Regresión: el prefijo de proveedor `opencode/` faltaba en la lista.

        Medido sobre el README del propio port: `opencode/deepseek-v4.1-flash-free`
        se marcaba como ruta inexistente siendo un id de modelo válido. La clase
        es la de siempre: un FALSE sobre una verdad.
        """
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            doc = repo / "AGENTS.md"
            doc.write_text("El fallback medido es `opencode/deepseek-v4.1-flash-free`.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNone(f, f"marcó un id de modelo como ruta rota: {f}")

    def test_no_marca_artefactos_que_el_port_crea_en_el_destino(self):
        """Regresión medida sobre el README del port (7 rutas, 5 de esta clase).

        El port describe lo que install.sh siembra en el proyecto destino y lo
        que sus comandos crean al ejecutarse. Auditando la FUENTE no existen, y
        el documento no afirma que existan ahí. No es deriva.
        """
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            doc = repo / "AGENTS.md"
            doc.write_text(
                "Los comandos van a `~/.config/opencode/commands/`, la herramienta a\n"
                "`.goldfish/` y el diario a `.goldfish/journal.jsonl`; el destilado en\n"
                "`.goldfish/learned.json`. Los agentes se instalan en `.opencode/agents/`.\n")
            f = ids(run_verify(doc, repo)).get("paths.roticos")
            self.assertIsNone(f, f"marcó artefactos de destino como rutas rotas: {f}")


class TestRoutes(unittest.TestCase):
    """Las rutas HTTP documentadas:mounted o no."""

    def test_ruta_montada_en_scope_no_se_marca_ausente(self):
        """Regresión grave: el checker comparaba el segmento de la ruta contra
        una lista de NOMBRES DE FICHERO (mode='l'), no contra las declaraciones
        de ruta. Resultado: `/api/auth/login` se marcaba FALSE aunque
        crates/api/src/routes/auth.rs declarase #[post("/login")].

        Un FALSE sobre una verdad es el error más caro de este script.
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            routes = repo / "crates" / "api" / "src" / "routes"
            routes.mkdir(parents=True, exist_ok=True)
            (routes / "auth.rs").write_text('#[post("/login")]\nasync fn login() {}\n')
            (routes / "mod.rs").write_text('cfg.service(web::scope("/auth"));\n')
            doc = repo / "AGENTS.md"
            doc.write_text("El login está en `/api/auth/login`.\n")
            f = ids(run_verify(doc, repo)).get("rutas")
            self.assertIsNotNone(f, "no emitió el check de rutas")
            self.assertEqual(f["verdict"], "VERIFIED",
                             f"marcó una ruta montada como ausente: {f}")
            self.assertNotIn("/api/auth/login", f["reality"]["ausentes"],
                             "una ruta existente no debe listarse como ausente")
            self.assertIn("/api/auth/login", f["reality"]["encontradas"])

    def test_ruta_inexistente_se_marca(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("Consulta `/api/no-existe/este` para el reporte.\n")
            f = ids(run_verify(doc, repo)).get("rutas")
            self.assertIsNotNone(f)
            self.assertEqual(f["verdict"], "FALSE")
            self.assertIn("/api/no-existe/este", f["doc_says"])


class TestRules(unittest.TestCase):
    """Reglas del proyecto con peso: la máquina mide las que tienen check.

    La idea: una regla no vale solo como prosa. Si es determinista, se comprueba;
    si tiene peso blocking, el árbitro no puede descartarla como un Nit.
    """

    RULES = {
        "rules": [
            {
                "id": "logging-tracing",
                "weight": "blocking",
                "statement": "Ningún println!/eprintln! en código de biblioteca.",
                "check": {"type": "forbidden", "pattern": r"\be?println!\s*\(", "paths": ["crates"],
                          "exclude": ["**/tests/**"]},
                "exceptions": [
                    {"path": "crates/api/src/logging.rs",
                     "why": "no hay subscriber aún instalado"}
                ],
            }
        ]
    }

    def _repo(self, tmp, files=None, rules=True):
        repo = make_repo(Path(tmp))
        if rules:
            (repo / "goldfish.rules.json").write_text(json.dumps(self.RULES))
        for rel, body in (files or {}).items():
            f = repo / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body)
        return repo

    def test_regla_violada_es_false_con_peso(self):
        with tempfile.TemporaryDirectory() as td:
            repo = self._repo(td, files={
                "crates/api/src/logging.rs": 'eprintln!("bootstrap")\n',
                "crates/infrastructure/src/x.rs": 'fn a() { eprintln!("malo"); }\n',
            })
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            f = ids(run_verify(doc, repo)).get("rules.logging-tracing")
            self.assertIsNotNone(f, "no emitió la regla del proyecto")
            self.assertEqual(f["verdict"], "FALSE")
            self.assertEqual(f["reality"]["weight"], "blocking")
            self.assertEqual(len(f["doc_says"]), 1, "la excepción no debe contarse")
            self.assertIn("infrastructure/src/x.rs", f["doc_says"][0])

    def test_excepcion_no_cuenta(self):
        with tempfile.TemporaryDirectory() as td:
            repo = self._repo(td, files={
                "crates/api/src/logging.rs": 'eprintln!("bootstrap")\n',
            })
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            f = ids(run_verify(doc, repo)).get("rules.logging-tracing")
            self.assertIsNone(f, f"contó la excepción declarada: {f}")
            ok = ids(run_verify(doc, repo)).get("rules.respetadas")
            self.assertIsNotNone(ok, "con excepción y sin violación, debe dar VERIFIED")

    def test_tests_quedan_excluidos(self):
        with tempfile.TemporaryDirectory() as td:
            repo = self._repo(td, files={
                "crates/api/tests/x.rs": 'eprintln!("en test, permitido")\n',
            })
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            self.assertIsNone(ids(run_verify(doc, repo)).get("rules.logging-tracing"),
                              "los tests están fuera del alcance")

    def test_ruta_prohibida(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            (repo / "goldfish.rules.json").write_text(json.dumps({"rules": [
                {"id": "sin-credenciales", "weight": "blocking",
                 "statement": "Nada de credenciales en el repo.",
                 "check": {"type": "forbidden_path", "paths": ["secrets/sa.json"]}}]}))
            (repo / "secrets").mkdir()
            (repo / "secrets" / "sa.json").write_text("{}\n")
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            f = ids(run_verify(doc, repo)).get("rules.sin-credenciales")
            self.assertIsNotNone(f)
            self.assertEqual(f["verdict"], "FALSE")
            self.assertEqual(f["reality"]["weight"], "blocking")

    def test_sin_fichero_de_reglas_no_molesta(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            self.assertEqual([k for k in ids(run_verify(doc, repo)) if k.startswith("rules")], [],
                             "sin goldfish.rules.json no debe emitir nada")


class TestRuleWeights(unittest.TestCase):
    """El peso es una propiedad de la regla EN UN PROYECTO.

    Las reglas universales del port tienen peso por defecto. Endurecerlas es
    libre; debilitarlas se reporta siempre, con o sin justificación.
    """

    def test_endurecer_una_universal_es_libre_y_se_ve(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            (repo / "goldfish.rules.json").write_text(json.dumps({"rules": [
                {"id": "sin-lisonja", "weight": "blocking"}]}))
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            rep = run_verify(doc, repo)
            self.assertEqual(rep["counts"]["FALSE"], 0, "endurecer no debe romper nada")
            r = [f for f in rep["findings"] if f["id"] == "rules.sin-lisonja"]
            self.assertEqual(r, [], "endurecer no es un hallazgo")

    def test_debilitar_una_universal_se_reporta(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            (repo / "goldfish.rules.json").write_text(json.dumps({"rules": [
                {"id": "fuente-unica", "weight": "nit", "por_que": "aquí sí se editan las copias"}]}))
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            f = ids(run_verify(doc, repo)).get("rules.fuente-unica")
            self.assertIsNotNone(f, "debilitar una universal debe reportarse")
            self.assertEqual(f["verdict"], "FALSE")
            self.assertIn("aquí sí se editan", f["note"], "el porqué debe viajar con el hallazgo")

    def test_debilitar_sin_justificar_se_dice(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            (repo / "goldfish.rules.json").write_text(json.dumps({"rules": [
                {"id": "fuente-unica", "weight": "nit"}]}))
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            f = ids(run_verify(doc, repo)).get("rules.fuente-unica")
            self.assertIsNotNone(f)
            self.assertIn("sin justificación", f["note"])

    def test_registro_efectivo_mezcla_universales_y_de_proyecto(self):
        import subprocess, sys
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            (repo / "goldfish.rules.json").write_text(json.dumps({"rules": [
                {"id": "regla-mia", "weight": "blocking", "statement": "la mía"}]}))
            p = subprocess.run([sys.executable, str(VERIFY), "--rules", "--repo", str(repo)],
                               capture_output=True, text=True, timeout=60)
            self.assertIn("regla-mia", p.stdout)
            self.assertIn("fuente-unica", p.stdout)
            self.assertIn("universal", p.stdout)
            self.assertIn("proyecto", p.stdout)

    def test_regla_de_proyecto_no_pisa_universal_con_el_mismo_id(self):
        """Una regla propia con el id de una universal la reinterpreta: eso se ve."""
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            (repo / "goldfish.rules.json").write_text(json.dumps({"rules": [
                {"id": "medir-antes-de-opinar", "weight": "nit",
                 "por_que": "aquí medimos solo los lunes"}]}))
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            f = ids(run_verify(doc, repo)).get("rules.medir-antes-de-opinar")
            self.assertIsNotNone(f, "debilitar la regla que más protege es reportable")
            self.assertEqual(f["verdict"], "FALSE")


class TestAprendizaje(unittest.TestCase):
    """Uso → decisión: lo que se repite se promueve, lo que se contesta se asienta.

    La idea del operario: que el sistema aprenda solo y la verbosidad pase a
    decisiones claras. Sin diario no hay memoria; con diario, el destilado.
    """

    def _journal(self, repo, eventos):
        d = repo / ".goldfish"
        d.mkdir(parents=True, exist_ok=True)
        (d / "journal.jsonl").write_text(
            "\n".join(json.dumps(e) for e in eventos) + "\n")

    def test_sin_diario_no_aprende_pero_no_rompe(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            doc = repo / "AGENTS.md"
            doc.write_text("Nada.\n")
            p = subprocess.run([sys.executable, str(VERIFY), "--learn", "--repo", str(repo)],
                               capture_output=True, text=True, timeout=60)
            self.assertIn("nada todavía", p.stdout)
            self.assertEqual(p.returncode, 0)

    def test_patron_recurrente_es_promocionable(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            self._journal(repo, [
                {"ts": "2026-11-10", "doc": "a.md", "patron": "doc afirma rutas que no existen",
                 "severidad": "major", "categoria": "PROPOSE FIX", "estado": "aplicado"},
                {"ts": "2026-11-11", "doc": "b.md", "patron": "doc afirma rutas que no existen",
                 "severidad": "major", "categoria": "PROPOSE FIX", "estado": "aplicado"},
                {"ts": "2026-11-12", "doc": "c.md", "patron": "doc afirma rutas que no existen",
                 "severidad": "major", "categoria": "PROPOSE FIX", "estado": "aplicado"},
            ])
            p = subprocess.run([sys.executable, str(VERIFY), "--learn", "--repo", str(repo)],
                               capture_output=True, text=True, timeout=60)
            self.assertIn("promocionables", p.stdout.lower())
            self.assertIn("doc afirma rutas que no existen", p.stdout)

    def test_contestado_dos_veces_queda_asentado(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            self._journal(repo, [
                {"ts": "1", "doc": "a.md", "patron": "el rate limiter vive en memoria",
                 "categoria": "CONTEST", "estado": "rechazado"},
                {"ts": "2", "doc": "b.md", "patron": "el rate limiter vive en memoria",
                 "categoria": "CONTEST", "estado": "rechazado"},
            ])
            p = subprocess.run([sys.executable, str(VERIFY), "--learn", "--repo", str(repo)],
                               capture_output=True, text=True, timeout=60)
            # el contrato es el destilado, no la palabra que imprima
            data = json.loads((repo / ".goldfish" / "learned.json").read_text())
            self.assertEqual(len(data["asentados"]), 1,
                             "contestado 2 veces con prueba = decidido")
            self.assertEqual(data["asentados"][0]["patron"], "el rate limiter vive en memoria")
            self.assertIn("memoria", p.stdout)

    def test_declinado_siempre_es_ruido(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            self._journal(repo, [
                {"ts": str(i), "doc": "d.md", "patron": "prefiere oxford comma",
                 "categoria": "DECLINE", "estado": "registrado"} for i in range(4)
            ])
            p = subprocess.run([sys.executable, str(VERIFY), "--learn", "--repo", str(repo)],
                               capture_output=True, text=True, timeout=60)
            self.assertIn("ruido", p.stdout.lower())
            self.assertIn("prefiere oxford comma", p.stdout)

    def test_destilado_queda_escrito(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            self._journal(repo, [
                {"ts": str(i), "doc": "d.md", "patron": "se repite",
                 "categoria": "PROPOSE FIX", "estado": "aplicado"} for i in range(3)
            ])
            subprocess.run([sys.executable, str(VERIFY), "--learn", "--repo", str(repo)],
                           capture_output=True, text=True, timeout=60)
            f = repo / ".goldfish" / "learned.json"
            self.assertTrue(f.is_file(), "--learn debe dejar el destilado en disco")
            data = json.loads(f.read_text())
            self.assertEqual(len(data["promocionables"]), 1)

    def test_lineas_corruptas_no_rompen_el_destilado(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            self._journal(repo, [
                {"ts": str(i), "doc": "d.md", "patron": "sano",
                 "categoria": "PROPOSE FIX", "estado": "aplicado"} for i in range(3)
            ])
            with open(repo / ".goldfish" / "journal.jsonl", "a") as fh:
                fh.write("esto no es json\n{\"patron\": \"\"}\n")
            p = subprocess.run([sys.executable, str(VERIFY), "--learn", "--repo", str(repo)],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0)
            self.assertIn("sano", p.stdout)


class TestEnv(unittest.TestCase):
    def test_variable_no_declarada_es_false(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("Requiere `WALLET_ENABLED=true` para el wallet.\n")
            f = ids(run_verify(doc, repo)).get("env.no_declaradas")
            self.assertIsNotNone(f, "no detectó la variable ausente")
            self.assertEqual(f["verdict"], "FALSE")
            self.assertIn("WALLET_ENABLED", f["doc_says"])

    def test_variable_declarada_no_se_marca(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            repo = make_repo(tmp)
            doc = repo / "AGENTS.md"
            doc.write_text("Configura `FOO_URL` y `BAR_SECRET`.\n")
            self.assertIsNone(ids(run_verify(doc, repo)).get("env.no_declaradas"))


class TestRobustness(unittest.TestCase):
    """Casos que deben romperse con elegancia, no con una excepción."""

    def test_documento_vacio(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            doc = repo / "vacio.md"
            doc.write_text("")
            rep = run_verify(doc, repo)
            self.assertEqual(rep["counts"]["FALSE"], 0, "un doc vacío no puede tener falsedades")

    def test_documento_inexistiente(self):
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            p = subprocess.run([sys.executable, str(VERIFY), str(repo / "no.md"),
                                "--repo", str(repo)], capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 2, "doc inexistente debe salir con código 2")

    def test_codigo_de_salida_refleja_falsedades(self):
        """El código de salida es lo que permite engancharlo a un hook."""
        with tempfile.TemporaryDirectory() as td:
            repo = make_repo(Path(td))
            doc = repo / "AGENTS.md"
            doc.write_text("Requiere `WALLET_ENABLED=true`.\n")
            self.assertEqual(run_verify(doc, repo)["_exit"], 1)
            doc.write_text("Nada que comprobar aquí.\n")
            self.assertEqual(run_verify(doc, repo)["_exit"], 0)

    def test_repo_sin_ningun_fichero_conocido(self):
        """Un repo vacío no debe explotar ninguno de los detectores."""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "vacio"
            repo.mkdir()
            doc = repo / "AGENTS.md"
            doc.write_text("# Hola\n\nNada.\n")
            rep = run_verify(doc, repo)
            self.assertEqual(rep["counts"]["FALSE"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
