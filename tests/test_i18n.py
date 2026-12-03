"""Offline unit tests for i18n catalogs, language resolution, Settings, CLI, and OntologyAgent."""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from typer.testing import CliRunner

from stock_ontology.agent import OntologyAgent, build_agent_system_prompt
from stock_ontology.cli import app as cli_app
from stock_ontology.config import Settings
from stock_ontology.db import OntologyDB
from stock_ontology.i18n import (
    DEFAULT_LANGUAGE,
    LOCALES_DIR,
    SUPPORTED_LANGUAGE_CODES,
    format_via_label,
    get_clippy_i18n,
    load_catalogs,
    normalize_language,
    parse_accept_language,
    resolve_language,
    translate,
    translate_enum,
    translate_facet_label,
    translate_subtype,
)
from stock_ontology.models import ConsensusSynthesis, ExtractionResult, Node, Observation

DIM = 16
PLACEHOLDER_RE = re.compile(r"\{([^{}]+)\}")


def _unit_vec(idx: int) -> list[float]:
    v = [0.0] * DIM
    v[idx % DIM] = 1.0
    return v


def test_locale_files_parity_placeholders_and_no_html_entities() -> None:
    assert SUPPORTED_LANGUAGE_CODES == ("en", "zh", "ko", "ja", "es", "fr")
    load_catalogs.cache_clear()
    catalogs = load_catalogs()
    assert set(catalogs.keys()) == set(SUPPORTED_LANGUAGE_CODES)

    en_path = LOCALES_DIR / "en.json"
    en_data = json.loads(en_path.read_text(encoding="utf-8"))
    en_keys = set(en_data.keys())
    assert len(en_keys) > 200

    for code in SUPPORTED_LANGUAGE_CODES:
        loc_path = LOCALES_DIR / f"{code}.json"
        assert loc_path.exists()
        raw_data = json.loads(loc_path.read_text(encoding="utf-8"))
        assert set(raw_data.keys()) == en_keys, f"{code}.json key mismatch"

        for key, value in raw_data.items():
            assert isinstance(value, str)
            assert value.strip() != "", f"{code}.json key {key!r} is empty"
            assert "&amp;" not in value and "&lt;" not in value and "&gt;" not in value, (
                f"{code}.json key {key!r} should use plain Unicode instead of HTML entities"
            )
            en_placeholders = set(PLACEHOLDER_RE.findall(en_data[key]))
            loc_placeholders = set(PLACEHOLDER_RE.findall(value))
            assert loc_placeholders == en_placeholders, (
                f"{code}.json key {key!r} placeholders {loc_placeholders} != {en_placeholders}"
            )

        assert "Mr. User" in raw_data["clippy.welcome_intro"]
        assert "Mr. User" in raw_data["cli.chat_goodbye"]


def test_normalize_and_accept_language_and_resolution_precedence() -> None:
    assert normalize_language("en") == "en"
    assert normalize_language("EN-US") == "en"
    assert normalize_language("zh_CN") == "zh"
    assert normalize_language("zh-Hans") == "zh"
    assert normalize_language("Chinese") == "zh"
    assert normalize_language("ko-KR") == "ko"
    assert normalize_language("Japanese") == "ja"
    assert normalize_language("es-MX") == "es"
    assert normalize_language("fr-CA") == "fr"
    assert normalize_language("de") is None
    assert normalize_language("") is None
    assert normalize_language(None) is None

    assert parse_accept_language("fr-CH, fr;q=0.9, en;q=0.8") == "fr"
    assert parse_accept_language("de-DE;q=0.9, ja-JP;q=0.8, en;q=0.7") == "ja"
    assert parse_accept_language("ko;q=0, zh-CN;q=0.5") == "zh"
    assert parse_accept_language("de-DE, pt-BR") is None

    assert (
        resolve_language(
            query_lang="ja",
            cookie_lang="zh",
            accept_language="ko,fr;q=0.9",
            default="es",
        )
        == "ja"
    )
    assert (
        resolve_language(
            query_lang="invalid",
            cookie_lang="zh",
            accept_language="ko,fr;q=0.9",
            default="es",
        )
        == "zh"
    )
    assert (
        resolve_language(
            query_lang=None,
            cookie_lang="invalid",
            accept_language="ko-KR,en;q=0.8",
            default="es",
        )
        == "ko"
    )
    assert (
        resolve_language(
            query_lang=None,
            cookie_lang=None,
            accept_language="de-DE",
            default="fr",
        )
        == "fr"
    )
    assert resolve_language() == DEFAULT_LANGUAGE


