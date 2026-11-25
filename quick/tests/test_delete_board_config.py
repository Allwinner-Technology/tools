#!/usr/bin/env python3

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "delete_board_config"
BOARD = "delete_me"
DEVICE = "v861_e907"
SYMBOL = "PROJECT_V861_E907_DELETE_ME"


class DeleteBoardConfigTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.top = Path(self.temporary_directory.name)
        self.device_board = (
            self.top / "device/config/chips/v861/configs" / BOARD
        )
        board_config = self.device_board / "openwrt/BoardConfig.mk"
        board_config.parent.mkdir(parents=True)
        board_config.write_text(
            "LICHEE_RTOS_PROJECT_NAME:={}_{}\n".format(DEVICE, BOARD),
            encoding="utf-8",
        )

        self.openwrt_target = self.top / "openwrt/target/v861/v861-delete_me"
        self.openwrt_target.mkdir(parents=True)

        self.rtos_board = self.top / "rtos/board" / DEVICE / BOARD
        self.rtos_project = self.top / "rtos/lichee/rtos/projects" / DEVICE / BOARD
        self.rtos_board.mkdir(parents=True)
        self.rtos_project.mkdir(parents=True)

        self.kconfig = self.top / "rtos/lichee/rtos/projects/Kconfig"
        self.kconfig.parent.mkdir(parents=True, exist_ok=True)
        self.kconfig.write_text(
            """choice
    prompt "Configure Application"
    default {symbol}

config PROJECT_V861_E907_KEEP
    bool "keep"

config {symbol}
    bool "delete me"
    select PROJECT_V861_E907
    ---help---
        generated board

endchoice
""".format(symbol=SYMBOL),
            encoding="utf-8",
        )
        self.makefile = self.kconfig.parent / DEVICE / "Makefile"
        self.makefile.parent.mkdir(parents=True, exist_ok=True)
        self.makefile.write_text(
            "obj-$(CONFIG_{}) += {}/\n".format(SYMBOL, BOARD)
            + "obj-$(CONFIG_PROJECT_V861_E907_KEEP) += keep/\n",
            encoding="utf-8",
        )

        self.output_file = self.top / "out/v861/delete_me/openwrt/firmware.bin"
        self.output_file.parent.mkdir(parents=True)
        self.output_file.write_text("output", encoding="utf-8")

        self.buildconfig = self.top / ".buildconfig"
        self.buildconfig.write_text(
            "\n".join(
                [
                    "export LICHEE_TOP_DIR={}".format(self.top),
                    "export LICHEE_IC=v861",
                    "export LICHEE_BOARD=base_board",
                    "export LICHEE_LINUX_DEV=openwrt",
                    "export LICHEE_KERN_VER=linux-6.6",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def run_script(self, *arguments, input_text=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.buildconfig)] + list(arguments),
            input=input_text,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_deletes_board_artifacts_and_rtos_references(self):
        result = self.run_script(BOARD, "--yes")

        self.assertEqual(result.returncode, 0, result.stderr)
        for path in (
            self.device_board,
            self.openwrt_target,
            self.rtos_board,
            self.rtos_project,
        ):
            self.assertFalse(path.exists(), str(path))
        self.assertNotIn(SYMBOL, self.kconfig.read_text(encoding="utf-8"))
        self.assertNotIn(SYMBOL, self.makefile.read_text(encoding="utf-8"))
        self.assertIn(
            "PROJECT_V861_E907_KEEP", self.makefile.read_text(encoding="utf-8")
        )
        self.assertTrue(self.output_file.is_file())

    def test_dry_run_changes_nothing(self):
        original_kconfig = self.kconfig.read_text(encoding="utf-8")

        result = self.run_script(BOARD, "--dry-run")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Dry run only", result.stdout)
        self.assertTrue(self.device_board.is_dir())
        self.assertTrue(self.openwrt_target.is_dir())
        self.assertEqual(original_kconfig, self.kconfig.read_text(encoding="utf-8"))

    def test_requires_exact_confirmation(self):
        result = self.run_script(BOARD, input_text="no\n")

        self.assertEqual(result.returncode, 1)
        self.assertIn("Deletion cancelled", result.stdout)
        self.assertTrue(self.device_board.is_dir())

    def test_rejects_unsafe_board_name(self):
        result = self.run_script("../delete_me", "--yes")

        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid board name", result.stderr.lower())
        self.assertTrue(self.device_board.is_dir())


if __name__ == "__main__":
    unittest.main()
