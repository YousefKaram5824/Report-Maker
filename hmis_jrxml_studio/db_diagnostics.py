"""Oracle/JDBC connection diagnostics (standard library only).

Used by the Studio's database panel (error classification, TCP pre-flight) and by the
``--db-check`` CLI, which can run on any Windows/Linux machine that has Java and an Oracle
JDBC jar, without needing a JasperReports runtime.
"""
import os
import re
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

from .java_helpers import QUERY_HELPER_JAVA

_THIN_HOST_PORT = re.compile(
    r"^jdbc:oracle:thin:@(?://)?(?P<host>\[[^\]]+\]|[^:/\s]+)(?::(?P<port>\d+))?(?P<rest>[:/].*)?$", re.I)
_DESCRIPTION_HOST = re.compile(r"HOST\s*=\s*([^)\s]+)", re.I)
_DESCRIPTION_PORT = re.compile(r"PORT\s*=\s*(\d+)", re.I)

# ORA code -> (short meaning, what to try)
ORA_HINTS = {
    1017: ("Invalid username or password.", "Check user/password and whether the account is locked (ORA-28000)."),
    28000: ("The account is locked.", "Ask the DBA to unlock the account."),
    28001: ("The password has expired.", "Reset the password with the DBA, then retry."),
    12505: ("The listener does not know this SID.", "The URL uses a SID (host:port:SID) but the database registers a service name. Try the service-name form jdbc:oracle:thin:@//HOST:PORT/SERVICE (run 'lsnrctl services' on the DB server to see names)."),
    12514: ("The listener does not know this service name.", "Check the service name in the URL, or try the SID form jdbc:oracle:thin:@HOST:PORT:SID."),
    12541: ("No listener at that host/port.", "Check host and port (default 1521) and that the Oracle listener is running."),
    12170: ("Connection timed out.", "A firewall or routing issue is blocking host:port. Run this check from a machine on the same network as the database."),
    12537: ("The listener closed the connection.", "Listener/firewall rejected the client; check listener.log and any valid-node checking (TNS)."),
    12154: ("The connect identifier could not be resolved.", "The URL's service/alias is not valid; use an explicit host:port and SID or service name."),
    17002: ("Network I/O error.", "Host unreachable or connection reset; verify the network path and port."),
    17008: ("Connection closed.", "The server dropped the session; retry and check the DB alert log."),
    12519: ("The listener has no available handler.", "The database may be at its process limit or still starting."),
    12528: ("The database instance is starting or blocked.", "Wait for the instance to finish starting, or ask the DBA."),
    12500: ("The listener failed to start a server process.", "Check server resources / processes limit."),
    1034: ("The Oracle instance is not available.", "The database is down or not open; ask the DBA."),
    1031: ("Insufficient privileges.", "The account lacks the needed privilege."),
}


def parse_thin_url(jdbc_url: str) -> dict:
    """Return {host, port, style} for a jdbc:oracle:thin URL, or {} if it cannot be parsed."""
    url = str(jdbc_url or "").strip()
    m = None if url.lower().startswith("jdbc:oracle:thin:@(") else _THIN_HOST_PORT.match(url)
    if m:
        rest = m.group("rest") or ""
        style = "service-name" if (url.lower().startswith("jdbc:oracle:thin:@//") or rest.startswith("/")) else "sid"
        return {"host": m.group("host").strip("[]"), "port": int(m.group("port") or 1521), "style": style}
    if url.lower().startswith("jdbc:oracle:thin:@(") or "(DESCRIPTION" in url.upper():
        host = _DESCRIPTION_HOST.search(url)
        port = _DESCRIPTION_PORT.search(url)
        if host:
            return {"host": host.group(1), "port": int(port.group(1)) if port else 1521, "style": "tns-descriptor"}
    return {}


