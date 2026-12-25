"""Embedded Java source used by preview and database helpers."""

PREVIEW_HELPER_JAVA = r'''
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.math.BigDecimal;
import java.sql.*;
import java.text.SimpleDateFormat;
import java.util.*;
import net.sf.jasperreports.engine.*;
import net.sf.jasperreports.engine.data.*;
import net.sf.jasperreports.engine.DefaultJasperReportsContext;
import net.sf.jasperreports.engine.export.HtmlExporter;
import net.sf.jasperreports.engine.export.JRCsvExporter;
import net.sf.jasperreports.engine.export.ooxml.JRXlsxExporter;
import net.sf.jasperreports.export.*;

public class PreviewHelper {
  // The net.sf.jasperreports.default.* entries in params are inert and retained for compatibility; context properties set before compile are effective.
  // Metadata uses "missingGlyphs":null when no real glyph check is available.
  private static Object coerce(String value, String className) throws Exception {
    if (className.equals("java.lang.String")) return value;
    if (className.equals("java.lang.Long")) return Long.valueOf(value);
    if (className.equals("java.lang.Integer")) return Integer.valueOf(value);
    if (className.equals("java.math.BigDecimal")) return new BigDecimal(value);
    if (className.equals("java.lang.Boolean")) return Boolean.valueOf(value);
    if (className.equals("java.util.Date") || className.equals("java.sql.Date") || className.equals("java.sql.Timestamp")) {
      String pattern = value.length() > 10 ? "yyyy-MM-dd'T'HH:mm:ss" : "yyyy-MM-dd";
      SimpleDateFormat f=new SimpleDateFormat(pattern, Locale.ROOT); f.setLenient(false);
      java.util.Date d=f.parse(value);
      if (className.equals("java.sql.Date")) return new java.sql.Date(d.getTime());
      if (className.equals("java.sql.Timestamp")) return new java.sql.Timestamp(d.getTime());
      return d;
    }
    return value;
  }
  private static String warningJson(List<String> warnings) {
    StringBuilder b=new StringBuilder("[");
    for (int i=0;i<warnings.size();i++) { if(i>0)b.append(','); b.append("\"").append(jsonEscape(warnings.get(i))).append("\""); }
    return b.append(']').toString();
  }
  private static String jsonEscape(String s) {
    if (s == null) return "";
    return s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "\\r");
  }
  public static void main(String[] a) throws Exception {
    if (a.length < 6) throw new IllegalArgumentException("preview arguments missing");
    String jrxml=a[0], dataFile=a[1], dataType=a[2], lang=a[3], paramsFile=a[4], pdfFile=a[5];
    DefaultJasperReportsContext ctx=DefaultJasperReportsContext.getInstance();
    ctx.setProperty("net.sf.jasperreports.default.font.name", "DejaVu Sans");
    ctx.setProperty("net.sf.jasperreports.default.pdf.font.name", "DejaVu Sans");
    ctx.setProperty("net.sf.jasperreports.default.pdf.encoding", "Identity-H");
    ctx.setProperty("net.sf.jasperreports.default.pdf.embedded", "true");
    ctx.setProperty("net.sf.jasperreports.export.pdf.force.linebreak.policy", "true");
    ctx.setProperty("net.sf.jasperreports.awt.ignore.missing.font", "true");
    JasperReport report=JasperCompileManager.compileReport(jrxml);
    List<String> warnings=new ArrayList<String>();
    Map<String,Object> params=new HashMap<String,Object>();
    params.put("lang", lang);
    params.put("net.sf.jasperreports.default.font.name", "DejaVu Sans");
    params.put("net.sf.jasperreports.default.pdf.font.name", "DejaVu Sans");
    params.put("net.sf.jasperreports.default.pdf.encoding", "Identity-H");
    params.put("net.sf.jasperreports.default.pdf.embedded", "true");
    if (!paramsFile.isEmpty()) {
      Properties p=new Properties(); p.load(new InputStreamReader(new FileInputStream(paramsFile), StandardCharsets.UTF_8));
      for (String k : p.stringPropertyNames()) params.put(k, p.getProperty(k));
    }
    String autoSubreportDir = params.containsKey("__studio_subreport_dir") ? String.valueOf(params.remove("__studio_subreport_dir")) : "";
    for (JRParameter parameter : report.getParameters()) {
      String name=parameter.getName(); Object raw=params.get(name);
      if (name.equalsIgnoreCase("SUBREPORT_DIR") && (raw == null || String.valueOf(raw).isEmpty()) && !autoSubreportDir.isEmpty()) {
        String dirVal = autoSubreportDir.endsWith(File.separator) ? autoSubreportDir : (autoSubreportDir + File.separator);
        params.put(name, dirVal);
        File dirObj = new File(dirVal);
        if (dirObj.isDirectory()) {
          File[] kids = dirObj.listFiles();
          if (kids != null) {
            for (File f : kids) {
              if (f.isFile() && f.getName().toLowerCase(Locale.ROOT).endsWith(".jrxml")) {
                String jasperName = f.getName().substring(0, f.getName().length() - 6) + ".jasper";
                File jasperOut = new File(dirObj, jasperName);
                if (!jasperOut.exists()) {
                  try { JasperCompileManager.compileReportToFile(f.getAbsolutePath(), jasperOut.getAbsolutePath()); } catch (Exception ignored) { }
                }
              }
            }
          }
        }
        continue;
      }
      if (raw instanceof String && !((String)raw).isEmpty()) {
        try {
          String cls=parameter.getValueClassName(); params.put(name, coerce((String)raw, cls));
          if (!(cls.equals("java.lang.String") || cls.equals("java.lang.Long") || cls.equals("java.lang.Integer") || cls.equals("java.math.BigDecimal") || cls.equals("java.lang.Boolean") || cls.equals("java.util.Date") || cls.equals("java.sql.Date") || cls.equals("java.sql.Timestamp"))) warnings.add("Unknown parameter class left as String: " + cls);
        } catch (Exception ex) { warnings.add("Could not coerce parameter " + name + " to " + parameter.getValueClassName()); }
      }
    }
    JasperPrint print;
    if (dataType.equalsIgnoreCase("jdbc")) {
      BufferedReader r=new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
      String jdbcUrl=r.readLine(), jdbcUser=r.readLine(), jdbcPass=r.readLine(), jdbcDriver=r.readLine(), limitLine=r.readLine();
      int maxRows=Integer.parseInt(limitLine == null || limitLine.trim().isEmpty() ? "50" : limitLine.trim());
      params.put(JRParameter.REPORT_MAX_COUNT, Integer.valueOf(maxRows));
      if (jdbcDriver != null && !jdbcDriver.trim().isEmpty()) Class.forName(jdbcDriver.trim());
      try (Connection conn=DriverManager.getConnection(jdbcUrl, jdbcUser, jdbcPass)) {
        conn.setReadOnly(true);
        conn.setAutoCommit(false);
        try (Statement tx=conn.createStatement()) { tx.execute("SET TRANSACTION READ ONLY"); }
        print=JasperFillManager.fillReport(report, params, conn);
        try { conn.rollback(); } catch (SQLException ignored) { }
      }
    } else if (dataType.equalsIgnoreCase("csv")) {
      JRCsvDataSource csv=new JRCsvDataSource(new File(dataFile));
      csv.setUseFirstRowAsHeader(true); csv.setFieldDelimiter(',');
      print=JasperFillManager.fillReport(report, params, csv);
    } else {
      JsonDataSource json=new JsonDataSource(new FileInputStream(dataFile));
      json.setDatePattern("yyyy-MM-dd'T'HH:mm:ss"); json.setNumberPattern("0.############"); json.setLocale(Locale.ROOT);
      print=JasperFillManager.fillReport(report, params, json);
    }
    JasperExportManager.exportReportToPdfFile(print, pdfFile);
    for (int extraIdx = 6; extraIdx < a.length; extraIdx++) {
      String extraPath = a[extraIdx];
      if (extraPath == null || extraPath.isEmpty()) continue;
      if (extraPath.toLowerCase(Locale.ROOT).endsWith(".xlsx")) {
        JRXlsxExporter xlsx = new JRXlsxExporter();
        xlsx.setExporterInput(new SimpleExporterInput(print));
        xlsx.setExporterOutput(new SimpleOutputStreamExporterOutput(extraPath));
        SimpleXlsxReportConfiguration xcfg = new SimpleXlsxReportConfiguration();
        xcfg.setOnePagePerSheet(false);
        xcfg.setDetectCellType(true);
        xcfg.setRemoveEmptySpaceBetweenRows(true);
        xcfg.setWhitePageBackground(false);
        xlsx.setConfiguration(xcfg);
        xlsx.exportReport();
      } else if (extraPath.toLowerCase(Locale.ROOT).endsWith(".csv")) {
        JRCsvExporter csv = new JRCsvExporter();
        csv.setExporterInput(new SimpleExporterInput(print));
        csv.setExporterOutput(new SimpleWriterExporterOutput(extraPath, "UTF-8"));
        csv.exportReport();
      } else {
        HtmlExporter html=new HtmlExporter();
        html.setExporterInput(new SimpleExporterInput(print));
        html.setExporterOutput(new SimpleHtmlExporterOutput(extraPath));
        html.exportReport();
      }
    }
    System.out.print("{\"pages\":" + print.getPages().size() + ",\"missingGlyphs\":null,\"warnings\":" + warningJson(warnings) + "}");
  }
}
'''

