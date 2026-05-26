from __future__ import annotations

from pathlib import Path

import click

from frtb_align.common.io import read_yaml_config
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.parse.adapters._fedreg_url import FederalRegisterUrlConfig
from frtb_align.parse.adapters.bcbs import BcbsConfig
from frtb_align.parse.adapters.bcbs import parse_file as parse_bcbs_file
from frtb_align.parse.adapters.bcbs import write_outputs as write_bcbs_outputs
from frtb_align.parse.adapters.eurlex import EurlexConfig
from frtb_align.parse.adapters.eurlex import parse_file as parse_eurlex_file
from frtb_align.parse.adapters.eurlex import write_outputs as write_eurlex_outputs
from frtb_align.parse.adapters.fedreg import FedregConfig
from frtb_align.parse.adapters.fedreg import parse_file as parse_fedreg_file
from frtb_align.parse.adapters.fedreg import write_outputs as write_fedreg_outputs


@click.command()
@click.option(
    "--doc",
    "doc_id",
    required=True,
    type=click.Choice(["BCBS", "US_NPR_2023", "US_NPR_2026", "EU"]),
)
@click.option(
    "--config",
    "config_path",
    default="ingestion-pipeline/libs/frtb_align/config/pipeline.yaml",
    type=click.Path(path_type=Path),
)
def main(doc_id: str, config_path: Path) -> None:
    run_id = configure_logging()
    config = read_yaml_config(config_path)
    parsed_dir = Path(config["paths"]["parsed_dir"])

    if doc_id == "BCBS":
        _parse_bcbs(config, parsed_dir, run_id, doc_id)
    elif doc_id == "US_NPR_2023":
        _parse_fedreg(config, "us_npr_2023", parsed_dir, run_id, doc_id)
    elif doc_id == "US_NPR_2026":
        _parse_fedreg(config, "us_npr_2026", parsed_dir, run_id, doc_id)
    elif doc_id == "EU":
        _parse_eu(config, parsed_dir, run_id, doc_id)


def _parse_bcbs(config: dict[str, object], parsed_dir: Path, run_id: str, doc_id: str) -> None:
    bcbs_config = config["bcbs"]
    if not isinstance(bcbs_config, dict):
        raise TypeError("bcbs config must be a mapping")
    adapter_config = BcbsConfig(
        doc_id=str(bcbs_config["doc_id"]),
        source_file=Path(str(bcbs_config["source_file"])),
        inforce=str(bcbs_config["inforce"]),
        published=str(bcbs_config["published"]),
    )
    with stage_timer("parse", run_id=run_id, doc_id=doc_id):
        result = parse_bcbs_file(adapter_config)
        write_bcbs_outputs(result, parsed_dir / doc_id)
    click.echo(f"parsed {doc_id}: {result.index.scope_counts}")


def _parse_fedreg(
    config: dict[str, object], config_key: str, parsed_dir: Path, run_id: str, doc_id: str
) -> None:
    fedreg_config = config[config_key]
    if not isinstance(fedreg_config, dict):
        raise TypeError("us_npr_2023 config must be a mapping")
    url_config = fedreg_config["federal_register"]
    if not isinstance(url_config, dict):
        raise TypeError("federal_register config must be a mapping")
    adapter_config = FedregConfig(
        doc_id=str(fedreg_config["doc_id"]),
        source_file=Path(str(fedreg_config["source_file"])),
        url=FederalRegisterUrlConfig(
            year=str(url_config["year"]),
            month=str(url_config["month"]),
            day=str(url_config["day"]),
            fr_doc_no=str(url_config["fr_doc_no"]),
            slug=str(url_config["slug"]),
        ),
        html_file=Path(str(fedreg_config["html_file"])) if "html_file" in fedreg_config else None,
        html_assets_dir=(
            Path(str(fedreg_config["html_assets_dir"]))
            if "html_assets_dir" in fedreg_config
            else None
        ),
    )
    with stage_timer("parse", run_id=run_id, doc_id=doc_id):
        result = parse_fedreg_file(adapter_config)
        write_fedreg_outputs(result, parsed_dir / doc_id)
    click.echo(f"parsed {doc_id}: {result.index.scope_counts}")


def _parse_eu(config: dict[str, object], parsed_dir: Path, run_id: str, doc_id: str) -> None:
    eu_config = config["eu"]
    if not isinstance(eu_config, dict):
        raise TypeError("eu config must be a mapping")
    adapter_config = EurlexConfig(
        doc_id=str(eu_config["doc_id"]),
        source_file=Path(str(eu_config["source_file"])),
        celex_id=str(eu_config["celex_id"]),
    )
    with stage_timer("parse", run_id=run_id, doc_id=doc_id):
        result = parse_eurlex_file(adapter_config)
        write_eurlex_outputs(result, parsed_dir / doc_id)
    click.echo(f"parsed {doc_id}: {result.index.scope_counts}")


if __name__ == "__main__":
    main()
