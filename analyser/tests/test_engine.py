import os
from pathlib import Path

import chess
import pytest
from conftest import ScriptedEngine

from blunderdrill.config import AnalyseConfig
from blunderdrill.engine import (
    ENGINE_ENV_VAR,
    EngineNotFoundError,
    EngineProtocol,
    StockfishEngine,
    find_engine,
)


def real_engine_path() -> Path | None:
    import shutil

    candidate = os.environ.get(ENGINE_ENV_VAR) or shutil.which("stockfish")
    return Path(candidate) if candidate and Path(candidate).is_file() else None


needs_engine = pytest.mark.skipif(
    real_engine_path() is None, reason="no Stockfish binary available"
)


class TestFindEngine:
    def test_an_explicit_path_is_used(self, tmp_path):
        binary = tmp_path / "stockfish"
        binary.write_text("")
        assert find_engine(binary) == binary

    def test_a_bad_explicit_path_is_reported(self, tmp_path):
        with pytest.raises(EngineNotFoundError, match="no engine at"):
            find_engine(tmp_path / "missing")

    def test_the_environment_variable_is_used(self, tmp_path, monkeypatch):
        binary = tmp_path / "stockfish"
        binary.write_text("")
        monkeypatch.setenv(ENGINE_ENV_VAR, str(binary))
        assert find_engine() == binary

    def test_a_missing_engine_explains_how_to_fix_it(self, monkeypatch):
        monkeypatch.delenv(ENGINE_ENV_VAR, raising=False)
        monkeypatch.setattr("shutil.which", lambda _: None)
        with pytest.raises(EngineNotFoundError, match="Stockfish not found"):
            find_engine()


def test_the_scripted_engine_satisfies_the_protocol():
    assert isinstance(ScriptedEngine(), EngineProtocol)


@needs_engine
class TestRealEngine:
    @pytest.mark.engine
    def test_reports_its_name(self):
        with StockfishEngine(real_engine_path(), AnalyseConfig(depth=6)) as engine:
            assert "stockfish" in engine.name.lower()

    @pytest.mark.engine
    def test_returns_lines_best_first(self):
        with StockfishEngine(real_engine_path(), AnalyseConfig(depth=8)) as engine:
            lines = engine.analyse_position(chess.Board(), multipv=3)
        assert len(lines) == 3
        assert lines[0].score_cp >= lines[1].score_cp >= lines[2].score_cp

    @pytest.mark.engine
    def test_finds_a_mate_in_one(self):
        # Black is mated by Qxf7.
        board = chess.Board("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4")
        with StockfishEngine(real_engine_path(), AnalyseConfig(depth=8)) as engine:
            lines = engine.analyse_position(board, multipv=1)
        assert lines[0].move.uci() == "h5f7"
        assert lines[0].is_mate is True
        assert lines[0].mate_in == 1

    @pytest.mark.engine
    def test_a_finished_game_has_nothing_to_search(self):
        mated = chess.Board("r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4")
        with StockfishEngine(real_engine_path(), AnalyseConfig(depth=6)) as engine:
            assert engine.analyse_position(mated, multipv=2) == []

    @pytest.mark.engine
    def test_multipv_is_capped_by_the_legal_moves(self):
        # Only one legal move: the king must step out of check.
        board = chess.Board("4k3/8/8/8/8/8/5PPP/6rK w - - 0 1")
        with StockfishEngine(real_engine_path(), AnalyseConfig(depth=6)) as engine:
            assert len(engine.analyse_position(board, multipv=5)) == 1