def test_translate_helpers_enums_subtypes_facets_and_via() -> None:
    assert translate("home.browse_by_company", lang="zh") == "按公司浏览"
    assert translate("nonexistent.key", lang="ko") == "nonexistent.key"

    assert translate_enum("sentiment", "positive", lang="zh") == "正面"
    assert translate_enum("sentiment", "POSITIVE", lang="ko") == "긍정"
    assert translate_enum("sentiment", "negative", lang="ja") == "ネガティブ"
    assert translate_enum("relation", "SUPPLIES_TO", lang="es") == "SUMINISTRA A"
    assert translate_enum("bool", True, lang="fr") == "Oui"
    assert translate_enum("bool", False, lang="en") == "No"
    assert translate_enum("sentiment", "custom_rating", lang="zh") == "custom_rating"

    assert translate_subtype("company", lang="zh", node_type="entity") == "公司"
    assert translate_subtype("rumor", lang="ko", node_type="view") == "루머"
    assert translate_subtype("accelerating", lang="ja", node_type="theme") == "加速期"
    assert translate_subtype("unspecified", lang="es") == "sin especificar"
    assert translate_subtype("custom_sub", lang="fr") == "custom_sub"

    assert translate_facet_label("ticker", lang="zh") == "股票代码"
    assert translate_facet_label("custom_metric", lang="zh") == "Custom Metric"

    assert format_via_label("direct", lang="zh") == "直接"
    assert format_via_label("via event evt_1", lang="zh") == "经由 事件 evt_1"
    assert format_via_label("event: Blackwell Ramp", lang="ko") == "이벤트: Blackwell Ramp"
    assert format_via_label("custom link", lang="ja") == "custom link"

    clippy_zh = get_clippy_i18n("zh")
    assert clippy_zh["send_btn"] == "询问 Clippy"
    assert "reset_message" in clippy_zh


def test_settings_app_language_env_and_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_LANGUAGE", "zh-CN")
    s = Settings.from_env()
    assert s.default_language == "zh"

    monkeypatch.delenv("APP_LANGUAGE", raising=False)
    monkeypatch.setenv("STOCK_ONTOLOGY_LANG", "spanish")
    s2 = Settings.from_env()
    assert s2.default_language == "es"

    monkeypatch.setenv("APP_LANGUAGE", "klingon")
    with pytest.raises(ValueError, match="Invalid APP_LANGUAGE"):
        Settings.from_env()


