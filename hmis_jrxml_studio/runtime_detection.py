"""JDK and iReport/JasperReports installation discovery."""

import glob
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import winreg
except ImportError:
    winreg = None


def _verify_jdk_dir(jdk_dir):
    """Return Java and javac executable paths when a directory contains a working JDK."""
    if not jdk_dir or not jdk_dir.is_dir():
        return None
    bin_dir = jdk_dir / "bin"
    java_exe = bin_dir / ("java.exe" if sys.platform == "win32" else "java")
    javac_exe = bin_dir / ("javac.exe" if sys.platform == "win32" else "javac")
    if not (java_exe.is_file() and javac_exe.is_file()):
        return None
    try:
        result = subprocess.run(
            [str(javac_exe), "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if result.returncode == 0:
            return str(java_exe), str(javac_exe)
    except Exception:
        pass
    return None


def _jdk8_sort_key(path):
    """Prefer JDK 8 (1.8) with the highest update number when several are installed."""
    name = path.name.lower()
    is_jdk8 = 1 if ("1.8" in name or "jdk8" in name or "jdk-8" in name) else 0
    match = re.search(r"(?:1\.8\.0_|jdk-?8u?)(\d+)", name)
    build_num = int(match.group(1)) if match else 0
    return is_jdk8, build_num


def find_jdk8():
    """Locate a usable JDK, preferring JDK 8, via environment, registry, and common paths."""
    candidates = []
    env_java_home = os.environ.get("JAVA_HOME")
    if env_java_home:
        candidates.append(Path(env_java_home))

    which_javac = shutil.which("javac")
    if which_javac:
        candidates.append(Path(which_javac).resolve().parent.parent)

    if winreg is not None:
        registry_paths = (
            r"SOFTWARE\JavaSoft\Java Development Kit",
            r"SOFTWARE\Eclipse Adoptium\JDK",
            r"SOFTWARE\AdoptOpenJDK\JDK",
            r"SOFTWARE\Amazon\Corretto\JDK",
            r"SOFTWARE\Azul Systems\Zulu",
        )
        views = (
            getattr(winreg, "KEY_WOW64_64KEY", 0),
            getattr(winreg, "KEY_WOW64_32KEY", 0),
        )
        for view in views:
            for registry_path in registry_paths:
                try:
                    key = winreg.OpenKey(
                        winreg.HKEY_LOCAL_MACHINE,
                        registry_path,
                        0,
                        winreg.KEY_READ | view,
                    )
                except OSError:
                    continue
                with key:
                    index = 0
                    while True:
                        try:
                            subkey_name = winreg.EnumKey(key, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            with winreg.OpenKey(key, subkey_name) as subkey:
                                for value_name in ("JavaHome", "InstallationPath"):
                                    try:
                                        value, _ = winreg.QueryValueEx(
                                            subkey, value_name
                                        )
                                        if value:
                                            candidates.append(Path(value))
                                    except OSError:
                                        pass
                                try:
                                    with winreg.OpenKey(
                                        subkey, r"hotspot\MSI"
                                    ) as msi_key:
                                        value, _ = winreg.QueryValueEx(msi_key, "Path")
                                        if value:
                                            candidates.append(Path(value))
                                except OSError:
                                    pass
                        except OSError:
                            continue

    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    search_roots = [
        Path(program_files_x86) / "Java",
        Path(program_files) / "Java",
        Path(program_files) / "Eclipse Adoptium",
        Path(program_files) / "AdoptOpenJDK",
        Path(program_files) / "Amazon Corretto",
        Path(program_files) / "Zulu",
        Path(r"C:\Java"),
    ]
    for root in search_roots:
        if root.is_dir():
            try:
                candidates.extend(child for child in root.iterdir() if child.is_dir())
            except OSError:
                pass

    unique_candidates = list(
        dict.fromkeys(p.resolve() for p in candidates if p.exists())
    )
    unique_candidates.sort(key=_jdk8_sort_key, reverse=True)
    for jdk_path in unique_candidates:
        verified = _verify_jdk_dir(jdk_path)
        if verified:
            java_exe, javac_exe = verified
            return {"jdk_home": str(jdk_path), "java": java_exe, "javac": javac_exe}
    return None


def _collect_jasper_jars(jasper_home):
    """Return JAR files under an iReport or JasperReports installation containing JasperReports."""
    if not jasper_home or not jasper_home.is_dir():
        return []
    try:
        jars = sorted(str(path) for path in jasper_home.rglob("*.jar"))
    except OSError:
        return []
    if any(Path(jar).name.lower().startswith("jasperreports-") for jar in jars):
        return jars
    return []


def _build_jasper_classpath(jars, force_windows=None):
    """Use Java directory wildcards when a large Windows classpath risks WinError 206."""
    paths = [Path(jar).resolve() for jar in jars]
    explicit = os.pathsep.join(str(path) for path in paths)
    is_windows = os.name == "nt" if force_windows is None else bool(force_windows)
    if not is_windows or len(explicit) < 24000:
        return explicit

    by_directory = {}
    for path in paths:
        by_directory.setdefault(path.parent, []).append(path)

    compact = []
    for directory, included_paths in by_directory.items():
        try:
            on_disk = {
                os.path.normcase(os.path.abspath(str(path)))
                for path in directory.iterdir()
                if path.is_file() and path.suffix.lower() == ".jar"
            }
        except OSError:
            on_disk = set()
        included = {
            os.path.normcase(os.path.abspath(str(path))) for path in included_paths
        }
        if on_disk and on_disk.issubset(included):
            compact.append(str(directory / "*"))
        else:
            compact.extend(str(path) for path in included_paths)

    compressed = os.pathsep.join(compact)
    return compressed if len(compressed) < len(explicit) else explicit


def find_ireport_home(explicit_home=None):
    """Locate an iReport/JasperReports installation and collect its runtime classpath."""
    candidates = []
    if explicit_home:
        candidates.append(Path(explicit_home))
    for env_name in ("JASPER_HOME", "IREPORT_HOME"):
        if os.environ.get(env_name):
            candidates.append(Path(os.environ[env_name]))

    if winreg is not None:
        uninstall_keys = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        )
        for uninstall_key in uninstall_keys:
            try:
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, uninstall_key)
            except OSError:
                continue
            with key:
                index = 0
                while True:
                    try:
                        subkey_name = winreg.EnumKey(key, index)
                    except OSError:
                        break
                    index += 1
                    try:
                        with winreg.OpenKey(key, subkey_name) as subkey:
                            display_name, _ = winreg.QueryValueEx(subkey, "DisplayName")
                            if "ireport" not in str(display_name).lower():
                                continue
                            install_location, _ = winreg.QueryValueEx(
                                subkey, "InstallLocation"
                            )
                            if install_location:
                                candidates.append(Path(install_location))
                    except OSError:
                        continue

    patterns = (
        r"C:\Program Files (x86)\Jaspersoft\iReport*",
        r"C:\Program Files\Jaspersoft\iReport*",
        r"C:\Jaspersoft\iReport*",
        r"C:\iReport*",
        r"D:\Jaspersoft\iReport*",
        r"D:\iReport*",
    )
    for pattern in patterns:
        candidates.extend(Path(match) for match in glob.glob(pattern))

    unique_candidates = list(
        dict.fromkeys(path.resolve() for path in candidates if path.exists())
    )
    unique_candidates.sort(
        key=lambda path: 1 if "5.6" in path.name else 0, reverse=True
    )
    for folder in unique_candidates:
        jars = _collect_jasper_jars(folder)
        if jars:
            return {
                "jasper_home": str(folder),
                "jars": jars,
                "classpath": _build_jasper_classpath(jars),
            }
    return None
