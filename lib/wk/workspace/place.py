"""What every module of the lane starts from: a machine's conf and wk home, its SDK image and upstream's SDK checkout."""

from wk.webkit import PROJECT


def place(inv, machine):
    """(the machine's Conf, its wk home)."""
    return inv.fleet.here if machine is inv.here else inv.fleet.get(machine.name), inv.wk_home_on(machine)


def image(conf):
    return PROJECT["sdk_image"]


def sdk_name():
    """The name, under the wk home's `cache/`, of the sdk role's checkout of webkit-container-sdk: at the image's own tag,
    whose `wkdev-create` makes a container of that image and no other."""
    return "webkit-container-sdk-" + PROJECT["sdk_image"].rsplit(":", 1)[1]


def sdk(home):
    return "%s/cache/%s" % (home, sdk_name())
