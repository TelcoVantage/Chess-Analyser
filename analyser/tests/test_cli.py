import json
from pathlib import Path

import pytest
from conftest import ScriptedEngine
from test_analysis import blunder_script, make_pgn

from blunderdrill.cli import main


class FakeEngine(ScriptedEngine):
    """A scripted engine that can stand in for the real process."""

    def __enter__(self) -> "FakeEngine":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None


@pytest.fixture
def install_engine(monkeypatch):
    def install(script=None):
        engine = FakeEngine(script or blunder_script())
        monkeypatch.setattr("blunderdrill.cli.find_engine", lambda *_: Path("/fake/stockfish"))
        monkeypatch.setattr("blunderdrill.cli.StockfishEngine", lambda *_args, **_kwargs: engine)
        return engine

    return install


@pytest.fixture
def pgn_with_a_blunder(tmp_path) -> Path:
    path = tmp_path / "game.pgn"
    path.write_text(make_pgn().pgn)
    return path


def run(*argv) -> int:
    return main(list(argv))


def analyse_args(pgn: Path, out: Path, tmp_path: Path) -> list[str]:
    return [
        "analyse",
        "--pgn",
        str(pgn),
        "--user",
        "me",
        "--out",
        str(out),
        "--cache",
        str(tmp_path / "cache"),
        "--quiet",
    ]


