import json
from unittest.mock import patch

from click.testing import CliRunner

from dosctl.main import cli


@patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
@patch("dosctl.commands.play.install_game")
def test_play_command_game_not_found(mock_install_game, mock_is_installed):
    """Tests that the play command handles a missing game."""
    runner = CliRunner()
    mock_install_game.side_effect = FileNotFoundError("Game not found")

    result = runner.invoke(cli, ["play", "fake_id"])
    assert result.exit_code == 1
    assert "Error: Game not found" in result.output


class TestPlayNoExec:
    """Tests for the --no-exec flag."""

    @patch("dosctl.commands.play.get_dosbox_launcher")
    @patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
    @patch("dosctl.commands.play.install_game")
    @patch("dosctl.lib.decorators.create_collection")
    def test_no_exec_launches_dosbox_without_command(
        self,
        mock_collection,
        mock_install,
        mock_dosbox_installed,
        mock_launcher,
        tmp_path,
    ):
        """--no-exec should launch DOSBox without running any executable."""
        runner = CliRunner()
        game_path = tmp_path / "game"
        game_path.mkdir()
        mock_install.return_value = ({}, game_path)

        result = runner.invoke(cli, ["play", "abc12345", "--no-exec"])
        assert result.exit_code == 0
        assert "Opening DOSBox at game directory" in result.output

        # Verify launcher was called with command=None
        mock_launcher.return_value.launch_game.assert_called_once()
        call_kwargs = mock_launcher.return_value.launch_game.call_args[1]
        assert call_kwargs["command"] is None

    @patch("dosctl.commands.play.get_dosbox_launcher")
    @patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
    @patch("dosctl.commands.play.install_game")
    @patch("dosctl.lib.decorators.create_collection")
    def test_no_exec_skips_executable_prompt(
        self,
        mock_collection,
        mock_install,
        mock_dosbox_installed,
        mock_launcher,
        tmp_path,
    ):
        """--no-exec should not prompt for an executable."""
        runner = CliRunner()
        game_path = tmp_path / "game"
        game_path.mkdir()
        mock_install.return_value = ({}, game_path)

        with patch("dosctl.commands.play.get_or_prompt_command") as mock_prompt:
            result = runner.invoke(cli, ["play", "abc12345", "--no-exec"])
            assert result.exit_code == 0
            mock_prompt.assert_not_called()

    @patch("dosctl.commands.play.get_dosbox_launcher")
    @patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
    @patch("dosctl.commands.play.install_game")
    @patch("dosctl.lib.decorators.create_collection")
    def test_no_exec_with_floppy(
        self,
        mock_collection,
        mock_install,
        mock_dosbox_installed,
        mock_launcher,
        tmp_path,
    ):
        """--no-exec with --floppy should mount A: drive too."""
        runner = CliRunner()
        game_path = tmp_path / "game"
        game_path.mkdir()
        mock_install.return_value = ({}, game_path)

        result = runner.invoke(cli, ["play", "abc12345", "--no-exec", "--floppy"])
        assert result.exit_code == 0

        # Verify launcher was called with floppy=True and command=None
        call_kwargs = mock_launcher.return_value.launch_game.call_args[1]
        assert call_kwargs["command"] is None
        assert call_kwargs["floppy"] is True

    @patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
    @patch("dosctl.lib.decorators.create_collection")
    def test_no_exec_with_configure_errors(
        self,
        mock_collection,
        mock_dosbox_installed,
    ):
        """--no-exec with --configure should show an error."""
        runner = CliRunner()
        result = runner.invoke(cli, ["play", "abc12345", "--no-exec", "--configure"])
        assert result.exit_code == 2
        assert "--no-exec cannot be used with --configure" in result.output

    @patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
    @patch("dosctl.lib.decorators.create_collection")
    def test_no_exec_with_command_parts_errors(
        self,
        mock_collection,
        mock_dosbox_installed,
    ):
        """--no-exec with command arguments should show an error."""
        runner = CliRunner()
        result = runner.invoke(cli, ["play", "abc12345", "--no-exec", "setup.exe"])
        assert result.exit_code == 2
        assert "--no-exec cannot be used with" in result.output

    @patch("dosctl.commands.play.get_dosbox_launcher")
    @patch("dosctl.commands.play.is_dosbox_installed", return_value=True)
    @patch("dosctl.commands.play.install_game")
    @patch("dosctl.lib.decorators.create_collection")
    def test_no_exec_short_flag(
        self,
        mock_collection,
        mock_install,
        mock_dosbox_installed,
        mock_launcher,
        tmp_path,
    ):
        """Short flag -n should work the same as --no-exec."""
        runner = CliRunner()
        game_path = tmp_path / "game"
        game_path.mkdir()
        mock_install.return_value = ({}, game_path)

        result = runner.invoke(cli, ["play", "abc12345", "-n"])
        assert result.exit_code == 0
        assert "Opening DOSBox at game directory" in result.output
        mock_launcher.return_value.launch_game.assert_called_once()


class TestPlaySavedCommand:
    """A command is checked before it replaces the saved default."""

    def _invoke(self, tmp_path, args, saved=None):
        game_path = tmp_path / "game"
        game_path.mkdir()
        (game_path / "DOOM.EXE").write_text("")
        config_file = tmp_path / "play_config.json"
        if saved is not None:
            config_file.write_text(json.dumps(saved))
        with patch("dosctl.lib.config_store.CONFIG_FILE", config_file), \
             patch("dosctl.lib.config_store.OLD_CONFIG_FILE", tmp_path / "run_config.json"), \
             patch("dosctl.lib.aliases.ALIASES_FILE", tmp_path / "aliases.json"), \
             patch("dosctl.commands.play.is_dosbox_installed", return_value=True), \
             patch("dosctl.commands.play.install_game", return_value=({}, game_path)), \
             patch("dosctl.commands.play.get_dosbox_launcher") as launcher, \
             patch("dosctl.lib.decorators.create_collection") as collection:
            collection.return_value.scope = "tdc"
            result = CliRunner().invoke(cli, ["play", "abc12345", *args])
        stored = json.loads(config_file.read_text()) if config_file.exists() else {}
        return result, stored, launcher

    def test_typo_keeps_the_saved_command(self, tmp_path):
        result, stored, launcher = self._invoke(
            tmp_path, ["typo.exe"], saved={"tdc:abc12345": "DOOM.EXE"})
        assert result.exit_code == 1
        assert "Executable 'typo.exe' not found" in result.output
        assert stored == {"tdc:abc12345": "DOOM.EXE"}
        launcher.return_value.launch_game.assert_not_called()

    def test_broken_saved_command_is_cleared(self, tmp_path):
        result, stored, _ = self._invoke(tmp_path, [], saved={"tdc:abc12345": "GONE.EXE"})
        assert result.exit_code == 1
        assert stored == {}

    def test_dos_style_command_is_accepted_and_saved_per_collection(self, tmp_path):
        result, stored, launcher = self._invoke(tmp_path, ["--", "doom", "-warp", "1"])
        assert result.exit_code == 0
        assert stored == {"tdc:abc12345": "doom -warp 1"}
        launcher.return_value.launch_game.assert_called_once()
