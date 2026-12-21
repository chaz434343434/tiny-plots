import pygame
import pytest

from game.core.sim import Simulation
from game.core.tasks import TaskType
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import load_item_sprites
from game.ui.hud import TOAST_SECONDS
from game.ui.root import MENUS, GameUi
from game.ui.tools import Tool
from game.ui.widgets import Button, Checkbox, Label, Row, ScrollList


@pytest.fixture
def ui():
    sim = Simulation()
    sim.economy.gold = 1000
    for i in range(12):                                    # enough to need scrolling
        sim.add_fella(f"Extra {i}", (18, 20))
    ui = GameUi(sim, load_item_sprites(sim.economy.items))
    ui.update(0)
    return ui


def boxes(ui):
    return [box for layer in ui.layers for box in layer.hit_boxes()]


def box_of(ui, wanted):
    """The visible click area of the button with this text."""
    for widget, rect in boxes(ui):
        if isinstance(widget, Button) and (widget.text() if callable(widget.text) else widget.text) == wanted:
            return rect
        if isinstance(widget, Row) and any(isinstance(c, Label) and c.text == wanted
                                           for c in widget.children):
            return rect
    raise AssertionError(f"no {wanted!r} on screen")


def lists_in(ui):
    return [c for c in ui.menus[ui.menu].children if isinstance(c, ScrollList)]


# Layout

@pytest.mark.parametrize("menu", MENUS)
def test_no_click_areas_overlap_at_any_scroll(ui, menu):
    for item_id in ui.sim.economy.items:
        ui.sim.economy.storage.add(item_id, 9999)
    ui.open(menu)
    ui.update(0)
    screen = pygame.Rect((0, 0), INTERNAL_SIZE)
    scrolls = max((box.max_scroll for box in lists_in(ui)), default=0)
    for scroll in range(0, scrolls + 1, 7):
        for box in lists_in(ui):
            box.scroll_to(scroll)
        found = boxes(ui)
        assert len(found) > 5
        for i, (a, rect_a) in enumerate(found):
            assert screen.contains(rect_a)
            for b, rect_b in found[i + 1:]:
                nested = isinstance(a, Row) and b in a.children
                assert nested or not rect_a.colliderect(rect_b), (a, b)


@pytest.mark.parametrize("menu", MENUS)
def test_buttons_and_labels_fit(ui, menu):
    """Text must stay inside its button, and labels inside the visible part of their row."""
    ui.open(menu)
    font = ui.skin.font
    for widget, rect in boxes(ui):
        if isinstance(widget, Button) and not widget.image:
            text = widget.text() if callable(widget.text) else widget.text
            assert font.width(text) <= widget.rect.width - 4, text
    for box in lists_in(ui):
        for row in box.rows:
            labels = [c for c in row.children if isinstance(c, Label)]
            for label in labels:
                text = label.text() if callable(label.text) else label.text
                assert font.width(text) + (0 if label.right else label.offset[0]) <= row.rect.width


def test_scroll_bar_strip_is_never_covered_by_rows(ui):
    ui.open("Fellas")
    people = lists_in(ui)[0]
    assert people.thumb and not people.view.colliderect(people.track)
    before = ui.menus["Fellas"].selected
    for y in range(people.track.top, people.track.bottom, 5):
        ui.click((people.track.centerx, y))
        ui.release()
    assert ui.menus["Fellas"].selected == before


def test_scroll_bar_drag_and_wheel(ui):
    ui.open("Fellas")
    people = lists_in(ui)[0]
    x = people.track.centerx
    ui.click((x, people.thumb.y + 2))
    ui.drag((x, 9999))
    assert people.scroll == people.max_scroll
    ui.drag((x, 0))
    assert people.scroll == 0
    ui.release()
    ui.drag((x, 9999))
    assert people.scroll == 0
    assert ui.wheel(people.view.center, -1) and people.scroll > 0


def test_rows_scrolled_out_of_view_cannot_be_clicked(ui):
    ui.open("Fellas")
    people = lists_in(ui)[0]
    people.scroll_to(people.max_scroll)
    above = (people.view.centerx, people.view.top - 2)
    assert people.rows[0].rect.bottom < people.view.top
    ui.click(above)
    ui.click((people.view.centerx, people.view.bottom + 1))
    assert ui.menus["Fellas"].selected == 0


# Input order

def test_ui_uses_every_click_inside_it_and_none_outside(ui):
    ui.open("Shop")
    panel = ui.menus["Shop"].rect
    gold = ui.sim.economy.gold
    for pos in (panel.topleft, (panel.right - 1, panel.bottom - 1), ui.hud.panel.rect.center):
        assert ui.contains(pos) and ui.click(pos)
    assert ui.sim.economy.gold == gold
    for pos in ((panel.right, 100), (300, 135), None):
        assert not ui.contains(pos) and not ui.click(pos) and not ui.wheel(pos, 1)