def test_settings_today_is_unset_by_default_and_only_an_iso_day(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from datetime import UTC, date, datetime

    env_file = tmp_path / "empty.env"
    env_file.write_text("", encoding="utf-8")
    monkeypatch.delenv("ONTOLOGY_TODAY", raising=False)
    unset = Settings.from_env(env_file=env_file)
    assert unset.today is None
    assert unset.current_day() == datetime.now(UTC).date().isoformat()
    assert unset.current_day("2025-01-02") == "2025-01-02", "unset, a worker clock's day wins"

    monkeypatch.setenv("ONTOLOGY_TODAY", " 2027-03-15 ")
    demo = Settings.from_env(env_file=env_file)
    assert demo.today == date(2027, 3, 15)
    assert demo.current_day() == demo.current_day("2025-01-02") == "2027-03-15"

    monkeypatch.setenv("ONTOLOGY_TODAY", "")
    assert Settings.from_env(env_file=env_file).today is None

    for bad in ("2027-02-30", "20270315", "2027-03-15Z", "2027-03-15 00:00"):
        monkeypatch.setenv("ONTOLOGY_TODAY", bad)
        with pytest.raises(ValueError, match="Invalid ONTOLOGY_TODAY"):
            Settings.from_env(env_file=env_file)


class _LanguageCapturingLLM:
    def __init__(self, loop_forever: bool = False) -> None:
        self.loop_forever = loop_forever
        self.seen_system_instructions: list[str] = []

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [_unit_vec(0) for _ in texts]

    def extract_document(self, **kwargs: Any) -> ExtractionResult:
        raise NotImplementedError

    def synthesize_consensus(self, **kwargs: Any) -> ConsensusSynthesis:
        raise NotImplementedError

    @property
    def model(self) -> FunctionModel:
        return FunctionModel(self.respond)

    def respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.seen_system_instructions.append(info.instructions or "")
        if self.loop_forever:
            return ModelResponse(parts=[ToolCallPart("list_catalog", {})])
        return ModelResponse(parts=[TextPart("OK")])


def test_ontology_agent_language_prompt_and_max_rounds(tmp_path: Path) -> None:
    db_path = tmp_path / "agent_i18n.db"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(
            Node(
                id="ent_nvda",
                node_type="entity",
                name="NVIDIA",
                summary="GPU leader.",
                facets={"entity_type": "company", "ticker": "NVDA"},
            ),
            embedding=_unit_vec(0),
        )

    prompt_zh = build_agent_system_prompt("zh")
    assert "Simplified Chinese" in prompt_zh
    assert "facets.source.file_path" in prompt_zh

    with OntologyDB(db_path, embedding_dim=DIM, read_only=True) as ro:
        llm = _LanguageCapturingLLM()
        agent = OntologyAgent(ro, llm, model=llm.model, language="zh")
        assert agent.language == "zh"
        assert agent.ask("Check NVDA") == "OK"
        assert "Simplified Chinese" in llm.seen_system_instructions[0]

        loop_llm = _LanguageCapturingLLM(loop_forever=True)
        loop_agent = OntologyAgent(ro, loop_llm, model=loop_llm.model, language="ja")
        msg = loop_agent.ask("Loop", max_rounds=1)
        assert msg == translate("agent.max_rounds_reached", lang="ja")


def test_cli_inspect_and_invalid_lang(tmp_path: Path) -> None:
    db_path = tmp_path / "cli_i18n.db"
    with OntologyDB(db_path, embedding_dim=DIM, read_only=False) as db:
        db.upsert_node(
            Node(
                id="ent_nvda",
                node_type="entity",
                name="NVIDIA",
                summary="Original English summary.",
                aliases=["NVDA"],
                facets={"entity_type": "company", "ticker": "NVDA"},
            ),
            embedding=_unit_vec(0),
        )

    runner = CliRunner()
    res_ja = runner.invoke(cli_app, ["inspect", "--db", str(db_path), "--lang", "ja"])
    assert res_ja.exit_code == 0
    assert "エンティティ一覧" in res_ja.stdout
    assert "NVIDIA" in res_ja.stdout

    res_bad = runner.invoke(cli_app, ["inspect", "--db", str(db_path), "--lang", "xx"])
    assert res_bad.exit_code != 0
    assert "Unsupported language" in res_bad.stdout


def test_load_catalogs_reloads_when_locale_file_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import stock_ontology.i18n as i18n_mod

    for code in SUPPORTED_LANGUAGE_CODES:
        payload = {"catalog.heading": "Research Notes"}
        (tmp_path / f"{code}.json").write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(i18n_mod, "LOCALES_DIR", tmp_path)
    load_catalogs.cache_clear()

    assert translate("catalog.by_author", lang="en") == "catalog.by_author"

    en_file = tmp_path / "en.json"
    en_file.write_text(
        json.dumps(
            {
                "catalog.heading": "Research Notes",
                "catalog.by_author": "By Author ({count})",
            }
        ),
        encoding="utf-8",
    )
    assert translate("catalog.by_author", lang="en", count=3) == "By Author (3)"


def test_every_vocab_member_has_an_enum_key_in_every_locale() -> None:
    from stock_ontology.vocab import ALL_VOCABS

    catalogs = load_catalogs()
    missing = [
        (code, f"enum.{v.group}.{member}")
        for code in SUPPORTED_LANGUAGE_CODES
        for v in ALL_VOCABS
        for member in v.members
        if f"enum.{v.group}.{member}" not in catalogs.get(code, {})
    ]
    assert missing == []


def test_every_locale_calls_the_consensus_the_markets() -> None:
    market = {
        "en": "Market consensus", "zh": "市场共识", "ko": "시장 컨센서스", "ja": "市場コンセンサス",
        "es": "Consenso del mercado", "fr": "Consensus du marché",
    }
    ours = {
        "en": ("house consensus", "fund consensus", "our consensus"), "zh": ("团队共识", "基金团队", "我们的共识"),
        "ko": ("하우스 컨센서스", "펀드 컨센서스", "우리의 컨센서스"),
        "ja": ("ハウスコンセンサス", "ハウス・コンセンサス", "ファンドコンセンサス", "当社のコンセンサス"),
        "es": ("consenso interno", "consensos de fondo", "nuestra visión de consenso"),
        "fr": ("consensus interne", "consensus du fonds", "notre consensus"),
    }
    catalogs = load_catalogs()
    for code, words in market.items():
        catalog = catalogs[code]
        assert catalog["consensus.heading"] == catalog["cli.house_consensus_label"] == words
        for key in ("ontology.struct_view_lifecycle", "ontology.struct_view_description",
                    "clippy.chip_meeting_prompt"):
            assert words.casefold() in catalog[key].casefold(), (code, key)
        left = [(key, word) for key, value in catalog.items() for word in ours[code] if word in value.casefold()]
        assert left == [], code


# The contract's fixed words (data model, Part 2), as English shows them.
_FIXED_WORDS = {
    "thesis.status_open": "Undecided", "thesis.sentiment_positive": "Positive",
    "thesis.sentiment_negative": "Negative", "thesis.status_accept": "Accept", "thesis.status_reject": "Reject",
    "thesis.polarity_support": "Supports", "thesis.polarity_detract": "Detracts",
    "thesis.occurred_open": "Waiting", "thesis.occurred_occurred": "Occurred",
    "thesis.occurred_did_not_occur": "Did not occur",
    "thesis.followed_open": "Waiting", "thesis.followed_followed": "Came true",
    "thesis.followed_did_not_follow": "Did not come true",
    "thesis.evidence_supports": "Supports", "thesis.evidence_contradicts": "Contradicts",
    "thesis.basis_suggested": "New", "thesis.basis_confirmed": "Acknowledged",
    "thesis.past_due": "Past due", "thesis.by_hand": "Graded by hand, no record",
    "thesis.new_supports": "New evidence for", "thesis.new_contradicts": "New evidence against",
    "thesis.keep_followed": "Keep Came true", "thesis.keep_did_not_follow": "Keep Did not come true",
    "thesis.change_followed": "Change to Came true", "thesis.change_did_not_follow": "Change to Did not come true",
    "thesis.change_open": "Back to waiting",
}


def test_claim_labels_are_the_contracts_fixed_words_and_the_old_words_are_gone() -> None:
    catalogs = load_catalogs()
    assert {key: catalogs["en"].get(key) for key in _FIXED_WORDS} == _FIXED_WORDS
    for code in SUPPORTED_LANGUAGE_CODES:
        assert all(catalogs[code].get(key) for key in _FIXED_WORDS), code
        left = [key for key in catalogs[code] if re.match(
            r"thesis\.(predictions|drivers?|effect|verdict|decide|role|suggestions|same_as|history|change_(link|occurred|"
            r"happened|status|did_not_(occur|happen))|col_(news|target|reason|decision|when|change|detail|verdict)|"
            r"awaiting|evidence_(count|repeat)|status_(in|out|candidate)|.*(prediction|driver))", key)]
        assert left == [], (code, left)


def test_thesis_pages_and_claim_forms_render_in_every_language(tmp_path: Path) -> None:
    """The thesis page with every action it offers, the theme page's thesis list and form, and the company
    page's thesis section, with every verdict and computed label, resolve every locale key in all six
    languages (proposals theme-catalysts-phase-1, catalyst-demo, claim-contract)."""
    from fastapi.testclient import TestClient
    from web_support import DIM as WEB_DIM
    from web_support import FakeWebLLM, seed_web_db

    from stock_ontology.models import Edge, Node
    from stock_ontology.web import create_app

    db_path = tmp_path / "claims_i18n.db"
    seed_web_db(db_path)
    settings = Settings(db_path=db_path, embedding_dim=WEB_DIM, data_dir=tmp_path, registry_path=tmp_path / "none.json")
    past = "2019-12-01T00:00:00+00:00"
    with OntologyDB(db_path, embedding_dim=WEB_DIM) as db:
        for node_id in ("evt_match", "evt_a", "evt_b", "evt_c"):
            db.upsert_node(Node(id=node_id, node_type="event", name=node_id, summary="s",
                                facets={"event_type": "news", "status": "occurred", "event_date": "2020-01-01"}),
                           embedding=[1.0] + [0.0] * (WEB_DIM - 1))
            db.upsert_edge(Edge(id=f"edge_{node_id}", from_id=node_id, to_id="ent_nvda", relation="RELATES_TO",
                                facets={"basis": "extracted"}))
        theses = {status: db.claims.add_theses(
            "thm_power", ["ent_nvda"], f"Cooling wins: {status}.", sentiment, past)[0]
            for status, sentiment in (("open", "positive"), ("accept", "positive"), ("reject", "negative"))}

        def catalyst(thesis: str, by: str = "2020-01-01", polarity: str = "support") -> str:
            return db.claims.add_catalyst(theses[thesis], event="Qualification", by_date=by, polarity=polarity,
                                          outcome="Volume orders.", settle_by=by, reason="It gates orders.", now=past)

        catalyst("open", "2999-01-01", "detract")
        catalyst("open")
        missed, waiting, followed, not_followed, by_hand = (catalyst("open") for _ in range(5))
        with db.transaction():
            db.claims.set_occurred(missed, "did_not_occur", None, past)
            for row in (waiting, followed, not_followed, by_hand):
                db.claims.set_occurred(row, "occurred", "evt_match", past)
            db.claims.set_followed(followed, "followed", past)
            db.claims.set_followed(not_followed, "did_not_follow", past)
            db.claims.set_followed(by_hand, "followed", past)
            for row in (followed, not_followed):
                db.claims.add_evidence([(theses["open"], row, "evt_a", "supports"),
                                        (theses["open"], row, "evt_b", "contradicts")], "suggested")
            db.claims.record_evidence(theses["open"], followed, "evt_c", "supports")
            for status in ("accept", "reject"):
                db.claims.set_thesis_status(theses[status], status, "Settled.", past)
                db.claims.add_evidence([(theses[status], None, "evt_a", "supports"),
                                        (theses[status], None, "evt_b", "contradicts")], "suggested")
    llm = FakeWebLLM()
    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model, note_actions=True))
    key_re = re.compile(r"(?<![.\w])(?:thesis|theme|entity|page_context|api)\.[a-z_]+\b")
    for lang in SUPPORTED_LANGUAGE_CODES:
        pages = {}
        for url in (*(f"/thesis/{i}" for i in theses.values()), "/theme/thm_power", "/entity/ent_nvda"):
            page = client.get(url, params={"lang": lang})
            assert page.status_code == 200, (lang, url)
            assert key_re.findall(page.text) == [], (lang, url, key_re.findall(page.text))
            pages[url] = html.unescape(page.text)
        thesis_page = pages[f"/thesis/{theses['open']}"]
        for key in (*_FIXED_WORDS, "thesis.past_settle_by", "thesis.match", "thesis.grade", "thesis.grade_again",
                    "thesis.link", "thesis.confirm", "thesis.unlink", "thesis.add_catalyst", "thesis.remove_catalyst",
                    "thesis.settle"):
            if key not in ("thesis.new_supports", "thesis.new_contradicts", "thesis.sentiment_negative"):
                assert translate(key, lang=lang) in thesis_page, (lang, key)
        settled = pages[f"/thesis/{theses['accept']}"]
        for key in ("thesis.new_supports", "thesis.new_contradicts", "thesis.reopen"):
            assert translate(key, lang=lang) in settled, (lang, key)
        assert 'data-thesis-sentiment="negative"' in pages[f"/thesis/{theses['reject']}"]
        # The theme and company pages show each catalyst with its verdicts and labels too.
        for url in ("/theme/thm_power", "/entity/ent_nvda"):
            for key in ("thesis.polarity_detract", "thesis.occurred_did_not_occur", "thesis.followed_did_not_follow",
                        "thesis.past_due", "thesis.past_settle_by", "thesis.by_hand", "thesis.new_supports",
                        "thesis.status_reject", "thesis.sentiment_positive", "thesis.sentiment_negative"):
                assert translate(key, lang=lang) in pages[url], (lang, url, key)


