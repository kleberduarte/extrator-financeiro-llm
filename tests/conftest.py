from pathlib import Path

import pytest

from extrator.sinteticos import gerar_dataset


@pytest.fixture(scope="session")
def dataset(tmp_path_factory) -> Path:
    destino = tmp_path_factory.mktemp("dataset")
    gerar_dataset(destino)
    return destino
