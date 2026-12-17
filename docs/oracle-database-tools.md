# Local Oracle database tools

The Studio includes a local JDBC panel for testing an Oracle connection, browsing HMIS schema metadata, and running a manually reviewed `SELECT` query. The panel is displayed only when the Studio detects an Oracle JDBC driver and database access is permitted for the current server bind.

## Configuration

Run the Studio on the Windows computer that can reach the database. Keep it bound to localhost; do not enable LAN access just to reach Oracle, because the app itself connects from the Windows machine. Ensure the detected Jasper/iReport runtime includes `ojdbc7.jar`. The driver class field defaults to `oracle.jdbc.driver.OracleDriver`.

The connection fields are prefilled with the JWEB SID URL and HMIS username. Enter the password in the password field when using the panel. The app does not save it in the project or browser storage; it is sent to the local Studio only with a database request and passed to Java over standard input rather than a command-line argument or file. Clear the results or close the page when finished. Do not put the password in source code, SQL, project settings, or screenshots.

## Use

1. Click **Test connection**. This runs `SELECT 1 AS CONNECTION_TEST FROM DUAL` and reports whether a fresh database session can be opened.
2. Click **Browse HMIS tables / columns** to retrieve rows from Oracle's `USER_TAB_COLUMNS` view. The browser caps the metadata request at 200 rows.
3. Enter a query in the SQL box and click **Run SELECT**. A confirmation prompt appears because the results may contain real patient or business information. Results render in the page and are capped at the selected limit (1–200 rows, default 50).
4. Use **Clear results** when done. The connection is not held open between actions; each action opens a new session.

The JDBC helper applies a 30-second statement timeout, requests a read-only JDBC connection, and starts an Oracle `SET TRANSACTION READ ONLY` transaction. The app accepts one `SELECT` or a `WITH` query whose top-level operation is `SELECT`; row-locking `SELECT ... FOR UPDATE`, direct `$P!{...}` substitutions, and multiple statements are rejected. Binds use prepared statements. The RAG planner and SQL-draft features remain review-only and do not execute SQL automatically.

## Data and permission boundary

Credentials and query-result rows are not included in model requests or written to the project. Results are returned to the local browser for display. This panel is an interactive query grid; it does not yet fill a JRXML report or produce a real-data Jasper PDF. Generated report SQL also remains separate from this panel and must be reviewed and run explicitly.

The application-side checks and read-only transaction reduce risk, but they are not a substitute for database-enforced least privilege. The configured account may have privileges beyond reading, and Oracle `SELECT` statements can invoke functions with side effects. For the strongest guarantee, use an account granted only the required `SELECT` privileges. The current same-account configuration is provided for local testing as requested.

## Verification limits

The project tests validate SQL gates, payload handling, credential non-disclosure, and Java helper compilation without contacting the database. To verify the live connection, run the Studio on the Windows machine and use **Test connection** there; the development sandbox does not have access to the user's private LAN database.

## Checking the connection from a remote machine (`--db-check`)

If the computer you work on is not on the database's network, copy this folder to a computer that is (for example the one you reach by remote desktop) and run, in PowerShell:

```powershell
python hmis_jrxml_studio_5.py --db-check --jdbc-url "jdbc:oracle:thin:@192.168.1.60:1521:jwebdb" --db-user HMIS --driver-jar "C:\path\to\ojdbc7.jar"
```

It asks for the password (or reads `HMIS_DB_PASSWORD`) and never stores it. Stages reported: Java, JDK compiler, driver jar, TCP reachability of host:port, and the Oracle login (`SELECT 1 FROM DUAL`). On failure it prints the ORA code and a fix hint (for example ORA-12505 means the listener expects a service name: use `jdbc:oracle:thin:@//HOST:1521/SERVICE`). Without `--driver-jar` it lists `ojdbc*.jar` files it finds. Only Python and a JDK are required, not a JasperReports runtime.

The Studio's own database panel now also runs the TCP check first and returns the ORA code and hint instead of a generic failure message.
