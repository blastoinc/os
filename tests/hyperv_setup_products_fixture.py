"""Check the same GTK product decision shipped to the disposable guest, without a display."""
from dataclasses import dataclass

from hyperv_setup import products_skipped


@dataclass
class Menu:
    name: str | None
    action: str | None = "skip"

    def get_accessible(self):
        return self

    def get_name(self):
        return self.name

    def get_active_id(self):
        return self.action


def measure(scenario):
    if not 0 <= scenario <= 33:
        raise AssertionError("Unknown Desktop product page case")
    menus = [Menu(name) for name in ("Vibe", "Pulse", "Bots", "Node", "Command Center", "Core")]
    checks = []
    if scenario == 1:
        menus.reverse()
    elif scenario == 2:
        menus.clear()
    elif scenario == 3:
        menus.pop()
    elif scenario == 4:
        menus.append(Menu("Other"))
    elif 5 <= scenario <= 7:
        menus[-1].name = ("Node", None, "Other")[scenario - 5]
    elif 8 <= scenario <= 10:
        checks = ([False], [True], [False, False])[scenario - 8]
    elif 11 <= scenario <= 14:
        menus[0].action = (None, "", "other", "required")[scenario - 11]
    elif scenario == 15:
        menus[-1].action = "required"
    elif scenario >= 16:
        action, product = divmod(scenario - 16, 6)
        menus[product].action = ("install", "link", "install-link")[action]
    return int(products_skipped(menus, checks))