def test_note_reader_changed_and_missing_states_render_in_every_language(tmp_path: Path) -> None:
    """The note reader's changed and missing notices resolve their locale keys in all six
    languages (proposal catalyst-resolution)."""
    from fastapi.testclient import TestClient
    from web_support import DIM as WEB_DIM
    from web_support import FakeWebLLM, seed_web_db

    from stock_ontology.web import create_app

    db_path = tmp_path / "notes_i18n.db"
    seed_web_db(db_path)
    data_dir = tmp_path / "notes"
    data_dir.mkdir()
    (data_dir / "changed.md").write_text("# Changed\n\nEdited after ingestion.\n", encoding="utf-8")
    with OntologyDB(db_path, embedding_dim=WEB_DIM) as db:
        db.upsert_ingestion_log("changed.md", "doc_changed_i18n", "sha256:original", entity_ids=())
        db.upsert_ingestion_log("missing.md", "doc_missing_i18n", "sha256:gone", entity_ids=())
        db.update_ingestion_stat("missing.md", None, None, disk_state="missing")
    settings = Settings(db_path=db_path, embedding_dim=WEB_DIM, data_dir=data_dir, registry_path=tmp_path / "none.json")
    llm = FakeWebLLM()
    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model, note_actions=True))
    key_re = re.compile(r"(?<![.\w])(?:note_reader|catalog|api)\.[a-z_]+\b")
    for lang in SUPPORTED_LANGUAGE_CODES:
        for file, state in (("changed.md", "changed"), ("missing.md", "missing")):
            page = client.get("/catalog", params={"file": file, "lang": lang})
            assert page.status_code == 200, (lang, file)
            assert key_re.findall(page.text) == [], (lang, file, key_re.findall(page.text))
            text = html.unescape(page.text)
            assert f'data-note-state="{state}"' in text, (lang, file)
            assert translate(f"note_reader.disk_{state}", lang=lang) in text, (lang, file)
            # The catalog's list marks the same note, and a correction names the way out.
            listed = html.unescape(client.get("/catalog", params={"view": "all", "lang": lang}).text)
            assert translate(f"catalog.note_{state}", lang=lang) in listed, (lang, file)
        assert key_re.findall(client.get("/catalog", params={"view": "all", "lang": lang}).text) == [], lang
        refused = client.post(
            "/api/notes/relationship/delete", json={"file": "changed.md", "edge_id": "ed1"})
        assert refused.status_code == 409, refused.text
        assert refused.json()["detail"] == translate("service_error.note_changed", lang=lang), lang
        assert refused.json()["detail"] != translate("service_error.stale_source_note", lang=lang), lang


