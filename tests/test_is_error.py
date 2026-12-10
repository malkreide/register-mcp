"""Ein Fehler muss am Flag erkennbar sein, nicht nur am Wortlaut.

Bis 0.7.1 kamen Transportfehler, Zefix-Fehlercodes, ungueltige Eingaben und
unlesbares XML als gewoehnliches Ergebnis zurueck (`isError: false`). Ein
Client, der nur das Flag liest — eine Shell-Pipeline ueber mcpfs, eine
Wiederholungsschleife —, hielt «Fehler 503» fuer eine Antwort und reichte sie
weiter.

«Keine Treffer» ist dagegen eine Auskunft und bleibt ein Ergebnis; die
Positivkontrolle unten haelt das fest, damit die Umstellung nicht ueber das
Ziel hinausschiesst.

Geprueft ueber einen echten `Client` statt durch direkten Funktionsaufruf:
nur dort ist `is_error` ueberhaupt zu sehen.
"""

from __future__ import annotations

import httpx
import respx
from fixture_data import fixture_json
from mcp import Client

from register_mcp.server import ZEFIX_BASE, mcp

_NO_RESULT = fixture_json("zefix_no_result.json")
_LEGAL_FORMS = fixture_json("zefix_legal_forms.json")


def _legal_forms(router: respx.Router) -> None:
    router.get(f"{ZEFIX_BASE}/legalForm").mock(return_value=httpx.Response(200, json=_LEGAL_FORMS))


async def test_transportfehler_kommt_als_fehler() -> None:
    with respx.mock as router:
        _legal_forms(router)
        router.post(f"{ZEFIX_BASE}/firm/search.json").mock(return_value=httpx.Response(503))
        async with Client(mcp) as client:
            result = await client.call_tool(
                "zefix_search_companies", {"params": {"name": "Migros"}}
            )

    assert result.is_error is True, "ein 503 ist keine Auskunft ueber das Handelsregister"
    assert "503" in result.content[0].text


async def test_zefix_fehlercode_kommt_als_fehler() -> None:
    with respx.mock as router:
        _legal_forms(router)
        router.post(f"{ZEFIX_BASE}/firm/search.json").mock(
            return_value=httpx.Response(404, json={"error": {"code": "SERVER_ERROR"}})
        )
        async with Client(mcp) as client:
            result = await client.call_tool(
                "zefix_search_companies", {"params": {"name": "Migros"}}
            )

    assert result.is_error is True
    assert "SERVER_ERROR" in result.content[0].text


async def test_fehlende_eingabe_kommt_als_fehler() -> None:
    async with Client(mcp) as client:
        result = await client.call_tool("zefix_search_companies", {"params": {}})

    assert result.is_error is True
    assert "name" in result.content[0].text


async def test_keine_treffer_bleiben_ein_ergebnis() -> None:
    """Positivkontrolle mit der aufgezeichneten NORESULT-Antwort (404 + Umschlag)."""
    with respx.mock as router:
        _legal_forms(router)
        router.post(f"{ZEFIX_BASE}/firm/search.json").mock(
            return_value=httpx.Response(_NO_RESULT["status_code"], json=_NO_RESULT["body"])
        )
        async with Client(mcp) as client:
            result = await client.call_tool(
                "zefix_search_companies", {"params": {"name": "FirmaXxNichtExistentXx"}}
            )

    assert result.is_error is False, "«keine Treffer» ist eine Antwort, kein Fehler"
    assert "Keine Ergebnisse" in result.content[0].text
