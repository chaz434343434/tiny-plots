import pygame
import pytest

from game.core.sim import Simulation
from game.render.world_view import load_item_sprites
from game.ui.hud import TOAST_SECONDS, Hud


@pytest.fixture
def hud():
    pygame.font.init()
    sim = Simulation()
    sim.fellas.clear()
    sim.economy.storage.add("carrot", 4)
    return Hud(sim, pygame.font.Font(None, 16), load_item_sprites(sim.economy.items))


def test_buttons(hud):
    economy = hud.sim.economy
    assert hud.click(hud.auto_button.center) and not economy.auto_sell
    assert hud.click(hud.auto_button.center) and economy.auto_sell
    assert hud.click(hud.sell_button.center) and economy.gold == 12


def test_hud_only_takes_clicks_on_itself(hud):
    assert hud.click(hud.panel.center) and hud.sim.economy.gold == 0
    assert not hud.click((240, 135)) and not hud.click(None)


def test_toast_appears_and_fades(hud):
    hud.update(0.1)
    assert not hud.toasts
    hud.sim.sell_all()
    hud.update(0.1)
    assert hud.toasts[0][0] == "+12 gold"
    hud.draw(pygame.Surface((480, 270)), None)
    hud.update(TOAST_SECONDS)
    assert not hud.toasts


def test_nothing_overlaps_with_every_item_in_storage(hud):
    for item_id in hud.sim.economy.items:
        hud.sim.economy.storage.add(item_id, 9999)
    assert not hud.panel.colliderect(hud.sell_button)
    assert not hud.sell_button.colliderect(hud.auto_button)


def test_button_labels_fit(hud):
    for text, rect in (("Sell all", hud.sell_button), ("Auto-sell: off", hud.auto_button)):
        assert hud.font.size(text)[0] <= rect.width - 4