def tcp_preflight(jdbc_url: str, timeout: float = 5.0) -> dict:
    """Check that host:port from the JDBC URL accepts TCP connections."""
    target = parse_thin_url(jdbc_url)
    if not target:
        return {"ok": None, "skipped": True, "detail": "Could not read host/port from the JDBC URL; skipping the network check."}
    host, port = target["host"], target["port"]
    try:
        addr = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)[0][4]
    except socket.gaierror as exc:
        return {"ok": False, "host": host, "port": port, "code": "DNS", "detail": "Cannot resolve host %r (%s). Use the server's IP address or fix DNS." % (host, exc)}
    try:
        with socket.create_connection(addr[:2], timeout=timeout):
            pass
    except socket.timeout:
        return {"ok": False, "host": host, "port": port, "code": "TIMEOUT", "detail": "Timed out connecting to %s:%d. This machine is probably not on the database's network, or a firewall drops the traffic." % (host, port)}
    except OSError as exc:
        return {"ok": False, "host": host, "port": port, "code": "REFUSED", "detail": "Connection to %s:%d failed (%s). Wrong port, or the Oracle listener is not running." % (host, port, exc.strerror or exc)}
    return {"ok": True, "host": host, "port": port, "style": target["style"], "detail": "TCP connection to %s:%d succeeded (%s URL)." % (host, port, target["style"])}


def classify_helper_error(stderr: str, password: str = "") -> dict:
    """Turn QueryHelper stderr into {detail, oraCode, meaning, hint}. Never echoes the password."""
    text = str(stderr or "").strip()
    if password:
        text = text.replace(password, "***")
    line = ""
    for candidate in text.splitlines():
        if candidate.startswith("QueryHelper failed"):
            line = candidate
            break
    out = {"detail": line or text[:500]}
    ora = re.search(r"ORA-(\d{4,5})", text)
    code = int(ora.group(1)) if ora else None
    if code is None:
        m = re.search(r"sqlcode=(\d+)", text)
        code = int(m.group(1)) if m and int(m.group(1)) else None
    if code is None and re.search(r"IO Error|Network Adapter|Connection refused|timed out|UnknownHost", text, re.I):
        code = 17002
    if code is not None:
        out["oraCode"] = code
        if code in ORA_HINTS:
            out["meaning"], out["hint"] = ORA_HINTS[code]
    if "ClassNotFoundException" in text:
        out["meaning"] = "The JDBC driver class was not found."
        out["hint"] = "Use oracle.jdbc.OracleDriver (or oracle.jdbc.driver.OracleDriver for ojdbc6/7) and make sure the ojdbc jar is on the classpath."
    if "UnsupportedClassVersionError" in text or "major.minor" in text:
        out["meaning"] = "The ojdbc jar needs a newer Java than the one running."
        out["hint"] = "Use ojdbc8 with Java 8+, or a newer Java for ojdbc11, or an older ojdbc for old Java."
    return out


def find_java(java_home: str = "") -> dict:
    """Locate java and javac from --java-home, JAVA_HOME, or PATH."""
    exe = ".exe" if os.name == "nt" else ""
    for base in (java_home, os.environ.get("JAVA_HOME", "")):
        if base and (Path(base) / "bin" / ("java" + exe)).is_file():
            javac = Path(base) / "bin" / ("javac" + exe)
            return {"java": str(Path(base) / "bin" / ("java" + exe)), "javac": str(javac) if javac.is_file() else ""}
    return {"java": shutil.which("java") or "", "javac": shutil.which("javac") or ""}


def find_driver_jars(extra_dirs=()) -> list:
    """Find ojdbc*.jar in the given dirs and a few common install locations."""
    dirs = [Path(d) for d in extra_dirs if d]
    for var in ("JASPER_HOME", "IREPORT_HOME", "ORACLE_HOME"):
        if os.environ.get(var):
            dirs.append(Path(os.environ[var]))
    dirs += [Path.cwd(), Path.home() / "Downloads"]
    if os.name == "nt":
        for pf in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), r"C:\HMIS_ORA", r"C:\oracle", r"C:\app"):
            dirs.append(Path(pf))
    found = []
    for d in dirs:
        if not d.is_dir():
            continue
        try:
            for i, jar in enumerate(d.rglob("ojdbc*.jar")):
                if i > 200:
                    break
                found.append(str(jar))
        except OSError:
            continue
    return sorted(set(found))


def _query_helper_classpath(helper_dir: str, driver_jar: str) -> str:
    """Build the Java classpath without shell parsing (including paths with spaces)."""
    return os.pathsep.join((str(helper_dir), str(driver_jar)))