def test_note_reader_publish_and_ingestion_dates_render_in_every_language(tmp_path: Path) -> None:
    """Published shows only when stored, Ingested for every logged note in UTC, both under a changed or missing
    notice so the file's new text isn't shown as published then (proposal publish-date)."""
    from fastapi.testclient import TestClient
    from web_support import DIM as WEB_DIM
    from web_support import FakeWebLLM, seed_web_db

    from stock_ontology.web import create_app

    db_path = tmp_path / "notes_i18n.db"
    seed_web_db(db_path)
    data_dir = tmp_path / "notes"
    data_dir.mkdir()
    for file in ("dated.md", "undated.md", "new.md"):
        (data_dir / file).write_text("# Note\n\nBody.\n", encoding="utf-8")
    logged = {"dated.md": "2027-01-30", "missing.md": "2027-02-02", "undated.md": None}
    with OntologyDB(db_path, embedding_dim=WEB_DIM) as db:
        for file, day in logged.items():
            at = "2026-11-24T17:05:30+08:00" if file == "dated.md" else "2026-11-24T09:05:30"
            db.upsert_ingestion_log(file, f"doc_{file}", "sha256:original", at, entity_ids=(), publish_date=day)
        db.update_ingestion_stat("missing.md", None, None, disk_state="missing")
    settings = Settings(db_path=db_path, embedding_dim=WEB_DIM, data_dir=data_dir, registry_path=tmp_path / "none.json")
    llm = FakeWebLLM()
    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model))
    for lang in SUPPORTED_LANGUAGE_CODES:
        published, ingested = (translate(f"note_reader.{key}", lang=lang) for key in ("published", "ingested"))
        assert not {published, ingested} & {"note_reader.published", "note_reader.ingested"}, lang
        assert lang == DEFAULT_LANGUAGE or ingested != translate("note_reader.ingested", lang=DEFAULT_LANGUAGE), lang
        for file, day in logged.items():
            page = html.unescape(client.get("/catalog", params={"file": file, "lang": lang}).text)
            dates = re.search(r"<p[^>]*data-note-dates[^>]*>(.*?)</p>", page, re.DOTALL)
            assert dates is not None, (lang, file)
            shown = " ".join(re.sub(r"<[^>]*>", " ", dates.group(1)).split())
            assert f"{ingested}: 2026-11-24 09:05 UTC" in shown, (lang, file)
            assert (f"{published}: {day}" in shown) if day else (published not in shown), (lang, file)
            if file != "undated.md":
                assert page.index("data-note-state=") < dates.start(), (lang, file)
        assert "data-note-dates" not in client.get("/catalog", params={"file": "new.md", "lang": lang}).text, lang