QUERY_HELPER_JAVA = r'''
import java.io.*;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.sql.*;
import java.text.SimpleDateFormat;
import java.util.*;

public class QueryHelper {
  private static String esc(String s) {
    if (s == null) return "";
    StringBuilder out = new StringBuilder(s.length() + 8);
    for (int i = 0; i < s.length(); i++) {
      char ch = s.charAt(i);
      switch (ch) {
        case '\\': out.append("\\\\"); break;
        case '"':  out.append("\\\""); break;
        case '\b': out.append("\\b"); break;
        case '\f': out.append("\\f"); break;
        case '\n': out.append("\\n"); break;
        case '\r': out.append("\\r"); break;
        case '\t': out.append("\\t"); break;
        default:
          if (ch < 0x20) out.append(String.format(Locale.ROOT, "\\u%04x", (int) ch));
          else out.append(ch);
      }
    }
    return out.toString();
  }
  private static byte[] decode64(String value) throws IOException {
    final String alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    ByteArrayOutputStream out=new ByteArrayOutputStream(); int acc=0, bits=0;
    for (int i=0;i<value.length();i++) {
      char ch=value.charAt(i); if(ch=='=') break;
      int digit=alphabet.indexOf(ch); if(digit<0) throw new IOException("Invalid base64 input");
      acc=(acc<<6)|digit; bits+=6;
      if(bits>=8){ bits-=8; out.write((acc>>bits)&255); acc &= (1<<bits)-1; }
    }
    return out.toByteArray();
  }
  private static String javaClass(int t) {
    switch (t) {
      case Types.INTEGER: case Types.BIGINT: case Types.SMALLINT: case Types.TINYINT: return "java.lang.Long";
      case Types.NUMERIC: case Types.DECIMAL: case Types.FLOAT: case Types.DOUBLE: case Types.REAL: return "java.math.BigDecimal";
      case Types.DATE: case Types.TIME: case Types.TIMESTAMP: return "java.sql.Timestamp";
      case Types.BOOLEAN: case Types.BIT: return "java.lang.Boolean";
      default: return "java.lang.String";
    }
  }
  private static String formatCell(ResultSet rs, ResultSetMetaData md, int col, SimpleDateFormat isoFmt) throws SQLException {
    int t = md.getColumnType(col);
    if (t == Types.DATE || t == Types.TIMESTAMP || t == Types.TIME) {
      Timestamp ts = rs.getTimestamp(col);
      return ts == null ? null : isoFmt.format(ts);
    }
    if (t == Types.CLOB || t == Types.NCLOB) {
      return rs.getString(col);
    }
    Object v = rs.getObject(col);
    if (v == null) return null;
    if (v instanceof java.util.Date) return isoFmt.format((java.util.Date) v);
    return String.valueOf(v);
  }
  private static List<String[]> parseBinds(String line) throws IOException {
    List<String[]> out=new ArrayList<String[]>();
    if (line == null || line.isEmpty()) return out;
    for (String pair : line.split(",", -1)) {
      String[] parts=pair.split(":", 2);
      if (parts.length != 2) throw new IllegalArgumentException("Malformed bind pair");
      String type=new String(decode64(parts[0]), StandardCharsets.UTF_8);
      String value=new String(decode64(parts[1]), StandardCharsets.UTF_8);
      out.add(new String[]{type, value});
    }
    return out;
  }
  private static int sqlTypeFor(String type) {
    if (type.equals("java.lang.Long")) return Types.BIGINT;
    if (type.equals("java.lang.Integer")) return Types.INTEGER;
    if (type.equals("java.math.BigDecimal")) return Types.NUMERIC;
    if (type.equals("java.sql.Date") || type.equals("java.util.Date")) return Types.DATE;
    if (type.equals("java.sql.Timestamp")) return Types.TIMESTAMP;
    if (type.equals("java.lang.Boolean")) return Types.BOOLEAN;
    return Types.VARCHAR;
  }
  private static Object bindValue(String type, String value) throws Exception {
    if (type.equals("java.lang.Long")) return Long.valueOf(value);
    if (type.equals("java.lang.Integer")) return Integer.valueOf(value);
    if (type.equals("java.math.BigDecimal")) return new BigDecimal(value);
    if (type.equals("java.lang.Boolean")) return Boolean.valueOf(value);
    if (type.equals("java.sql.Date") || type.equals("java.util.Date")) {
      String trimmed = value.length() >= 10 ? value.substring(0, 10) : value;
      return java.sql.Date.valueOf(trimmed);
    }
    if (type.equals("java.sql.Timestamp")) {
      String pattern=value.length()==10 ? "yyyy-MM-dd" : "yyyy-MM-dd'T'HH:mm:ss";
      return new Timestamp(new SimpleDateFormat(pattern, Locale.ROOT).parse(value).getTime());
    }
    return value;
  }
  private static void bind(PreparedStatement st, List<String[]> binds) throws SQLException {
    for (int i=0;i<binds.size();i++) {
      String type=binds.get(i)[0];
      String val=binds.get(i)[1];
      try {
        if (val == null || val.isEmpty()) {
          st.setNull(i+1, sqlTypeFor(type));
        } else {
          st.setObject(i+1, bindValue(type, val));
        }
      }
      catch (Exception ex) {
        System.err.println("Parameter " + (i+1) + " of class " + type + " could not be converted (" + ex.getClass().getName() + ")");
        throw new SQLException("Database parameter conversion failed");
      }
    }
  }
  public static void main(String[] args) {
    try { run(); }
    catch (SQLException ex) {
      // Report the driver's error code/message (never credentials) so connection problems are diagnosable.
      String msg = ex.getMessage() == null ? "" : ex.getMessage().replace("\r", " ").replace("\n", " ").trim();
      System.err.println("QueryHelper failed (" + ex.getClass().getName() + ") sqlcode=" + ex.getErrorCode() + " sqlstate=" + ex.getSQLState() + " message=" + msg);
      System.exit(2);
    }
    catch (Exception ex) {
      System.err.println("QueryHelper failed (" + ex.getClass().getName() + ") message=" + (ex instanceof ClassNotFoundException ? String.valueOf(ex.getMessage()) : ""));
      System.exit(2);
    }
  }
  private static void run() throws Exception {
    BufferedReader r=new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
    String mode=r.readLine(), url=r.readLine(), user=r.readLine(), password=r.readLine();
    String query64=r.readLine(), limitLine=r.readLine(), driver=r.readLine(), bindLine=r.readLine();
    String query=new String(decode64(query64), StandardCharsets.UTF_8);
    List<String[]> binds=parseBinds(bindLine);
    int limit=Integer.parseInt(limitLine == null || limitLine.isEmpty() ? "50" : limitLine);
    if (driver != null && !driver.isEmpty()) Class.forName(driver);
    try (Connection c=DriverManager.getConnection(url, user, password)) {
      c.setReadOnly(true);
      c.setAutoCommit(false);
      try (Statement transaction=c.createStatement()) { transaction.execute("SET TRANSACTION READ ONLY"); }
      String sql=query.trim();
      PrintStream utf8Out = new PrintStream(new BufferedOutputStream(System.out, 65536), false, "UTF-8");
      if (mode.equals("dump-relationships")) {
        int maxRows = Math.max(1, Math.min(limit, 60000));
        String relSql =
          "SELECT a.CONSTRAINT_NAME, a.TABLE_NAME, a.COLUMN_NAME, " +
          "c_pk.TABLE_NAME AS REFERENCED_TABLE, b.COLUMN_NAME AS REFERENCED_COLUMN, " +
          "a.POSITION " +
          "FROM USER_CONS_COLUMNS a " +
          "JOIN USER_CONSTRAINTS c ON a.CONSTRAINT_NAME = c.CONSTRAINT_NAME " +
          "JOIN USER_CONSTRAINTS c_pk ON c.R_CONSTRAINT_NAME = c_pk.CONSTRAINT_NAME " +
          "JOIN USER_CONS_COLUMNS b ON b.CONSTRAINT_NAME = c_pk.CONSTRAINT_NAME AND b.POSITION = a.POSITION " +
          "WHERE c.CONSTRAINT_TYPE = 'R' " +
          "AND a.TABLE_NAME NOT LIKE 'BIN$%' " +
          "AND c_pk.TABLE_NAME NOT LIKE 'BIN$%' " +
          "ORDER BY a.TABLE_NAME, a.CONSTRAINT_NAME, a.POSITION";
        try (PreparedStatement st=c.prepareStatement(relSql)) {
          st.setQueryTimeout(120);
          st.setFetchSize(1000);
          st.setMaxRows(maxRows);
          try (ResultSet rs=st.executeQuery()) {
            ResultSetMetaData md=rs.getMetaData(); int n=md.getColumnCount();
            utf8Out.print("{\"columns\":[");
            for(int i=1;i<=n;i++){ if(i>1)utf8Out.print(','); utf8Out.print("{\"name\":\""); utf8Out.print(esc(md.getColumnLabel(i))); utf8Out.print("\",\"jdbcType\":\""); utf8Out.print(esc(md.getColumnTypeName(i))); utf8Out.print("\",\"javaClass\":\""); utf8Out.print(javaClass(md.getColumnType(i))); utf8Out.print("\"}"); }
            utf8Out.print("],\"rows\":["); int row=0;
            while(rs.next() && row<maxRows){
              if(row>0)utf8Out.print(',');
              utf8Out.print('{');
              for(int i=1;i<=n;i++){
                if(i>1)utf8Out.print(',');
                Object v=rs.getObject(i);
                utf8Out.print('"'); utf8Out.print(esc(md.getColumnLabel(i))); utf8Out.print("\":");
                if(v==null)utf8Out.print("null");
                else { utf8Out.print('"'); utf8Out.print(esc(String.valueOf(v))); utf8Out.print('"'); }
              }
              utf8Out.print('}');
              row++;
            }
            utf8Out.print("]}"); utf8Out.flush();
          }
        }
      } else if (mode.equals("dump-catalog")) {
        int maxRows = Math.max(1, Math.min(limit, 60000));
        String catalogSql =
          "SELECT c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.COLUMN_ID, c.NULLABLE, " +
          "c.DATA_LENGTH, c.DATA_PRECISION, c.DATA_SCALE, tc.COMMENTS AS TABLE_COMMENTS, " +
          "cc.COMMENTS AS COLUMN_COMMENTS " +
          "FROM USER_TAB_COLUMNS c " +
          "LEFT JOIN USER_TAB_COMMENTS tc ON tc.TABLE_NAME = c.TABLE_NAME " +
          "LEFT JOIN USER_COL_COMMENTS cc ON cc.TABLE_NAME = c.TABLE_NAME AND cc.COLUMN_NAME = c.COLUMN_NAME " +
          "WHERE c.TABLE_NAME NOT LIKE 'BIN$%' " +
          "ORDER BY c.TABLE_NAME, c.COLUMN_ID";
        try (PreparedStatement st=c.prepareStatement(catalogSql)) {
          st.setQueryTimeout(120);
          st.setFetchSize(1000);
          st.setMaxRows(maxRows + 1);
          try (ResultSet rs=st.executeQuery()) {
            ResultSetMetaData md=rs.getMetaData(); int n=md.getColumnCount();
            utf8Out.print("{\"columns\":[");
            for(int i=1;i<=n;i++){ if(i>1)utf8Out.print(','); utf8Out.print("{\"name\":\""); utf8Out.print(esc(md.getColumnLabel(i))); utf8Out.print("\",\"jdbcType\":\""); utf8Out.print(esc(md.getColumnTypeName(i))); utf8Out.print("\",\"javaClass\":\""); utf8Out.print(javaClass(md.getColumnType(i))); utf8Out.print("\"}"); }
            utf8Out.print("],\"rows\":["); int row=0;
            while(rs.next() && row<maxRows+1){
              if(row>0)utf8Out.print(',');
              utf8Out.print('{');
              for(int i=1;i<=n;i++){
                if(i>1)utf8Out.print(',');
                Object v=rs.getObject(i);
                utf8Out.print('"'); utf8Out.print(esc(md.getColumnLabel(i))); utf8Out.print("\":");
                if(v==null)utf8Out.print("null");
                else { utf8Out.print('"'); utf8Out.print(esc(String.valueOf(v))); utf8Out.print('"'); }
              }
              utf8Out.print('}');
              row++;
            }
            utf8Out.print("]}"); utf8Out.flush();
          }
        }
      } else if (mode.equals("introspect")) {
        try (PreparedStatement st=c.prepareStatement(sql)) {
          st.setQueryTimeout(30); bind(st, binds);
          st.setMaxRows(Math.max(1, Math.min(limit, 200)));
          try (ResultSet rs=st.executeQuery()) {
            ResultSetMetaData md=rs.getMetaData(); int n=md.getColumnCount();
            StringBuilder out=new StringBuilder("{\"columns\":[");
            for(int i=1;i<=n;i++){ if(i>1)out.append(','); out.append("{\"name\":\"").append(esc(md.getColumnLabel(i))).append("\",\"jdbcType\":\"").append(esc(md.getColumnTypeName(i))).append("\",\"javaClass\":\"").append(javaClass(md.getColumnType(i))).append("\"}"); }
            out.append("]}"); utf8Out.print(out.toString()); utf8Out.flush();
          }
        }
      } else {
        try (PreparedStatement st=c.prepareStatement(sql)) {
          st.setQueryTimeout(30); bind(st, binds);
          st.setMaxRows(Math.max(1, Math.min(limit, 200)));
          try (ResultSet rs=st.executeQuery()) {
            ResultSetMetaData md=rs.getMetaData(); int n=md.getColumnCount();
            StringBuilder out=new StringBuilder("{\"columns\":[");
            for(int i=1;i<=n;i++){ if(i>1)out.append(','); out.append("{\"name\":\"").append(esc(md.getColumnLabel(i))).append("\",\"jdbcType\":\"").append(esc(md.getColumnTypeName(i))).append("\",\"javaClass\":\"").append(javaClass(md.getColumnType(i))).append("\"}"); }
            out.append("],\"rows\":["); int row=0;
            SimpleDateFormat isoFmt = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.ROOT);
            while(rs.next() && row++<limit){ if(row>1)out.append(','); out.append('{'); for(int i=1;i<=n;i++){if(i>1)out.append(','); String cell=formatCell(rs, md, i, isoFmt); out.append("\"").append(esc(md.getColumnLabel(i))).append("\":"); if(cell==null)out.append("null"); else out.append("\"").append(esc(cell)).append("\"");} out.append('}'); }
            out.append("]}"); utf8Out.print(out.toString()); utf8Out.flush();
          }
        }
      }
      try { c.rollback(); } catch (SQLException ignored) { }
    }
  }
}
'''