class TestAnalyse:
    def test_writes_the_puzzle_it_finds(self, install_engine, pgn_with_a_blunder, tmp_path):
        install_engine()
        out = tmp_path / "puzzles.json"
        assert run(*analyse_args(pgn_with_a_blunder, out, tmp_path)) == 0

        data = json.loads(out.read_text())
        assert data["schema_version"] == 1
        assert data["puzzle_count"] == 1
        assert data["puzzles"][0]["played_move_san"] == "Ng5"
        assert data["puzzles"][0]["best_move_san"] == "d3"

    def test_a_second_run_adds_nothing_and_changes_nothing(
        self, install_engine, pgn_with_a_blunder, tmp_path
    ):
        install_engine()
        out = tmp_path / "puzzles.json"
        args = [*analyse_args(pgn_with_a_blunder, out, tmp_path), "--reanalyse"]
        run(*args)
        first = out.read_text()
        run(*args)
        assert out.read_text() == first

    def test_the_cache_stops_a_game_being_analysed_twice(
        self, install_engine, pgn_with_a_blunder, tmp_path, capsys
    ):
        install_engine()
        out = tmp_path / "puzzles.json"
        args = analyse_args(pgn_with_a_blunder, out, tmp_path)
        run(*args)
        run(*args)
        assert "already analysed" in capsys.readouterr().out

    def test_a_dry_run_writes_nothing(self, install_engine, pgn_with_a_blunder, tmp_path):
        install_engine()
        out = tmp_path / "puzzles.json"
        assert run(*analyse_args(pgn_with_a_blunder, out, tmp_path), "--dry-run") == 0
        assert not out.exists()

    def test_the_summary_names_the_themes(
        self, install_engine, pgn_with_a_blunder, tmp_path, capsys
    ):
        install_engine()
        out = tmp_path / "puzzles.json"
        run(*analyse_args(pgn_with_a_blunder, out, tmp_path))
        printed = capsys.readouterr().out
        assert "blunderdrill run summary" in printed
        assert "hung piece" in printed
        assert "puzzles added" in printed

    def test_a_missing_user_is_refused(self, install_engine, pgn_with_a_blunder, tmp_path):
        install_engine()
        assert run("analyse", "--pgn", str(pgn_with_a_blunder), "--user", "") == 2

    def test_a_nonsense_since_window_is_refused(self, install_engine, tmp_path):
        install_engine()
        code = run("analyse", "--source", "lichess", "--user", "me", "--since", "soon")
        assert code == 2

    def test_a_missing_pgn_is_refused(self, install_engine, tmp_path):
        install_engine()
        assert run("analyse", "--pgn", str(tmp_path / "nope.pgn"), "--user", "me") == 2

    def test_a_missing_engine_is_refused(self, monkeypatch, pgn_with_a_blunder, tmp_path):
        from blunderdrill.engine import EngineNotFoundError

        def explode(*_args):
            raise EngineNotFoundError("Stockfish not found")

        monkeypatch.setattr("blunderdrill.cli.find_engine", explode)
        out = tmp_path / "puzzles.json"
        assert run(*analyse_args(pgn_with_a_blunder, out, tmp_path)) == 2

    def test_a_corrupt_puzzle_file_is_refused_before_any_work(
        self, install_engine, pgn_with_a_blunder, tmp_path
    ):
        install_engine()
        out = tmp_path / "puzzles.json"
        out.write_text("{broken")
        assert run(*analyse_args(pgn_with_a_blunder, out, tmp_path)) == 2

    def test_the_username_can_come_from_the_environment(
        self, install_engine, pgn_with_a_blunder, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("CHESS_USER", "me")
        install_engine()
        out = tmp_path / "puzzles.json"
        code = main(
            [
                "analyse",
                "--pgn",
                str(pgn_with_a_blunder),
                "--out",
                str(out),
                "--cache",
                str(tmp_path / "cache"),
                "--quiet",
            ]
        )
        assert code == 0
        assert json.loads(out.read_text())["puzzle_count"] == 1


class TestExport:
    @pytest.fixture
    def puzzles(self, install_engine, pgn_with_a_blunder, tmp_path) -> Path:
        install_engine()
        out = tmp_path / "puzzles.json"
        run(*analyse_args(pgn_with_a_blunder, out, tmp_path))
        return out

    def test_writes_pgn(self, puzzles, tmp_path):
        out = tmp_path / "puzzles.pgn"
        assert run("export", "--format", "pgn", "--in", str(puzzles), "--out", str(out)) == 0
        text = out.read_text()
        assert "[FEN " in text
        assert "the move to find" in text

    def test_the_exported_pgn_can_be_read_back(self, puzzles, tmp_path):
        import chess.pgn

        out = tmp_path / "puzzles.pgn"
        run("export", "--format", "pgn", "--in", str(puzzles), "--out", str(out))
        with out.open() as handle:
            game = chess.pgn.read_game(handle)
        assert game is not None
        assert game.board().fen() == game.headers["FEN"]

    def test_writes_json(self, puzzles, tmp_path):
        out = tmp_path / "subset.json"
        run("export", "--format", "json", "--in", str(puzzles), "--out", str(out))
        assert isinstance(json.loads(out.read_text()), list)

    def test_writes_an_anki_package(self, puzzles, tmp_path):
        import zipfile

        pytest.importorskip("genanki")
        out = tmp_path / "deck.apkg"
        assert run("export", "--format", "apkg", "--in", str(puzzles), "--out", str(out)) == 0
        with zipfile.ZipFile(out) as package:
            assert "collection.anki2" in package.namelist()
            assert "media" in package.namelist()

    def test_filters_by_theme(self, puzzles, tmp_path):
        out = tmp_path / "subset.json"
        run(
            "export",
            "--format",
            "json",
            "--in",
            str(puzzles),
            "--out",
            str(out),
            "--theme",
            "hung-piece",
        )
        assert len(json.loads(out.read_text())) == 1

    def test_an_empty_filter_result_is_an_error(self, puzzles, tmp_path):
        out = tmp_path / "subset.json"
        code = run(
            "export",
            "--format",
            "json",
            "--in",
            str(puzzles),
            "--out",
            str(out),
            "--theme",
            "missed-mate",
        )
        assert code == 1

    def test_filters_by_phase(self, puzzles, tmp_path):
        out = tmp_path / "subset.json"
        code = run(
            "export",
            "--format",
            "json",
            "--in",
            str(puzzles),
            "--out",
            str(out),
            "--phase",
            "endgame",
        )
        assert code == 1

    def test_respects_a_limit(self, puzzles, tmp_path):
        out = tmp_path / "subset.json"
        run(
            "export",
            "--format",
            "json",
            "--in",
            str(puzzles),
            "--out",
            str(out),
            "--limit",
            "1",
        )
        assert len(json.loads(out.read_text())) == 1

    def test_a_missing_input_file_gives_no_puzzles(self, tmp_path):
        out = tmp_path / "subset.json"
        code = run(
            "export",
            "--format",
            "json",
            "--in",
            str(tmp_path / "nope.json"),
            "--out",
            str(out),
        )
        assert code == 1


def test_version_is_reported():
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