def test_the_numbers_section_renders_in_every_language(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from web_support import DIM as WEB_DIM
    from web_support import FakeWebLLM

    from stock_ontology.web import create_app

    db_path = tmp_path / "numbers_i18n.db"
    kinds = ("actual", "guidance", "street_estimate")
    with OntologyDB(db_path, embedding_dim=WEB_DIM) as db:
        db.upsert_node(Node(id="ent_a", node_type="entity", name="Acme", summary="", facets={
            "entity_type": "company", "sector": "Tech"}))
        for kind in kinds:
            db.insert_observation(Observation(
                id=kind, company_id="ent_a", source_doc_id="doc_a", metric="Revenue", kind=kind, currency="USD",
                period_start="2026-10-01", period_end="2026-12-31", low=5e9, high=5e9, words="$5B", as_of=None))
    settings = Settings(db_path=db_path, embedding_dim=WEB_DIM, data_dir=tmp_path, registry_path=tmp_path / "none.json")
    llm = FakeWebLLM()
    client = TestClient(create_app(settings, llm=llm, agent_model=llm.model))
    for lang in SUPPORTED_LANGUAGE_CODES:
        page = html.unescape(client.get("/entity/ent_a", params={"lang": lang}).text)
        section = page.split('id="sec-numbers"', 1)[1].split("</section>", 1)[0]
        heading = translate("section.numbers_heading", lang=lang)
        labels = [translate_enum("observation_kind", kind, lang=lang) for kind in kinds]
        assert f"<h2>{heading}</h2>" in section and all(f">{label}<" in section for label in labels), lang
        assert len(set(labels)) == 3 and not {heading, *labels} & {"section.numbers_heading", *kinds}, lang
        assert lang == DEFAULT_LANGUAGE or labels[2] != "Street estimate", lang


def test_event_replacement_labels_and_errors_are_written_in_every_language() -> None:
    for key in ("event.replaced_by", "event.replaces", "service_error.replacement_loop", "service_error.replacement_note"):
        texts = [load_catalogs()[lang][key] for lang in SUPPORTED_LANGUAGE_CODES]
        assert len(set(texts)) == len(texts), key
