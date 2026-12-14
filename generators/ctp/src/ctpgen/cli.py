# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: Apache-2.0

"""Command-line interface for CTP table generation."""

from pathlib import Path
from typing import Annotated

import typer

from ctpgen import norm, params, templates, testplans

app = typer.Typer(context_settings={"help_option_names": ["-h", "--help"]}, add_completion=False)

# Where make -C docs/ctp norm-rules puts the pinned norm-rules.json, relative to the repository root
NORM_RULES = Path("docs/ctp/build/norm-rules.json")
NormRulesOption = Annotated[
    Path,
    typer.Option(
        "--norm-rules",
        exists=True,
        dir_okay=False,
        help="The ISA manual's norm-rules.json, from make -C docs/ctp norm-rules",
    ),
]
OutputArgument = Annotated[Path, typer.Argument(dir_okay=False, help="Output YAML file")]


@app.command()
def docs(
    out: Annotated[Path, typer.Option("-o", "--output", file_okay=False, help="Output directory")],
    root: Annotated[Path, typer.Option(exists=True, file_okay=False, help="riscv-arch-test checkout")] = Path(),
    norm_rules: NormRulesOption = NORM_RULES,
) -> None:
    """Generate the test plan, normative rule and parameter tables that the CTP includes."""
    root = root.resolve()
    rules = norm.load_rules(norm_rules)
    norm_files = norm.load_norm_files(root / "coverpoints/norm", rules)
    params.write_tables(root, out / "param")
    norm.write_tables(root, rules, norm_files, out / "norm")
    testplans.write_tables(root, rules, norm_files, out / "testplans")


@app.command()
def chapter_template(
    chapter: Annotated[str, typer.Argument(help="ISA manual chapter title, e.g. 'Atomic Instructions'")],
    output: OutputArgument,
    norm_rules: NormRulesOption = NORM_RULES,
) -> None:
    """Write a coverpoints/norm YAML file that maps every rule of an ISA manual chapter to no coverpoints."""
    output.write_text(templates.chapter_template(norm.load_rules(norm_rules), chapter), encoding="utf-8")


@app.command()
def testplan_template(
    testplan: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="CSV test plan")],
    output: OutputArgument,
    norm_rules: NormRulesOption = NORM_RULES,
) -> None:
    """Write a coverpoints/norm YAML file that maps each instruction's <instr>_op rule to its CSV coverpoints."""
    output.write_text(templates.testplan_template(norm.load_rules(norm_rules), testplan), encoding="utf-8")
