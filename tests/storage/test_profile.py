"""The client's profile: the name and color their report carries."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from dataguia.container import Container
from dataguia.settings import Settings
from dataguia.storage.profile import BRAND_COLORS, Profile


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def test_a_company_starts_without_a_profile(container: Container) -> None:
    assert container.profiles.get("acme") is None


def test_the_profile_is_saved_and_logged(container: Container) -> None:
    profile = Profile(name="  Ferretería   El Tornillo ", color=BRAND_COLORS[1])
    container.profiles.save("acme", "ana", profile)
    saved = container.profiles.get("acme")
    assert saved == Profile(name="Ferretería El Tornillo", color=BRAND_COLORS[1])
    container.profiles.save("acme", "ana", Profile(name="El Tornillo", color=BRAND_COLORS[0]))
    assert container.profiles.get("acme") == Profile(name="El Tornillo", color=BRAND_COLORS[0])
    actions = [entry.action for entry in container.audit.list("acme")]
    assert actions.count("profile_saved") == 2


@pytest.mark.parametrize(
    "values",
    [{"name": "", "color": BRAND_COLORS[0]}, {"name": "x" * 81, "color": BRAND_COLORS[0]}],
)
def test_a_name_must_fit(values: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        Profile.model_validate(values)


def test_only_colors_of_the_list() -> None:
    with pytest.raises(ValidationError):
        Profile(name="Acme", color="#000000; background: url(x)")


def test_profiles_stay_in_their_company(container: Container) -> None:
    container.profiles.save("acme", "ana", Profile(name="Acme", color=BRAND_COLORS[0]))
    assert container.profiles.get("beta") is None


def test_the_profile_comes_back_from_a_backup(container: Container, tmp_path: Path) -> None:
    container.uploads.load("acme", "ana", "ventas.csv", b"Fecha,Total\n01/01/2026,5\n")
    container.profiles.save("acme", "ana", Profile(name="Acme", color=BRAND_COLORS[3]))
    other = Container(Settings(data_dir=tmp_path / "otra"))
    other.backup.restore("acme", "ana", container.backup.build("acme", "ana"))
    assert other.profiles.get("acme") == Profile(name="Acme", color=BRAND_COLORS[3])