def run_connection_check(jdbc_url: str, user: str, password: str, driver_jar: str, driver_class: str = "", java_home: str = "", tcp_timeout: float = 5.0, java_timeout: int = 60) -> dict:
    """Run staged checks and return {ok, stages:[{name, ok, detail, hint?}]}."""
    stages = []

    def add(name, ok, detail, hint=""):
        stage = {"name": name, "ok": ok, "detail": detail}
        if hint:
            stage["hint"] = hint
        stages.append(stage)
        return ok

    java = find_java(java_home)
    if not add("Java", bool(java["java"]), java["java"] or "java not found", "" if java["java"] else "Install a JDK/JRE or pass --java-home."):
        return {"ok": False, "stages": stages}
    prebuilt = Path(__file__).with_name("prebuilt")
    have_prebuilt = (prebuilt / "QueryHelper.class").is_file()
    if java["javac"]:
        add("Java compiler", True, java["javac"])
    elif have_prebuilt:
        add("Java compiler", True, "javac not found; using the precompiled helper (Java 8+).")
    else:
        add("Java compiler", False, "javac not found", "Install a JDK or restore hmis_jrxml_studio/prebuilt/QueryHelper.class.")
        return {"ok": False, "stages": stages}
    if user.strip().upper() in ("", "YOUR_USER"):
        add("Username", False, "No real database user given (got %r)." % user, "Pass --db-user with your actual Oracle username.")
        return {"ok": False, "stages": stages}
    jar_ok = bool(driver_jar) and Path(driver_jar).is_file()
    if not add("JDBC driver jar", jar_ok, driver_jar or "no --driver-jar given", "" if jar_ok else "Pass --driver-jar PATH\\ojdbc8.jar (candidates are listed by --db-check without it)."):
        return {"ok": False, "stages": stages}
    net = tcp_preflight(jdbc_url, tcp_timeout)
    add("Network (TCP)", net.get("ok") if net.get("ok") is not None else True, net.get("detail", ""), "" if net.get("ok") is not False else "Run this check on a computer that can reach the database.")
    if net.get("ok") is False:
        return {"ok": False, "stages": stages}
    with tempfile.TemporaryDirectory() as td:
        if java["javac"]:
            src = Path(td) / "QueryHelper.java"
            src.write_text(QUERY_HELPER_JAVA, encoding="utf-8")
            comp = subprocess.run([java["javac"], "-encoding", "UTF-8", "-cp", driver_jar, str(src)], capture_output=True, text=True, errors="replace", timeout=java_timeout)
            if not add("Compile helper", comp.returncode == 0, "ok" if comp.returncode == 0 else (comp.stderr or "javac failed")[:400]):
                return {"ok": False, "stages": stages}
            helper_dir = td
        else:
            helper_dir = str(prebuilt)
        sql = "SELECT 1 AS CONNECTION_TEST FROM DUAL"
        import base64
        stdin = "\n".join(["sample-rows", jdbc_url, user, password, base64.b64encode(sql.encode()).decode(), "1", driver_class, ""]) + "\n"
        try:
            run = subprocess.run([java["java"], "-Dfile.encoding=UTF-8", "-cp", _query_helper_classpath(helper_dir, driver_jar), "QueryHelper"], input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=java_timeout)
        except subprocess.TimeoutExpired:
            add("Oracle login", False, "Timed out after %ds." % java_timeout, "Network accepted the TCP connection but Oracle did not answer; check the listener.")
            return {"ok": False, "stages": stages}
    if run.returncode == 0:
        add("Oracle login", True, "Connected and ran SELECT 1 FROM DUAL: %s" % (run.stdout or "").strip()[:200])
        return {"ok": True, "stages": stages}
    info = classify_helper_error(run.stderr, password)
    detail = info.get("detail", "login failed")
    if info.get("meaning"):
        detail += " — " + info["meaning"]
    add("Oracle login", False, detail, info.get("hint", ""))
    return {"ok": False, "stages": stages}


def format_report(result: dict) -> str:
    lines = []
    for st in result.get("stages", []):
        lines.append("[%s] %-16s %s" % ("PASS" if st["ok"] else "FAIL", st["name"], st["detail"]))
        if st.get("hint") and not st["ok"]:
            lines.append("       -> " + st["hint"])
    lines.append("")
    lines.append("RESULT: " + ("connected to Oracle." if result.get("ok") else "not connected."))
    return "\n".join(lines)
