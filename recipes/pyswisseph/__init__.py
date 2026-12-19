"""python-for-android recipe for pyswisseph (Swiss Ephemeris), built from its PyPI source.

The setup.py is switched to its bundled libswe only: no pkg-config look-ups (which would
find the build machine's libraries) and no swephelp/sqlite3 extras (the engine uses none).
"""
from os.path import join

from pythonforandroid.recipe import CompiledComponentsPythonRecipe


class PySwissEphRecipe(CompiledComponentsPythonRecipe):
    name = "pyswisseph"
    version = "2.10.3.2"
    url = "https://files.pythonhosted.org/packages/source/p/pyswisseph/pyswisseph-{version}.tar.gz"
    md5sum = "0d01b42ddf082f41000cf08a85ff18fe"
    depends = ["setuptools"]
    site_packages_name = "swisseph"
    call_hostpython_via_targetpython = False

    def prebuild_arch(self, arch):
        super().prebuild_arch(arch)
        path = join(self.get_build_dir(arch.arch), "setup.py")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        for old, new in (("swe_detection = True", "swe_detection = False"),
                         ("use_swephelp = True", "use_swephelp = False"),
                         ("sqlite3_detection = True", "sqlite3_detection = False")):
            src = src.replace(old, new)
        with open(path, "w", encoding="utf-8") as f:
            f.write(src)


recipe = PySwissEphRecipe()
