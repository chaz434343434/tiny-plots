"""See every fella, choose their jobs and put the jobs in order."""

from game.core.fella import Fella
from game.core.sim import Simulation
from game.core.tasks import TaskType
from game.render.palette import WOOD
from game.ui.art import UiArt
from game.ui.make_menu import bonus_text
from game.ui.widgets import Button, Checkbox, Icon, Label, Panel, Row, ScrollList

JOB_NAMES = {TaskType.PLANT: "Plant", TaskType.WATER: "Water", TaskType.WEED: "Pull weeds",
             TaskType.HARVEST: "Harvest", TaskType.CARRY: "Carry", TaskType.FISH: "Fish",
             TaskType.FEED: "Supply", TaskType.COLLECT: "Collect", TaskType.CRAFT: "Craft"}
LEISURE_NAMES = {"sit": "Relaxing", "chat": "Chatting", "wave": "Waving"}
PERSON_HEIGHT = 20


class FellaMenu(Panel):
    def __init__(self, offset, size, sim: Simulation, art: UiArt, on_close):
        super().__init__(offset, size,
                         lambda: f"Fellas, {len(sim.fellas)} of {sim.fella_limit}", on_close)
        self.sim, self.art = sim, art
        self.selected = 0
        width, height = size
        inner = width - 2 * self.PAD
        self.people = ScrollList((self.PAD, 22), (inner, 83))
        self.jobs = ScrollList((self.PAD, 133), (inner, height - 140))
        self.set_children([
            self.people,
            Label((self.PAD, 110), lambda: f"{self.fella.name}'s jobs"),
            Label((self.PAD, 121), "Top of the list comes first", WOOD[1]),
            self.jobs])
        self._shown: tuple | None = None
        self.refresh()

    @property
    def fella(self) -> Fella:
        return self.sim.fellas[self.selected]

    def select(self, fella_id: int) -> None:
        self.selected = fella_id
        self.refresh()
        self.people.scroll_to((fella_id - 1) * (PERSON_HEIGHT + ScrollList.SPACING))

    def refresh(self) -> None:
        shown = (len(self.sim.fellas), self.selected, tuple(self.fella.priority))
        if shown == self._shown:
            return
        if self._shown is None or shown[0] != self._shown[0]:
            self.people.set_rows([self._person(f) for f in self.sim.fellas])
        self.jobs.set_rows([self._job(kind) for kind in self.fella.priority])
        self._shown = shown

    def _person(self, fella: Fella) -> Row:
        def doing() -> str:
            if fella.task is None:
                return LEISURE_NAMES.get(fella.leisure, "Resting")
            return "Delivering" if fella.task.deliver else JOB_NAMES[fella.task.type]

        return Row(PERSON_HEIGHT, [
            Icon((3, 1), (16, 18), self.art.fellas[fella.type.hat]), Label((23, 6), fella.name),
            Label((0, 6), doing, WOOD[1], right=self.people.view.width - 5)],
            lambda: setattr(self, "selected", fella.id), lambda: self.selected == fella.id,
            tip=f"{fella.type.name}\n{bonus_text(fella.type)}")

    def _change(self, action, *args) -> None:
        action(*args)
        self.sim.progress.add("jobs_changed")

    def _job(self, kind: TaskType) -> Row:
        fella, right = self.fella, self.jobs.view.width

        def tip() -> str:
            goal = fella.xp_for_next(kind)
            progress = f"{fella.xp[kind]} of {goal} jobs to next level" if goal else "Top level"
            return f"Works at {fella.work_speed(kind):.0%} speed\n{progress}"

        return Row(19, [
            Checkbox((4, 4), JOB_NAMES[kind], lambda: kind in fella.enabled,
                     lambda: self._change(fella.toggle, kind), right - 70),
            Label((0, 6), lambda: f"Lv {fella.level(kind)}", WOOD[1], right=right - 35),
            Button((right - 31, 3), (13, 13), "", lambda: self._change(fella.move_priority, kind, -1),
                   lambda: fella.priority[0] != kind, image="arrow_up", tip="Do this sooner"),
            Button((right - 16, 3), (13, 13), "", lambda: self._change(fella.move_priority, kind, 1),
                   lambda: fella.priority[-1] != kind, image="arrow_down", tip="Do this later")],
            tip=tip)