def test_back_puts_the_tool_away_before_closing_the_menu(ui):
    ui.open("Seeds")
    ui.click(box_of(ui, "Carrot").center)
    assert (ui.tools.tool, ui.tools.choice) == (Tool.SEED, "carrot")
    ui.back()
    assert ui.tools.tool is Tool.NONE and ui.menu == "Seeds"
    ui.back()
    assert ui.menu is None


# Doing everything by mouse

def test_toolbar_opens_and_closes_menus(ui):
    for name in MENUS:
        ui.click(box_of(ui, name).center)
        assert ui.menu == name
    ui.click(box_of(ui, MENUS[-1]).center)
    assert ui.menu is None


def test_seed_menu_plants_and_clears(ui):
    world = ui.sim.world
    ui.open("Seeds")
    ui.click(box_of(ui, "Carrot").center)
    assert ui.tools.use(world.get(18, 21)) and ui.tools.use(world.get(19, 21), dragging=True)
    assert world.get(19, 21).planned == "carrot"
    ui.click(box_of(ui, "Clear plots").center)
    ui.tools.use(world.get(18, 21))
    assert list(world.plots) == [(19, 21)]
    ui.click(box_of(ui, "Wheat").center)                   # locked, so it leads to the shop
    assert ui.menu == "Shop"


def test_replant_checkbox(ui):
    ui.open("Seeds")
    box = next(r for w, r in boxes(ui) if isinstance(w, Checkbox))
    ui.click(box.center)
    ui.tools.pick(Tool.SEED, "carrot")
    ui.tools.use(ui.sim.world.get(18, 21))
    assert not ui.sim.world.get(18, 21).replant


def test_shop_unlocks_and_sells_land(ui):
    ui.open("Shop")
    cost = ui.sim.world.crops["wheat"].unlock_cost
    ui.click(box_of(ui, f"{cost} gold").center)
    assert "wheat" in ui.sim.unlocked and ui.sim.economy.gold == 1000 - cost
    ui.click(box_of(ui, "Land tile").center)
    assert ui.tools.use(ui.sim.world.get(16, 18)) and ui.sim.world.get(16, 18).owned
    assert not ui.tools.use(ui.sim.world.get(5, 5))
    assert ui.hud.toasts[-1][0] == "Must touch your land"


def test_build_move_and_demolish(ui):
    world, tools = ui.sim.world, ui.tools
    ui.open("Build")
    ui.click(box_of(ui, "Storage Crate").center)
    assert tools.ghost == "crate" and tools.use(world.get(20, 22))
    assert not tools.use(world.get(21, 22), dragging=True)     # no accidental rows of crates
    ui.click(box_of(ui, "Move").center)
    tools.use(world.get(20, 22))
    assert tools.moving and tools.ghost == "crate"
    tools.use(world.get(21, 22))
    assert world.building_at(21, 22) and not world.building_at(20, 22) and not tools.moving
    ui.click(box_of(ui, "Demolish").center)
    tools.use(world.get(21, 22))
    assert not world.building_at(21, 22)
    assert not tools.use(world.get(18, 17))                    # the only crate left


def test_fella_menu_changes_jobs(ui):
    ui.open_fella(0)
    fella, menu = ui.sim.fellas[0], ui.menus["Fellas"]
    first, second = fella.priority[:2]
    row = menu.jobs.rows[0]
    ui.click(row.children[0].rect.center)
    assert first not in fella.enabled
    ui.click(row.children[3].rect.center)                      # move down
    assert fella.priority[:2] == [second, first]
    ui.update(0)
    assert menu.jobs.rows[1].children[0].get() is False        # the list follows
    ui.click(menu.jobs.rows[0].children[2].rect.center)        # already on top
    assert fella.priority[:2] == [second, first]


def test_selecting_a_fella_scrolls_to_them(ui):
    ui.open_fella(13)
    people = ui.menus["Fellas"].people
    assert people.view.contains(people.rows[13].rect)
    assert ui.menus["Fellas"].fella.name == "Extra 11"


# HUD

def test_hud_buttons_and_toast(ui):
    economy = ui.sim.economy
    economy.storage.add("carrot", 4)
    ui.update(0.1)
    ui.click(box_of(ui, "Auto-sell on").center)
    assert not economy.auto_sell
    ui.click(box_of(ui, "Sell all").center)
    assert economy.gold == 1012
    ui.update(0.1)
    assert ui.hud.toasts[0][0] == "+12 gold"
    ui.update(TOAST_SECONDS)
    assert not ui.hud.toasts


def test_everything_draws(ui):
    surface = pygame.Surface(INTERNAL_SIZE)
    for name in (None, *MENUS):
        ui.menu = name
        for tool, choice in ((Tool.NONE, ""), (Tool.SEED, "carrot"), (Tool.BUILD, "crate"),
                             (Tool.MOVE, ""), (Tool.DEMOLISH, ""), (Tool.LAND, ""), (Tool.CLEAR, "")):
            ui.tools.tool, ui.tools.choice = tool, choice
            for mouse in (None, (20, 60), (250, 130), (470, 260)):
                ui.draw(surface, mouse, ui.sim.world.get(18, 17))
    assert TaskType.CARRY in ui.sim.fellas[0].priority
