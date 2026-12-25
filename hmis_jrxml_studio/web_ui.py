"""Embedded browser UI template for the Studio."""

WEB_UI_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>HMIS JRXML Studio — Python Backend (Spec v9)</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='7' fill='%230F6E7A'/%3E%3Ctext x='16' y='22' text-anchor='middle' font-family='sans-serif' font-size='16' font-weight='700' fill='%23FFFFFF'%3EJR%3C/text%3E%3C/svg%3E" />
  <style>
    :root {
      --teal: #0F6E7A;
      --teal-dark: #0A535C;
      --teal-light: #CFE8EB;
      --tint: #E6F4F6;
      --ink: #0F172A;
      --muted: #475569;
      --grey: #E5E7EB;
      --zebra: #F1F5F9;
      --border: #CBD5E1;
      --line: #E2E8F0;
      --white: #FFFFFF;
      --app: #F1F5F9;
      --code: #0F172A;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
      background: var(--app);
      color: var(--ink);
      height: 100vh;
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }
    header {
      background: linear-gradient(135deg, var(--teal), var(--teal-dark));
      color: var(--white);
      padding: 11px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.14);
    }
    header h1 {
      font-size: 15px;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .badge, .status-pill {
      border-radius: 999px;
      padding: 3px 9px;
      font-size: 11px;
      font-weight: 700;
      background: rgba(255, 255, 255, 0.18);
      color: #fff;
      cursor: pointer;
    }
    .report-pill {
      border-radius: 999px;
      padding: 3px 9px;
      background: var(--tint);
      color: var(--teal-dark);
      font-size: 11px;
      font-weight: 700;
      max-width: 210px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .toolbar-actions { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; flex-shrink: 0; }
    button {
      cursor: pointer;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--white);
      color: var(--ink);
      padding: 5px 10px;
      font-size: 11.5px;
      font-weight: 600;
      transition: all 150ms ease;
    }
    button:hover:not(:disabled) { border-color: var(--teal); color: var(--teal-dark); background: var(--tint); }
    button:disabled { opacity: 0.45; cursor: not-allowed; }
    button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, [tabindex]:focus-visible { outline: 3px solid #F59E0B; outline-offset: 2px; }
    button.header-btn { background: var(--white); color: var(--teal); border: none; padding: 6px 12px; }
    button.primary-btn { background: var(--teal); color: var(--white); border-color: var(--teal); }
    button.primary-btn:hover:not(:disabled) { background: var(--teal-dark); color: var(--white); }
    button.danger-btn { color: #B91C1C; border-color: #FECACA; padding: 3px 7px; font-size: 11px; }
    button.danger-btn:hover:not(:disabled) { background: #FEE2E2; }
    main {
      display: grid;
      grid-template-columns: 470px 1fr;
      flex: 1;
      overflow: hidden;
    }
    .sidebar {
      background: var(--white);
      border-right: 1px solid var(--line);
      overflow-y: auto;
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .panel {
      border: 1px solid var(--line);
      border-radius: 10px;
      padding: 11px;
      background: var(--white);
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    .panel h3 {
      font-size: 11.5px;
      text-transform: uppercase;
      letter-spacing: 0.4px;
      color: var(--teal);
      margin-bottom: 8px;
      border-bottom: 1px solid var(--line);
      padding-bottom: 5px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 8px; }
    .row-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 6px; margin-bottom: 6px; }
    .field { display: flex; flex-direction: column; gap: 3px; margin-bottom: 7px; }
    label { font-size: 11px; font-weight: 600; color: var(--muted); }
    input, select, textarea {
      border: 1px solid var(--line);
      border-radius: 6px;
      padding: 5px 7px;
      font-size: 12px;
      font-family: inherit;
      background: var(--white);
      color: var(--ink);
      width: 100%;
    }
    input:focus, select:focus, textarea:focus {
      outline: none;
      border-color: var(--teal);
      box-shadow: 0 0 0 3px rgba(15, 110, 122, 0.15);
    }
    textarea { font-family: 'Consolas', 'Courier New', monospace; font-size: 11px; resize: vertical; }
    textarea#queryString, #schemaSearch {
      background: var(--code);
      color: #E2E8F0;
      border-color: #1E293B;
    }
    .dropzone {
      border: 1px dashed #94A3B8;
      border-radius: 8px;
      padding: 8px 10px;
      background: var(--tint);
      margin-top: 6px;
      font-size: 11px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .chosen-list {
      display: flex;
      flex-direction: column;
      gap: 5px;
      margin-top: 8px;
    }
    .chosen-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 6px 9px;
      border: 1px solid var(--line);
      border-radius: 7px;
      background: var(--zebra);
      font-size: 11.5px;
      cursor: pointer;
      transition: all 140ms ease;
    }
    .chosen-item:hover { border-color: var(--teal); background: var(--tint); }
    .chosen-item.active {
      background: var(--teal);
      color: var(--white);
      border-color: var(--teal-dark);
      font-weight: 700;
    }
    .designer-tabs { display: flex; gap: 4px; margin: 6px 0 8px; flex-wrap: wrap; }
    .designer-tab {
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 11px;
      background: var(--zebra);
      color: var(--muted);
    }
    .designer-tab.active {
      background: var(--teal);
      color: var(--white);
      border-color: var(--teal);
    }
    .designer-pane { display: none; }
    .designer-pane.active { display: block; }
    .v-card {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 8px;
      margin-bottom: 7px;
      background: #FAFCFD;
    }
    .v-card-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 6px;
      font-size: 11px;
      font-weight: 700;
      color: var(--teal-dark);
    }
    .budget-meter { height: 7px; background: #E2E8F0; border-radius: 999px; overflow: hidden; margin: 5px 0 8px; }
    .budget-meter span { display: block; height: 100%; background: #059669; transition: width 150ms ease; }
    .workspace { display: flex; flex-direction: column; overflow: hidden; }
    .tabs {
      display: flex;
      background: var(--white);
      border-bottom: 1px solid var(--line);
      padding: 0 12px;
      gap: 4px;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
    }
    .tab-group { display: flex; gap: 4px; }
    .tab {
      padding: 9px 12px;
      font-size: 12px;
      font-weight: 600;
      border: none;
      border-radius: 0;
      border-bottom: 2px solid transparent;
      background: transparent;
      color: var(--muted);
    }
    .tab.active { color: var(--teal); border-bottom-color: var(--teal); }
    .tab-content { flex: 1; overflow: auto; padding: 16px; display: none; }
    .tab-content.active { display: block; animation: utility-enter .18s ease both; }
    .desk {
      background-color: #F1F5F9;
      background-image: radial-gradient(#CBD5E1 1px, transparent 1px);
      background-size: 16px 16px;
    }
    pre.code-box {
      background: #0F172A;
      color: #E2E8F0;
      padding: 14px;
      border-radius: 8px;
      font-family: 'Consolas', 'Courier New', monospace;
      font-size: 11.5px;
      line-height: 1.45;
      overflow-x: auto;
      white-space: pre;
    }
    .sheet {
      background: var(--white);
      border: 1px solid var(--border);
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
      margin: 0 auto;
      padding: 28px 36px;
      width: 595px;
      min-height: 842px;
      transform-origin: top center;
    }
    .sheet.landscape { width: 842px; min-height: 595px; }
    .empty-hero {
      height: 100%;
      min-height: 760px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      color: var(--muted);
      padding: 32px;
      border: 1.5px dashed var(--border);
      border-radius: 10px;
      background: #FAFCFD;
    }
    .empty-hero h2 { color: var(--teal-dark); font-size: 17px; margin: 12px 0 6px; }
    .empty-hero p { font-size: 12.5px; max-width: 390px; line-height: 1.55; margin-bottom: 16px; }
    .empty-actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
    .audit-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 9px 12px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--white);
      margin-bottom: 6px;
      font-size: 12px;
    }
    .pass { color: #065F46; background: #D1FAE5; border-radius: 999px; padding: 2px 9px; font-weight: 700; font-size: 11px; }
    .fail { color: #991B1B; background: #FEE2E2; border-radius: 999px; padding: 2px 9px; font-weight: 700; font-size: 11px; }
    .warn { color: #92400E; background: #FEF3C7; border-radius: 999px; padding: 2px 9px; font-weight: 700; font-size: 11px; }
    .chk-inline { display: flex; align-items: center; gap: 6px; font-size: 12px; margin-top: 4px; }
    .chk-inline input { width: auto; }
    .schema-table { width: 100%; border-collapse: collapse; background: #fff; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; }
    .schema-table th, .schema-table td { padding: 7px 9px; border-bottom: 1px solid var(--line); text-align: left; font-size: 11.5px; }
    .schema-table th { background: var(--tint); color: var(--teal-dark); position: sticky; top: 0; z-index: 1; }
    .schema-toolbar { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 10px; }
    .schema-toolbar input[type="search"], .schema-toolbar input#schemaSearch { flex: 1 1 240px; min-width: 180px; }
    .schema-meta-pill { font-size: 11px; color: var(--teal-dark); background: var(--tint); border: 1px solid var(--teal-light); border-radius: 999px; padding: 3px 10px; font-weight: 700; white-space: nowrap; }
    .schema-explorer-grid { display: grid; grid-template-columns: minmax(250px, 34%) minmax(0, 1fr); gap: 10px; align-items: stretch; }
    .schema-pane { background: var(--white); border: 1px solid var(--line); border-radius: 10px; display: flex; flex-direction: column; min-height: 440px; max-height: 68vh; overflow: hidden; }
    .schema-pane-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 12px; background: var(--tint); border-bottom: 1px solid var(--line); font-size: 12px; color: var(--teal-dark); font-weight: 700; }
    .schema-pane-sub { font-size: 11px; color: var(--muted); font-weight: 400; padding: 5px 12px; border-bottom: 1px solid var(--line); background: #FAFCFD; }
    .schema-pane-body { flex: 1 1 auto; overflow: auto; }
    .schema-table-item { width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 8px; text-align: left; background: #fff; border: 0; border-bottom: 1px solid var(--line); border-left: 3px solid transparent; border-radius: 0; padding: 7px 11px; cursor: pointer; font-size: 11.5px; color: var(--ink); }
    .schema-table-item:hover { background: var(--zebra); }
    .schema-table-item.active { background: var(--tint); border-left-color: var(--teal); color: var(--teal-dark); font-weight: 700; }
    .schema-table-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; }
    .schema-table-comment { display: block; font-family: inherit; font-weight: 400; font-size: 10.5px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 100%; margin-top: 1px; }
    .schema-col-badge { flex: 0 0 auto; font-size: 10.5px; font-weight: 700; color: var(--teal-dark); background: var(--zebra); border: 1px solid var(--border); border-radius: 999px; padding: 1px 7px; }
    .schema-pager { display: flex; justify-content: space-between; align-items: center; gap: 6px; padding: 7px 10px; border-top: 1px solid var(--line); background: #FAFCFD; font-size: 11px; color: var(--muted); flex-wrap: wrap; }
    .schema-pager button { padding: 3px 8px; font-size: 11px; }
    .rag-pin-zone { margin-top: 6px; padding: 7px 9px; border: 1.5px dashed var(--teal-light); border-radius: 8px; background: #FAFCFD; font-size: 11px; transition: background .12s, border-color .12s; }
    .rag-pin-zone.drag-over { background: var(--tint); border-color: var(--teal); }
    .rag-pin-chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
    .rag-pin-chip { display: inline-flex; align-items: center; gap: 4px; background: var(--tint); color: var(--teal-dark); border: 1px solid var(--teal-light); border-radius: 999px; padding: 2px 8px; font-size: 10.5px; font-weight: 600; }
    .rag-pin-chip button { border: 0; background: transparent; color: var(--teal-dark); padding: 0 2px; font-size: 12px; line-height: 1; cursor: pointer; }
    .schema-pin-btn { padding: 2px 6px; font-size: 10.5px; flex: 0 0 auto; }
    @media (max-width: 860px) {
      .schema-explorer-grid { grid-template-columns: 1fr; }
      .schema-pane { min-height: 260px; max-height: 46vh; }
    }
    .toast-stack { position: fixed; right: 18px; bottom: 18px; z-index: 30; display: flex; flex-direction: column; gap: 8px; }
    .toast { min-width: 240px; max-width: 400px; padding: 10px 13px; border-radius: 8px; color: #fff; box-shadow: 0 8px 24px rgba(15, 23, 42, 0.2); font-size: 12px; font-weight: 600; }
    #utilityBackdrop { position:fixed; inset:0; z-index:44; background:rgba(15,23,42,.24); opacity:0; visibility:hidden; pointer-events:none; transition:opacity .16s ease-out,visibility 0s linear .16s; }
    #utilityBackdrop.open { opacity:1; visibility:visible; pointer-events:auto; transition:opacity .16s ease-out; }
    #utilityPanel { position:fixed; z-index:46; top:0; right:0; bottom:0; width:min(1180px,95vw); background:var(--app); box-shadow:-8px 0 30px rgba(15,23,42,.18); transform:translate3d(100%,0,0); visibility:hidden; transition:transform .18s cubic-bezier(.2,.7,.25,1),visibility 0s linear .16s; overflow:auto; padding:14px; }
    #utilityPanel.pdf-fullscreen { width:100vw; }
    .pdf-view-tabs { display:flex; align-items:center; gap:6px; margin-top:8px; }
    .pdf-view-tabs button.active { background:var(--teal); color:#fff; border-color:var(--teal); }
    .pdf-frame-wrap { background:#525659; border:1px solid #cbd5e1; border-radius:6px; overflow:hidden; }
    .pdf-frame-head { display:flex; justify-content:space-between; align-items:center; padding:5px 10px; background:#334155; color:#f8fafc; font-size:11.5px; }
    .pdf-iframe { width:100%; height:calc(100vh - 255px); min-height:600px; border:0; display:none; background:#525659; }
    #utilityPanel.is-animating { will-change:transform; }
    #utilityPanel.open { transform:translate3d(0,0,0); visibility:visible; transition:transform .18s cubic-bezier(.2,.7,.25,1),visibility 0s; }
    .utility-header { display:flex; justify-content:space-between; align-items:flex-start; gap:10px; padding-bottom:10px; border-bottom:1px solid var(--line); }
    .utility-header strong { font-size:15px; color:var(--teal-dark); }
    .utility-nav { display:flex; gap:6px; position:sticky; top:-14px; z-index:3; background:var(--app); padding:10px 0; }
    .utility-nav button.active { background:var(--teal); color:#fff; border-color:var(--teal); }
    .utility-section { display:block; animation:utility-enter .12s ease-out both; }
    .utility-section[hidden] { display:none; }
    .utility-section .panel { margin:0 0 10px !important; }
    .utility-section .row-3 { grid-template-columns:minmax(0,1fr); gap:8px; }
    @keyframes utility-enter { from { opacity:0; } to { opacity:1; } }
    @media (prefers-reduced-motion: reduce) { *,*::before,*::after { scroll-behavior:auto !important; animation-duration:.01ms !important; animation-iteration-count:1 !important; transition-duration:.01ms !important; } }
    #runtimePopover { position:fixed; z-index:41; right:14px; top:58px; max-width:350px; background:white; color:var(--ink); border:1px solid var(--border); padding:12px; border-radius:8px; box-shadow:0 8px 24px #0f172a33; display:none; }
    #recoveryBanner, #archetypeReview { background:#FFFBEB; border:1px solid #FCD34D; padding:10px; border-radius:8px; margin:8px 0; }
    #generateBtn.busy { opacity:.8; }
    .spinner { display:inline-block; width:12px; height:12px; border:2px solid currentColor; border-right-color:transparent; border-radius:50%; animation:spin .7s linear infinite; vertical-align:-2px; }
    @keyframes spin { to { transform:rotate(360deg); } }
    .unavailable-option { color:var(--muted); font-size:12px; }
    .sidebar details.panel { padding:0; overflow:visible; }
    .sidebar details.panel > summary { list-style:none; cursor:pointer; padding:11px; color:var(--teal); font-size:12px; font-weight:700; }
    .sidebar details.panel > summary::-webkit-details-marker { display:none; }
    .sidebar details.panel > summary::after { content:"▸"; float:right; color:var(--muted); }
    .sidebar details.panel[open] > summary::after { content:"▾"; }
    .sidebar details.panel > .section-body { padding:0 11px 11px; }
    #activeReportStrip { padding:8px 10px; }
    #dropChoiceBanner { position:fixed; z-index:45; left:50%; top:72px; transform:translateX(-50%); max-width:min(620px,94vw); background:white; border:1px solid var(--border); border-radius:10px; padding:14px; box-shadow:0 12px 32px #0f172a33; }
    .preview-note { padding:8px 12px; margin:0 0 12px; border:1px solid var(--teal-light); border-radius:8px; background:#F0FAFB; color:var(--teal-dark); font-size:12px; }
    .preview-kpi-grid { display:grid; align-items:stretch; }
    .preview-kpi-card { min-width:0; min-height:48px; height:auto; padding:6px 8px; overflow:hidden; display:flex; flex-direction:column; justify-content:center; }
    .preview-kpi-value { font-size:14pt; font-weight:700; color:#0F6E7A; line-height:1.05; }
    .preview-kpi-label { font-size:8pt; color:#6B7280; line-height:1.15; overflow-wrap:anywhere; }
    .queue-row { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px; padding:8px; margin:6px 0; border:1px solid var(--line); border-radius:8px; background:white; align-items:center; }
    .queue-row-actions { display:flex; gap:5px; flex-wrap:wrap; justify-content:flex-end; }
    .queue-details { grid-column:1/-1; width:100%; max-height:220px; overflow:auto; background:#F8FAFC; padding:8px; border-radius:6px; }
    .toast.success { background: #059669; } .toast.warning { background: #D97706; } .toast.error { background: #DC2626; } .toast.info { background: #0F6E7A; }
    [dir="rtl"] { font-family: Tahoma, "Segoe UI", Arial, sans-serif; }
    .data-table-wrap { max-height: min(52vh, 520px); overflow:auto; border:1px solid var(--line); border-radius:8px; background:#fff; }
    table.data-table { width:100%; border-collapse:separate; border-spacing:0; background:#fff; }
    .data-table th { position:sticky; top:0; z-index:1; background:var(--tint); color:var(--teal-dark); padding:8px; text-align:left; border-bottom:1px solid var(--border); white-space:nowrap; }
    .data-table td { padding:6px; border-bottom:1px solid var(--line); vertical-align:middle; }
    .data-table td[dir="rtl"] { text-align:right; }
    .data-table .table-sort { background:transparent; border:0; color:inherit; padding:0; font:inherit; }
    .table-empty { padding:12px; color:var(--muted); }
    .sr-only { position:absolute !important; width:1px !important; height:1px !important; padding:0 !important; margin:-1px !important; overflow:hidden !important; clip:rect(0,0,0,0) !important; white-space:nowrap !important; border:0 !important; }
    body { font-size:12px; }
    body :not(svg):not(path):not(h1):not(h2):not(h3):not(.sheet):not(.sheet *):not(.code-box):not(.code-box *) { font-size:max(12px,1em) !important; }
    button, input, select, textarea { font-size:12px !important; }
    .badge,.status-pill,.report-pill,.pass,.fail,.warn,label,.chosen-item,.designer-tab { font-size:12px !important; }
    .mobile-mode-switch { display:none; }
    #mobileHeaderToggle { display:none; }
    @media (max-width: 1023px) {
      header { position:relative; z-index:20; gap:8px; }
      #mobileHeaderToggle { display:inline-flex; }
      header .toolbar-actions { display:none !important; position:fixed; z-index:50; top:58px; right:10px; left:10px; max-width:none; max-height:75vh; overflow:auto; padding:12px; border:1px solid var(--line); border-radius:10px; background:var(--white); box-shadow:0 10px 30px #0f172a33; }
      body.mobile-menu-open header .toolbar-actions { display:flex !important; }
      .mobile-mode-switch { display:flex; gap:8px; padding:8px 12px; background:#fff; border-bottom:1px solid var(--line); }
      .mobile-mode-switch button[aria-pressed="true"] { background:var(--teal); color:#fff; border-color:var(--teal); }
      main { display:block; grid-template-columns:1fr; min-height:0; }
      .sidebar,.workspace { display:none; height:100%; max-height:none; }
      body.mobile-edit .sidebar { display:flex; height:100%; border-right:0; }
      body.mobile-preview .workspace { display:flex; height:100%; }
      .tabs { align-items:flex-start; }
      .tab-group { flex-wrap:wrap; }
      #utilityPanel { width:100vw; }
    }
  </style>
</head>
<body class="mobile-edit">
  <datalist id="fieldSuggestions"></datalist>

  <header>
    <div>
      <h1>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
          <path d="M4 4h10l6 6v10H4z"/><path d="M14 4v6h6M7 14h10M7 17h7"/>
        </svg>
        HMIS JRXML Studio
        <span id="reportFilePill" class="report-pill" style="display:none;"></span>
        <span class="badge">Spec v9</span>
      </h1>
    </div>
    <button id="mobileHeaderToggle" type="button" aria-label="Open header menu" aria-expanded="false" aria-controls="headerActions" onclick="toggleMobileHeaderMenu()">Menu</button>
    <div id="headerActions" class="toolbar-actions">
      <span id="auditPill" class="status-pill" title="Report status">No report loaded</span>
      <button id="runtimePill" class="status-pill" type="button" onclick="toggleRuntimePopover()">Checking runtime…</button>
      <span aria-hidden="true" style="width:1px;height:20px;background:rgba(255,255,255,.28);margin:0 2px;"></span>
      <button id="clearBtn" class="header-btn" onclick="resetToEmpty()" style="display:none;">Clear</button>
      <button id="generateBtn" class="header-btn primary-btn" onclick="generateJrxml()" disabled title="Load or create a report first">▶ Generate &amp; Audit</button>
      <details id="exportMenu"><summary class="header-btn">Export</summary><div class="panel"><button id="downloadBtn" onclick="downloadJrxml()" disabled title="Generate a report first">↓ Download .jrxml</button><button id="compileBtn" onclick="compileJasper()" disabled title="Generate a report and configure Java/Jasper first">Compile .jasper</button><button id="downloadJasperBtn" onclick="downloadJasper()" disabled title="Compile a report first">↓ Download .jasper</button></div></details>
      <button id="downloadZipBtn" class="header-btn" onclick="downloadAllZip()" style="display:none;">↓ Download All (.zip)</button>
    </div>
  </header>
  <div id="runtimePopover" role="status"><strong>Compile and preview status</strong><div id="runtimeExplanation" style="margin-top:5px;"></div></div>
  <div id="recoveryBanner" style="display:none;position:fixed;z-index:42;top:58px;left:14px;max-width:440px;"></div>
  <div id="dropChoiceBanner" role="dialog" aria-label="Choose spreadsheet import type" hidden></div>

  <div id="mobileModeSwitch" class="mobile-mode-switch" role="group" aria-label="Mobile workspace view">
    <button type="button" id="mobileEditBtn" aria-pressed="true" onclick="setMobileView('edit')">Edit</button>
    <button type="button" id="mobilePreviewBtn" aria-pressed="false" onclick="setMobileView('preview')">Preview</button>
  </div>
  <main>
    <aside class="sidebar">
      <div id="activeReportStrip" class="panel" style="display:none;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;"><strong>Loaded reports</strong><button id="addMoreFilesBtn" type="button" onclick="document.getElementById('jrxmlFileInput').click()">Add files</button></div>
      </div>
      <details id="sidebarRagSection" class="panel" open>
        <summary>1. Describe &amp; Build Report (RAG)</summary>
        <div class="section-body">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:6px;font-size:11px;color:var(--muted);">
            <span id="schemaStatus" style="color:var(--teal-dark);font-weight:700;">No schema loaded</span>
            <button type="button" style="padding:2px 7px;font-size:10.5px;" onclick="switchTab('schema')">Browse Tables</button>
          </div>
          <label for="ragRequest" class="sr-only">Describe the report</label>
          __LLM_DISCLOSURE__
          <textarea id="ragRequest" rows="4" dir="auto" placeholder="Describe the report in English or Arabic…" ondragover="ragPinDragOver(event)" ondragleave="ragPinDragLeave(event)" ondrop="ragPinDrop(event)"></textarea>
          <div id="ragPinnedDropzone" class="rag-pin-zone" ondragover="ragPinDragOver(event)" ondragleave="ragPinDragLeave(event)" ondrop="ragPinDrop(event)">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
              <span style="color:var(--muted);">Pinned context — drag tables/columns from <strong>Schema Explorer</strong> or click <strong>+ RAG</strong>.</span>
              <button type="button" id="ragClearPinsBtn" style="display:none;padding:2px 7px;font-size:10.5px;" onclick="clearRagPins()">Clear pins</button>
            </div>
            <div id="ragPinnedChips" class="rag-pin-chips"></div>
          </div>
          <div id="ragExamples" style="display:flex;gap:5px;flex-wrap:wrap;margin-top:5px;"></div>
          <div id="ragNoSchema" class="panel" style="display:none;margin-top:7px;background:var(--zebra);">
            <div style="font-size:11px;margin-bottom:6px;">No schema is loaded. Load a schema export for new SQL, or plan from fields in the current report.</div>
            <button type="button" onclick="document.getElementById('schemaSheet').click()">Load schema export</button>
            <button type="button" onclick="useCurrentReportFields()">Use current report fields</button>
          </div>
          <div style="display:flex;gap:6px;align-items:center;margin-top:6px;">
            <button id="showRagPlanBtn" class="primary-btn" onclick="showRagPlan()">Show plan</button>
            <span style="font-size:10.5px;color:var(--muted);">Review the plan and SQL before creating a report.</span>
          </div>
          <div id="ragStatus" role="status" aria-live="polite" style="font-size:11px;margin-top:6px;"></div>
          <section id="ragPlanCard" class="panel" style="display:none;margin-top:8px;" aria-label="Report plan review">
            <h3 style="font-size:12px;">Plan review</h3>
            <div id="ragPlanSummary" style="font-size:12px;margin-bottom:7px;"></div>
            <div id="ragWarningsGrouped" class="panel" style="display:none;margin-bottom:7px;font-size:11px;"></div>
            <div id="ragProfileDiagnostics" class="panel" style="display:none;margin-bottom:7px;font-size:11px;" role="status" aria-live="polite"></div>
            <div id="ragQuestions" style="margin-bottom:7px;"></div>
            <div id="ragExemplars" class="panel" style="display:none;margin-bottom:7px;font-size:11px;"></div>
            <div id="ragBlueprintFilters" class="panel" style="display:none;margin-bottom:7px;font-size:11px;"></div>
            <div id="ragPlanChips"></div>
            <div class="field" style="margin-top:8px;">
              <label for="ragAddSearch">Add a catalog field</label>
              <div style="display:flex;gap:5px;">
                <input id="ragAddSearch" placeholder="Search table, column, or comment" oninput="renderRagAddResults()" />
                <select id="ragAddRole" aria-label="Add field as"><option value="columns">Column</option><option value="groups">Group</option><option value="measures">Measure</option><option value="filters">Filter</option></select>
              </div>
              <div id="ragAddResults" style="display:grid;gap:3px;margin-top:4px;"></div>
            </div>
            <div class="field" style="margin-top:8px;">
              <label for="ragSql">SQL draft — edit and review lint findings</label>
              <details><summary>Show SQL and lint findings</summary>
                <textarea id="ragSql" rows="7" spellcheck="false" oninput="updateRagCreateButton();queueRagSqlLint()"></textarea>
                <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px;">
                  <button type="button" onclick="sendRagSqlToOracleData()">Run in Oracle Data</button>
                </div>
                <div id="ragLintFindings" style="font-size:11px;margin-top:4px;"></div>
              </details>
            </div>
            <div class="field" style="margin-top:8px;border-top:1px solid var(--line);padding-top:8px;">
              <label for="ragChangeRequest">Change something</label>
              <div style="display:flex;gap:5px;"><input id="ragChangeRequest" dir="auto" placeholder="e.g. group by department / أضف التاريخ" /><button type="button" onclick="applyRagFollowup()">Apply</button><button type="button" id="ragUndoBtn" onclick="undoRagPlan()" disabled>Undo</button></div>
              <div id="ragChangeStatus" style="font-size:11px;margin-top:4px;"></div>
            </div>
            <button id="createRagReportBtn" type="button" class="primary-btn" onclick="createReportFromPlan()" disabled>Create report</button>
          </section>
        </div>
      </details>

      <details id="sidebarSection1" class="panel">
        <summary>2. Import Reports &amp; Dictionaries</summary>
        <div class="section-body">
          <div id="localReportsBrowser" class="panel" style="margin-bottom:8px;padding:7px 8px;background:var(--zebra);">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:5px;">
              <strong style="font-size:11.5px;color:var(--teal-dark);">Local Reports Library</strong>
              <span id="localReportsCount" class="muted" style="font-size:10.5px;">Loading…</span>
            </div>
            <div style="display:flex;gap:5px;margin-bottom:5px;">
              <input id="localReportSearch" type="search" placeholder="Search local .jrxml reports…" oninput="renderLocalReportsList()" style="flex:1;" />
              <select id="localReportFolderFilter" aria-label="Filter by folder" onchange="renderLocalReportsList()" style="width:auto;max-width:130px;">
                <option value="">All folders</option>
              </select>
            </div>
            <div id="localReportsList" style="max-height:165px;overflow:auto;display:grid;gap:3px;"></div>
          </div>
          <div style="display:flex;gap:6px;align-items:center;margin-bottom:6px;">
            <button onclick="loadSampleReport()" style="padding:3px 8px;font-size:11px;">Load Sample</button>
            <span class="muted" style="font-size:10.5px;">Or drop files anywhere on the window.</span>
          </div>
          <div class="row">
            <div class="dropzone">
              <strong>Choose .jrxml Report(s)</strong>
              <input id="jrxmlFileInput" type="file" accept=".jrxml,.xml" multiple onchange="handleFileUpload(event)" />
            </div>
            <div class="dropzone">
              <strong>REPORTPARAMETERS (.xlsx/.csv)</strong>
              <input id="paramsSheet" type="file" accept=".xlsx,.csv" onchange="applyParamsSheet(event)" />
            </div>
            <div class="dropzone">
              <strong>Compiled .jasper</strong>
              <input id="jasperFileInput" type="file" accept=".jasper,application/octet-stream" multiple onchange="handleJasperUpload(event)" />
              <div style="font-size:10px;color:var(--muted);margin-top:4px;">Optional compiled binary for the selected report.</div>
            </div>
          </div>
          <div id="chosenReportsBox"></div>
          <details style="margin-top:8px;">
            <summary style="cursor:pointer;font-size:11.5px;color:var(--muted);">Import custom TOAD schema export (.csv / .xlsx)</summary>
            <div class="dropzone" style="margin-top:6px;">
              <strong>TOAD Oracle Schema Export (.csv / .xlsx)</strong>
              <input id="schemaSheet" type="file" accept=".xlsx,.csv" onchange="applySchemaSheet(event)" />
            </div>
          </details>
        </div>
      </details>

      <details id="sidebarSqlSection" class="panel">
        <summary>3. Oracle SQL Query</summary>
        <div class="section-body">
          <div class="field">
            <label for="queryString">Oracle SQL Query</label>
            <textarea id="queryString" rows="6" placeholder="Paste an Oracle SELECT query or insert columns from Schema Explorer…"></textarea>
          </div>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button class="primary-btn" onclick="parseSql()">Extract SQL Fields &amp; Params</button>
            <button onclick="inferSqlConfig()">Re-Infer Layout from SQL</button>
            <button onclick="lintSql()">Lint SQL</button>
            <button onclick="fixOrderBy()">Fix Missing ORDER BY</button>
          </div>
          <div id="sqlStatus" style="font-size:11px;margin-top:6px;"></div>
        </div>
      </details>

      <details id="sidebarSection2" class="panel">
        <summary>4. Report Metadata &amp; Branding</summary>
        <div class="section-body">
        <div class="row">
          <div class="field">
            <label>Report File Name (_j)</label>
            <input id="reportName" placeholder="e.g. hmis_report_j" oninput="markActiveAndSchedule()" />
          </div>
          <div class="field">
            <label>Page Orientation</label>
            <select id="orientation" onchange="updateBudget(); markActiveAndSchedule()">
              <option value="Portrait">Portrait (A4 595×842)</option>
              <option value="Landscape">Landscape (A4 842×595)</option>
            </select>
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Row Render Mode</label>
            <select id="rowRenderMode" onchange="markActiveAndSchedule()">
              <option value="detail">Detail Band (Standard Rows)</option>
              <option value="innermost_group_footer">Innermost Group Footer (Aggregated)</option>
            </select>
          </div>
          <div class="field">
            <label>Logo Path</label>
            <input id="logoPath" oninput="markActiveAndSchedule()" />
          </div>
        </div>
        <div class="field">
          <label>JasperReports Compatibility Target</label>
          <select id="targetJasperVersion" onchange="markActiveAndSchedule()">
            <option value="auto">Auto (current runtime; preserve output)</option>
            <option value="6.x">6.x (legacy JRXML)</option>
            <option value="6.20.6">6.20.6 (legacy JRXML)</option>
            <option value="7.x">7.x (requires 7.x Studio conversion for legacy JRXML)</option>
            <option value="7.0.x">7.0.x (requires 7.x Studio conversion for legacy JRXML)</option>
          </select>
          <div style="font-size:10.5px;color:var(--muted);margin-top:3px;">Exact minor-version differences are marked unverified unless confirmed by the matching JAR.</div>
        </div>
        <div class="field">
          <label>English Report Title (EN)</label>
          <input id="titleEn" placeholder="Enter English report title..." oninput="markActiveAndSchedule()" />
        </div>
        <div class="field">
          <label>Arabic Report Title (AR)</label>
          <input id="titleAr" dir="rtl" placeholder="أدخل عنوان التقرير بالعربية..." oninput="markActiveAndSchedule()" />
        </div>
        <div class="row">
          <div class="field">
            <label>Hospital EN Field</label>
            <input id="hospitalEnField" list="fieldSuggestions" oninput="markActiveAndSchedule()" />
          </div>
          <div class="field">
            <label>Hospital AR Field</label>
            <input id="hospitalArField" list="fieldSuggestions" oninput="markActiveAndSchedule()" />
          </div>
        </div>
        <div class="row">
          <div class="field">
            <label>Sorted By (EN)</label>
            <input id="sortedByEn" placeholder="e.g. Department > Doctor" oninput="markActiveAndSchedule()" />
          </div>
          <div class="field">
            <label>Sorted By (AR)</label>
            <input id="sortedByAr" dir="rtl" placeholder="مثال: القسم > الطبيب" oninput="markActiveAndSchedule()" />
          </div>
        </div>
        <div class="row">
          <label class="chk-inline"><input type="checkbox" id="showLogo" checked onchange="markActiveAndSchedule()" /> Show Logo (90×80)</label>
          <label class="chk-inline"><input type="checkbox" id="showPrintedBy" checked onchange="markActiveAndSchedule()" /> Show "Printed by"</label>
        </div>
        </div>
      </details>

      <details id="sidebarSection3" class="panel">
        <summary>5. Columns, Groups &amp; Filters</summary>
        <div class="section-body">
        <div class="designer-tabs">
          <button class="designer-tab active" data-dpane="cols" onclick="switchDesignerPane('cols')">Columns</button>
          <button class="designer-tab" data-dpane="groups" onclick="switchDesignerPane('groups')">Groups (1–3)</button>
          <button class="designer-tab" data-dpane="filters" onclick="switchDesignerPane('filters')">Filters</button>
          <button class="designer-tab" data-dpane="params" onclick="switchDesignerPane('params')">Parameters</button>
          <button class="designer-tab" data-dpane="json" onclick="switchDesignerPane('json')">Raw JSON</button>
        </div>

        <div id="dpane-cols" class="designer-pane active">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <label>Width Budget: <strong id="budgetLabel">—</strong></label>
            <div style="display:flex;gap:4px;">
              <button onclick="autoFitColumnWidths()">Auto-Fit Widths</button>
              <button class="primary-btn" onclick="addColumnItem()">+ Column</button>
            </div>
          </div>
          <div class="budget-meter"><span id="budgetBar" style="width:0%"></span></div>
          <div id="columnsBuilder"></div>
        </div>

        <div id="dpane-groups" class="designer-pane">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <label>Hierarchy Levels (Max 3)</label>
            <button id="addGroupBtn" class="primary-btn" onclick="addGroupItem()">+ Group Level</button>
          </div>
          <div id="groupsBuilder"></div>
        </div>

        <div id="dpane-filters" class="designer-pane">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <label>Summary Filter Box Pairs</label>
            <button class="primary-btn" onclick="addFilterItem()">+ Filter Pair</button>
          </div>
          <div id="filtersBuilder"></div>
        </div>

        <div id="dpane-params" class="designer-pane">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <label>Declared JRXML Parameters</label>
            <button class="primary-btn" onclick="addParameterItem()">+ Parameter</button>
          </div>
          <div id="parametersBuilder"></div>
        </div>

        <div id="dpane-json" class="designer-pane">
          <div class="field">
            <label>Groups (Levels 1–3 JSON)</label>
            <textarea id="groupsJson" rows="4" oninput="syncFromJsonTextareas()"></textarea>
          </div>
          <div class="field">
            <label>Table Columns (JSON)</label>
            <textarea id="columnsJson" rows="5" oninput="syncFromJsonTextareas()"></textarea>
          </div>
          <div class="field">
            <label>Parameters (JSON)</label>
            <textarea id="parametersJson" rows="4" oninput="syncFromJsonTextareas()"></textarea>
          </div>
          <div class="field">
            <label>Filter Box Pairs (JSON)</label>
            <textarea id="filtersJson" rows="4" oninput="syncFromJsonTextareas()"></textarea>
          </div>
        </div>
        </div>
      </details>
    </aside>

    <section class="workspace">
      <div class="tabs">
        <div class="tab-group">
          <button class="tab active" data-tab="preview" onclick="switchTab('preview')">Live Spec v9 Preview</button>
          <button class="tab" data-tab="query" onclick="switchTab('query')">Query &amp; Parameters</button>
          <button class="tab" data-tab="schema" onclick="switchTab('schema')">TOAD Schema Explorer</button>
        </div>
        <div style="display:flex; gap:6px; align-items:center;">
          <button id="utilityPanelButton" type="button" aria-expanded="false" aria-controls="utilityPanel" onclick="openUtilityPanel('pdf')">Preview &amp; Data Tools</button>
          <label for="previewMode" style="margin:0;">Language:</label>
          <select id="previewMode" style="width:auto;" onchange="renderPreview()">
            <option value="L">English (lang="L")</option>
            <option value="A">Arabic (lang="A" • Non-Mirrored)</option>
            <option value="NODATA_L">NoData (English)</option>
            <option value="NODATA_A">NoData (Arabic • Non-Italic)</option>
          </select>
          <select id="previewZoom" style="width:auto;" onchange="renderPreview()">
            <option value="fit">Fit width</option>
            <option value="0.85">85%</option>
            <option value="1" selected>100%</option>
            <option value="1.15">115%</option>
          </select>
          <label for="pdfPageSize" style="margin:0;">Page:</label>
          <select id="pdfPageSize" style="width:auto;"><option value="A4">A4</option><option value="A3">A3</option></select>
          <button id="copyXmlBtn" onclick="copyXml()" disabled>Copy XML</button>
        </div>
      </div>

      <div id="tab-preview" class="tab-content desk active">
        <div class="preview-note"><strong>Approximate HTML layout.</strong> This view is a visual guide, not JasperReports output. Open <strong>Preview &amp; Data Tools</strong> for the engine-rendered PDF preview and Oracle data tools.</div>
        <div id="previewCanvas" class="sheet"></div>
      </div>

      <div id="tab-query" class="tab-content desk">
        <div class="panel" style="max-width:1100px;margin:0 auto 12px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
            <div>
              <strong style="font-size:13px;color:var(--teal-dark);">Current Report SQL Query</strong>
              <span id="reportQueryMeta" class="muted" style="margin-left:8px;font-size:11px;"></span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button id="toggleEditSqlBtn" type="button" onclick="toggleEditReportQuerySql()">Edit SQL</button>
              <button id="formatSqlBtn" type="button" onclick="formatReportQuerySql()" style="display:none;">Format SQL</button>
              <button id="applySqlBtn" type="button" class="primary-btn" onclick="applyEditedReportQuerySql()" style="display:none;">Sync &amp; Apply</button>
              <button type="button" onclick="testCurrentQueryTopRows()">Test Query (Top 25)</button>
              <button type="button" onclick="copyReportQuerySql()">Copy SQL</button>
              <button type="button" onclick="openCurrentQueryInOracleData()">Run in Oracle Data</button>
            </div>
          </div>
          <pre id="reportQuerySqlOutput" class="code-box" style="max-height:360px;overflow:auto;white-space:pre-wrap;margin:0;">No report loaded.</pre>
          <textarea id="reportQuerySqlEditor" class="code-box" rows="14" spellcheck="false" style="display:none;width:100%;font-family:Consolas,monospace;white-space:pre;margin:0;background:#0F172A;color:#E2E8F0;border:1px solid var(--teal);"></textarea>
          <div id="reportQueryTestWrap" style="display:none;margin-top:10px;border-top:1px solid var(--line);padding-top:8px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
              <strong style="font-size:12px;color:var(--teal-dark);">Live Query Test Results</strong>
              <span id="reportQueryTestStatus" class="muted" style="font-size:11px;"></span>
            </div>
            <div id="reportQueryTestOutput" class="data-table-wrap" style="max-height:260px;"></div>
          </div>
        </div>
        <div class="panel" style="max-width:1100px;margin:0 auto;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
            <strong style="font-size:13px;color:var(--teal-dark);">Report Parameters</strong>
            <span id="reportParamsCount" class="schema-meta-pill">0 parameters</span>
          </div>
          <div id="reportParamsTableOutput" class="data-table-wrap">
            <div class="muted" style="padding:8px;">No report loaded.</div>
          </div>
        </div>
      </div>

      <div id="tab-schema" class="tab-content desk">
        <div class="schema-toolbar">
          <input id="schemaSearch" type="search" autocomplete="off" placeholder="Search tables or columns: *PAT (starts with), PAT* (ends with), *PAT* (contains), THTTAM…" oninput="onSchemaFilterInput()" />
          <select id="schemaSearchScope" style="width:auto;" aria-label="Search scope" onchange="setSchemaSearchScope(this.value)">
            <option value="all" selected>Tables &amp; Columns</option>
            <option value="tables">Tables only</option>
            <option value="columns">Columns only</option>
          </select>
          <button type="button" onclick="clearSchemaFilter()">Clear</button>
          <select id="schemaPageSize" style="width:auto;" aria-label="Tables per page" onchange="setSchemaPageSize(this.value)">
            <option value="25">25 / page</option>
            <option value="50" selected>50 / page</option>
            <option value="100">100 / page</option>
            <option value="200">200 / page</option>
          </select>
          <button type="button" id="schemaResetSourceBtn" style="display:none;" onclick="resetSchemaToSavedCatalog()">Use saved CSV catalog</button>
          <span id="schemaExplorerSummary" class="schema-meta-pill">No schema loaded</span>
        </div>
        <div id="schemaOutput" class="schema-explorer-grid">
          <section class="schema-pane" aria-label="Database tables">
            <div class="schema-pane-head">
              <span>Tables</span>
              <span id="schemaTableMatchInfo" style="font-size:11px;font-weight:600;">—</span>
            </div>
            <div id="schemaTablesList" class="schema-pane-body">
              <div class="audit-item" style="margin:8px;">Loading schema catalog…</div>
            </div>
            <div class="schema-pager">
              <span id="schemaPageInfo">Page 0 of 0</span>
              <div style="display:flex;gap:4px;">
                <button type="button" id="schemaFirstBtn" onclick="goSchemaPage(1)" title="First page">«</button>
                <button type="button" id="schemaPrevBtn" onclick="goSchemaPage(schemaExplorerState.page - 1)">Prev</button>
                <button type="button" id="schemaNextBtn" onclick="goSchemaPage(schemaExplorerState.page + 1)">Next</button>
                <button type="button" id="schemaLastBtn" onclick="goSchemaPage(schemaExplorerState.totalPages)" title="Last page">»</button>
              </div>
            </div>
          </section>
          <section class="schema-pane" aria-label="Selected table columns">
            <div class="schema-pane-head">
              <span id="schemaSelectedTableTitle" style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">Select a table to view its columns</span>
              <span style="display:flex;gap:6px;align-items:center;flex:0 0 auto;">
                <span id="schemaSelectedTableCount" style="font-size:11px;font-weight:600;"></span>
                <button type="button" id="schemaPreviewTableBtn" style="display:none;padding:2px 8px;font-size:11px;" onclick="previewSelectedTableRows()">Preview 50 rows</button>
              </span>
            </div>
            <div id="schemaSelectedTableMeta" class="schema-pane-sub" style="display:none;"></div>
            <div id="schemaRelatedTablesBar" class="schema-pane-sub" style="display:none;background:#F8FAFC;"></div>
            <div id="schemaColumnsOutput" class="schema-pane-body">
              <div class="audit-item" style="margin:8px;">Choose a table from the list on the left to inspect all of its columns here.</div>
            </div>
          </section>
        </div>
      </div>
    </section>
  </main>

  <div id="utilityBackdrop" onclick="closeUtilityPanel()" aria-hidden="true"></div>
  <aside id="utilityPanel" aria-label="Preview and data tools" aria-hidden="true" inert>
    <div class="utility-header">
      <div><strong>Preview &amp; Data Tools</strong><div class="muted">Optional tools, kept beside the main workspace.</div></div>
      <button type="button" onclick="closeUtilityPanel()" aria-label="Close tools panel">Close</button>
    </div>
    <nav class="utility-nav" role="tablist" aria-label="Tool sections">
      <button type="button" id="utilityPdfTab" class="active" role="tab" aria-selected="true" aria-controls="utilityPdfSection" onclick="switchUtilityView('pdf')">PDF Preview</button>
      <button type="button" id="utilityDbTab" role="tab" aria-selected="false" aria-controls="utilityDbSection" onclick="switchUtilityView('db')">Oracle Data</button>
    </nav>
    <section id="utilityPdfSection" class="utility-section active" role="tabpanel" aria-labelledby="utilityPdfTab">
        <div class="panel">
          <div class="panel-title">Real JasperReports PDF preview / معاينة JasperReports</div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <label for="pdfPreviewDataSource" style="margin:0;">Data</label>
            <select id="pdfPreviewDataSource" style="width:auto;" aria-label="PDF preview data source" onchange="refreshPdfPreviewParams()">
              <option value="auto" selected>Live Oracle DB (auto-fallback)</option>
              <option value="database">Live Oracle DB (strict)</option>
              <option value="sample">Synthetic sample data</option>
            </select>
            <label style="margin:0;">Rows</label><input id="pdfPreviewRows" type="number" min="1" max="500" value="25" style="width:74px;">
            <select id="pdfPreviewLang" style="width:auto;"><option value="both">English + Arabic</option><option value="L">English</option><option value="A">Arabic</option></select>
            <select id="pdfOpenLang" style="width:auto;"><option value="L">Open English PDF</option><option value="A">Open Arabic PDF</option></select>
            <button onclick="openPdfPreviewTab()">Open PDF in new tab</button>
            <button onclick="downloadPdfPreview()">Download PDF</button>
            <button id="exportExcelPreviewBtn" type="button" onclick="exportExcelPreview()">Export Excel (.xlsx)</button>
            <button id="exportCsvPreviewBtn" type="button" onclick="exportCsvPreview()">Export CSV (.csv)</button>
            <button id="pdfFullscreenBtn" type="button" onclick="togglePdfFullscreen()">Fullscreen</button>
            <span id="pdfPreviewStatus" class="muted"></span>
          </div>
          <div id="pdfPreviewParamsBar" class="panel" style="display:none;margin-top:8px;padding:6px 8px;font-size:11px;"></div>
          <details id="pdfWarningDetails" style="margin-top:8px;"><summary>Preview and target warnings</summary><div id="pdfPreviewWarning" class="muted"></div></details>
          <div id="pdfViewModeBar" class="pdf-view-tabs" style="display:none;">
            <button type="button" id="pdfViewTabL" class="active" onclick="setPdfViewMode('L')">English PDF</button>
            <button type="button" id="pdfViewTabA" onclick="setPdfViewMode('A')">Arabic PDF</button>
            <button type="button" id="pdfViewTabBoth" onclick="setPdfViewMode('both')">Side-by-Side</button>
          </div>
          <div id="pdfPreviewFrames" style="display:grid;grid-template-columns:1fr;gap:10px;margin-top:8px;">
            <div id="pdfCardL" class="pdf-frame-wrap" style="display:none;">
              <div class="pdf-frame-head"><strong>English PDF</strong><span id="pdfPagesL"></span></div>
              <iframe id="pdfPreviewL" class="pdf-iframe" title="English PDF preview"></iframe>
            </div>
            <div id="pdfCardA" class="pdf-frame-wrap" style="display:none;">
              <div class="pdf-frame-head"><strong>Arabic PDF / معاينة عربية</strong><span id="pdfPagesA"></span></div>
              <iframe id="pdfPreviewA" class="pdf-iframe" title="Arabic PDF preview"></iframe>
            </div>
          </div>
        </div>
    </section>
    <section id="utilityDbSection" class="utility-section" role="tabpanel" aria-labelledby="utilityDbTab" hidden>
        <div id="dbTools" class="panel" style="display:none;">
          <div class="panel-title">Oracle / JDBC data tools</div>
          <div class="muted">Schema metadata is cached once in <code>studio_data/oracle_catalog.csv</code> (maximum 60,000 columns). Database queries are read-only and capped at 200 rows; leave Password blank on localhost to use the startup session password. Sample/query rows and credentials are never sent to a model.</div>
          <div class="row-3" style="margin-top:8px;">
            <div class="field"><label for="dbJdbcUrl">JDBC URL (SID)</label><input id="dbJdbcUrl" value="jdbc:oracle:thin:@192.168.1.60:1521:jwebdb" autocomplete="off"></div>
            <div class="field"><label for="dbUsername">Username</label><input id="dbUsername" value="HMIS" autocomplete="username"></div>
            <div class="field"><label for="dbPassword">Password (optional on localhost)</label><input id="dbPassword" type="password" autocomplete="current-password" placeholder="Uses startup session if blank"></div>
          </div>
          <div class="row-3">
            <div class="field"><label for="dbDriverJar">Oracle JDBC driver JAR (local file path)</label><input id="dbDriverJar" list="dbDriverJarOptions" value="C:\ojdbc7.jar" placeholder="C:\ojdbc7.jar" autocomplete="off"><datalist id="dbDriverJarOptions"></datalist></div>
            <div class="field"><label for="dbDriverClass">Driver class</label><input id="dbDriverClass" value="oracle.jdbc.driver.OracleDriver" autocomplete="off"></div>
            <div class="field"><label for="dbRowLimit">Maximum rows (1–200)</label><input id="dbRowLimit" type="number" min="1" max="200" value="50"></div>
          </div>
          <div style="display:flex;gap:7px;flex-wrap:wrap;margin:4px 0 8px;">
            <button type="button" onclick="testOracleConnection()">Test connection</button>
            <button id="browseOracleSchemaBtn" type="button" onclick="browseOracleSchema()">Load full HMIS schema into RAG</button>
            <button type="button" onclick="runOracleSelect()">Run SELECT</button>
            <button id="previewOracleRowsBtn" type="button" onclick="previewOracleRowsInPdf()" disabled title="Run a SELECT query first">Preview PDF with these rows</button>
            <button type="button" onclick="clearOracleResults()">Clear results</button>
          </div>
          <div class="field"><label for="dbSql">SQL query — only SELECT / WITH SELECT is allowed</label><textarea id="dbSql" rows="7" spellcheck="false" placeholder="Example: SELECT * FROM YOUR_TABLE WHERE ROWNUM &lt;= 50"></textarea></div>
          <div id="dbStatus" class="muted" role="status" aria-live="polite" style="margin:6px 0;"></div>
          <progress id="dbCatalogProgress" hidden aria-label="Oracle schema import in progress" style="width:100%;margin:0 0 6px;"></progress>
          <div id="dbResultSummary" class="muted" style="margin:4px 0;"></div>
          <div id="dbResult" class="data-table-wrap" style="max-height:420px;overflow:auto;"></div>
        </div>
        <div id="dbToolsBlockedNote" class="muted" style="margin-top:8px;display:none;">Database tools need a localhost-bound Studio, or start with <code>--allow-db-over-lan</code> to enable them over the LAN.</div>
    </section>
  </aside>

  <div id="round5Banner" style="display:none;padding:7px 14px;background:#FEF3C7;color:#78350F;font-size:12px;font-weight:700;"></div>

  <script>
    const EMPTY_TEMPLATE = __INITIAL_CONFIG__;
    const SAMPLE_TEMPLATE = __SAMPLE_CONFIG__;

    let currentConfig = JSON.parse(JSON.stringify(EMPTY_TEMPLATE));
    let hasActiveReport = false;
    let loadedReports = [];
    let activeReportIndex = -1;
    let latestJrxml = "";
    let pdfPreviewGenerationId = 0;
    let generateTimer = null;
    let generateSequence = 0;
    let schemaRows = [];
    let visibleSchemaRows = [];
    let ragCurrentPlan = null;
    let ragPlanEdited = false;
    let ragCurrentRequest = "";
    let ragRetrieved = [];
    let ragExpectedSqlFields = [];
    let ragSqlFieldsValid = false;
    let ragUndoStack = [];
    let ragExampleRequests = [];
    let ragLintTimer = null;
    let ragLintHasErrors = false;
    let ragLintPending = false;
    let round5ReadOnly = false;
    let archetypeCandidate = null;
    let uploadWasCollapsed = false;
    let pendingAmbiguousDrops = [];
    let activeGenerateRequests = 0;
    let openQueueDetails = new Set();
    try { openQueueDetails = new Set(JSON.parse(localStorage.getItem("hmis-studio-open-queue-details") || "[]")); } catch (e) { openQueueDetails = new Set(); }
    let workflowDrawerOpener = null;
    let workflowDrawerSection = "project";
    let reportEditBurstTimer = null;
    let reportEditBurstOpen = false;

    function escHtml(v) {
      return String(v ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function showToast(message, kind = "info") {
      const stack = document.querySelector(".toast-stack") || (() => {
        const el = document.createElement("div");
        el.className = "toast-stack";
        el.setAttribute("role","status"); el.setAttribute("aria-live","polite"); el.setAttribute("aria-atomic","false");
        document.body.appendChild(el);
        return el;
      })();
      const item = document.createElement("div");
      item.className = "toast " + kind;
      item.textContent = message;
      stack.appendChild(item);
      setTimeout(() => item.remove(), 3500);
    }

    function toggleRuntimePopover() {
      const pop = document.getElementById("runtimePopover");
      pop.style.display = pop.style.display === "block" ? "none" : "block";
    }
    function setRuntimeExplanation(d) {
      const missing = [];
      if (!d.javac) missing.push("Java compiler not detected");
      if (!(d.jars || []).length) missing.push("JasperReports JARs not detected");
      const p = document.getElementById("runtimePill");
      const text = d.available ? "Compile and preview available" : "Compile and preview unavailable";
      if (p) { p.textContent = text; p.style.background = d.available ? "#059669" : "#D97706"; }
      const guidance = missing.length ? `${missing.join("; ")}. Set --java-home to the JDK folder and --jasper-home to the JasperReports/iReport runtime folder, then restart the Studio.` : "Java and JasperReports runtime prerequisites are available.";
      document.getElementById("runtimeExplanation").textContent = guidance;
    }
    function initializeSidebarSections() {
      const sections=["sidebarSection1","sidebarSection2","sidebarSection3"].map(id=>document.getElementById(id));
      let saved={};
      try { saved=JSON.parse(localStorage.getItem("hmis-studio-sidebar-sections")||"{}"); if(!saved||typeof saved!=="object"||Array.isArray(saved))saved={}; } catch (e) { saved={}; }
      sections.forEach((section,index)=>{
        section.open=typeof saved[section.id]==="boolean"?saved[section.id]:index===0;
        section.addEventListener("toggle",()=>{try{saved[section.id]=section.open;localStorage.setItem("hmis-studio-sidebar-sections",JSON.stringify(saved));}catch(e){}});
      });
    }
    function updateUploadSectionState() {
      const strip=document.getElementById("activeReportStrip");
      const upload=document.getElementById("sidebarSection1");
      if(!strip||!upload)return;
      strip.style.display=loadedReports.length?"block":"none";
      if(loadedReports.length&&!uploadWasCollapsed){upload.open=false;uploadWasCollapsed=true;}
      if(!loadedReports.length) uploadWasCollapsed=false;
    }
    function accessibleControlLabel(control){
      if(control.labels&&control.labels.length)return;
      if(control.id&&document.querySelector(`label[for="${CSS.escape(control.id)}"]`))return;
      let labelText="";
      const cell=control.closest("td");
      if(cell){const table=cell.closest("table");const headers=table&&table.querySelectorAll("thead th");if(headers&&headers[cell.cellIndex])labelText=headers[cell.cellIndex].textContent.trim();}
      if(!labelText){const field=control.closest(".field");const labels=field&&Array.from(field.children).filter(el=>el.tagName==="LABEL");if(labels&&labels.length===1){if(!control.id)control.id="a11y-control-"+Math.random().toString(36).slice(2,10);labels[0].htmlFor=control.id;return;}}
      if(!labelText){const zone=control.closest(".dropzone");const strong=zone&&zone.querySelector("strong");if(strong)labelText=strong.textContent.trim();}
      labelText=labelText||control.getAttribute("aria-label")||control.getAttribute("placeholder")||control.getAttribute("title")||control.name||control.id.replace(/([A-Z])/g," $1").replace(/[_-]/g," ").trim()||"Form control";
      if(!control.id)control.id="a11y-control-"+Math.random().toString(36).slice(2,10);
      const label=document.createElement("label");label.className="sr-only";label.htmlFor=control.id;label.textContent=labelText;
      control.parentNode.insertBefore(label,control);
    }
    function applyAccessibleNames(){document.querySelectorAll("input,select,textarea").forEach(accessibleControlLabel);document.querySelectorAll("button").forEach(button=>{if(button.getAttribute("aria-label"))return;const text=button.textContent.trim();if(text&&!/^[×✕↑↓←→↻✓+\-•]+$/.test(text))return;const iconLabel={"×":"Remove item","✕":"Close","↑":"Move item up","↓":"Move item down","←":"Move item left","→":"Move item right","↻":"Refresh","✓":"Confirm","+":"Add item"}[text];button.setAttribute("aria-label",button.title||iconLabel||"Action");});}
    function setupAccessibleTabs(){
      document.querySelectorAll(".tab-group").forEach((group,index)=>{group.setAttribute("role","tablist");group.setAttribute("aria-label",index===0?"Report workspace tabs":"Tabs");group.querySelectorAll(".tab").forEach((tab,i)=>{tab.setAttribute("role","tab");if(!tab.id)tab.id="workspace-tab-"+tab.dataset.tab;tab.setAttribute("aria-controls","tab-"+tab.dataset.tab);tab.setAttribute("aria-selected",tab.classList.contains("active")?"true":"false");tab.tabIndex=tab.classList.contains("active")?0:-1;const panel=document.getElementById("tab-"+tab.dataset.tab);if(panel){panel.setAttribute("role","tabpanel");panel.setAttribute("aria-labelledby",tab.id);panel.tabIndex=0;}tab.addEventListener("keydown",e=>{const tabs=Array.from(group.querySelectorAll(".tab"));let next=null;if(e.key==="ArrowRight")next=tabs[(i+1)%tabs.length];else if(e.key==="ArrowLeft")next=tabs[(i-1+tabs.length)%tabs.length];else if(e.key==="Home")next=tabs[0];else if(e.key==="End")next=tabs[tabs.length-1];if(next){e.preventDefault();next.focus();switchTab(next.dataset.tab);}});});});
      document.querySelectorAll(".designer-tabs").forEach(group=>{group.setAttribute("role","tablist");group.setAttribute("aria-label","Report structure editors");group.querySelectorAll(".designer-tab").forEach((tab,i)=>{tab.setAttribute("role","tab");const pane=document.getElementById("dpane-"+tab.dataset.dpane);tab.id="designer-tab-"+tab.dataset.dpane;tab.setAttribute("aria-controls",pane.id);tab.setAttribute("aria-selected",tab.classList.contains("active")?"true":"false");tab.tabIndex=tab.classList.contains("active")?0:-1;pane.setAttribute("role","tabpanel");pane.setAttribute("aria-labelledby",tab.id);tab.addEventListener("keydown",e=>{const tabs=Array.from(group.querySelectorAll(".designer-tab"));let next=null;if(e.key==="ArrowRight")next=tabs[(i+1)%tabs.length];else if(e.key==="ArrowLeft")next=tabs[(i-1+tabs.length)%tabs.length];if(next){e.preventDefault();next.focus();switchDesignerPane(next.dataset.dpane);}});});});
      const drawerTabs=Array.from(document.querySelectorAll("[data-drawer-tab]"));const drawerNav=document.querySelector("#workflowDrawer .drawer-nav");if(drawerNav)drawerNav.setAttribute("aria-label","Workflow sections");const drawerPanel=document.getElementById("round5Panel");if(drawerPanel)drawerPanel.setAttribute("role","tabpanel");drawerTabs.forEach((tab,index)=>{tab.setAttribute("role","tab");if(!tab.id)tab.id="drawer-tab-"+tab.dataset.drawerTab;tab.setAttribute("aria-controls","round5Panel");tab.setAttribute("aria-selected",String(tab.dataset.drawerTab===workflowDrawerSection));tab.tabIndex=tab.dataset.drawerTab===workflowDrawerSection?0:-1;tab.addEventListener("keydown",e=>{let next=null;if(e.key==="ArrowRight")next=drawerTabs[(index+1)%drawerTabs.length];else if(e.key==="ArrowLeft")next=drawerTabs[(index-1+drawerTabs.length)%drawerTabs.length];if(next){e.preventDefault();openWorkflowDrawer(next.dataset.drawerTab,null,true);next.focus();}});});
    }
    function setupUnsavedWarning(){window.addEventListener("beforeunload",e=>{if(glossaryIsDirty()||dictionaryIsDirty()){e.preventDefault();e.returnValue="";}});}
    function setMobileView(view){const preview=view==="preview";document.body.classList.toggle("mobile-preview",preview);document.body.classList.toggle("mobile-edit",!preview);document.getElementById("mobileEditBtn").setAttribute("aria-pressed",String(!preview));document.getElementById("mobilePreviewBtn").setAttribute("aria-pressed",String(preview));if(preview)renderPreview();}
    function toggleMobileHeaderMenu(){const open=document.body.classList.toggle("mobile-menu-open");document.getElementById("mobileHeaderToggle").setAttribute("aria-expanded",String(open));document.getElementById("mobileHeaderToggle").setAttribute("aria-label",open?"Close header menu":"Open header menu");}
    function workflowDataTags() {
      setupAccessibleTabs();applyAccessibleNames();setupUnsavedWarning();
      const observer=new MutationObserver(()=>{if(!window._a11yRefreshQueued){window._a11yRefreshQueued=true;requestAnimationFrame(()=>{window._a11yRefreshQueued=false;applyAccessibleNames();});}});observer.observe(document.body,{childList:true,subtree:true});
      document.getElementById("mobileHeaderToggle").style.display=window.innerWidth<1024?"inline-flex":"none";
      const chosen=document.getElementById("chosenReportsBox");
      if(chosen)document.getElementById("activeReportStrip").appendChild(chosen);
      initializeSidebarSections();
      const notice=document.getElementById("featureNotice");
      if(notice && (currentConfig.useFragments || currentConfig.kpiLayout && currentConfig.kpiLayout!=="cards" || currentConfig.arabicIndicDigits || (currentConfig.charts||[]).length)) notice.hidden=false;
      renderRagExamples();
      loadLocalReportsList();
    }
    function reportConfigEditTarget(target) {
      if (!target || !target.closest(".sidebar")) return false;
      return target.matches("input, textarea, select, [contenteditable='true']") && !["file","button","submit","reset"].includes((target.type||"").toLowerCase());
    }
    function snapshotReportEdit(event) {
      if (!reportConfigEditTarget(event.target) || !hasActiveReport) return;
      clearTimeout(reportEditBurstTimer);
      if (!reportEditBurstOpen) { round5Snapshot(); reportEditBurstOpen=true; }
      reportEditBurstTimer=setTimeout(()=>{reportEditBurstOpen=false;},800);
    }
    document.addEventListener("beforeinput", snapshotReportEdit, true);
    document.addEventListener("focusin", e=>{if(reportConfigEditTarget(e.target)){clearTimeout(reportEditBurstTimer);if(!reportEditBurstOpen){round5Snapshot();reportEditBurstOpen=true;}reportEditBurstTimer=setTimeout(()=>{reportEditBurstOpen=false;},800);}}, true);
    document.addEventListener("click", e=>{const button=e.target.closest(".sidebar button");if(!button||button.classList.contains("designer-tab")||!hasActiveReport)return;clearTimeout(reportEditBurstTimer);if(!reportEditBurstOpen){round5Snapshot();reportEditBurstOpen=true;}reportEditBurstTimer=setTimeout(()=>{reportEditBurstOpen=false;},800);}, true);

    function syncToolbarState() {
      const genBtn = document.getElementById("generateBtn");
      const dlBtn = document.getElementById("downloadBtn");
      const zipBtn = document.getElementById("downloadZipBtn");
      const compileBtn = document.getElementById("compileBtn");
      const jasperBtn = document.getElementById("downloadJasperBtn");
      const clearBtn = document.getElementById("clearBtn");
      const copyBtn = document.getElementById("copyXmlBtn");

      if (genBtn) { genBtn.disabled = !hasActiveReport || round5ReadOnly; genBtn.title=round5ReadOnly?"Read-only mode":(!hasActiveReport?"Load or create a report first":"Generate and audit the active report"); }
      if (dlBtn) { dlBtn.disabled = !hasActiveReport || !latestJrxml || round5ReadOnly; dlBtn.title=round5ReadOnly?"Read-only mode":(!latestJrxml?"Generate a report first":"Download the generated JRXML"); }
      if (compileBtn) { compileBtn.disabled = !hasActiveReport || !latestJrxml || round5ReadOnly; compileBtn.title=round5ReadOnly?"Read-only mode":(!latestJrxml?"Generate a report first":"Compile requires Java and JasperReports runtime prerequisites"); }
      if (jasperBtn) { jasperBtn.disabled = !hasActiveReport || !activeCompiledJasper() || round5ReadOnly; jasperBtn.title=round5ReadOnly?"Read-only mode":(!activeCompiledJasper()?"Compile or attach a .jasper file first":"Download compiled .jasper"); }
      if (copyBtn) copyBtn.disabled = !hasActiveReport || !latestJrxml;
      if (clearBtn) { clearBtn.style.display = hasActiveReport ? "inline-block" : "none"; clearBtn.disabled=round5ReadOnly; clearBtn.title=round5ReadOnly?"Read-only mode":"Clear the current workspace"; }
      if (zipBtn) zipBtn.style.display = loadedReports.length > 1 ? "inline-block" : "none";
      if (copyBtn) { copyBtn.title=round5ReadOnly?"Read-only mode":(!latestJrxml?"Generate a report first":"Copy the generated XML"); copyBtn.disabled=!hasActiveReport||!latestJrxml||round5ReadOnly; }
    }
    function applyReadOnlyMode() {
      if (!round5ReadOnly) return;
      document.querySelectorAll(".sidebar button,.sidebar input,.sidebar select,.sidebar textarea,#recoveryBanner button").forEach(el=>{
        if (el.hasAttribute("data-readonly-safe") || el.dataset.tab || el.dataset.dpane) return;
        el.disabled=true; el.title="Read-only mode — this control cannot change data";
      });
      syncToolbarState();
    }

    function updateReportStatus(audit) {
      const pill = document.getElementById("auditPill");
      const file = document.getElementById("reportFilePill");
      if (!hasActiveReport) {
        if (pill) { pill.textContent = "No report loaded"; pill.style.background = "rgba(255, 255, 255, 0.18)"; }
        if (file) { file.textContent = ""; file.style.display="none"; }
        syncToolbarState();
        return;
      }
      if (pill) {
        const counts = auditIssueCounts(audit);
        pill.textContent = auditStatusLabel(audit);
        pill.style.background = !audit ? "#D97706" : (counts.errors ? "#DC2626" : (counts.warnings ? "#D97706" : "#059669"));
        pill.title = "Open Audit tab";
      }
      if (file) {
        const raw = (document.getElementById("reportName").value || "hmis_report_j").trim();
        file.textContent = (raw.endsWith("_j") ? raw : raw + "_j") + ".jrxml";
        file.style.display="inline-block";
      }
      syncToolbarState();
    }

    function auditIssueCounts(audit) {
      const checks=audit&&audit.checks||[];
      const checkWarnings=checks.filter(c=>!c.passed && String(c.severity||"").toLowerCase()==="warning").length;
      const checkErrors=checks.filter(c=>!c.passed && String(c.severity||"").toLowerCase()!=="warning").length;
      const warnings=(audit && audit.warnings !== null && audit.warnings !== undefined && audit.warnings !== "" && Number.isFinite(Number(audit.warnings)))?Number(audit.warnings):checkWarnings;
      const errors=(audit && audit.errors !== null && audit.errors !== undefined && audit.errors !== "" && Number.isFinite(Number(audit.errors)))?Number(audit.errors):checkErrors;
      return {errors,warnings};
    }
    function auditStatusLabel(audit) {
      if (!audit) return "Audit pending";
      const counts=auditIssueCounts(audit);
      const summary=`${counts.errors} ${counts.errors===1?"error":"errors"} · ${counts.warnings} ${counts.warnings===1?"warning":"warnings"}`;
      return counts.errors||counts.warnings ? summary : `PASS · ${summary}`;
    }

    function renderChosenReportsList() {
      const box = document.getElementById("chosenReportsBox");
      if (!box) return;
      if (!loadedReports.length) {
        box.innerHTML = "";
        updateUploadSectionState();
        return;
      }
      box.innerHTML = `
        <div style="margin-top:8px;font-size:11px;font-weight:700;color:var(--teal-dark);display:flex;justify-content:space-between;align-items:center;">
          <span>Chosen Reports (${loadedReports.length})</span>
          <span style="color:var(--muted);font-weight:600;">Click to switch</span>
        </div>
        <div class="chosen-list">
          ${loadedReports.map((item, idx) => {
            const counts = auditIssueCounts(item.audit);
            const statusText = auditStatusLabel(item.audit);
            const outName = (item.config.reportName || item.fileName || "report_j").replace(/\.jrxml$/i, "") + ".jrxml";
            return `
              <div class="chosen-item ${idx === activeReportIndex ? "active" : ""}" onclick="selectLoadedReport(${idx})">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:270px;">${escHtml(outName)}</span>
                <span style="font-size:10px;padding:1px 7px;border-radius:999px;background:${counts.errors ? "#FEE2E2" : (counts.warnings ? "#FEF3C7" : "#D1FAE5")};color:${counts.errors ? "#991B1B" : (counts.warnings ? "#92400E" : "#065F46")};font-weight:700;">
                  ${escHtml(statusText)}
                </span>
              </div>
            `;
          }).join("")}
        </div>
      `;
      updateUploadSectionState();
    }

    function selectLoadedReport(idx) {
      if (idx < 0 || idx >= loadedReports.length) return;
      if (activeReportIndex >= 0 && loadedReports[activeReportIndex]) {
        loadedReports[activeReportIndex].config = JSON.parse(JSON.stringify(readConfigFromForm()));
        loadedReports[activeReportIndex].jrxml = latestJrxml;
        loadedReports[activeReportIndex].jasperBase64 = loadedReports[activeReportIndex].jasperBase64 || "";
      }
      activeReportIndex = idx;
      const item = loadedReports[idx];
      hasActiveReport = true;
      currentConfig = JSON.parse(JSON.stringify(item.config));
      latestJrxml = item.jrxml || "";
      loadConfigToForm(currentConfig);
      renderChosenReportsList();
      if (latestJrxml) {
        const xmlOut = document.getElementById("xmlOutput"); if (xmlOut) xmlOut.textContent = latestJrxml;
        renderAudit(item.audit);
        updateReportStatus(item.audit);
        renderDiff(item.diff);
        renderPreview();
        renderReportQueryAndParams();
      } else {
        generateJrxml();
      }
    }

    function clearPdfPreview() {
      pdfPreviewGenerationId += 1;
      ["L", "A"].forEach(lang => {
        const frame = document.getElementById("pdfPreview" + lang);
        if (frame) { frame.removeAttribute("src"); frame.style.display = "none"; }
      });
      const status = document.getElementById("pdfPreviewStatus");
      const warning = document.getElementById("pdfPreviewWarning");
      const warningDetails = document.getElementById("pdfWarningDetails");
      const rows = document.getElementById("pdfPreviewRows");
      const language = document.getElementById("pdfPreviewLang");
      const openLanguage = document.getElementById("pdfOpenLang");
      if (status) status.textContent = "";
      if (warning) warning.textContent = "";
      if (warningDetails) warningDetails.open = false;
      if (rows) rows.value = "10";
      if (language) language.value = "both";
      if (openLanguage) openLanguage.value = "L";
    }

    function renderEmptyWorkspace() {
      clearPdfPreview();
      hasActiveReport = false;
      latestJrxml = "";
      updateReportStatus(null);
      const xmlOut = document.getElementById("xmlOutput");
      if (xmlOut) xmlOut.textContent =
        "<!-- Workspace is empty.\n" +
        "     Choose one or more .jrxml report files in Section 1, paste an Oracle SQL query,\n" +
        "     or click 'Load Sample' to populate the Studio. -->";
      const auditOut = document.getElementById("auditOutput");
      if (auditOut) auditOut.innerHTML =
        '<div class="audit-item"><div><strong>No Report Loaded</strong><div style="color:#475569;font-size:11px;margin-top:2px;">Choose one or more .jrxml files or extract an Oracle SQL query to run the Spec v9 compliance audit.</div></div><span class="pass" style="background:#E2E8F0;color:#475569;">EMPTY</span></div>';
      renderDiff(null);
      renderReportQueryAndParams();
      const sheet = document.getElementById("previewCanvas");
      sheet.className = "sheet";
      sheet.style.transform = "scale(1)";
      sheet.innerHTML = `
        <div class="empty-hero">
          <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="#0F6E7A" stroke-width="1.6">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
            <polyline points="14 2 14 8 20 8"/>
            <line x1="12" y1="18" x2="12" y2="12"/>
            <line x1="9" y1="15" x2="15" y2="15"/>
          </svg>
          <h2>Workspace Ready — Choose Reports to Begin</h2>
          <p>Select one or more existing <strong>.jrxml</strong> report files from the left panel, paste an <strong>Oracle SQL</strong> query to infer a new Spec v9 layout, or load the sample template.</p>
          <div class="empty-actions">
            <button class="primary-btn" onclick="document.getElementById('jrxmlFileInput').click()">Choose .jrxml Report(s)</button>
            <button onclick="loadSampleReport()">Load Sample Report</button>
          </div>
        </div>
      `;
      if (round5ReadOnly) sheet.querySelectorAll("button").forEach(b=>{b.disabled=true;b.title="Read-only mode";});
    }

    function resetToEmpty() {
      loadedReports = [];
      activeReportIndex = -1;
      currentConfig = JSON.parse(JSON.stringify(EMPTY_TEMPLATE));
      const fileInput = document.getElementById("jrxmlFileInput");
      if (fileInput) fileInput.value = "";
      document.getElementById("sqlStatus").textContent = "";
      renderChosenReportsList();
      loadConfigToForm(currentConfig);
      renderEmptyWorkspace();
      showToast("Workspace cleared", "info");
    }

    async function loadSampleReport() {
      hasActiveReport = true;
      currentConfig = JSON.parse(JSON.stringify(SAMPLE_TEMPLATE));
      loadedReports = [{
        fileName: currentConfig.reportName + ".jrxml",
        sourceJrxml: "",
        config: JSON.parse(JSON.stringify(currentConfig)),
        jrxml: "",
        jasperBase64: "",
        audit: null,
        diff: null,
      }];
      activeReportIndex = 0;
      loadConfigToForm(currentConfig);
      renderChosenReportsList();
      await generateJrxml();
      showToast("Loaded sample HMIS report", "success");
    }

    function openUtilityPanel(view = "pdf") {
      const panel = document.getElementById("utilityPanel");
      const backdrop = document.getElementById("utilityBackdrop");
      const opener = document.getElementById("utilityPanelButton");
      if (!panel || !backdrop) return;
      switchUtilityView(view);
      prepareUtilityPanelMotion(panel);
      panel.inert = false;
      panel.setAttribute("aria-hidden", "false");
      panel.classList.add("open");
      backdrop.classList.add("open");
      backdrop.setAttribute("aria-hidden", "false");
      if (opener) opener.setAttribute("aria-expanded", "true");
      document.body.classList.add("utility-open");
    }

    function closeUtilityPanel() {
      const panel = document.getElementById("utilityPanel");
      const backdrop = document.getElementById("utilityBackdrop");
      const opener = document.getElementById("utilityPanelButton");
      if (!panel || !backdrop) return;
      prepareUtilityPanelMotion(panel);
      panel.classList.remove("open");
      panel.inert = true;
      panel.setAttribute("aria-hidden", "true");
      backdrop.classList.remove("open");
      backdrop.setAttribute("aria-hidden", "true");
      if (opener) { opener.setAttribute("aria-expanded", "false"); opener.focus(); }
      document.body.classList.remove("utility-open");
    }

    function prepareUtilityPanelMotion(panel) {
      panel.classList.add("is-animating");
      if (panel.dataset.motionCleanupAttached) return;
      panel.addEventListener("transitionend", event => {
        if (event.target === panel && event.propertyName === "transform") {
          panel.classList.remove("is-animating");
        }
      });
      panel.dataset.motionCleanupAttached = "true";
    }

    function switchUtilityView(view) {
      const showDb = view === "db";
      const pdfSection = document.getElementById("utilityPdfSection");
      const dbSection = document.getElementById("utilityDbSection");
      const pdfTab = document.getElementById("utilityPdfTab");
      const dbTab = document.getElementById("utilityDbTab");
      if (pdfSection) pdfSection.hidden = showDb;
      if (dbSection) dbSection.hidden = !showDb;
      if (pdfTab) { pdfTab.classList.toggle("active", !showDb); pdfTab.setAttribute("aria-selected", String(!showDb)); }
      if (dbTab) { dbTab.classList.toggle("active", showDb); dbTab.setAttribute("aria-selected", String(showDb)); }
      if (!showDb) {
        refreshPdfPreviewParams();
        const st = document.getElementById("pdfPreviewStatus");
        const embL = document.getElementById("pdfPreviewL");
        const embA = document.getElementById("pdfPreviewA");
        const hasPdf = (embL && embL.style.display !== "none" && embL.getAttribute("src")) || (embA && embA.style.display !== "none" && embA.getAttribute("src"));
        if (st && !hasPdf) {
          st.textContent = latestJrxml ? "Set parameters (or leave blank for All data) and click Run PDF Preview." : "Generate the JRXML first.";
        }
      }
    }

    async function loadRuntimeStatus() {
      try {
        const r = await fetch("/api/runtime");
        const d = await r.json();
        const p = document.getElementById("runtimePill");
        if (p) {
          setRuntimeExplanation(d);
        }
        const jdbcJars = d.jdbcJars || [];
        const hasJdbcDriver = jdbcJars.length > 0;
        const driverInput = document.getElementById("dbDriverJar");
        if (driverInput) {
          const preferred = jdbcJars.find(x => /ojdbc7\.jar$/i.test(String(x))) || jdbcJars.find(x => /ojdbc|oracle/i.test(String(x))) || jdbcJars[0];
          const options = document.getElementById("dbDriverJarOptions");
          if (options) options.innerHTML = jdbcJars.map(x => `<option value="${escHtml(x)}">${escHtml(String(x).split(/[\\/]/).pop())}</option>`).join("");
          if (!driverInput.value && preferred) driverInput.value = preferred;
        }
        const dbAllowed = Boolean(d.dbAllowed);
        const db = document.getElementById("dbTools");
        if (db) db.style.display = dbAllowed ? "block" : "none";
        const dbBlockedNote = document.getElementById("dbToolsBlockedNote");
        if (dbBlockedNote) dbBlockedNote.style.display = !dbAllowed ? "block" : "none";
        const dbState = d.dbStatus || {};
        window.serverHasDbPassword = Boolean(dbState.hasSessionPassword);
        if (dbState.jdbcUrl && document.getElementById("dbJdbcUrl") && !document.getElementById("dbJdbcUrl").value) {
          document.getElementById("dbJdbcUrl").value = dbState.jdbcUrl;
        }
        if (dbState.username && document.getElementById("dbUsername") && !document.getElementById("dbUsername").value) {
          document.getElementById("dbUsername").value = dbState.username;
        }
        if (dbState.driverJar && driverInput && !driverInput.value) {
          driverInput.value = dbState.driverJar;
        }
        const cat = dbState.catalog || {};
        if (cat.cached) {
          window.__cachedOracleCatalogAvailable = true;
          const schemaStatusEl = document.getElementById("schemaStatus");
          if (schemaStatusEl && (!Array.isArray(schemaRows) || !schemaRows.length)) {
            schemaStatusEl.textContent = `Cached Oracle schema: ${cat.tableCount} tables / ${cat.columnCount} columns (saved locally)`;
          }
          const noSchemaEl = document.getElementById("ragNoSchema");
          if (noSchemaEl) noSchemaEl.style.display = "none";
          const btn = document.getElementById("browseOracleSchemaBtn");
          if (btn) btn.textContent = "Refresh saved HMIS schema";
        }
        if (cat.cached || dbState.connected || dbState.lastError) {
          const parts = [];
          if (dbState.connected) parts.push(`Connected to Oracle (${dbState.username || "HMIS"}).`);
          else if (dbState.lastError) parts.push(`Startup DB check: ${dbState.lastError}`);
          if (cat.cached) parts.push(`Cached schema: ${cat.tableCount} tables / ${cat.columnCount} columns saved locally — RAG uses cache (DB queries are data-only).`);
          else parts.push("Schema catalog not cached yet.");
          setOracleDbStatus(parts.join(" "), "muted");
        }
      } catch (e) {}
    }

    function oracleDbPayload(extra = {}) {
      const limit = Math.max(1, Math.min(200, Number(document.getElementById("dbRowLimit").value || 50)));
      return {
        jdbcUrl: document.getElementById("dbJdbcUrl").value.trim(),
        username: document.getElementById("dbUsername").value.trim(),
        password: document.getElementById("dbPassword").value,
        driverJar: document.getElementById("dbDriverJar").value,
        driverClass: document.getElementById("dbDriverClass").value.trim(),
        limit,
        ...extra,
      };
    }

    async function postOracleDb(path, payload) {
      const response = await fetch(`/api/db/${path}`, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload), cache:"no-store"});
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || `Database request failed (${response.status})`);
      return result;
    }

    function setOracleDbStatus(text, kind = "muted") {
      const el = document.getElementById("dbStatus");
      if (el) { el.className = kind; el.textContent = text; }
    }

    async function testOracleConnection() {
      const payload = oracleDbPayload({sql:"SELECT 1 AS CONNECTION_TEST FROM DUAL", limit:1});
      if (!payload.jdbcUrl || !payload.username || (!payload.password && !window.serverHasDbPassword) || !payload.driverJar || !payload.driverClass) {
        setOracleDbStatus("Enter the JDBC URL, username, password, and an Oracle driver JAR path first.", "muted"); return;
      }
      setOracleDbStatus("Testing Oracle connection…");
      try {
        const result = await postOracleDb("introspect", payload);
        setOracleDbStatus(`Connection test passed (${(result.columns || []).length} result column). Each action opens a fresh database session.`, "muted");
      } catch (e) { setOracleDbStatus(e.message || "Connection test failed.", "muted"); }
    }

    async function browseOracleSchema() {
      const payload = oracleDbPayload({limit:200});
      if (!payload.password && !window.serverHasDbPassword) { setOracleDbStatus("Enter the database password to browse the HMIS schema.", "muted"); return; }
      const button = document.getElementById("browseOracleSchemaBtn");
      const progress = document.getElementById("dbCatalogProgress");
      if (button) button.disabled = true;
      if (progress) progress.hidden = false;
      setOracleDbStatus("Importing Oracle schema metadata in pages of up to 200 rows (maximum 60,000 columns). The previous catalog stays active until the import completes…");
      try {
        const result = await postOracleDb("catalog", payload);
        const metadataRows = Array.isArray(result.rows) ? result.rows : [];
        schemaRows = metadataRows;
        schemaExplorerState.useLocalRows = false;
        schemaExplorerState.page = 1;
        schemaExplorerState.selectedTable = "";
        const tableCount = new Set(metadataRows.map(row => row.TABLE_NAME)).size;
        const shownRows = metadataRows.slice(0, 50);
        renderOracleResults({columns: ["TABLE_NAME", "COLUMN_NAME", "DATA_TYPE", "COLUMN_COMMENTS"], rows: shownRows}, `Oracle schema metadata preview (first ${shownRows.length} of ${metadataRows.length})`);
        const summary = document.getElementById("dbResultSummary");
        if (summary) summary.textContent = `Complete RAG catalog: ${metadataRows.length} columns across ${tableCount} tables, fetched in ${result.pageCount || 0} page(s). Showing ${shownRows.length} metadata rows below.`;
        document.getElementById("schemaStatus").textContent = `Oracle schema: ${tableCount} tables / ${metadataRows.length} columns indexed (saved locally as CSV)`;
        if (button) button.textContent = "Refresh saved HMIS schema";
        refreshFieldSuggestions();
        renderSchema();
        renderRagExamples();
        setOracleDbStatus(`Complete schema metadata loaded and saved locally: ${metadataRows.length} columns from ${tableCount} tables in ${result.pageCount || 0} page(s). Sample/query rows and credentials are not sent to models.`, "muted");
      } catch (e) { setOracleDbStatus(e.message || "Schema request failed.", "muted"); }
      finally { if (button) button.disabled = false; if (progress) progress.hidden = true; }
    }

    let lastOracleRows = [];

    async function runOracleSelect() {
      const sql = document.getElementById("dbSql").value.trim();
      const payload = oracleDbPayload({sql});
      if (!sql) { setOracleDbStatus("Enter a SELECT query first.", "muted"); return; }
      if (!payload.password && !window.serverHasDbPassword) { setOracleDbStatus("Enter the database password before running the query.", "muted"); return; }
      if (!window.confirm("Run this SELECT against the configured Oracle database? Results may contain real patient or business data.")) return;
      setOracleDbStatus("Running SELECT…");
      try {
        const result = await postOracleDb("sample-rows", payload);
        lastOracleRows = Array.isArray(result.rows) ? result.rows : [];
        const previewBtn = document.getElementById("previewOracleRowsBtn");
        if (previewBtn) previewBtn.disabled = !lastOracleRows.length;
        renderOracleResults(result, "Query results (limited to the selected maximum)");
        setOracleDbStatus(`SELECT completed (${lastOracleRows.length} row(s)). Click "Preview PDF with these rows" to render the report with real data. Results remain in this page and are never sent to any model.`, "muted");
      } catch (e) { setOracleDbStatus(e.message || "SELECT failed.", "muted"); }
    }

    function renderOracleResults(result, label) {
      const columns = result.columns || [];
      const rows = result.rows || [];
      const summary = document.getElementById("dbResultSummary");
      const target = document.getElementById("dbResult");
      if (summary) summary.textContent = `${label}: ${rows.length} row(s), ${columns.length} column(s).`;
      if (!target) return;
      if (!columns.length) { target.textContent = "No columns returned."; return; }
      const names = columns.map(c => typeof c === "string" ? c : c.name);
      target.innerHTML = `<table class="data-table"><thead><tr>${names.map(n => `<th>${escHtml(n)}</th>`).join("")}</tr></thead><tbody>${rows.map(row => `<tr>${names.map(n => `<td>${escHtml(row[n])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    }

    function clearOracleResults() {
      lastOracleRows = [];
      const previewBtn = document.getElementById("previewOracleRowsBtn");
      if (previewBtn) previewBtn.disabled = true;
      const result = document.getElementById("dbResult");
      const summary = document.getElementById("dbResultSummary");
      if (result) result.textContent = "";
      if (summary) summary.textContent = "";
      setOracleDbStatus("Results cleared from the page.", "muted");
    }

    async function previewOracleRowsInPdf() {
      if (!lastOracleRows.length) {
        setOracleDbStatus("Run a SELECT query that returns rows first.", "muted");
        return;
      }
      if (!latestJrxml) {
        setOracleDbStatus("Create or generate a JRXML report first, then preview it with these rows.", "muted");
        showToast("Generate a report first (Create report / Generate & Audit).", "warning");
        return;
      }
      switchUtilityView("pdf");
      await generatePdfPreview(lastOracleRows);
    }

    function _extractSqlParamsWithMeta(xmlText) {
      const src = String(xmlText || "");
      const m = src.match(/<queryString[^>]*>([\s\S]*?)<\/queryString>/i);
      if (!m) return [];
      const classMap = {};
      (currentConfig.parameters || []).forEach(p => {
        if (p && p.name && p.class) classMap[String(p.name)] = String(p.class);
      });
      const paramTagRe = /<parameter\b([^>]*?)(?:\/>|>)/gi;
      let pm;
      while ((pm = paramTagRe.exec(src)) !== null) {
        const attrs = pm[1] || "";
        const nm = attrs.match(/\bname="([^"]+)"/i);
        if (!nm) continue;
        const cm = attrs.match(/\bclass="([^"]+)"/i);
        classMap[nm[1]] = cm ? cm[1] : (classMap[nm[1]] || "java.lang.String");
      }
      const sql = m[1].replace(/<!\[CDATA\[|\]\]>/g, "");
      const found = [];
      const seen = new Set();
      const re = /\$P\{([A-Za-z_][A-Za-z0-9_]*)\}/g;
      let match;
      while ((match = re.exec(sql)) !== null) {
        const name = match[1];
        if (name.toLowerCase() !== "lang" && !seen.has(name)) {
          seen.add(name);
          found.push({ name, cls: classMap[name] || "java.lang.String" });
        }
      }
      return found;
    }

    function _isDateParam(name, cls) {
      if (cls === "java.util.Date" || cls === "java.sql.Date" || cls === "java.sql.Timestamp") return true;
      return /(?:^|_)(?:date|dt)(?:$|_)|^(?:from_date|to_date|start_date|end_date|date_from|date_to|as_of_date|birth_date|trans_date|visit_date)$/i.test(String(name || ""));
    }

    function _isTimeParam(name, cls) {
      return cls === "java.lang.String" && /(?:^|_)time(?:$|_)|^(?:from_time|to_time|start_time|end_time)$/i.test(String(name || ""));
    }

    window.__pdfParamOptionsCache = window.__pdfParamOptionsCache || {};
    const _KNOWN_ORACLE_LOOKUP_PARAMS = new Set([
      "hscd", "hospital", "hosp_code", "branch", "branch_code",
      "dpcd", "dept", "dept_code", "department", "department_code",
      "clinic", "clinic_code", "clcd",
      "fin_cat", "fccd", "fin_cat_code", "financial_category",
      "doctor", "doctor_code", "doc_code", "drcd",
      "nationality", "nat_code", "nacd",
      "patient_type", "iop"
    ]);

    async function _loadPdfParamOptions(names) {
      const missing = names.filter(n => _KNOWN_ORACLE_LOOKUP_PARAMS.has(n.toLowerCase()) && !window.__pdfParamOptionsCache[n.toLowerCase()]);
      if (!missing.length) return;
      try {
        const payload = { names: missing };
        const jdbcEl = document.getElementById("dbJdbcUrl");
        const userEl = document.getElementById("dbUsername");
        const passEl = document.getElementById("dbPassword");
        const jarEl = document.getElementById("dbDriverJar");
        const clsEl = document.getElementById("dbDriverClass");
        if (jdbcEl && jdbcEl.value.trim()) payload.jdbcUrl = jdbcEl.value.trim();
        if (userEl && userEl.value.trim()) payload.username = userEl.value.trim();
        if (passEl && passEl.value) payload.password = passEl.value;
        if (jarEl && jarEl.value.trim()) payload.driverJar = jarEl.value.trim();
        if (clsEl && clsEl.value.trim()) payload.driverClass = clsEl.value.trim();
        const res = await fetch("/api/db/param-options", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (res.ok && data.ok && data.options) {
          let updated = false;
          Object.entries(data.options).forEach(([k, list]) => {
            if (Array.isArray(list) && list.length) {
              window.__pdfParamOptionsCache[k.toLowerCase()] = list;
              updated = true;
            }
          });
          if (updated) refreshPdfPreviewParams(true);
        }
      } catch (_) {}
    }

    function refreshPdfPreviewParams(skipFetch = false) {
      const bar = document.getElementById("pdfPreviewParamsBar");
      const dsEl = document.getElementById("pdfPreviewDataSource");
      if (!bar) return;
      const mode = dsEl ? dsEl.value : "auto";
      const paramsMeta = _extractSqlParamsWithMeta(latestJrxml || "");
      if (mode === "sample" || !paramsMeta.length) {
        bar.style.display = "block";
        const note = mode === "sample" ? "Synthetic sample data mode" : "No SQL parameters declared in this report";
        bar.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;"><span class="muted" style="font-size:11px;">${note}</span><button id="runPdfPreviewBtn" type="button" class="primary" style="padding:2px 10px;font-size:11px;" onclick="generatePdfPreview()">Run PDF Preview</button></div>`;
        return;
      }
      const existing = {};
      bar.querySelectorAll("input[data-pdf-param], select[data-pdf-param]").forEach(inp => { existing[inp.dataset.pdfParam] = inp.value; });
      bar.style.display = "block";
      const hasDates = paramsMeta.some(p => _isDateParam(p.name, p.cls));
      const datePresetsHtml = hasDates ? `<div style="display:flex;gap:4px;align-items:center;flex-wrap:wrap;"><span class="muted" style="font-size:10px;">Quick dates:</span><button type="button" style="padding:1px 6px;font-size:10px;" onclick="applyPdfDatePreset('today')">Today</button><button type="button" style="padding:1px 6px;font-size:10px;" onclick="applyPdfDatePreset('month')">This Month</button><button type="button" style="padding:1px 6px;font-size:10px;" onclick="applyPdfDatePreset('last30')">Last 30 Days</button><button type="button" style="padding:1px 6px;font-size:10px;" onclick="applyPdfDatePreset('year')">This Year</button><button type="button" style="padding:1px 6px;font-size:10px;" onclick="applyPdfDatePreset('all')">All Data</button></div>` : "";
      const profiles = _loadPdfParamProfiles();
      const profileOpts = `<option value="">Saved profiles (${Object.keys(profiles).length})…</option>` + Object.keys(profiles).sort().map(k => `<option value="${escHtml(k)}">${escHtml(k)}</option>`).join("");
      const profileBarHtml = `<div style="display:flex;gap:4px;align-items:center;flex-wrap:wrap;"><select id="pdfParamProfileSelect" style="width:auto;max-width:170px;padding:1px 5px;font-size:10px;" onchange="applyPdfParamProfile(this.value)">${profileOpts}</select><button type="button" style="padding:1px 6px;font-size:10px;" onclick="savePdfParamProfile()">Save Profile</button><button type="button" style="padding:1px 6px;font-size:10px;" onclick="deletePdfParamProfile()">Delete</button></div>`;
      bar.innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;"><strong style="font-size:11px;">Live DB query parameters <span class="muted" style="font-weight:400;">(leave blank for All data)</span></strong><div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">${profileBarHtml}<button type="button" style="padding:2px 8px;font-size:11px;" onclick="clearPdfPreviewParams()">Clear (All data)</button><button id="runPdfPreviewBtn" type="button" class="primary" style="padding:2px 10px;font-size:11px;" onclick="generatePdfPreview()">Run PDF Preview</button></div></div>${datePresetsHtml ? `<div style="margin-top:5px;">${datePresetsHtml}</div>` : ""}<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px;">${paramsMeta.map(({ name, cls }) => {
        const val = existing[name] !== undefined ? existing[name] : "";
        if (_isDateParam(name, cls)) {
          return `<label style="display:inline-flex;align-items:center;gap:4px;margin:0;font-size:11px;"><code>$P{${escHtml(name)}}</code><input type="date" data-pdf-param="${escHtml(name)}" value="${escHtml(val)}" onkeydown="if(event.key==='Enter')generatePdfPreview()" title="Pick a date or leave blank for All data" style="width:138px;padding:2px 5px;font-size:11px;" /></label>`;
        }
        if (_isTimeParam(name, cls)) {
          return `<label style="display:inline-flex;align-items:center;gap:4px;margin:0;font-size:11px;"><code>$P{${escHtml(name)}}</code><input type="time" data-pdf-param="${escHtml(name)}" value="${escHtml(val)}" onkeydown="if(event.key==='Enter')generatePdfPreview()" title="Pick a time or leave blank for All data" style="width:102px;padding:2px 5px;font-size:11px;" /></label>`;
        }
        const lookupOpts = window.__pdfParamOptionsCache[name.toLowerCase()];
        if (Array.isArray(lookupOpts) && lookupOpts.length) {
          const optsHtml = `<option value="">All data</option>` + lookupOpts.map(o => {
            const lbl = [o.code, o.labelEn, o.labelAr].filter(Boolean).join(" — ");
            return `<option value="${escHtml(o.code)}" ${val === o.code ? "selected" : ""}>${escHtml(lbl)}</option>`;
          }).join("");
          return `<label style="display:inline-flex;align-items:center;gap:4px;margin:0;font-size:11px;"><code>$P{${escHtml(name)}}</code><select data-pdf-param="${escHtml(name)}" style="max-width:210px;padding:2px 5px;font-size:11px;">${optsHtml}</select></label>`;
        }
        return `<label style="display:inline-flex;align-items:center;gap:4px;margin:0;font-size:11px;"><code>$P{${escHtml(name)}}</code><input data-pdf-param="${escHtml(name)}" value="${escHtml(val)}" onkeydown="if(event.key==='Enter')generatePdfPreview()" style="width:120px;padding:2px 5px;font-size:11px;" placeholder="All data" /></label>`;
      }).join("")}</div>`;
      if (!skipFetch) {
        _loadPdfParamOptions(paramsMeta.map(p => p.name));
      }
    }

    function clearPdfPreviewParams() {
      const bar = document.getElementById("pdfPreviewParamsBar");
      if (!bar) return;
      bar.querySelectorAll("input[data-pdf-param], select[data-pdf-param]").forEach(inp => { inp.value = ""; });
      const st = document.getElementById("pdfPreviewStatus");
      if (st) st.textContent = "Parameters cleared (All data). Click Run PDF Preview to render.";
    }

    function _fmtIsoDate(d) {
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return `${y}-${m}-${day}`;
    }

    function applyPdfDatePreset(preset) {
      const bar = document.getElementById("pdfPreviewParamsBar");
      if (!bar) return;
      const now = new Date();
      let fromStr = "", toStr = "";
      if (preset === "today") {
        fromStr = toStr = _fmtIsoDate(now);
      } else if (preset === "month") {
        fromStr = _fmtIsoDate(new Date(now.getFullYear(), now.getMonth(), 1));
        toStr = _fmtIsoDate(now);
      } else if (preset === "last30") {
        const d0 = new Date(now.getTime() - 30 * 86400000);
        fromStr = _fmtIsoDate(d0);
        toStr = _fmtIsoDate(now);
      } else if (preset === "year") {
        fromStr = `${now.getFullYear()}-01-01`;
        toStr = _fmtIsoDate(now);
      }
      const dateInputs = Array.from(bar.querySelectorAll('input[type="date"][data-pdf-param]'));
      dateInputs.forEach((inp, idx) => {
        const n = String(inp.dataset.pdfParam || "").toLowerCase();
        if (preset === "all") { inp.value = ""; return; }
        if (/from|start|begin|min/.test(n)) inp.value = fromStr;
        else if (/to|end|until|max/.test(n)) inp.value = toStr;
        else inp.value = idx === 0 ? fromStr : toStr;
      });
      const st = document.getElementById("pdfPreviewStatus");
      if (st) st.textContent = preset === "all" ? "Date range cleared (All data). Click Run PDF Preview." : `Applied date preset (${fromStr} to ${toStr}). Click Run PDF Preview.`;
    }

    function _profileStorageKey() {
      return "hmis_param_profiles_v1::" + String((currentConfig && currentConfig.reportName) || "default");
    }

    function _loadPdfParamProfiles() {
      try {
        const raw = localStorage.getItem(_profileStorageKey());
        const parsed = raw ? JSON.parse(raw) : {};
        return (parsed && typeof parsed === "object") ? parsed : {};
      } catch (_) { return {}; }
    }

    function savePdfParamProfile() {
      const values = _collectPdfPreviewParams();
      const name = (window.prompt("Profile name (e.g. Main Hospital — This Month):", "") || "").trim();
      if (!name) return;
      const profiles = _loadPdfParamProfiles();
      profiles[name] = values;
      try { localStorage.setItem(_profileStorageKey(), JSON.stringify(profiles)); } catch (_) {}
      refreshPdfPreviewParams(true);
      showToast(`Saved parameter profile "${name}"`, "success");
    }

    function applyPdfParamProfile(name) {
      if (!name) return;
      const profiles = _loadPdfParamProfiles();
      const values = profiles[name];
      if (!values || typeof values !== "object") return;
      const bar = document.getElementById("pdfPreviewParamsBar");
      if (!bar) return;
      bar.querySelectorAll("input[data-pdf-param], select[data-pdf-param]").forEach(inp => {
        const k = inp.dataset.pdfParam;
        inp.value = values[k] !== undefined ? values[k] : "";
      });
      const st = document.getElementById("pdfPreviewStatus");
      if (st) st.textContent = `Loaded profile "${name}". Click Run PDF Preview to render.`;
    }

    function deletePdfParamProfile() {
      const sel = document.getElementById("pdfParamProfileSelect");
      const name = sel ? sel.value : "";
      if (!name) { showToast("Select a saved profile first", "info"); return; }
      const profiles = _loadPdfParamProfiles();
      delete profiles[name];
      try { localStorage.setItem(_profileStorageKey(), JSON.stringify(profiles)); } catch (_) {}
      refreshPdfPreviewParams(true);
      showToast(`Deleted profile "${name}"`, "info");
    }

    function _collectPdfPreviewParams() {
      const out = {};
      const bar = document.getElementById("pdfPreviewParamsBar");
      if (!bar) return out;
      bar.querySelectorAll("input[data-pdf-param], select[data-pdf-param]").forEach(inp => {
        const v = String(inp.value || "").trim();
        if (v !== "") out[inp.dataset.pdfParam] = v;
      });
      return out;
    }

    async function generatePdfPreview(overrideRows = null) {
      const requestId = ++pdfPreviewGenerationId;
      const status = document.getElementById("pdfPreviewStatus");
      const warning = document.getElementById("pdfPreviewWarning");
      if (!latestJrxml) { if (status) status.textContent = "Generate the JRXML first."; return; }
      refreshPdfPreviewParams();
      const useRealRows = Array.isArray(overrideRows) && overrideRows.length > 0;
      const dsEl = document.getElementById("pdfPreviewDataSource");
      const requestedSource = useRealRows ? "sample" : (dsEl ? dsEl.value : "auto");
      const rowLimit = Math.max(1, Math.min(500, Number(document.getElementById("pdfPreviewRows").value || 25)));
      if (status) {
        if (useRealRows) status.textContent = `Rendering PDF with ${overrideRows.length} real Oracle row(s)…`;
        else if (requestedSource !== "sample") status.textContent = `Fetching up to ${rowLimit} live Oracle row(s) and rendering PDF…`;
        else status.textContent = "Generating…";
      }
      if (warning) warning.textContent = "";
      try {
        let previewRows = useRealRows ? overrideRows : [];
        if (!useRealRows && requestedSource === "sample") {
          const sample = await fetch("/api/sample-data/generate", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({xml:latestJrxml, rows:rowLimit, reportName:(currentConfig.reportName || "report")})});
          const sd = await sample.json();
          if (requestId !== pdfPreviewGenerationId) return;
          if (!sample.ok || !sd.ok) throw new Error(sd.error || "Sample data generation failed");
          previewRows = sd.rows;
        }
        const previewXml = latestJrxml;
        const pageSize = document.getElementById("pdfPageSize").value;
        let resizedXml = previewXml;
        if (pageSize === "A3") {
          const wm = previewXml.match(/\bpageWidth="(\d+)"/);
          const hm = previewXml.match(/\bpageHeight="(\d+)"/);
          const isLand = (wm && hm) ? (Number(wm[1]) > Number(hm[1])) : (currentConfig.orientation === "Landscape");
          const dims = isLand ? [1191, 842] : [842, 1191];
          resizedXml = previewXml.replace(/\bpageWidth="\d+"/, `pageWidth="${dims[0]}"`).replace(/\bpageHeight="\d+"/, `pageHeight="${dims[1]}"`);
        }
        const payload = {
          xml: resizedXml,
          sampleData: previewRows,
          dataSource: requestedSource,
          rowLimit,
          params: _collectPdfPreviewParams(),
          lang: document.getElementById("pdfPreviewLang").value,
          reportName: (currentConfig.reportName || "report"),
        };
        if (requestedSource !== "sample") {
          const jdbcEl = document.getElementById("dbJdbcUrl");
          const userEl = document.getElementById("dbUsername");
          const passEl = document.getElementById("dbPassword");
          const jarEl = document.getElementById("dbDriverJar");
          const clsEl = document.getElementById("dbDriverClass");
          if (jdbcEl && jdbcEl.value.trim()) payload.jdbcUrl = jdbcEl.value.trim();
          if (userEl && userEl.value.trim()) payload.username = userEl.value.trim();
          if (passEl && passEl.value) payload.password = passEl.value;
          if (jarEl && jarEl.value.trim()) payload.driverJar = jarEl.value.trim();
          if (clsEl && clsEl.value.trim()) payload.driverClass = clsEl.value.trim();
        }
        const pr = await fetch("/api/preview", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)});
        const d = await pr.json();
        if (requestId !== pdfPreviewGenerationId) return;
        if (!pr.ok || !d.ok) throw new Error(d.error || "Preview runtime unavailable");
        window.__pdfBlobUrls = window.__pdfBlobUrls || {};
        ["L","A"].forEach(k => {
          const el = document.getElementById("pdfPreview" + k);
          const card = document.getElementById("pdfCard" + k);
          const pagesEl = document.getElementById("pdfPages" + k);
          if (window.__pdfBlobUrls[k]) { try { URL.revokeObjectURL(window.__pdfBlobUrls[k]); } catch (_) {} delete window.__pdfBlobUrls[k]; }
          const item = d.outputs && d.outputs[k];
          if (item && item.pdfBase64) {
            const bytes = Uint8Array.from(atob(item.pdfBase64), c => c.charCodeAt(0));
            const blobUrl = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
            window.__pdfBlobUrls[k] = blobUrl;
            el.src = blobUrl + "#view=FitH&toolbar=1&navpanes=0";
            el.style.display = "block";
            if (card) card.style.display = "block";
            if (pagesEl) pagesEl.textContent = item.pageCount ? `${item.pageCount} page(s)` : "";
          } else {
            el.removeAttribute("src");
            el.style.display = "none";
            if (card) card.style.display = "none";
            if (pagesEl) pagesEl.textContent = "";
          }
        });
        const hasL = Boolean(window.__pdfBlobUrls.L);
        const hasA = Boolean(window.__pdfBlobUrls.A);
        const modeBar = document.getElementById("pdfViewModeBar");
        if (modeBar) modeBar.style.display = (hasL && hasA) ? "flex" : "none";
        setPdfViewMode(hasL && hasA ? (window.__pdfViewMode || "L") : (hasL ? "L" : "A"));
        const arabic = d.outputs && d.outputs.A;
        if (warning) { const messages=(d.warnings||[]).concat(d.targetWarnings||[]).map(x=>typeof x==="string"?x:(x.message||JSON.stringify(x))); if(arabic&&arabic.missingGlyphs===true)messages.push("Arabic preview reports missing glyphs / square characters; verify DejaVu Sans and Identity-H in the runtime."); warning.textContent=[...new Set(messages)].join("\n")||"No preview or target warnings."; }
        else if (warning && arabic && arabic.missingGlyphs === null) warning.textContent = "Arabic glyph status is unknown; inspect extracted text if square characters appear and verify DejaVu Sans / Identity-H.";
        const usedDb = useRealRows || d.dataSourceUsed === "database";
        const pagesCount = (d.outputs && ((d.outputs.L && d.outputs.L.pageCount) || (d.outputs.A && d.outputs.A.pageCount))) || 0;
        const sourceLabel = usedDb
          ? (d.fillMode === "jdbc" ? `Live Oracle JDBC (${pagesCount} page(s), max ${d.rowLimit || rowLimit} rows)` : `${useRealRows ? overrideRows.length : Number(d.rowCount || 0)} real Oracle row(s) — local DB`)
          : (d.dbFallbackError ? "synthetic sample data (DB fallback)" : "synthetic sample data");
        if (status) status.textContent = `Done (${d.timings ? d.timings.totalMs : 0} ms) · ${sourceLabel}`;
      } catch (e) { if (requestId === pdfPreviewGenerationId && status) status.textContent = e.message || "Preview failed"; }
    }

    function setPdfViewMode(mode) {
      window.__pdfViewMode = mode;
      const frames = document.getElementById("pdfPreviewFrames");
      const cardL = document.getElementById("pdfCardL");
      const cardA = document.getElementById("pdfCardA");
      const hasL = Boolean(window.__pdfBlobUrls && window.__pdfBlobUrls.L);
      const hasA = Boolean(window.__pdfBlobUrls && window.__pdfBlobUrls.A);
      ["L", "A", "Both"].forEach(k => {
        const btn = document.getElementById("pdfViewTab" + k);
        if (btn) btn.classList.toggle("active", (k === "Both" ? "both" : k) === mode);
      });
      if (frames) frames.style.gridTemplateColumns = (mode === "both" && hasL && hasA) ? "1fr 1fr" : "1fr";
      if (cardL) cardL.style.display = (hasL && (mode === "L" || mode === "both")) ? "block" : "none";
      if (cardA) cardA.style.display = (hasA && (mode === "A" || mode === "both")) ? "block" : "none";
    }

    function togglePdfFullscreen() {
      const panel = document.getElementById("utilityPanel");
      const btn = document.getElementById("pdfFullscreenBtn");
      if (!panel) return;
      const on = panel.classList.toggle("pdf-fullscreen");
      if (btn) btn.textContent = on ? "Restore Width" : "Fullscreen";
    }

    function downloadPdfPreview() {
      const lang = document.getElementById("pdfOpenLang").value;
      const url = window.__pdfBlobUrls && window.__pdfBlobUrls[lang];
      if (!url) { showToast("Run PDF Preview first", "info"); return; }
      const a = document.createElement("a");
      a.href = url;
      a.download = `${currentConfig.reportName || "report"}_${lang}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }

    async function exportExcelPreview() {
      const status = document.getElementById("pdfPreviewStatus");
      if (!latestJrxml) { showToast("Generate the JRXML first", "error"); return; }
      const lang = document.getElementById("pdfOpenLang").value || "L";
      const dsEl = document.getElementById("pdfPreviewDataSource");
      const requestedSource = dsEl ? dsEl.value : "auto";
      const rowLimit = Math.max(1, Math.min(500, Number(document.getElementById("pdfPreviewRows").value || 25)));
      if (status) status.textContent = `Exporting Excel (.xlsx) (${lang === "A" ? "Arabic" : "English"})…`;
      try {
        let previewRows = [];
        if (requestedSource === "sample") {
          const sample = await fetch("/api/sample-data/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ xml: latestJrxml, rows: rowLimit, reportName: (currentConfig.reportName || "report") }) });
          const sd = await sample.json();
          if (!sample.ok || !sd.ok) throw new Error(sd.error || "Sample data generation failed");
          previewRows = sd.rows;
        }
        const payload = {
          xml: latestJrxml,
          sampleData: previewRows,
          dataSource: requestedSource,
          rowLimit,
          params: _collectPdfPreviewParams(),
          lang,
          includeXlsx: true,
          reportName: (currentConfig.reportName || "report"),
        };
        if (requestedSource !== "sample") {
          const jdbcEl = document.getElementById("dbJdbcUrl");
          const userEl = document.getElementById("dbUsername");
          const passEl = document.getElementById("dbPassword");
          const jarEl = document.getElementById("dbDriverJar");
          const clsEl = document.getElementById("dbDriverClass");
          if (jdbcEl && jdbcEl.value.trim()) payload.jdbcUrl = jdbcEl.value.trim();
          if (userEl && userEl.value.trim()) payload.username = userEl.value.trim();
          if (passEl && passEl.value) payload.password = passEl.value;
          if (jarEl && jarEl.value.trim()) payload.driverJar = jarEl.value.trim();
          if (clsEl && clsEl.value.trim()) payload.driverClass = clsEl.value.trim();
        }
        const pr = await fetch("/api/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const d = await pr.json();
        if (!pr.ok || !d.ok) throw new Error(d.error || "Excel export failed");
        const item = d.outputs && d.outputs[lang];
        if (!item || !item.xlsxBase64) throw new Error("Excel output was not generated");
        const bytes = Uint8Array.from(atob(item.xlsxBase64), c => c.charCodeAt(0));
        const url = URL.createObjectURL(new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
        const a = document.createElement("a");
        a.href = url;
        a.download = `${currentConfig.reportName || "report"}_${lang}.xlsx`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
        if (status) status.textContent = `Excel exported (${d.timings ? d.timings.totalMs : 0} ms)`;
        showToast("Excel (.xlsx) downloaded", "success");
      } catch (e) {
        if (status) status.textContent = e.message || "Excel export failed";
        showToast(e.message || "Excel export failed", "error");
      }
    }

    async function exportCsvPreview() {
      const status = document.getElementById("pdfPreviewStatus");
      if (!latestJrxml) { showToast("Generate the JRXML first", "error"); return; }
      const lang = document.getElementById("pdfOpenLang").value || "L";
      const dsEl = document.getElementById("pdfPreviewDataSource");
      const requestedSource = dsEl ? dsEl.value : "auto";
      const rowLimit = Math.max(1, Math.min(500, Number(document.getElementById("pdfPreviewRows").value || 25)));
      if (status) status.textContent = `Exporting CSV (.csv) (${lang === "A" ? "Arabic" : "English"})…`;
      try {
        let previewRows = [];
        if (requestedSource === "sample") {
          const sample = await fetch("/api/sample-data/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ xml: latestJrxml, rows: rowLimit, reportName: (currentConfig.reportName || "report") }) });
          const sd = await sample.json();
          if (!sample.ok || !sd.ok) throw new Error(sd.error || "Sample data generation failed");
          previewRows = sd.rows;
        }
        const payload = {
          xml: latestJrxml,
          sampleData: previewRows,
          dataSource: requestedSource,
          rowLimit,
          params: _collectPdfPreviewParams(),
          lang,
          includeCsv: true,
          reportName: (currentConfig.reportName || "report"),
        };
        if (requestedSource !== "sample") {
          const jdbcEl = document.getElementById("dbJdbcUrl");
          const userEl = document.getElementById("dbUsername");
          const passEl = document.getElementById("dbPassword");
          const jarEl = document.getElementById("dbDriverJar");
          const clsEl = document.getElementById("dbDriverClass");
          if (jdbcEl && jdbcEl.value.trim()) payload.jdbcUrl = jdbcEl.value.trim();
          if (userEl && userEl.value.trim()) payload.username = userEl.value.trim();
          if (passEl && passEl.value) payload.password = passEl.value;
          if (jarEl && jarEl.value.trim()) payload.driverJar = jarEl.value.trim();
          if (clsEl && clsEl.value.trim()) payload.driverClass = clsEl.value.trim();
        }
        const pr = await fetch("/api/preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const d = await pr.json();
        if (!pr.ok || !d.ok) throw new Error(d.error || "CSV export failed");
        const item = d.outputs && d.outputs[lang];
        if (!item || !item.csvBase64) throw new Error("CSV output was not generated");
        const rawBytes = Uint8Array.from(atob(item.csvBase64), c => c.charCodeAt(0));
        const bom = new Uint8Array([0xEF, 0xBB, 0xBF]);
        const url = URL.createObjectURL(new Blob([bom, rawBytes], { type: "text/csv;charset=utf-8" }));
        const a = document.createElement("a");
        a.href = url;
        a.download = `${currentConfig.reportName || "report"}_${lang}.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
        if (status) status.textContent = `CSV exported (${d.timings ? d.timings.totalMs : 0} ms)`;
        showToast("CSV (.csv) downloaded", "success");
      } catch (e) {
        if (status) status.textContent = e.message || "CSV export failed";
        showToast(e.message || "CSV export failed", "error");
      }
    }

    function refreshFieldSuggestions() {
      const dl = document.getElementById("fieldSuggestions");
      if (!dl) return;
      const names = new Set(["ROW_NUM"]);
      (currentConfig.fields || []).forEach(f => { if (f.name) names.add(f.name); });
      schemaRows.forEach(r => { if (r.COLUMN_NAME) names.add(r.COLUMN_NAME); });
      dl.innerHTML = Array.from(names).sort().map(n => `<option value="${escHtml(n)}"></option>`).join("");
    }

    function getBudgetTarget() {
      const gCount = (currentConfig.groups || []).length;
      const indent = gCount <= 1 ? 0 : (gCount === 2 ? 17 : 31);
      return (currentConfig.orientation === "Landscape" ? 770 : 523) - indent;
    }

    function updateBudget() {
      const cols = currentConfig.columns || [];
      const used = cols.reduce((n, c) => n + (Number(c.width) || 0), 0);
      const target = getBudgetTarget();
      const pct = target > 0 ? Math.min(100, Math.round((used / target) * 100)) : 0;
      const bar = document.getElementById("budgetBar");
      const label = document.getElementById("budgetLabel");
      if (bar) {
        bar.style.width = pct + "%";
        bar.style.background = used === target ? "#059669" : (used > target ? "#DC2626" : "#D97706");
      }
      if (label) {
        if (!cols.length && !hasActiveReport) {
          label.textContent = `0 / ${target} pt (Empty)`;
        } else {
          const tag = used === target ? "Exact Fit" : (used > target ? "Overflow" : "Underfill");
          label.textContent = `${used} / ${target} pt (${tag})`;
        }
      }
    }

    function switchDesignerPane(pane) {
      document.querySelectorAll(".designer-tab").forEach(b => {const active=b.dataset.dpane===pane;b.classList.toggle("active",active);b.setAttribute("aria-selected",String(active));b.tabIndex=active?0:-1;});
      document.querySelectorAll(".designer-pane").forEach(p => p.classList.toggle("active", p.id === "dpane-" + pane));
    }

    function syncJsonFromConfig() {
      document.getElementById("groupsJson").value = JSON.stringify(currentConfig.groups || [], null, 2);
      document.getElementById("columnsJson").value = JSON.stringify(currentConfig.columns || [], null, 2);
      document.getElementById("parametersJson").value = JSON.stringify(currentConfig.parameters || [], null, 2);
      document.getElementById("filtersJson").value = JSON.stringify(currentConfig.filters || [], null, 2);
      updateBudget();
      refreshFieldSuggestions();
    }

    function syncFromJsonTextareas() {
      try { currentConfig.groups = JSON.parse(document.getElementById("groupsJson").value); } catch (e) {}
      try { currentConfig.columns = JSON.parse(document.getElementById("columnsJson").value); } catch (e) {}
      try { currentConfig.parameters = JSON.parse(document.getElementById("parametersJson").value); } catch (e) {}
      try { currentConfig.filters = JSON.parse(document.getElementById("filtersJson").value); } catch (e) {}
      renderVisualBuilders();
      updateBudget();
      markActiveAndSchedule();
    }

    function renderVisualBuilders() {
      const colsBox = document.getElementById("columnsBuilder");
      const cols = currentConfig.columns || [];
      colsBox.innerHTML = cols.length ? cols.map((c, idx) => `
        <div class="v-card" draggable="true" ondragstart="window.round5DragColumn=${idx}" ondragover="event.preventDefault()" ondrop="moveDraggedColumn(${idx})">
          <div class="v-card-head">
            <span>#${idx + 1} • ${escHtml(c.headerEn || c.field || "Column")}</span>
            <div style="display:flex;gap:3px;">
              <button onclick="moveColumnItem(${idx}, -1)" ${idx === 0 ? "disabled" : ""}>↑</button>
              <button onclick="moveColumnItem(${idx}, 1)" ${idx === cols.length - 1 ? "disabled" : ""}>↓</button>
              <button class="danger-btn" onclick="removeColumnItem(${idx})">×</button>
            </div>
          </div>
          <div class="row">
            <div class="field"><label>Header (EN)</label><input value="${escHtml(c.headerEn || "")}" oninput="updateCol(${idx}, 'headerEn', this.value)" /></div>
            <div class="field"><label>Header (AR)</label><input dir="rtl" value="${escHtml(c.headerAr || "")}" oninput="updateCol(${idx}, 'headerAr', this.value)" /></div>
          </div>
          <div class="row">
            <div class="field"><label>Field (EN)</label><input list="fieldSuggestions" value="${escHtml(c.field || "")}" oninput="updateCol(${idx}, 'field', this.value)" /></div>
            <div class="field"><label>Field (AR)</label><input list="fieldSuggestions" value="${escHtml(c.fieldAr || c.field || "")}" oninput="updateCol(${idx}, 'fieldAr', this.value)" /></div>
          </div>
          <div class="row-3">
            <div class="field">
              <label>Format</label>
              <select onchange="updateColFormat(${idx}, this.value)">
                <option value="text" ${c.format === "text" ? "selected" : ""}>text</option>
                <option value="number" ${c.format === "number" ? "selected" : ""}>number</option>
                <option value="money" ${c.format === "money" ? "selected" : ""}>money</option>
                <option value="date" ${c.format === "date" ? "selected" : ""}>date</option>
                <option value="datetime" ${c.format === "datetime" ? "selected" : ""}>datetime</option>
              </select>
            </div>
            <div class="field"><label>Width (pt)</label><input type="number" min="24" value="${Number(c.width) || 80}" oninput="updateCol(${idx}, 'width', Number(this.value) || 24)" /></div>
            <div class="field"><label>Counter</label><label class="chk-inline"><input type="checkbox" ${c.isRowNum ? "checked" : ""} onchange="updateCol(${idx}, 'isRowNum', this.checked)" /> # Row</label></div>
          </div>
          <div class="row-3"><div class="field"><label>Number format preset</label><select onchange="updateCol(${idx}, 'numberFormat', this.value)"><option value="">Legacy format</option><option value="integer" ${c.numberFormat === "integer" ? "selected" : ""}>Integer</option><option value="decimal2" ${c.numberFormat === "decimal2" ? "selected" : ""}>2 decimals</option><option value="arabic-indic" disabled title="Not available yet" ${c.numberFormat === "arabic-indic" ? "selected" : ""}>Arabic-Indic digits — Not available yet</option></select><label class="chk-inline"><input type="checkbox" ${c.arabicIndicDigits ? "checked" : ""} disabled title="Not available yet" onchange="updateCol(${idx}, 'arabicIndicDigits', this.checked)" /> Arabic-Indic in Arabic output — Not available yet</label></div><label class="chk-inline"><input type="checkbox" ${c.subtotal !== false ? "checked" : ""} onchange="updateCol(${idx}, 'subtotal', this.checked)" /> Subtotal</label><label class="chk-inline"><input type="checkbox" ${c.grandTotal !== false ? "checked" : ""} onchange="updateCol(${idx}, 'grandTotal', this.checked)" /> Grand total</label></div>
        </div>
      `).join("") : '<div style="font-size:11px;color:var(--muted);">No columns yet. Choose a report, extract SQL, or click + Column.</div>';

      const grpBox = document.getElementById("groupsBuilder");
      const groups = currentConfig.groups || [];
      const addGrpBtn = document.getElementById("addGroupBtn");
      if (addGrpBtn) addGrpBtn.disabled = groups.length >= 3;
      const lvlColors = ["#0F6E7A", "#0E7490", "#475569"];
      grpBox.innerHTML = groups.length ? groups.map((g, idx) => `
        <div class="v-card" style="border-left:4px solid ${lvlColors[idx] || "#0F6E7A"};">
          <div class="v-card-head">
            <span>Level ${idx + 1} • ${escHtml(g.name || `GRP_${idx + 1}`)}</span>
            <button class="danger-btn" onclick="removeGroupItem(${idx})">×</button>
          </div>
          <div class="row">
            <div class="field"><label>Group ID</label><input value="${escHtml(g.name || "")}" oninput="updateGrp(${idx}, 'name', this.value)" /></div>
            <div class="field"><label>Break Code Field</label><input list="fieldSuggestions" value="${escHtml(g.codeField || "")}" oninput="updateGrp(${idx}, 'codeField', this.value)" /></div>
            <label class="chk-inline"><input type="checkbox" ${g.showCode !== false ? "checked" : ""} onchange="updateGrp(${idx}, 'showCode', this.checked)" /> Show code in header</label>
          </div>
          <div class="row">
            <div class="field"><label>Name Field (EN)</label><input list="fieldSuggestions" value="${escHtml(g.nameFieldEn || "")}" oninput="updateGrp(${idx}, 'nameFieldEn', this.value)" /></div>
            <div class="field"><label>Name Field (AR)</label><input list="fieldSuggestions" value="${escHtml(g.nameFieldAr || "")}" oninput="updateGrp(${idx}, 'nameFieldAr', this.value)" /></div>
          </div>
          <div class="row">
            <div class="field"><label>Label (EN)</label><input value="${escHtml(g.labelEn || "")}" oninput="updateGrp(${idx}, 'labelEn', this.value)" /></div>
            <div class="field"><label>Label (AR)</label><input dir="rtl" value="${escHtml(g.labelAr || "")}" oninput="updateGrp(${idx}, 'labelAr', this.value)" /></div>
          </div>
          <div class="row">
            <div class="field"><label>Count Noun (EN)</label><input value="${escHtml(g.countNounEn || "records")}" oninput="updateGrp(${idx}, 'countNounEn', this.value)" /></div>
            <div class="field"><label>Count Noun (AR)</label><input dir="rtl" value="${escHtml(g.countNounAr || "سجل")}" oninput="updateGrp(${idx}, 'countNounAr', this.value)" /></div>
          </div>
        </div>
      `).join("") : '<div style="font-size:11px;color:var(--muted);">No group levels configured.</div>';

      const fltBox = document.getElementById("filtersBuilder");
      const filters = currentConfig.filters || [];
      fltBox.innerHTML = filters.length ? filters.map((f, idx) => `
        <div class="v-card">
          <div class="v-card-head">
            <span>Filter Pair #${idx + 1} (${escHtml(f.parameter || "custom")})</span>
            <div style="display:flex;gap:3px;">
              <button onclick="applyFilterPreset(${idx}, 'date')">Date</button>
              <button onclick="applyFilterPreset(${idx}, 'all')">'%' All</button>
              <button class="danger-btn" onclick="removeFilterItem(${idx})">×</button>
            </div>
          </div>
          <div class="row-3">
            <div class="field"><label>Parameter</label><input value="${escHtml(f.parameter || "")}" oninput="updateFlt(${idx}, 'parameter', this.value)" /></div>
            <div class="field"><label>Label (EN)</label><input value="${escHtml(f.labelEn || "")}" oninput="updateFlt(${idx}, 'labelEn', this.value)" /></div>
            <div class="field"><label>Label (AR)</label><input dir="rtl" value="${escHtml(f.labelAr || "")}" oninput="updateFlt(${idx}, 'labelAr', this.value)" /></div>
          </div>
          <div class="field"><label>EN Value Expression</label><input value="${escHtml(f.exprEn || "")}" oninput="updateFlt(${idx}, 'exprEn', this.value)" /></div>
          <div class="field"><label>AR Value Expression</label><input value="${escHtml(f.exprAr || "")}" oninput="updateFlt(${idx}, 'exprAr', this.value)" /></div>
        </div>
      `).join("") : '<div style="font-size:11px;color:var(--muted);">No filter pairs configured.</div>';

      const prmBox = document.getElementById("parametersBuilder");
      const params = currentConfig.parameters || [];
      prmBox.innerHTML = params.length ? params.map((p, idx) => `
        <div class="v-card">
          <div class="v-card-head">
            <span>$P{${escHtml(p.name || "")}}</span>
            <button class="danger-btn" onclick="removeParameterItem(${idx})">×</button>
          </div>
          <div class="row">
            <div class="field"><label>Name</label><input value="${escHtml(p.name || "")}" oninput="updatePrm(${idx}, 'name', this.value)" /></div>
            <div class="field">
              <label>Java Class</label>
              <select onchange="updatePrm(${idx}, 'class', this.value)">
                <option value="java.lang.String" ${p.class === "java.lang.String" ? "selected" : ""}>java.lang.String</option>
                <option value="java.util.Date" ${p.class === "java.util.Date" ? "selected" : ""}>java.util.Date</option>
                <option value="java.lang.Long" ${p.class === "java.lang.Long" ? "selected" : ""}>java.lang.Long</option>
                <option value="java.math.BigDecimal" ${p.class === "java.math.BigDecimal" ? "selected" : ""}>java.math.BigDecimal</option>
              </select>
            </div>
          </div>
          <div class="field"><label>Default Value Expression</label><input value="${escHtml(p.defaultValueExpression || "")}" oninput="updatePrm(${idx}, 'defaultValueExpression', this.value)" /></div>
        </div>
      `).join("") : '<div style="font-size:11px;color:var(--muted);">No parameters declared yet.</div>';
    }

    function updateCol(idx, key, val) { currentConfig.columns[idx][key] = val; syncJsonFromConfig(); markActiveAndSchedule(); }
    function updateColFormat(idx, fmt) {
      currentConfig.columns[idx].format = fmt;
      currentConfig.columns[idx].isNumeric = (fmt === "money" || fmt === "number");
      syncJsonFromConfig();
      markActiveAndSchedule();
    }
    function moveColumnItem(idx, dir) {
      const cols = currentConfig.columns;
      const target = idx + dir;
      if (target < 0 || target >= cols.length) return;
      [cols[idx], cols[target]] = [cols[target], cols[idx]];
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }
    function moveDraggedColumn(target) {
      const from = Number(window.round5DragColumn);
      if (!Number.isInteger(from) || from < 0 || from >= currentConfig.columns.length || target === from) return;
      const [column] = currentConfig.columns.splice(from, 1);
      currentConfig.columns.splice(target, 0, column);
      renderVisualBuilders(); syncJsonFromConfig(); markActiveAndSchedule();
    }
    function removeColumnItem(idx) {
      currentConfig.columns.splice(idx, 1);
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }
    function addColumnItem() {
      currentConfig.columns.push({ field: "NEW_COL", fieldAr: "NEW_COL", headerEn: "New Column", headerAr: "عمود جديد", width: 80, format: "text", isNumeric: false });
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }
    function autoFitColumnWidths() {
      const cols = currentConfig.columns || [];
      if (!cols.length) return;
      fetch("/api/auto-width", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({config:readConfigFromForm(),catalogRows:schemaRows})})
        .then(r=>r.json()).then(d=>{if(!d.widths)throw new Error(d.error||"Auto-width failed");cols.forEach((c,i)=>c.width=d.widths[i]);renderVisualBuilders();syncJsonFromConfig();markActiveAndSchedule();showToast((d.warnings&&d.warnings.length?d.warnings.join(" "): `Fitted ${cols.length} columns to the page width`),d.minimumReduced?"info":"success");})
        .catch(e=>showToast(e.message,"error"));
    }

    function updateGrp(idx, key, val) { currentConfig.groups[idx][key] = val; syncJsonFromConfig(); markActiveAndSchedule(); }
    function removeGroupItem(idx) { currentConfig.groups.splice(idx, 1); renderVisualBuilders(); syncJsonFromConfig(); markActiveAndSchedule(); }
    function addGroupItem() {
      if ((currentConfig.groups || []).length >= 3) return;
      const n = (currentConfig.groups || []).length + 1;
      currentConfig.groups.push({ name: `GRP_${n}`, codeField: "CODE", nameFieldEn: "NAME_L", nameFieldAr: "NAME_A", labelEn: `Group ${n}`, labelAr: `المجموعة ${n}`, countNounEn: "records", countNounAr: "سجل" });
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }

    function updateFlt(idx, key, val) { currentConfig.filters[idx][key] = val; syncJsonFromConfig(); markActiveAndSchedule(); }
    function removeFilterItem(idx) { currentConfig.filters.splice(idx, 1); renderVisualBuilders(); syncJsonFromConfig(); markActiveAndSchedule(); }
    function addFilterItem() {
      currentConfig.filters.push({ parameter: "param", labelEn: "Filter", labelAr: "الفلتر", exprEn: '"All"', exprAr: '"الكل"' });
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }
    function applyFilterPreset(idx, kind) {
      const f = currentConfig.filters[idx];
      const p = f.parameter || "param";
      if (kind === "date") {
        f.exprEn = `new java.text.SimpleDateFormat("dd/MM/yyyy").format($P{${p}})`;
        f.exprAr = f.exprEn;
      } else {
        f.exprEn = `"%".equals($P{${p}}) ? "All" : String.valueOf($P{${p}})`;
        f.exprAr = `"%".equals($P{${p}}) ? "الكل" : String.valueOf($P{${p}})`;
      }
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }

    function updatePrm(idx, key, val) { currentConfig.parameters[idx][key] = val; syncJsonFromConfig(); markActiveAndSchedule(); }
    function removeParameterItem(idx) { currentConfig.parameters.splice(idx, 1); renderVisualBuilders(); syncJsonFromConfig(); markActiveAndSchedule(); }
    function addParameterItem() {
      currentConfig.parameters.push({ name: "p_custom", class: "java.lang.String", defaultValueExpression: '"%"' });
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
    }

    const schemaExplorerState = {
      query: "",
      scope: "all",
      page: 1,
      pageSize: 50,
      totalPages: 1,
      totalTables: 0,
      totalColumns: 0,
      matchedTables: 0,
      totalMatchedColumns: 0,
      selectedTable: "",
      tables: [],
      columns: [],
      lastTableMeta: {},
      useLocalRows: false,
      tablesReqSeq: 0,
      colsReqSeq: 0,
    };

    function _formatOracleColumnType(r) {
      const base = String(r.DATA_TYPE || "").trim();
      const precision = String(r.DATA_PRECISION || "").trim();
      const scale = String(r.DATA_SCALE || "").trim();
      const len = String(r.DATA_LENGTH || "").trim();
      if (!base) return "";
      if (precision) return scale ? `${base}(${precision},${scale})` : `${base}(${precision})`;
      if (len && /^(VAR)?CHAR|^N?CHAR|^RAW$/i.test(base)) return `${base}(${len})`;
      return base;
    }

    function _parseSchemaFilter(rawQuery) {
      const q = String(rawQuery || "").trim().toUpperCase();
      if (!q) return { mode: "all", term: "" };
      const starts = q.startsWith("*");
      const ends = q.endsWith("*");
      const term = q.replace(/^\*+|\*+$/g, "").trim();
      if (!term) return { mode: "all", term: "" };
      if (starts && ends) return { mode: "contains", term };
      if (ends) return { mode: "suffix", term };
      return { mode: "prefix", term };
    }

    function _formatSchemaMatchLabel(count, rawQuery, mode, term) {
      const n = Number(count || 0).toLocaleString();
      if (!rawQuery || mode === "all" || !term) return `${n} total`;
      const colNote = schemaExplorerState.scope !== "tables" && schemaExplorerState.totalMatchedColumns
        ? ` (${Number(schemaExplorerState.totalMatchedColumns).toLocaleString()} cols)`
        : "";
      if (mode === "contains") return `${n} contain "${term}"${colNote}`;
      if (mode === "suffix") return `${n} end with "${term}"${colNote}`;
      return `${n} start with "${term}"${colNote}`;
    }

    function _matchesSchemaWildcard(value, parsedFilter) {
      const text = String(value || "").toUpperCase();
      if (!parsedFilter || parsedFilter.mode === "all" || !parsedFilter.term) return true;
      if (parsedFilter.mode === "contains") return text.includes(parsedFilter.term);
      if (parsedFilter.mode === "suffix") return text.endsWith(parsedFilter.term);
      return text.startsWith(parsedFilter.term);
    }

    function _columnMatchesSchemaFilter(row, parsedFilter) {
      if (!row || !parsedFilter || parsedFilter.mode === "all" || !parsedFilter.term) return false;
      const cname = String(row.COLUMN_NAME || "").trim();
      const comment = String(row.COLUMN_COMMENTS || "").toUpperCase();
      const purpose = String(row.COLUMN_PURPOSE || "").toUpperCase();
      return _matchesSchemaWildcard(cname, parsedFilter) || comment.includes(parsedFilter.term) || purpose.includes(parsedFilter.term);
    }

    function _localTablesGrouped() {
      const map = new Map();
      for (const r of (schemaRows || [])) {
        const name = String(r.TABLE_NAME || "").trim();
        if (!name) continue;
        let entry = map.get(name);
        if (!entry) {
          entry = { tableName: name, objectType: String(r.OBJECT_TYPE || "TABLE"), owner: String(r.OWNER || ""), comment: String(r.TABLE_COMMENTS || ""), columns: [] };
          map.set(name, entry);
        } else if (!entry.comment && r.TABLE_COMMENTS) {
          entry.comment = String(r.TABLE_COMMENTS || "");
        }
        entry.columns.push(r);
      }
      return map;
    }

    function _renderSchemaTablesPane() {
      const list = document.getElementById("schemaTablesList");
      const summary = document.getElementById("schemaExplorerSummary");
      const matchInfo = document.getElementById("schemaTableMatchInfo");
      const pageInfo = document.getElementById("schemaPageInfo");
      const resetBtn = document.getElementById("schemaResetSourceBtn");
      if (resetBtn) resetBtn.style.display = schemaExplorerState.useLocalRows ? "inline-flex" : "none";
      if (summary) {
        if (!schemaExplorerState.totalTables) {
          summary.textContent = "No schema loaded";
        } else {
          const fmt = schemaExplorerState.useLocalRows ? "uploaded export" : "saved CSV";
          summary.textContent = `${schemaExplorerState.totalTables.toLocaleString()} tables · ${schemaExplorerState.totalColumns.toLocaleString()} columns (${fmt})`;
        }
      }
      const parsedFilter = _parseSchemaFilter(schemaExplorerState.query);
      if (matchInfo) {
        matchInfo.textContent = _formatSchemaMatchLabel(schemaExplorerState.matchedTables, schemaExplorerState.query, parsedFilter.mode, parsedFilter.term);
      }
      if (pageInfo) {
        pageInfo.textContent = schemaExplorerState.matchedTables
          ? `Page ${schemaExplorerState.page} of ${schemaExplorerState.totalPages}`
          : "Page 0 of 0";
      }
      const firstBtn = document.getElementById("schemaFirstBtn");
      const prevBtn = document.getElementById("schemaPrevBtn");
      const nextBtn = document.getElementById("schemaNextBtn");
      const lastBtn = document.getElementById("schemaLastBtn");
      const atStart = schemaExplorerState.page <= 1 || !schemaExplorerState.matchedTables;
      const atEnd = schemaExplorerState.page >= schemaExplorerState.totalPages || !schemaExplorerState.matchedTables;
      if (firstBtn) firstBtn.disabled = atStart;
      if (prevBtn) prevBtn.disabled = atStart;
      if (nextBtn) nextBtn.disabled = atEnd;
      if (lastBtn) lastBtn.disabled = atEnd;
      if (!list) return;
      if (!schemaExplorerState.tables.length) {
        let msg = "No schema loaded yet. Save your Oracle catalog or upload a TOAD CSV/XLSX export.";
        const targetLabel = schemaExplorerState.scope === "columns" ? "columns" : (schemaExplorerState.scope === "all" ? "tables or columns" : "tables");
        if (parsedFilter.mode === "contains") msg = `No ${targetLabel} contain "${escHtml(parsedFilter.term)}".`;
        else if (parsedFilter.mode === "suffix") msg = `No ${targetLabel} end with "${escHtml(parsedFilter.term)}".`;
        else if (parsedFilter.mode === "prefix") msg = `No ${targetLabel} start with "${escHtml(parsedFilter.term)}".`;
        list.innerHTML = `<div class="audit-item" style="margin:8px;">${msg}</div>`;
        return;
      }
      list.innerHTML = schemaExplorerState.tables.map((t) => {
        const active = t.tableName === schemaExplorerState.selectedTable ? " active" : "";
        const comment = t.comment ? `<span class="schema-table-comment" title="${escHtml(t.comment)}">${escHtml(t.comment)}</span>` : "";
        const colHits = Array.isArray(t.matchedColumns) ? t.matchedColumns : [];
        const colHitCount = Number(t.matchedColumnCount || colHits.length || 0);
        const colPreview = colHitCount
          ? `<span class="schema-table-comment" style="color:var(--teal-dark);font-weight:600;" title="Matching columns: ${escHtml(colHits.join(", "))}">${colHitCount} matching col${colHitCount === 1 ? "" : "s"}: ${escHtml(colHits.slice(0, 3).join(", "))}${colHitCount > 3 ? "…" : ""}</span>`
          : "";
        return `<div class="schema-table-item${active}" draggable="true" data-table="${escHtml(t.tableName)}" ondragstart="onSchemaTableDragStart(event, this.dataset.table)" onclick="selectSchemaTable(this.dataset.table)" role="button" tabindex="0">
          <span style="min-width:0;flex:1 1 auto;overflow:hidden;">
            <span class="schema-table-name" title="${escHtml(t.tableName)}">${escHtml(t.tableName)}</span>
            ${colPreview}
            ${comment}
          </span>
          <span style="display:flex;align-items:center;gap:4px;flex:0 0 auto;">
            <button type="button" class="schema-pin-btn" data-table="${escHtml(t.tableName)}" onclick="event.stopPropagation();pinTableForRag(this.dataset.table)" title="Pin this table to RAG prompt">+ RAG</button>
            <span class="schema-col-badge" title="${t.columnCount} columns">${t.columnCount}</span>
          </span>
        </div>`;
      }).join("");
    }

    function _renderSchemaColumnsPane(meta = {}) {
      const titleEl = document.getElementById("schemaSelectedTableTitle");
      const countEl = document.getElementById("schemaSelectedTableCount");
      const previewBtn = document.getElementById("schemaPreviewTableBtn");
      const metaEl = document.getElementById("schemaSelectedTableMeta");
      const relBar = document.getElementById("schemaRelatedTablesBar");
      const box = document.getElementById("schemaColumnsOutput");
      const rawCols = Array.isArray(schemaExplorerState.columns) ? schemaExplorerState.columns : [];
      const parsedFilter = _parseSchemaFilter(schemaExplorerState.query);
      const highlightCols = Boolean(schemaExplorerState.query && parsedFilter.mode !== "all" && parsedFilter.term && schemaExplorerState.scope !== "tables");
      let matchedCountInTable = 0;
      const decorated = rawCols.map((r) => {
        const isMatch = highlightCols && _columnMatchesSchemaFilter(r, parsedFilter);
        if (isMatch) matchedCountInTable += 1;
        return { row: r, isMatch };
      });
      if (highlightCols && matchedCountInTable > 0) {
        decorated.sort((a, b) => (a.isMatch === b.isMatch ? 0 : (a.isMatch ? -1 : 1)));
      }
      visibleSchemaRows = decorated.map(x => x.row);
      if (!box) return;
      if (!schemaExplorerState.selectedTable) {
        if (titleEl) titleEl.textContent = "Select a table to view its columns";
        if (countEl) countEl.textContent = "";
        if (previewBtn) previewBtn.style.display = "none";
        if (metaEl) metaEl.style.display = "none";
        if (relBar) { relBar.style.display = "none"; relBar.innerHTML = ""; }
        box.innerHTML = '<div class="audit-item" style="margin:8px;">Choose a table from the list on the left to inspect all of its columns here.</div>';
        return;
      }
      if (titleEl) titleEl.textContent = schemaExplorerState.selectedTable;
      if (countEl) {
        countEl.textContent = matchedCountInTable > 0
          ? `${matchedCountInTable} matching / ${visibleSchemaRows.length} column${visibleSchemaRows.length === 1 ? "" : "s"}`
          : `${visibleSchemaRows.length} column${visibleSchemaRows.length === 1 ? "" : "s"}`;
      }
      if (previewBtn) previewBtn.style.display = "inline-flex";
      if (metaEl) {
        const bits = [];
        if (meta.domain) bits.push(`Domain: ${meta.domain}`);
        if (meta.objectType) bits.push(meta.objectType);
        if (meta.owner) bits.push(`Owner: ${meta.owner}`);
        if (meta.purpose) bits.push(meta.purpose);
        else if (meta.comment) bits.push(meta.comment);
        if (bits.length) {
          metaEl.textContent = bits.join(" · ");
          metaEl.style.display = "block";
        } else {
          metaEl.style.display = "none";
        }
      }
      if (relBar) {
        const rels = Array.isArray(meta.relatedTables) ? meta.relatedTables : [];
        if (rels.length) {
          const seen = new Set();
          const unique = [];
          for (const item of rels) {
            if (item && item.relatedTable && !seen.has(item.relatedTable)) {
              seen.add(item.relatedTable);
              unique.push(item);
            }
          }
          relBar.innerHTML = `<div style="display:flex;flex-wrap:wrap;gap:4px;align-items:center;"><strong style="font-size:10.5px;color:var(--teal-dark);margin-right:2px;">Related (FK):</strong>${unique.slice(0, 12).map(rel => `<span class="rag-pin-chip" title="${escHtml(rel.column)} = ${escHtml(rel.relatedTable)}.${escHtml(rel.relatedColumn)}"><button type="button" onclick="selectSchemaTable('${escHtml(rel.relatedTable)}')" style="font-weight:700;">${escHtml(rel.relatedTable)}</button><button type="button" onclick="pinTableForRag('${escHtml(rel.relatedTable)}')" title="Pin ${escHtml(rel.relatedTable)} to RAG">+ RAG</button></span>`).join("")}${unique.length > 12 ? `<span class="muted">+${unique.length - 12} more</span>` : ""}</div>`;
          relBar.style.display = "block";
        } else {
          relBar.style.display = "none";
          relBar.innerHTML = "";
        }
      }
      if (!visibleSchemaRows.length) {
        box.innerHTML = '<div class="audit-item" style="margin:8px;">No columns found for this table.</div>';
        return;
      }
      box.innerHTML = `
        <table class="schema-table">
          <thead><tr><th>#</th><th>Column</th><th>Oracle Type</th><th>Null</th><th>Comments</th><th>Actions</th></tr></thead>
          <tbody>
            ${decorated.map(({ row: r, isMatch }, i) => `
              <tr draggable="true" data-table="${escHtml(r.TABLE_NAME || '')}" data-column="${escHtml(r.COLUMN_NAME || '')}" ondragstart="onSchemaColumnDragStart(event, this.dataset.table, this.dataset.column)"${isMatch ? ' style="background:#FEF3C7;"' : ""}>
                <td style="color:var(--muted);width:34px;">${i + 1}</td>
                <td><code>${escHtml(r.COLUMN_NAME || "")}</code>${isMatch ? ' <span class="schema-col-badge" style="margin-left:4px;background:#0F766E;color:#fff;" title="Matches search">match</span>' : ""}</td>
                <td style="white-space:nowrap;">${escHtml(_formatOracleColumnType(r))}</td>
                <td style="width:42px;">${escHtml(r.NULLABLE || "")}</td>
                <td>${escHtml(r.COLUMN_COMMENTS || "")}</td>
                <td style="display:flex;gap:4px;white-space:nowrap;">
                  <button type="button" onclick="pinColumnForRag('${escHtml(r.TABLE_NAME || '')}', '${escHtml(r.COLUMN_NAME || '')}')" title="Pin this column to RAG prompt">+ RAG</button>
                  <button type="button" onclick="insertSchemaField(${i})">+ SQL</button>
                  <button type="button" onclick="addSchemaColumn(${i})">+ Col</button>
                </td>
              </tr>
            `).join("")}
          </tbody>
        </table>`;
    }

    async function selectSchemaTable(tableName) {
      schemaExplorerState.selectedTable = String(tableName || "");
      _renderSchemaTablesPane();
      if (!schemaExplorerState.selectedTable) {
        schemaExplorerState.columns = [];
        _renderSchemaColumnsPane();
        return;
      }
      if (schemaExplorerState.useLocalRows) {
        const grouped = _localTablesGrouped();
        const entry = grouped.get(schemaExplorerState.selectedTable);
        schemaExplorerState.columns = entry ? entry.columns : [];
        _renderSchemaColumnsPane(entry || {});
        return;
      }
      const seq = ++schemaExplorerState.colsReqSeq;
      const box = document.getElementById("schemaColumnsOutput");
      if (box) box.innerHTML = '<div class="audit-item" style="margin:8px;">Loading columns…</div>';
      try {
        const r = await fetch(`/api/catalog/table-columns?table=${encodeURIComponent(schemaExplorerState.selectedTable)}`);
        const d = await r.json();
        if (seq !== schemaExplorerState.colsReqSeq) return;
        schemaExplorerState.columns = Array.isArray(d.columns) ? d.columns : [];
        schemaExplorerState.lastTableMeta = d || {};
        _renderSchemaColumnsPane(d);
      } catch (e) {
        if (seq !== schemaExplorerState.colsReqSeq) return;
        schemaExplorerState.columns = [];
        if (box) box.innerHTML = '<div class="audit-item" style="margin:8px;">Could not load columns for this table.</div>';
      }
    }

    async function renderSchema() {
      const input = document.getElementById("schemaSearch");
      if (input) schemaExplorerState.query = input.value.trim();
      const scopeEl = document.getElementById("schemaSearchScope");
      if (scopeEl) schemaExplorerState.scope = scopeEl.value || "all";
      const parsedFilter = _parseSchemaFilter(schemaExplorerState.query);
      if (schemaExplorerState.useLocalRows) {
        const grouped = _localTablesGrouped();
        const allNames = Array.from(grouped.keys()).sort((a, b) => a.toUpperCase().localeCompare(b.toUpperCase()) || a.localeCompare(b));
        const matchedColsMap = new Map();
        let totalMatchedCols = 0;
        let matched = allNames;
        if (parsedFilter.mode !== "all" && parsedFilter.term) {
          if (schemaExplorerState.scope === "tables") {
            matched = allNames.filter(n => _matchesSchemaWildcard(n, parsedFilter));
          } else {
            matched = [];
            for (const name of allNames) {
              const entry = grouped.get(name);
              const tableHit = schemaExplorerState.scope === "all" && _matchesSchemaWildcard(name, parsedFilter);
              const colHits = (entry ? entry.columns : []).filter(r => _columnMatchesSchemaFilter(r, parsedFilter)).map(r => String(r.COLUMN_NAME || "").trim()).filter(Boolean);
              if (colHits.length) {
                matchedColsMap.set(name, colHits);
                totalMatchedCols += colHits.length;
              }
              if (tableHit || colHits.length) matched.push(name);
            }
          }
        }
        schemaExplorerState.totalTables = allNames.length;
        schemaExplorerState.totalColumns = (schemaRows || []).length;
        schemaExplorerState.matchedTables = matched.length;
        schemaExplorerState.totalMatchedColumns = totalMatchedCols;
        schemaExplorerState.totalPages = Math.max(1, Math.ceil(matched.length / schemaExplorerState.pageSize));
        schemaExplorerState.page = Math.max(1, Math.min(schemaExplorerState.page, schemaExplorerState.totalPages));
        const start = (schemaExplorerState.page - 1) * schemaExplorerState.pageSize;
        schemaExplorerState.tables = matched.slice(start, start + schemaExplorerState.pageSize).map(name => {
          const e = grouped.get(name);
          const colHits = matchedColsMap.get(name) || [];
          return { tableName: name, objectType: e.objectType, owner: e.owner, comment: e.comment, columnCount: e.columns.length, matchedColumns: colHits.slice(0, 50), matchedColumnCount: colHits.length };
        });
        const stillVisible = schemaExplorerState.selectedTable && matched.includes(schemaExplorerState.selectedTable);
        if (!stillVisible) {
          schemaExplorerState.selectedTable = schemaExplorerState.tables.length ? schemaExplorerState.tables[0].tableName : "";
        }
        _renderSchemaTablesPane();
        const entry = schemaExplorerState.selectedTable ? grouped.get(schemaExplorerState.selectedTable) : null;
        schemaExplorerState.columns = entry ? entry.columns : [];
        _renderSchemaColumnsPane(entry || {});
        return;
      }
      const seq = ++schemaExplorerState.tablesReqSeq;
      try {
        const url = `/api/catalog/tables?q=${encodeURIComponent(schemaExplorerState.query)}&scope=${encodeURIComponent(schemaExplorerState.scope)}&page=${schemaExplorerState.page}&pageSize=${schemaExplorerState.pageSize}`;
        const r = await fetch(url);
        const d = await r.json();
        if (seq !== schemaExplorerState.tablesReqSeq) return;
        schemaExplorerState.totalTables = Number(d.totalTables || 0);
        schemaExplorerState.totalColumns = Number(d.totalColumns || 0);
        schemaExplorerState.matchedTables = Number(d.matchedTables || 0);
        schemaExplorerState.totalMatchedColumns = Number(d.totalMatchedColumns || 0);
        schemaExplorerState.page = Number(d.page || 1);
        schemaExplorerState.totalPages = Number(d.totalPages || 1);
        schemaExplorerState.tables = Array.isArray(d.tables) ? d.tables : [];
        const statusEl = document.getElementById("schemaStatus");
        if (statusEl && d.available && !schemaExplorerState.useLocalRows) {
          const fmt = d.format ? ` (${String(d.format).toUpperCase()})` : "";
          statusEl.textContent = `Saved catalog: ${schemaExplorerState.totalTables.toLocaleString()} tables / ${schemaExplorerState.totalColumns.toLocaleString()} columns${fmt}`;
        }
        const inPage = schemaExplorerState.selectedTable && schemaExplorerState.tables.some(t => t.tableName === schemaExplorerState.selectedTable);
        _renderSchemaTablesPane();
        if (!inPage) {
          if (schemaExplorerState.tables.length) {
            await selectSchemaTable(schemaExplorerState.tables[0].tableName);
          } else {
            schemaExplorerState.selectedTable = "";
            schemaExplorerState.columns = [];
            _renderSchemaColumnsPane();
          }
        } else {
          _renderSchemaColumnsPane(schemaExplorerState.lastTableMeta || {});
        }
      } catch (e) {
        if (seq !== schemaExplorerState.tablesReqSeq) return;
        const list = document.getElementById("schemaTablesList");
        if (list) list.innerHTML = '<div class="audit-item" style="margin:8px;">Could not load catalog tables.</div>';
      }
    }

    function onSchemaFilterInput() {
      schemaExplorerState.page = 1;
      renderSchema();
    }

    function setSchemaSearchScope(value) {
      schemaExplorerState.scope = value || "all";
      schemaExplorerState.page = 1;
      renderSchema();
    }

    function clearSchemaFilter() {
      const input = document.getElementById("schemaSearch");
      if (input) input.value = "";
      schemaExplorerState.query = "";
      schemaExplorerState.page = 1;
      renderSchema();
    }

    function setSchemaPageSize(value) {
      schemaExplorerState.pageSize = Math.max(10, Math.min(200, Number(value) || 50));
      schemaExplorerState.page = 1;
      renderSchema();
    }

    function goSchemaPage(page) {
      const target = Math.max(1, Math.min(Number(page) || 1, schemaExplorerState.totalPages || 1));
      if (target === schemaExplorerState.page) return;
      schemaExplorerState.page = target;
      renderSchema();
    }

    function resetSchemaToSavedCatalog() {
      schemaExplorerState.useLocalRows = false;
      schemaExplorerState.page = 1;
      schemaExplorerState.selectedTable = "";
      renderSchema();
    }

    function _quoteOracleIdent(name) {
      const s = String(name || "").trim();
      if (!s) return "";
      if (/^[A-Z][A-Z0-9_$#]*$/.test(s)) return s;
      return `"${s.replace(/"/g, '""')}"`;
    }

    function insertSchemaField(idx) {
      const r = visibleSchemaRows[idx];
      if (!r || !r.COLUMN_NAME) return;
      const q = document.getElementById("queryString");
      const expr = r.TABLE_NAME ? `${_quoteOracleIdent(r.TABLE_NAME)}.${_quoteOracleIdent(r.COLUMN_NAME)}` : _quoteOracleIdent(r.COLUMN_NAME);
      q.value += (q.value.trim().endsWith(",") ? " " : "\n, ") + expr;
      showToast("Inserted " + expr + " into SQL", "success");
    }

    function previewSelectedTableRows() {
      const name = schemaExplorerState.selectedTable;
      if (!name) return;
      const sqlBox = document.getElementById("dbSql");
      if (sqlBox) sqlBox.value = `SELECT * FROM ${_quoteOracleIdent(name)} WHERE ROWNUM <= 50`;
      openUtilityPanel("db");
      showToast(`Ready to preview rows from ${name}`, "success");
    }

    function sendRagSqlToOracleData() {
      const ragSql = document.getElementById("ragSql");
      const sql = ragSql ? ragSql.value.trim() : "";
      if (!sql) { showToast("Draft a SQL query first.", "warning"); return; }
      const sqlBox = document.getElementById("dbSql");
      if (sqlBox) sqlBox.value = sql;
      openUtilityPanel("db");
      showToast("Copied RAG SQL to Oracle Data tools", "success");
    }

    function addSchemaColumn(idx) {
      const r = visibleSchemaRows[idx];
      if (!r || !r.COLUMN_NAME) return;
      const jcls = r.JAVA_CLASS || "";
      const fmt = jcls.includes("BigDecimal") ? "money" : (jcls.includes("Long") ? "number" : (jcls.includes("Timestamp") ? "date" : "text"));
      currentConfig.columns.push({
        field: r.COLUMN_NAME,
        fieldAr: r.COLUMN_NAME,
        headerEn: r.COLUMN_COMMENTS || r.COLUMN_NAME,
        headerAr: r.COLUMN_COMMENTS || r.COLUMN_NAME,
        width: 80,
        format: fmt,
        isNumeric: fmt === "money" || fmt === "number",
      });
      renderVisualBuilders();
      syncJsonFromConfig();
      markActiveAndSchedule();
      showToast("Added " + r.COLUMN_NAME + " to table columns", "success");
    }

    function loadConfigToForm(cfg) {
      document.getElementById("reportName").value = cfg.reportName || "";
      document.getElementById("orientation").value = cfg.orientation || "Portrait";
      document.getElementById("rowRenderMode").value = cfg.rowRenderMode || "detail";
      document.getElementById("targetJasperVersion").value = cfg.targetJasperVersion || "auto";
      document.getElementById("titleEn").value = cfg.titleEn || "";
      document.getElementById("titleAr").value = cfg.titleAr || "";
      document.getElementById("hospitalEnField").value = cfg.hospitalEnField || "HSHSNL";
      document.getElementById("hospitalArField").value = cfg.hospitalArField || "HSHSNA";
      document.getElementById("logoPath").value = cfg.logoPath || "";
      document.getElementById("showLogo").checked = cfg.showLogo !== false;
      document.getElementById("showPrintedBy").checked = cfg.showPrintedBy !== false;
      document.getElementById("sortedByEn").value = cfg.sortedByEn || "";
      document.getElementById("sortedByAr").value = cfg.sortedByAr || "";
      document.getElementById("queryString").value = cfg.queryString || "";
      const kpiSel = document.getElementById("kpiLayoutSelect"); if (kpiSel) kpiSel.value = cfg.kpiLayout || "cards";
      const chartsEd = document.getElementById("chartsEditor"); if (chartsEd) chartsEd.value = JSON.stringify(cfg.charts || [], null, 2);
      const arDigits = document.getElementById("arabicIndicDigitsToggle"); if (arDigits) arDigits.checked = Boolean(cfg.arabicIndicDigits);
      const useFrags = document.getElementById("useFragmentsToggle"); if (useFrags) useFrags.checked = Boolean(cfg.useFragments);
      document.getElementById("pdfPageSize").value = cfg.previewPageSize || "A4";
      renderChartsTable();
      syncJsonFromConfig();
      renderVisualBuilders();
      const notice=document.getElementById("featureNotice");
      if(notice) notice.hidden=!(cfg.useFragments || (cfg.kpiLayout && cfg.kpiLayout!=="cards") || cfg.arabicIndicDigits || (cfg.charts||[]).length);
      if(round5ReadOnly) applyReadOnlyMode();
      syncToolbarState();
    }

    function readConfigFromForm() {
      currentConfig.reportName = document.getElementById("reportName").value.trim();
      currentConfig.orientation = document.getElementById("orientation").value;
      currentConfig.rowRenderMode = document.getElementById("rowRenderMode").value;
      currentConfig.targetJasperVersion = document.getElementById("targetJasperVersion").value;
      currentConfig.titleEn = document.getElementById("titleEn").value;
      currentConfig.titleAr = document.getElementById("titleAr").value;
      currentConfig.hospitalEnField = document.getElementById("hospitalEnField").value;
      currentConfig.hospitalArField = document.getElementById("hospitalArField").value;
      currentConfig.logoPath = document.getElementById("logoPath").value;
      currentConfig.showLogo = document.getElementById("showLogo").checked;
      currentConfig.showPrintedBy = document.getElementById("showPrintedBy").checked;
      currentConfig.sortedByEn = document.getElementById("sortedByEn").value;
      currentConfig.sortedByAr = document.getElementById("sortedByAr").value;
      currentConfig.queryString = document.getElementById("queryString").value;
      const kpiSelR = document.getElementById("kpiLayoutSelect"); if (kpiSelR) currentConfig.kpiLayout = kpiSelR.value || "cards";
      const arDigitsR = document.getElementById("arabicIndicDigitsToggle"); if (arDigitsR) currentConfig.arabicIndicDigits = arDigitsR.checked;
      const useFragsR = document.getElementById("useFragmentsToggle"); if (useFragsR) currentConfig.useFragments = useFragsR.checked;
      currentConfig.previewPageSize = document.getElementById("pdfPageSize").value || "A4";
      const chartsEdR = document.getElementById("chartsEditor"); if (chartsEdR) { try { currentConfig.charts = JSON.parse(chartsEdR.value || "[]"); } catch (e) {} }
      try { currentConfig.groups = JSON.parse(document.getElementById("groupsJson").value); } catch (e) {}
      try { currentConfig.columns = JSON.parse(document.getElementById("columnsJson").value); } catch (e) {}
      try { currentConfig.parameters = JSON.parse(document.getElementById("parametersJson").value); } catch (e) {}
      try { currentConfig.filters = JSON.parse(document.getElementById("filtersJson").value); } catch (e) {}
      updateBudget();
      return currentConfig;
    }

    async function handleFileUpload(ev) {
      const files = Array.from(ev.target.files || []);
      if (!files.length) return;
      const newlyLoaded = [];
      for (const file of files) {
        const bytes = new Uint8Array(await file.arrayBuffer());
        let binary = "";
        for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const res = await fetch("/api/parse-jrxml", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ filename: file.name, xmlBase64: btoa(binary) })
        });
        const parsed = await res.json();
        if (parsed.error) {
          showToast(`${file.name}: ${parsed.error}`, "error");
          continue;
        }
        const text = parsed.sourceXml || "";
        const cfg = {
          ...JSON.parse(JSON.stringify(EMPTY_TEMPLATE)),
          ...parsed,
          isEmpty: false,
          sourceJrxml: text
        };
        const genRes = await fetch("/api/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...cfg, useFragments: false })
        });
        const genData = await genRes.json();
        newlyLoaded.push({
          fileName: file.name,
          sourceJrxml: text,
          config: cfg,
          jrxml: genData.jrxml || "",
          jasperBase64: "",
          audit: genData.audit || null,
          diff: genData.diff || null,
        });
      }
      if (!newlyLoaded.length) return;
      const startIdx = loadedReports.length;
      loadedReports.push(...newlyLoaded);
      activeReportIndex = -1;
      selectLoadedReport(startIdx);
      showToast(`Loaded ${newlyLoaded.length} report(s) into Studio`, "success");
    }

    function activeCompiledJasper() {
      return activeReportIndex >= 0 && loadedReports[activeReportIndex] && loadedReports[activeReportIndex].jasperBase64;
    }

    async function handleJasperUpload(ev) {
      const files = Array.from(ev.target.files || []);
      if (!files.length) return;
      if (!loadedReports.length) { showToast("Load or generate a JRXML report before attaching a .jasper file", "warning"); return; }
      for (const file of files) {
        const bytes = new Uint8Array(await file.arrayBuffer());
        if (!bytes.length) { showToast(`${file.name}: empty .jasper file`, "error"); continue; }
        let bin = "";
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
        const encoded = btoa(bin);
        const check = await fetch("/api/validate-jasper", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({content:encoded, fileName:file.name}) });
        const result = await check.json();
        if (result.error) { showToast(`${file.name}: ${result.error}`, "error"); continue; }
        const idx = activeReportIndex >= 0 ? activeReportIndex : 0;
        loadedReports[idx].jasperBase64 = encoded;
        loadedReports[idx].jasperFileName = file.name;
        if (idx === activeReportIndex) syncToolbarState();
        showToast(`Attached ${file.name} (${result.size} bytes)`, "success");
      }
      ev.target.value = "";
    }

    async function compileJasper() {
      if (!latestJrxml) return;
      const res = await fetch("/api/compile-jasper", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({xml:latestJrxml}) });
      const data = await res.json();
      if (!data.ok) { showToast(data.error || "Jasper compilation failed", "error"); return; }
      if (activeReportIndex >= 0) { loadedReports[activeReportIndex].jasperBase64 = data.jasperBase64; loadedReports[activeReportIndex].jasperFileName = (loadedReports[activeReportIndex].config.reportName || "report_j") + ".jasper"; }
      syncToolbarState();
      showToast(`Compiled .jasper (${data.size} bytes)`, "success");
    }

    function downloadJasper() {
      const encoded = activeCompiledJasper();
      if (!encoded) return;
      const bin = atob(encoded); const bytes = new Uint8Array(bin.length);
      for (let i=0;i<bin.length;i++) bytes[i]=bin.charCodeAt(i);
      const base = (document.getElementById("reportName").value.trim() || "report_j").replace(/\.jrxml$/i, "");
      const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([bytes], {type:"application/octet-stream"})); a.download=base+".jasper"; a.click();
    }

    function ragSchemaLabel(row) { return String(row.COLUMN_COMMENTS || row.COLUMN_COMMENT || row.COLUMN_NAME || row.column || ""); }
    function ragFindCatalogLabel(patterns) {
      const row=schemaRows.find(x=>patterns.some(p=>p.test(`${x.COLUMN_NAME||x.column||""} ${x.COLUMN_COMMENTS||x.COLUMN_COMMENT||""} ${x.TABLE_NAME||x.table||""}`)));
      return row ? ragSchemaLabel(row) : "";
    }
    function renderRagExamples() {
      const box=document.getElementById("ragExamples"), noSchema=document.getElementById("ragNoSchema");
      if(!box)return;
      const amount=ragFindCatalogLabel([/amount|revenue|income|amt|إيراد|دخل/i]);
      const doctor=ragFindCatalogLabel([/doctor|physician|drcd|drnm|طبيب/i]);
      const dept=ragFindCatalogLabel([/department|dept|dpcd|dpnm|قسم/i]);
      const date=ragFindCatalogLabel([/date|_dt|time|تاريخ/i]);
      const patient=ragFindCatalogLabel([/patient|pat.?name|مريض/i]);
      const first=schemaRows[0]||{};
      const firstTable=String(first.TABLE_NAME||first.table||"");
      ragExampleRequests=[];
      if(amount&&doctor)ragExampleRequests.push(`Show total ${amount} per ${doctor}`);
      if(dept)ragExampleRequests.push(`Count visits by ${dept}`);
      if(patient&&date)ragExampleRequests.push(`List ${patient} with ${date}`);
      if(doctor&&dept)ragExampleRequests.push(`Show ${doctor} by ${dept} for a date range`);
      while(ragExampleRequests.length<4&&firstTable)ragExampleRequests.push(`Show relevant fields from ${firstTable}`);
      ragExampleRequests=ragExampleRequests.slice(0,4);
      box.innerHTML=ragExampleRequests.map((x,i)=>`<button type="button" onclick="useRagExample(${i})">${escHtml(x)}</button>`).join("");
      if(noSchema)noSchema.style.display=(schemaRows.length || window.__cachedOracleCatalogAvailable)?"none":"block";
    }
    function useRagExample(index){if(ragExampleRequests[index]){const input=document.getElementById("ragRequest");input.value=ragExampleRequests[index];input.dispatchEvent(new Event("input",{bubbles:true}));}}
    function useCurrentReportFields(){
      const cfg=readConfigFromForm();
      if(!(cfg.fields||[]).length){showToast("Load a report with declared fields first, or load a schema export.","warning");return;}
      showToast("The plan will use current report fields. New SQL still needs catalog table lineage.","info");
      showRagPlan();
    }
    const ragPinnedTables = [];
    const ragPinnedColumns = [];

    function _renderRagPins() {
      const box = document.getElementById("ragPinnedChips");
      const clearBtn = document.getElementById("ragClearPinsBtn");
      const hasPins = ragPinnedTables.length > 0 || ragPinnedColumns.length > 0;
      if (clearBtn) clearBtn.style.display = hasPins ? "inline-flex" : "none";
      if (!box) return;
      const tChips = ragPinnedTables.map((t, i) => `<span class="rag-pin-chip">Table: ${escHtml(t)} <button type="button" aria-label="Remove table ${escHtml(t)}" onclick="removeRagPinnedTable(${i})">×</button></span>`);
      const cChips = ragPinnedColumns.map((c, i) => `<span class="rag-pin-chip">${escHtml(c.table)}.${escHtml(c.column)} <button type="button" aria-label="Remove column ${escHtml(c.table)}.${escHtml(c.column)}" onclick="removeRagPinnedColumn(${i})">×</button></span>`);
      box.innerHTML = tChips.concat(cChips).join("");
    }

    function pinTableForRag(tableName) {
      const t = String(tableName || "").trim();
      if (!t) return;
      if (!ragPinnedTables.some(x => x.toUpperCase() === t.toUpperCase())) {
        ragPinnedTables.push(t);
        _renderRagPins();
        showToast(`Pinned table ${t} to RAG`, "success");
      }
    }

    function pinColumnForRag(tableName, columnName) {
      const t = String(tableName || "").trim();
      const c = String(columnName || "").trim();
      if (!t || !c) return;
      if (!ragPinnedColumns.some(x => x.table.toUpperCase() === t.toUpperCase() && x.column.toUpperCase() === c.toUpperCase())) {
        ragPinnedColumns.push({ table: t, column: c });
        _renderRagPins();
        showToast(`Pinned ${t}.${c} to RAG`, "success");
      }
    }

    function removeRagPinnedTable(idx) { ragPinnedTables.splice(idx, 1); _renderRagPins(); }
    function removeRagPinnedColumn(idx) { ragPinnedColumns.splice(idx, 1); _renderRagPins(); }
    function clearRagPins() { ragPinnedTables.length = 0; ragPinnedColumns.length = 0; _renderRagPins(); }

    function onSchemaTableDragStart(ev, tableName) {
      ev.dataTransfer.setData("application/x-hmis-rag", JSON.stringify({ kind: "table", table: tableName }));
      ev.dataTransfer.setData("text/plain", tableName);
    }

    function onSchemaColumnDragStart(ev, tableName, columnName) {
      ev.dataTransfer.setData("application/x-hmis-rag", JSON.stringify({ kind: "column", table: tableName, column: columnName }));
      ev.dataTransfer.setData("text/plain", `${tableName}.${columnName}`);
    }

    function ragPinDragOver(ev) {
      ev.preventDefault();
      const zone = document.getElementById("ragPinnedDropzone");
      if (zone) zone.classList.add("drag-over");
    }

    function ragPinDragLeave() {
      const zone = document.getElementById("ragPinnedDropzone");
      if (zone) zone.classList.remove("drag-over");
    }

    function ragPinDrop(ev) {
      ev.preventDefault();
      ragPinDragLeave();
      const raw = ev.dataTransfer && ev.dataTransfer.getData("application/x-hmis-rag");
      if (!raw) return;
      try {
        const item = JSON.parse(raw);
        if (item.kind === "table" && item.table) pinTableForRag(item.table);
        else if (item.kind === "column" && item.table && item.column) pinColumnForRag(item.table, item.column);
      } catch (e) {}
    }

    function ragRequestPayload(plan) {
      const payload={request:ragCurrentRequest,config:{...readConfigFromForm(),useFragments:false},schemaRows};
      if(ragPinnedTables.length) payload.pinnedTables=[...ragPinnedTables];
      if(ragPinnedColumns.length) payload.pinnedColumns=ragPinnedColumns.map(x=>({table:x.table,column:x.column}));
      if(plan){payload.plan=plan;payload.planEdited=ragPlanEdited;}
      return payload;
    }
    async function showRagPlan(){
      ragCurrentRequest=document.getElementById("ragRequest").value.trim();
      if(!ragCurrentRequest){showToast("Describe the report first.","warning");return;}
      ragPlanEdited=false;
      const status=document.getElementById("ragStatus");if(status)status.textContent="Building a report plan…";
      ragUndoStack=[];document.getElementById("ragUndoBtn").disabled=true;
      try{
        const res=await fetch("/api/rag-plan",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(ragRequestPayload())});
        const data=await res.json();if(data.error)throw new Error(data.error);
        renderRagPlan(data);document.getElementById("ragPlanCard").style.display="block";
        if(status)status.textContent=data.generationNote||"Plan ready for review.";
      }catch(e){if(status)status.textContent=e.message;showToast(e.message,"error");}
    }
    function renderRagPlan(data){
      ragCurrentPlan=data.plan||null;ragRetrieved=data.retrieved||[];ragExpectedSqlFields=(data.sqlFields||[]).map(x=>String(x.field||x.name||"").toUpperCase());ragSqlFieldsValid=!!(ragCurrentPlan&&ragCurrentPlan.fallback_template);
      const card=document.getElementById("ragPlanCard");if(card)card.style.display=ragCurrentPlan?"block":"none";
      const missing=document.getElementById("ragNoSchema");if(missing)missing.style.display=data.hasSchema?"none":"block";
      const p=ragCurrentPlan||{};
      const measureText=(p.measures||[]).map(x=>`${x.aggregation||""} ${x.column||"*"}`).join(", ");
      const groupText=(p.groups||[]).map(x=>x.label_en||x.column).join(", ");
      const filterText=(p.filters||[]).map(x=>`${x.label_en||x.column} (${x.parameter||"parameter"})`).join(", ");
      const bpBadge=p.matchedPattern&&p.matchedPattern.id?` <span class="panel" style="display:inline-block;padding:1px 6px;font-size:10px;margin-left:4px;">Blueprint: <code>${escHtml(p.matchedPattern.id)}</code></span>`:"";
      document.getElementById("ragPlanSummary").innerHTML=`<strong>Understood:</strong> ${escHtml(p.title_en||"Report")}${p.title_ar?` / ${escHtml(p.title_ar)}`:""}${bpBadge}<br>${measureText?`Measures: ${escHtml(measureText)}. `:""}${groupText?`Groups: ${escHtml(groupText)}. `:""}${filterText?`Filters: ${escHtml(filterText)}.`:""}<br><span class="muted">Confidence: ${escHtml(p.confidence||"low")}</span>`;
      const warnRoot=document.getElementById("ragWarningsGrouped");
      if(warnRoot){
        const rawWarns=[...new Set((p.warnings||[]).filter(Boolean))];
        const buckets={Filters:[],Joins:[],Translation:[],Notes:[]};
        rawWarns.forEach(w=>{const s=String(w);if(/filter|guard|parameter|hscd|from_date/i.test(s))buckets.Filters.push(s);else if(/join|bridge|catalog join/i.test(s))buckets.Joins.push(s);else if(/arabic|translat/i.test(s))buckets.Translation.push(s);else buckets.Notes.push(s);});
        const parts=Object.entries(buckets).filter(([,list])=>list.length).map(([k,list])=>`<div><strong>${k}:</strong> ${list.map(x=>escHtml(x)).join(" | ")}</div>`);
        warnRoot.innerHTML=parts.join("");warnRoot.style.display=parts.length?"block":"none";
      }
      const diagnostics=document.getElementById("ragProfileDiagnostics"),conflicts=data.profileConflicts||[],evidence=data.joinEvidence||[],profiles=data.profiles||{};
      if(diagnostics){const conflictText=conflicts.map(x=>`${x.table}: ${(x.conflicts||[]).join("; ")}`).join(" | ");const confidenceText=Object.keys(profiles).slice(0,6).map(table=>`${table} ${profiles[table].profileConfidence||"unknown"}`).join(" | ");const evidenceText=evidence.slice(0,4).join(" | ");diagnostics.innerHTML=(confidenceText?`<div><strong>Profile confidence:</strong> ${escHtml(confidenceText)}</div>`:"")+(conflictText?`<div style="color:var(--warn,#92400e);"><strong>Profile warnings:</strong> ${escHtml(conflictText)}</div>`:"")+(evidenceText?`<div class="muted"><strong>Join evidence:</strong> ${escHtml(evidenceText)}</div>`:"");diagnostics.style.display=(confidenceText||conflictText||evidenceText)?"block":"none";}
      const sqlBox=document.getElementById("ragSql");sqlBox.value=p.sql||"";sqlBox.readOnly=!!p.fallback_template;
      const fallback=!!p.fallback_template;document.getElementById("ragAddSearch").disabled=fallback;document.getElementById("ragAddRole").disabled=fallback;document.getElementById("ragChangeRequest").disabled=fallback;document.querySelector("#ragPlanCard button[onclick=\"applyRagFollowup()\"]").disabled=fallback;
      ragLintHasErrors=false;renderRagQuestions();renderRagExemplars();renderRagBlueprintFilters();renderRagChips();renderRagAddResults();updateRagCreateButton();queueRagSqlLint();
    }
    function renderRagExemplars(){
      const root=document.getElementById("ragExemplars");if(!root)return;
      const p=ragCurrentPlan||{},list=Array.isArray(p.matchedExemplars)?p.matchedExemplars:[];
      window._ragMatchedExemplars=list;
      if(!list.length||p.fallback_template){root.style.display="none";root.innerHTML="";return;}
      root.style.display="block";
      root.innerHTML=`<strong style="font-size:11px;">Closest production reports</strong><div style="display:grid;gap:4px;margin-top:4px;">${list.map((ex,i)=>{
        const title=ex.titleEn||ex.id||"Report";
        const tbls=(ex.tables||[]).slice(0,5).map(t=>`<code>${escHtml(t)}</code>`).join(", ");
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;"><span><strong>${escHtml(title)}</strong>${ex.domain?` <span class="muted">(${escHtml(ex.domain)})</span>`:""}${tbls?` — ${tbls}`:""}</span><button type="button" style="padding:2px 6px;font-size:10px;" onclick="useRagExemplar(${i})">Use as prompt</button></div>`;
      }).join("")}</div>`;
    }
    function useRagExemplar(index){
      const ex=(window._ragMatchedExemplars||[])[index];if(!ex)return;
      const inp=document.getElementById("ragRequest");if(!inp)return;
      const title=String(ex.titleEn||ex.id||"").replace(/[\uFFFD]+/g," ").trim();
      if(title){inp.value=title;showRagPlan();}
    }
    function _parseBlueprintSuggestedFilters(rawList){
      const out=[],byCol={};
      (rawList||[]).forEach(raw=>{
        const s=String(raw||"").trim();
        let m=s.match(/^([A-Za-z0-9_$#]+)\.([A-Za-z0-9_$#]+)\s+LIKE\s+NVL\s*\(\s*\$P\{([a-z][a-z0-9_]*)\}/i);
        if(m){out.push({table:m[1].toUpperCase(),column:m[2].toUpperCase(),operator:"LIKE_NVL",parameter:m[3].toLowerCase(),parameter_to:"",label_en:m[3].toLowerCase()==="hscd"?"Hospital":m[2].toUpperCase(),label_ar:m[3].toLowerCase()==="hscd"?"المستشفى":"",raw:s});return;}
        m=s.match(/^([A-Za-z0-9_$#]+)\.([A-Za-z0-9_$#]+)\s*(>=|<=|=)\s*\$P\{([a-z][a-z0-9_]*)\}/i);
        if(!m)return;
        const t=m[1].toUpperCase(),c=m[2].toUpperCase(),op=m[3],p=m[4].toLowerCase(),k=t+"."+c;
        if(op===">="&&p==="from_date"){byCol[k]=byCol[k]||{table:t,column:c};byCol[k].from=p;return;}
        if(op==="<="&&p==="to_date"){byCol[k]=byCol[k]||{table:t,column:c};byCol[k].to=p;return;}
        if(op==="="){out.push({table:t,column:c,operator:"=",parameter:p,parameter_to:"",label_en:p.toUpperCase(),label_ar:"",raw:s});}
      });
      Object.values(byCol).forEach(entry=>{
        if(entry.from&&entry.to){out.push({table:entry.table,column:entry.column,operator:"BETWEEN",parameter:entry.from,parameter_to:entry.to,label_en:"Date Range",label_ar:"الفترة الزمنية",raw:`${entry.table}.${entry.column} BETWEEN $P{${entry.from}} AND $P{${entry.to}}`});}
      });
      return out;
    }
    function renderRagBlueprintFilters(){
      const root=document.getElementById("ragBlueprintFilters");if(!root)return;
      const p=ragCurrentPlan||{},mp=p.matchedPattern||null;
      const suggested=_parseBlueprintSuggestedFilters(mp&&mp.suggestedFilters||[]);
      window._ragBlueprintFilterDefs=suggested;
      if(!suggested.length||p.fallback_template){root.style.display="none";root.innerHTML="";return;}
      const active=p.filters||[];
      root.style.display="block";
      root.innerHTML=`<strong style="font-size:11px;">Recommended blueprint filters (${escHtml(mp.id||"blueprint")})</strong><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px;">${suggested.map((f,i)=>{
        const on=active.some(a=>String(a.table||"").toUpperCase()===f.table&&String(a.column||"").toUpperCase()===f.column&&String(a.parameter||"").toLowerCase()===f.parameter);
        return `<button type="button" data-bp-filter="${i}" class="${on?"primary-btn":""}" style="padding:3px 7px;font-size:10.5px;" onclick="toggleBlueprintFilter(${i})">${on?"✓ ":"+ "}${escHtml(f.label_en)} (<code>${escHtml(f.table)}.${escHtml(f.column)}</code>)</button>`;
      }).join("")}</div>`;
    }
    async function toggleBlueprintFilter(index){
      const f=(window._ragBlueprintFilterDefs||[])[index];if(!f||!ragCurrentPlan||ragCurrentPlan.fallback_template)return;
      pushRagUndo();ragPlanEdited=true;
      const cur=ragCurrentPlan.filters||[];
      const idx=cur.findIndex(a=>String(a.table||"").toUpperCase()===f.table&&String(a.column||"").toUpperCase()===f.column&&String(a.parameter||"").toLowerCase()===f.parameter);
      if(idx>=0){ragCurrentPlan.filters=cur.filter((_x,i)=>i!==idx);await applyRagPlanMutation("Removed blueprint filter "+f.label_en+".");}
      else{ragCurrentPlan.filters=cur.concat([{table:f.table,column:f.column,operator:f.operator,parameter:f.parameter,parameter_to:f.parameter_to||"",label_en:f.label_en,label_ar:f.label_ar,reason:"enabled from blueprint recommendations"}]);await applyRagPlanMutation("Enabled blueprint filter "+f.label_en+".");}
    }
    function renderRagChips(){
      const root=document.getElementById("ragPlanChips"),p=ragCurrentPlan||{},fallback=!!p.fallback_template;
      const labels={columns:"Columns",groups:"Groups",measures:"Measures",filters:"Filters"};
      root.innerHTML=Object.keys(labels).map(role=>{
        const values=p[role]||[];
        return `<div style="margin:5px 0;"><strong style="font-size:11px;">${labels[role]}</strong><div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:3px;">${values.length?values.map((x,i)=>`<span class="panel" style="padding:4px 6px;font-size:10.5px;max-width:100%;"><code>${escHtml(x.table||"")}.${escHtml(x.column||x.field||"")}</code> — ${escHtml(x.reason||"selected from catalog")} ${fallback?"":`<button type="button" class="danger-btn" title="Remove this choice" onclick="removeRagChip('${role}',${i})">×</button>`}</span>`).join(""):`<span class="muted" style="font-size:10px;">None selected</span>`}</div></div>`;
      }).join("");
    }
    function renderRagQuestions(){
      const root=document.getElementById("ragQuestions"),p=ragCurrentPlan||{},items=[];
      const hasGross=(p.warnings||[]).some(x=>/gross and net/i.test(x));
      if(hasGross){
        const options=ragRetrieved.filter(x=>/gross|net/i.test(String(x.column||""))).slice(0,4);
        items.push(`<div class="panel"><strong>Which amount should the report use?</strong><div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:4px;">${options.map(x=>{const i=ragRetrieved.indexOf(x);return `<button type="button" onclick="chooseRagMeasure(${i})">${escHtml(x.table)}.${escHtml(x.column)}</button>`;}).join("")}</div></div>`);
      }
      const unresolved=p.unresolved_terms||[];
      unresolved.slice(0,3).forEach(term=>{
        const options=(p.suggestions||[]).filter(x=>x.table&&x.column).slice(0,4);
        if(options.length)items.push(`<div class="panel"><strong>Which field did you mean by “${escHtml(term)}”?</strong><div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:4px;">${options.map(x=>{const i=ragRetrieved.findIndex(y=>y.table===x.table&&y.column===x.column);return i>=0?`<button type="button" onclick="chooseRagSuggestion(${i})">${escHtml(x.table)}.${escHtml(x.column)}</button>`:"";}).join("")}</div></div>`);
      });
      root.innerHTML=items.join("");
    }
    function pushRagUndo(){if(ragCurrentPlan)ragUndoStack.push(JSON.parse(JSON.stringify(ragCurrentPlan)));if(ragUndoStack.length>12)ragUndoStack.shift();document.getElementById("ragUndoBtn").disabled=!ragUndoStack.length;}
    async function refreshEditedRagPlan(editRequest=""){
      const payload=ragRequestPayload(ragCurrentPlan);if(editRequest)payload.editRequest=editRequest;
      const res=await fetch("/api/rag-plan",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
      const data=await res.json();if(data.error)throw new Error(data.error);renderRagPlan(data);return data;
    }
    async function removeRagChip(role,index){
      if(!ragCurrentPlan||ragCurrentPlan.fallback_template)return;pushRagUndo();ragPlanEdited=true;
      ragCurrentPlan[role]=(ragCurrentPlan[role]||[]).filter((_x,i)=>i!==index);
      await applyRagPlanMutation("Removed a "+role.slice(0,-1)+" choice.");
    }
    async function applyRagPlanMutation(message){
      try{const data=await refreshEditedRagPlan();const status=document.getElementById("ragStatus");if(status)status.textContent=message+(data.generationNote?" "+data.generationNote:"");}
      catch(e){showToast(e.message,"error");}
    }
    function renderRagAddResults(){
      const root=document.getElementById("ragAddResults");if(!root)return;
      if(ragCurrentPlan&&ragCurrentPlan.fallback_template){root.innerHTML="<span class='muted'>Load a schema export to edit the bundled template plan.</span>";return;}
      const q=(document.getElementById("ragAddSearch").value||"").trim().toLowerCase();
      if(!q){root.innerHTML="";return;}
      const rows=schemaRows.filter(x=>JSON.stringify(x).toLowerCase().includes(q)).slice(0,12);
      root.innerHTML=rows.map((x,i)=>`<button type="button" data-rag-add-index="${i}" onclick="addRagField(${i})">${escHtml(x.TABLE_NAME||x.table)}.${escHtml(x.COLUMN_NAME||x.column)} <span class="muted">${escHtml(x.COLUMN_COMMENTS||x.COLUMN_COMMENT||"")}</span></button>`).join("")||"<span class='muted'>No catalog fields match.</span>";
      window._ragAddRows=rows;
    }
    async function addRagField(index){
      if(!ragCurrentPlan)return;const row=(window._ragAddRows||[])[index];if(!row)return;pushRagUndo();ragPlanEdited=true;
      const table=String(row.TABLE_NAME||row.table||"").toUpperCase(),column=String(row.COLUMN_NAME||row.column||"").toUpperCase(),role=document.getElementById("ragAddRole").value;
      const record={table,column,field:column,score:1,reason:"added from catalog search",type:row.DATA_TYPE||row.TYPE||""};
      ragCurrentPlan[role]=ragCurrentPlan[role]||[];
      if(role==="groups"){record.label_en=row.COLUMN_COMMENTS||column;record.label_ar=row.COLUMN_COMMENTS_AR||"";}
      if(role==="measures"){record.aggregation="sum";record.alias="TOTAL_"+column;record.field=record.alias;}
      if(role==="filters"){const date=/DATE|_DT$/.test(column);record.operator=date?"BETWEEN":"=";record.parameter=date?"from_date":/DPCD|DEPT_ID/.test(column)?"dpcd":/DRCD|DOCTOR_ID/.test(column)?"drcd":"dpcd";if(date)record.parameter_to="to_date";record.label_en="Filter";record.label_ar="مرشح";}
      ragCurrentPlan[role].push(record);await applyRagPlanMutation("Added "+table+"."+column+".");
    }
    async function chooseRagMeasure(index){
      const x=ragRetrieved[index];if(!x||!ragCurrentPlan)return;pushRagUndo();ragPlanEdited=true;const alias="TOTAL_"+x.column;
      ragCurrentPlan.measures=[{table:x.table,column:x.column,aggregation:"sum",field:alias,alias,reason:"selected after amount clarification",score:x.score}];
      ragCurrentPlan.columns=(ragCurrentPlan.columns||[]).filter(c=>!/AMT|AMOUNT|REVENUE|INCOME|COST|FEE|PRICE|CHARGE/i.test(c.column||""));
      ragCurrentPlan.columns.push({table:x.table,column:x.column,field:x.column,header_en:x.column,header_ar:x.column_comment_ar||"",reason:"selected after amount clarification",score:x.score});
      await applyRagPlanMutation("Updated the selected amount field.");
    }
    async function chooseRagSuggestion(index){
      const x=ragRetrieved[index];if(!x||!ragCurrentPlan)return;pushRagUndo();ragPlanEdited=true;
      ragCurrentPlan.columns=ragCurrentPlan.columns||[];ragCurrentPlan.columns.push({table:x.table,column:x.column,field:x.column,header_en:x.column,header_ar:x.column_comment_ar||"",reason:"selected from clarification choices",score:x.score});
      ragCurrentPlan.unresolved_terms=[];await applyRagPlanMutation("Added "+x.table+"."+x.column+".");
    }
    async function applyRagFollowup(){
      const input=document.getElementById("ragChangeRequest"),request=input.value.trim();if(!request||!ragCurrentPlan)return;
      pushRagUndo();ragPlanEdited=true;try{const data=await refreshEditedRagPlan(request);document.getElementById("ragChangeStatus").textContent=(data.changes||[]).join(" ")||data.generationNote||"No plan changes applied.";input.value="";}
      catch(e){showToast(e.message,"error");}
    }
    async function undoRagPlan(){
      if(!ragUndoStack.length)return;ragCurrentPlan=ragUndoStack.pop();ragPlanEdited=true;document.getElementById("ragUndoBtn").disabled=!ragUndoStack.length;
      await applyRagPlanMutation("Restored the previous plan.");
    }
    function updateRagCreateButton(){
      const p=ragCurrentPlan||{},sql=(document.getElementById("ragSql")||{}).value||p.sql||"";
      const hasFields=(p.columns||[]).length+(p.groups||[]).length+(p.measures||[]).length>0;
      const fieldsValid=!!(p.fallback_template||(ragExpectedSqlFields.length&&ragSqlFieldsValid));
      const valid=/^\s*SELECT\b/i.test(sql)&&!/[\s\S]*;\s*\S/.test(sql)&&!ragLintHasErrors&&!ragLintPending&&fieldsValid;
      const button=document.getElementById("createRagReportBtn");if(button)button.disabled=!hasFields||!valid||round5ReadOnly;
    }
    function queueRagSqlLint(){
      clearTimeout(ragLintTimer);ragLintPending=true;updateRagCreateButton();ragLintTimer=setTimeout(async()=>{
        const sql=document.getElementById("ragSql").value;if(!sql.trim()){ragLintPending=false;ragLintHasErrors=true;document.getElementById("ragLintFindings").textContent="No SQL draft.";updateRagCreateButton();return;}
        try{const [lintRes,parseRes]=await Promise.all([fetch("/api/lint-sql",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({sql,groups:ragCurrentPlan&&ragCurrentPlan.groups||[]})}),fetch("/api/parse-sql",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({sql})})]);const data=await lintRes.json(),parsed=await parseRes.json(),findings=data.findings||[];ragLintHasErrors=findings.some(x=>x.severity==="error");const actual=(parsed.fields||[]).map(x=>String(x.name||x.field||"").toUpperCase());ragSqlFieldsValid=!parsed.error&&actual.length===ragExpectedSqlFields.length&&actual.every((x,i)=>x===ragExpectedSqlFields[i]);if(!ragCurrentPlan||ragCurrentPlan.fallback_template)ragSqlFieldsValid=true;const messages=findings.map(x=>`${x.severity}: ${x.message}`);if(!ragSqlFieldsValid)messages.push("SQL SELECT fields must match the reviewed plan in name and order.");document.getElementById("ragLintFindings").textContent=messages.join(" | ")||"No lint findings; SQL output fields match the plan.";}
        catch(e){ragLintHasErrors=true;ragSqlFieldsValid=false;document.getElementById("ragLintFindings").textContent="Lint request failed: "+e.message;}
        ragLintPending=false;updateRagCreateButton();
      },250);
    }
    async function createReportFromPlan(){
      if(!ragCurrentPlan)return;const sql=document.getElementById("ragSql").value.trim();ragCurrentPlan.sql=sql;
      const status=document.getElementById("ragStatus");if(status)status.textContent="Creating JRXML from the reviewed plan…";
      try{
        const payload=ragRequestPayload(ragCurrentPlan);payload.sql=sql;
        const res=await fetch("/api/rag-generate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
        const data=await res.json();if(data.error)throw new Error(data.error);
        if(!data.jrxml){const note=data.generationNote||"No report was created because the plan does not have usable SQL.";if(status)status.textContent=note;showToast(note,"warning");return;}
        if(data.generationNote)showToast(data.generationNote,"warning");
        currentConfig=data.config;hasActiveReport=true;
        loadedReports.push({fileName:(currentConfig.reportName||"hmis_rag_report_j")+".jrxml",sourceJrxml:"",config:JSON.parse(JSON.stringify(currentConfig)),jrxml:data.jrxml||"",jasperBase64:"",audit:data.audit||null,diff:null,retrieved:data.retrieved||[]});
        activeReportIndex=loadedReports.length-1;latestJrxml=data.jrxml||"";loadConfigToForm(currentConfig);renderChosenReportsList();{const _xo=document.getElementById("xmlOutput");if(_xo)_xo.textContent=latestJrxml;}renderAudit(data.audit);renderPreview();renderReportQueryAndParams();updateReportStatus(data.audit);
        if(status)status.textContent=`Created report with ${(data.config.fields||[]).length} declared fields.`;showToast(data.memoryMappingsSaved?`Created report; learned ${data.memoryMappingsSaved} catalog mapping(s).`:"Created a report from the reviewed plan","success");
      }catch(e){if(status)status.textContent=e.message;showToast(e.message,"error");}
    }
    async function parseSql() {
      const sql = document.getElementById("queryString").value.trim();
      if (!sql) {
        showToast("Enter an Oracle SQL query first", "warning");
        return;
      }
      const res = await fetch("/api/parse-sql", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql })
      });
      const parsed = await res.json();
      if (parsed.error) { document.getElementById("sqlStatus").textContent = parsed.error; return; }
      hasActiveReport = true;
      currentConfig = {
        ...currentConfig,
        ...parsed,
        isEmpty: false,
        reportName: currentConfig.reportName || "hmis_sql_report_j",
        titleEn: currentConfig.titleEn || "HMIS SQL Summary Report",
        titleAr: currentConfig.titleAr || "تقرير ملخص نظام إدارة المستشفيات",
        sortedByEn: (parsed.orderBy || []).join(" > "),
        sortedByAr: (parsed.orderBy || []).join(" > ")
      };
      if (activeReportIndex < 0) {
        loadedReports.push({
          fileName: currentConfig.reportName + ".jrxml",
          sourceJrxml: "",
          config: JSON.parse(JSON.stringify(currentConfig)),
          jrxml: "",
          audit: null,
          diff: null,
        });
        activeReportIndex = loadedReports.length - 1;
      } else {
        loadedReports[activeReportIndex].config = JSON.parse(JSON.stringify(currentConfig));
      }
      loadConfigToForm(currentConfig);
      renderChosenReportsList();
      await generateJrxml();
      showToast("Extracted SQL fields, parameters, filters & columns", "success");
    }

    async function inferSqlConfig() { await parseSql(); }

    async function applyParamsSheet(ev) {
      const file = ev.target.files[0];
      if (!file) return;
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (const b of bytes) binary += String.fromCharCode(b);
      const res = await fetch("/api/apply-params-sheet", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, content: btoa(binary), config: readConfigFromForm() })
      });
      const data = await res.json();
      if (data.error) { showToast(data.error, "error"); return; }
      currentConfig = data.config;
      loadConfigToForm(currentConfig);
      if (hasActiveReport) await generateJrxml();
      showToast(`Applied ${Object.keys(data.dictionary || {}).length} dictionary parameters (${data.encoding || "encoding unknown"})`, "success");
    }

    async function applySchemaSheet(ev) {
      const file = ev.target.files[0];
      if (!file) return;
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (const x of bytes) binary += String.fromCharCode(x);
      const r = await fetch("/api/parse-schema", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, content: btoa(binary) })
      });
      const d = await r.json();
      if (d.error) { showToast(d.error, "error"); return; }
      schemaRows = d.rows || [];
      schemaExplorerState.useLocalRows = true;
      schemaExplorerState.page = 1;
      schemaExplorerState.selectedTable = "";
      document.getElementById("schemaStatus").textContent = `${d.count} columns loaded (${d.encoding || "encoding unknown"})`;
      refreshFieldSuggestions();
      renderSchema();
      renderRagExamples();
      showToast(`Loaded ${d.count} TOAD schema columns (${d.encoding || "encoding unknown"})`, "success");
    }

    async function fixOrderBy() {
      const res = await fetch("/api/fix-order-by", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql: document.getElementById("queryString").value, groups: currentConfig.groups || [] })
      });
      const data = await res.json();
      if (data.sql) {
        document.getElementById("queryString").value = data.sql;
        currentConfig.queryString = data.sql;
        const msg = (data.changeNotes || []).join(" ") || "ORDER BY already matches group levels.";
        document.getElementById("sqlStatus").textContent = msg;
        showToast(msg, "info");
        if (hasActiveReport) await generateJrxml();
      }
    }

    async function lintSql() {
      const sql = document.getElementById("queryString").value;
      const res = await fetch("/api/lint-sql", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sql, groups: currentConfig.groups, fields: currentConfig.fields })
      });
      const data = await res.json();
      const box = document.getElementById("sqlStatus");
      box.innerHTML = (data.findings || []).map(f =>
        `<div style="padding:4px 7px;margin-top:4px;border-radius:5px;background:${f.severity === "warning" ? "#FEE2E2" : "#DBEAFE"}"><strong>${escHtml(f.severity.toUpperCase())}:</strong> ${escHtml(f.message)}</div>`
      ).join("") || '<span style="color:#059669;font-weight:600;">No SQL lint findings.</span>';
    }

    function markActiveAndSchedule() {
      hasActiveReport = true;
      currentConfig.isEmpty = false;
      syncToolbarState();
      clearTimeout(generateTimer);
      generateTimer = setTimeout(() => generateJrxml(), 250);
    }

    async function generateJrxml() {
      if (!hasActiveReport) return;
      const button=document.getElementById("generateBtn");
      activeGenerateRequests++;
      if(button){button.disabled=true;button.classList.add("busy");button.innerHTML='<span class="spinner" aria-hidden="true"></span> Generating…';}
      const sequence = ++generateSequence;
      try {
        const cfg = JSON.parse(JSON.stringify(readConfigFromForm()));
        const res = await fetch("/api/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...cfg, useFragments: false })
        });
        const data = await res.json();
        if (sequence !== generateSequence) return;
        if (!res.ok || data.error) { showToast(data.error || "Generation failed", "error"); return; }
        latestJrxml = data.jrxml;
        if (activeReportIndex >= 0 && loadedReports[activeReportIndex]) {
          loadedReports[activeReportIndex].config = JSON.parse(JSON.stringify(cfg));
          loadedReports[activeReportIndex].jrxml = latestJrxml;
          loadedReports[activeReportIndex].audit = data.audit;
          loadedReports[activeReportIndex].diff = data.diff || null;
          renderChosenReportsList();
        }
        const _xmlOut = document.getElementById("xmlOutput"); if (_xmlOut) _xmlOut.textContent = latestJrxml;
        renderAudit(data.audit);
        updateReportStatus(data.audit);
        renderDiff(data.diff);
        renderPreview();
        renderReportQueryAndParams();
      } catch(e) { showToast(e.message || "Generation failed", "error"); }
      finally {
        activeGenerateRequests=Math.max(0,activeGenerateRequests-1);
        if(!activeGenerateRequests){if(button){button.innerHTML="▶ Generate &amp; Audit";button.classList.remove("busy");}syncToolbarState();}
      }
    }

    function renderDiff(diff) {
      const summary = document.getElementById("diffSummary");
      const out = document.getElementById("diffOutput");
      if (!summary || !out) return;
      if (!diff) {
        summary.innerHTML = '<div class="audit-item">Choose an existing legacy .jrxml file in Section 1 to view Before/After parameter renames, resolved defects, and unified XML diff.</div>';
        out.textContent = "";
        return;
      }
      const renames = (diff.renamedParameters || []).map(([o, n]) => `${o} -> ${n}`).join(", ") || "None";
      const defects = diff.sourceDefects || {};
      const notes = (currentConfig.changeNotes || []).join(" | ") || "None";
      summary.innerHTML = `
        <div class="audit-item"><div><strong>Renamed Parameters</strong><div style="color:var(--muted);font-size:11px;">${escHtml(renames)}</div></div><span class="pass">NORMALIZED</span></div>
        <div class="audit-item"><div><strong>Legacy Defects Fixed</strong><div style="color:var(--muted);font-size:11px;">missingNoData=${Boolean(defects.missingNoData)}, nonDejaVuFonts=${Boolean(defects.nonDejaVuFonts)}, italicArabic=${Boolean(defects.italicArabic)}</div></div><span class="pass">SPEC v9</span></div>
        <div class="audit-item"><div><strong>Migration &amp; SQL Notes</strong><div style="color:var(--muted);font-size:11px;">${escHtml(notes)}</div></div><span class="pass">LOGGED</span></div>
      `;
      out.textContent = diff.unifiedDiff || "No differences.";
    }

    let round5LastFix = null;
    async function applyXmlFix(fixIds) {
      if (!latestJrxml) return;
      const r=await fetch("/api/fix",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({xml:latestJrxml,fixIds})});
      const d=await r.json(); if(!r.ok){showToast(d.error||"Fix failed","error");return;}
      const _ao = document.getElementById("auditOutput");
      round5LastFix={xml:latestJrxml,audit:_ao ? _ao.innerHTML : ""};
      latestJrxml=d.xml; const _xo=document.getElementById("xmlOutput"); if(_xo)_xo.textContent=latestJrxml; renderAudit(d.audit); renderDiff(d.structuralDiff); renderReportQueryAndParams(); showToast("Fixes applied: "+(d.applied||[]).join(", "),"success");
    }
    function revertLastFix(){if(!round5LastFix)return;latestJrxml=round5LastFix.xml;const _xo=document.getElementById("xmlOutput");if(_xo)_xo.textContent=latestJrxml;const _ao=document.getElementById("auditOutput");if(_ao)_ao.innerHTML=round5LastFix.audit;round5LastFix=null;renderReportQueryAndParams();showToast("Last fix reverted","info");}
    function renderAudit(audit) {
      const box = document.getElementById("auditOutput");
      if (!box || !audit) return;
      box.replaceChildren();
      const failedFixes=(audit.checks||[]).filter(c=>!c.passed&&c.fixAvailable).map(c=>c.fixAvailable===true?c.ruleId:c.fixAvailable).filter(Boolean);
      if(failedFixes.length){const all=document.createElement("button");all.className="primary-btn";all.textContent="Fix all";all.onclick=()=>applyXmlFix();box.appendChild(all);}
      if(round5LastFix){const revert=document.createElement("button");revert.textContent="Revert last fix";revert.style.marginLeft="6px";revert.onclick=revertLastFix;box.appendChild(revert);}
      for (const c of audit.checks || []) {
        const item = document.createElement("div");
        item.className = "audit-item";
        const body = document.createElement("div");
        const name = document.createElement("strong");
        name.textContent = c.name || "Check";
        const detail = document.createElement("div");
        detail.style.cssText = "color:#475569;font-size:11px;margin-top:2px;";
        detail.textContent = c.message || c.detail || "No additional explanation supplied.";
        const rule=document.createElement("div");
        rule.style.cssText="color:#64748B;font-size:10px;margin-top:3px;";
        rule.textContent="Rule: "+(c.ruleId||"Unspecified");
        body.append(name, detail, rule);
        const status = document.createElement("span");
        const warning = !c.passed && String(c.severity||"").toLowerCase()==="warning";
        status.className = c.passed ? "pass" : (warning ? "warn" : "fail");
        status.textContent = c.passed ? "PASS" : (warning ? "WARNING" : "ERROR");
        item.append(body, status);
        if(!c.passed && c.fixAvailable){const b=document.createElement("button");b.textContent="Fix";b.style.marginLeft="8px";b.onclick=()=>applyXmlFix([c.fixAvailable===true?c.ruleId:c.fixAvailable]);item.appendChild(b);}
        box.appendChild(item);
      }
    }

    function renderPreview() {
      if (!hasActiveReport) {
        renderEmptyWorkspace();
        return;
      }
      const cfg = readConfigFromForm();
      const mode = document.getElementById("previewMode").value;
      const zoomChoice = document.getElementById("previewZoom")?.value || "1";
      const baseWidth = cfg.orientation === "Landscape" ? 842 : 595;
      const zoom = zoomChoice === "fit" ? Math.max(0.3,Math.min(1.15,(document.getElementById("tab-preview").clientWidth-52)/baseWidth)) : Number(zoomChoice);
      const isAr = mode.endsWith("A");
      const isNoData = mode.startsWith("NODATA");
      const sheet = document.getElementById("previewCanvas");
      sheet.className = "sheet" + (cfg.orientation === "Landscape" ? " landscape" : "");
      sheet.style.transform = `scale(${zoom})`;

      const align = isAr ? "right" : "left";
      const title = isAr ? (cfg.titleAr || "تقرير نظام إدارة المستشفيات") : (cfg.titleEn || "HMIS Summary Report");
      const hospName = isAr ? "المستشفى الرئيسي" : "Main Hospital";
      const printedAt = isAr ? "تاريخ الطباعة: 12/12/2026 21:22" : "Printed at: 12/12/2026 21:22";
      const printedBy = isAr ? "طبع بواسطة: System User" : "Printed by: System User";

      if (isNoData) {
        sheet.innerHTML = `
          <div style="border:0.8px dashed #CBD5E1;padding:8px 10px;color:#6B7280;font-size:9pt;text-align:${align};font-style:${isAr ? "normal" : "italic"};">
            ${isAr ? "عفواً، لا توجد بيانات مطابقة لشروط البحث." : "No data found matching your search criteria."}
          </div>`;
        return;
      }

      const filters = cfg.filters || [];
      const fRows = [];
      for (let i = 0; i < filters.length; i += 3) fRows.push(filters.slice(i, i + 3));
      const filterRowsHtml = fRows.map(pairRow => {
        const chunks = pairRow.map(p => {
          const lbl = escHtml(isAr ? (p.labelAr || p.labelEn) : (p.labelEn || "Filter"));
          const rawExpr = isAr ? (p.exprAr || "") : (p.exprEn || "");
          const sampleVal = rawExpr.includes("dd/MM/yyyy") ? "01/01/2026" : (p.parameter === "hscd" ? hospName : (isAr ? "الكل" : "All"));
          return `<strong style="color:#6B7280;">${lbl}:</strong> ${escHtml(sampleVal)}`;
        });
        return `<div style="margin-bottom:4px;">${chunks.join(" &emsp;&emsp;&ensp; ")}</div>`;
      }).join("");

      const cols = cfg.columns || [];
      const groups = cfg.groups || [];
      const g1 = groups[0];
      const g2 = groups[1];
      const g3 = groups[2];
      const sampleValue = (c, row) => {
        if (c.isRowNum) return String(row);
        if (c.format === "money") return row === 1 ? "850.00" : "450.00";
        if (c.format === "number") return String(row * 3);
        if (c.format === "date" || c.format === "datetime") return "12/12/2026";
        return `${c.headerEn || c.field || "Value"} ${row}`;
      };

      const thHtml = cols.map(c => `<th style="padding:4px;font-size:8pt;color:#6B7280;border-bottom:0.8px solid #CBD5E1;text-align:center;">${escHtml(isAr ? (c.headerAr || c.headerEn) : c.headerEn)}</th>`).join("");
      const sampleRows = cfg.rowRenderMode === "innermost_group_footer" ? [1] : [1, 2];
      const trHtml = sampleRows.map((row, idx) => `
        <tr style="background:${idx % 2 === 1 ? "#F1F5F9" : "#FFFFFF"};">
          ${cols.map(c => `<td style="padding:3px 4px;font-size:8.5pt;color:${c.isRowNum ? "#6B7280" : "#111827"};border-bottom:0.5px solid #CBD5E1;text-align:center;">${escHtml(sampleValue(c, row))}</td>`).join("")}
        </tr>
      `).join("");

      const firstNumIdx = cols.findIndex(c => c.isNumeric || c.format === "money" || c.format === "number");
      let subRowHtml = "";
      if (cols.length > 0) {
        if (firstNumIdx > 0) {
          const tailCells = cols.slice(firstNumIdx).map(c => {
            const isNum = c.isNumeric || c.format === "money" || c.format === "number";
            return `<td style="text-align:center;">${isNum ? (c.format === "money" ? "1,300.00" : "6") : ""}</td>`;
          }).join("");
          subRowHtml = `<tr style="background:#E5E7EB;font-weight:700;font-size:8.5pt;"><td colspan="${firstNumIdx}" style="padding:3px 8px;text-align:${align};">${isAr ? "الإجمالي الفرعي:" : "Subtotal:"}</td>${tailCells}</tr>`;
        } else {
          subRowHtml = `<tr style="background:#E5E7EB;font-weight:700;font-size:8.5pt;"><td colspan="${cols.length}" style="padding:3px 8px;text-align:${align};">${isAr ? "الإجمالي الفرعي:" : "Subtotal:"}</td></tr>`;
        }
      }

      const numericCols = cols.filter(c => c.isNumeric || c.format === "money" || c.format === "number");
      const kpiCards = [
        ...groups.map(g => ({ en: g.kpiLabelEn || `Total ${g.labelEn || "Groups"}`, ar: g.kpiLabelAr || `إجمالي ${g.labelAr || "المجموعات"}`, value: "4" })),
        { en: "Total Records", ar: "إجمالي السجلات", value: "128" },
        ...numericCols.map(c => ({ en: `Total ${c.headerEn || c.field}`, ar: `إجمالي ${c.headerAr || c.field}`, value: c.format === "money" ? "64,250.00" : "384" }))
      ];
      const kpiHtml = kpiCards.map(card => `<div class="preview-kpi-card" style="border:0.8px solid #CBD5E1;"><div class="preview-kpi-value">${card.value}</div><div class="preview-kpi-label" style="text-align:${align};">${escHtml(isAr ? card.ar : card.en)}</div></div>`).join("");

      const tableBlock = cols.length ? `
        <table style="width:100%;border-collapse:collapse;margin-top:4px;">
          <thead><tr>${thHtml}</tr></thead>
          <tbody>${trHtml}${groups.length ? subRowHtml : ""}</tbody>
        </table>` : "";

      sheet.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:flex-start;min-height:98px;">
          <div style="flex:1;padding-right:10px;text-align:${align};">
            <div style="font-size:18pt;font-weight:700;color:#0F6E7A;line-height:1.2;">${escHtml(title)}</div>
            <div style="font-size:8pt;color:#6B7280;margin-top:4px;">${printedAt}</div>
            ${cfg.showPrintedBy ? `<div style="font-size:8pt;color:#6B7280;margin-top:2px;">${printedBy}</div>` : ""}
          </div>
          ${cfg.showLogo ? `
          <div style="width:90px;text-align:center;">
            <div style="width:90px;height:80px;border:1px solid #CBD5E1;background:#F1F5F9;display:flex;align-items:center;justify-content:center;font-size:9px;color:#0F6E7A;font-weight:700;">QRLOGO.png</div>
            <div style="width:90px;height:16px;margin-top:2px;font-size:8.5pt;font-weight:700;color:#111827;display:flex;align-items:center;justify-content:center;">${hospName}</div>
          </div>` : ""}
        </div>
        <div style="height:2.5px;background:#0F6E7A;margin-top:4px;"></div>
        <div style="font-size:10.5pt;font-weight:700;color:#0F6E7A;margin-top:8px;text-align:${align};">${isAr ? "الملخص" : "Summary"}</div>
        <div style="background:#E5E7EB;padding:6px 10px;margin-top:4px;font-size:8.5pt;text-align:${align};">
          ${filterRowsHtml}
          <div><strong style="color:#6B7280;">${isAr ? "الترتيب حسب:" : "Sorted by:"}</strong> ${escHtml(isAr ? (cfg.sortedByAr || "الترتيب الافتراضي") : (cfg.sortedByEn || "Default Order"))}</div>
        </div>
        <div class="preview-kpi-grid" style="grid-template-columns:repeat(${Math.max(1, Math.min(5, kpiCards.length))},minmax(0,1fr));gap:8px;margin-top:14px;">${kpiHtml}</div>

        ${g1 ? `
        <div style="background:#0F6E7A;color:#FFFFFF;height:22px;padding:0 10px;margin-top:14px;display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:10pt;">
          <span>${escHtml(`${isAr ? g1.labelAr : g1.labelEn}: [01]`)}</span>
          <span style="font-size:8.5pt;">${escHtml(isAr ? `2 ${g1.countNounAr || "سجل"}` : `2 ${g1.countNounEn || "records"}`)}</span>
        </div>` : ""}

        ${g2 ? `
        <div style="margin-left:14px;border-left:3px solid #0F6E7A;padding-left:0;margin-top:6px;">
          <div style="background:#CFE8EB;color:#111827;height:20px;padding:0 10px;display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:9.5pt;">
            <span>${escHtml(`${isAr ? g2.labelAr : g2.labelEn}: [105]`)}</span>
            <span style="font-size:8.5pt;color:#0F6E7A;">${escHtml(isAr ? `2 ${g2.countNounAr || "سجل"}` : `2 ${g2.countNounEn || "records"}`)}</span>
          </div>
          ${g3 ? `
          <div style="margin-left:14px;margin-top:5px;">
            <div style="background:#E5E7EB;color:#111827;height:18px;padding:0 10px;display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:9pt;">
              <span>${escHtml(`${isAr ? g3.labelAr : g3.labelEn}: [A1]`)}</span>
              <span style="font-size:8.5pt;color:#0F6E7A;">${escHtml(isAr ? `2 ${g3.countNounAr || "سجل"}` : `2 ${g3.countNounEn || "records"}`)}</span>
            </div>
            ${tableBlock}
          </div>` : tableBlock}
        </div>` : tableBlock}

        <div style="background:#0F6E7A;color:#FFFFFF;height:26px;padding:0 12px;margin-top:12px;display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:11pt;">
          <span>${isAr ? "الإجمالي العام" : "Grand Total"}</span>
          <span>${numericCols.length ? "64,250.00" : "128"}</span>
        </div>

        <div style="border-top:0.6px solid #CBD5E1;margin-top:18px;padding-top:4px;display:flex;justify-content:space-between;font-size:8pt;color:#6B7280;">
          <span style="font-style:italic;">DMS - HMIS</span>
          <span>${isAr ? "صفحة 1 من 4" : "Page 1 of 4"}</span>
        </div>
      `;
    }

    window.addEventListener("resize",()=>{if(document.getElementById("previewZoom")?.value==="fit")renderPreview();});

    function switchTab(name) {
      document.querySelectorAll(".tab").forEach(t => {const active=t.dataset.tab===name;t.classList.toggle("active",active);t.setAttribute("aria-selected",String(active));t.tabIndex=active?0:-1;});
      document.querySelectorAll(".tab-content").forEach(c => c.classList.toggle("active", c.id === "tab-" + name));
      if (name === "query") renderReportQueryAndParams();
    }

    function renderReportQueryAndParams() {
      const sqlOut = document.getElementById("reportQuerySqlOutput");
      const metaEl = document.getElementById("reportQueryMeta");
      const paramsOut = document.getElementById("reportParamsTableOutput");
      const countEl = document.getElementById("reportParamsCount");
      if (!sqlOut || !paramsOut) return;
      if (!hasActiveReport) {
        sqlOut.textContent = "No report loaded. Choose a .jrxml file or load a sample report to inspect its SQL query and parameters.";
        if (metaEl) metaEl.textContent = "";
        if (countEl) countEl.textContent = "0 parameters";
        paramsOut.innerHTML = '<div class="muted" style="padding:8px;">No report loaded.</div>';
        return;
      }
      let sqlText = String((document.getElementById("queryString") && document.getElementById("queryString").value) || (currentConfig && currentConfig.queryString) || "").trim();
      if (!sqlText && latestJrxml) {
        const qm = latestJrxml.match(/<queryString[^>]*>([\s\S]*?)<\/queryString>/i);
        if (qm) sqlText = qm[1].replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1").trim();
      }
      sqlOut.textContent = sqlText || "-- This report has no SQL <queryString> defined.";
      if (metaEl) {
        const lines = sqlText ? sqlText.split(/\r?\n/).length : 0;
        metaEl.textContent = sqlText ? `${lines} line(s) · ${sqlText.length} chars` : "No SQL query";
      }
      const usedInSql = new Set();
      const re = /\$P!?\{([A-Za-z_][A-Za-z0-9_]*)\}/g;
      let m;
      while ((m = re.exec(sqlText)) !== null) usedInSql.add(m[1]);
      const byName = new Map();
      (Array.isArray(currentConfig && currentConfig.parameters) ? currentConfig.parameters : []).forEach(p => {
        if (!p || !p.name) return;
        byName.set(String(p.name), {
          name: String(p.name),
          cls: String(p.class || p.type || "java.lang.String"),
          label: [p.labelEn, p.labelAr, p.description].filter(Boolean).join(" / "),
          defaultVal: p.default !== undefined && p.default !== null ? String(p.default) : (p.defaultValue !== undefined && p.defaultValue !== null ? String(p.defaultValue) : ""),
          usedInSql: usedInSql.has(String(p.name)),
        });
      });
      _extractSqlParamsWithMeta(latestJrxml || "").forEach(({ name, cls }) => {
        if (!byName.has(name)) {
          byName.set(name, { name, cls: cls || "java.lang.String", label: "", defaultVal: "", usedInSql: usedInSql.has(name) });
        }
      });
      usedInSql.forEach(name => {
        if (!byName.has(name)) {
          byName.set(name, { name, cls: "java.lang.String", label: "", defaultVal: "", usedInSql: true });
        }
      });
      const rows = Array.from(byName.values());
      if (countEl) countEl.textContent = `${rows.length} parameter${rows.length === 1 ? "" : "s"}`;
      if (!rows.length) {
        paramsOut.innerHTML = '<div class="muted" style="padding:8px;">This report declares no parameters.</div>';
        return;
      }
      paramsOut.innerHTML = `<table><thead><tr><th>Parameter</th><th>Java Type</th><th>Label / Description</th><th>Default</th><th>In SQL</th></tr></thead><tbody>${rows.map(r => `<tr><td><code>$P{${escHtml(r.name)}}</code></td><td><code>${escHtml(r.cls)}</code></td><td>${escHtml(r.label || "—")}</td><td><code>${escHtml(r.defaultVal || "All data")}</code></td><td>${r.usedInSql ? '<span class="pass">Yes</span>' : '<span class="muted">No</span>'}</td></tr>`).join("")}</tbody></table>`;
    }

    function copyReportQuerySql() {
      const sqlOut = document.getElementById("reportQuerySqlOutput");
      const sqlEd = document.getElementById("reportQuerySqlEditor");
      const text = (sqlEd && sqlEd.style.display !== "none" ? sqlEd.value : (sqlOut ? sqlOut.textContent : "")).trim();
      if (!text || !hasActiveReport) { showToast("No SQL query to copy", "info"); return; }
      navigator.clipboard.writeText(text);
      showToast("SQL query copied to clipboard", "success");
    }

    function toggleEditReportQuerySql(forceEdit) {
      const sqlOut = document.getElementById("reportQuerySqlOutput");
      const sqlEd = document.getElementById("reportQuerySqlEditor");
      const toggleBtn = document.getElementById("toggleEditSqlBtn");
      const fmtBtn = document.getElementById("formatSqlBtn");
      const applyBtn = document.getElementById("applySqlBtn");
      if (!sqlOut || !sqlEd) return;
      if (!hasActiveReport) { showToast("Load a report first to edit its SQL", "info"); return; }
      const editing = typeof forceEdit === "boolean" ? forceEdit : (sqlEd.style.display === "none");
      if (editing) {
        sqlEd.value = sqlOut.textContent.startsWith("-- This report has no SQL") ? "" : sqlOut.textContent;
        sqlOut.style.display = "none";
        sqlEd.style.display = "block";
        if (toggleBtn) toggleBtn.textContent = "Cancel Edit";
        if (fmtBtn) fmtBtn.style.display = "inline-block";
        if (applyBtn) applyBtn.style.display = "inline-block";
        sqlEd.focus();
      } else {
        sqlEd.style.display = "none";
        sqlOut.style.display = "block";
        if (toggleBtn) toggleBtn.textContent = "Edit SQL";
        if (fmtBtn) fmtBtn.style.display = "none";
        if (applyBtn) applyBtn.style.display = "none";
      }
    }

    function formatReportQuerySql() {
      const sqlEd = document.getElementById("reportQuerySqlEditor");
      if (!sqlEd) return;
      let s = String(sqlEd.value || "").replace(/\r\n/g, "\n").trim();
      if (!s) return;
      s = s.replace(/[ \t]+/g, " ");
      const clauses = ["SELECT", "FROM", "LEFT OUTER JOIN", "RIGHT OUTER JOIN", "INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "JOIN", "WHERE", "GROUP BY", "HAVING", "ORDER BY", "UNION ALL", "UNION"];
      clauses.forEach(cl => {
        const re = new RegExp("\\s+(" + cl.replace(/ /g, "\\s+") + ")\\b", "gi");
        s = s.replace(re, "\n" + cl);
      });
      s = s.replace(/\s+(AND|OR)\s+/gi, (m, kw) => "\n  " + kw.toUpperCase() + " ");
      sqlEd.value = s.trim();
      showToast("SQL formatted", "success");
    }

    async function applyEditedReportQuerySql() {
      const sqlEd = document.getElementById("reportQuerySqlEditor");
      if (!sqlEd || !hasActiveReport) return;
      const updated = sqlEd.value.trim();
      const qInput = document.getElementById("queryString");
      if (qInput) qInput.value = updated;
      if (currentConfig) currentConfig.queryString = updated;
      toggleEditReportQuerySql(false);
      await parseSql();
      markActiveAndSchedule();
      renderReportQueryAndParams();
      showToast("SQL updated and parameters synced", "success");
    }

    async function testCurrentQueryTopRows() {
      if (!hasActiveReport) { showToast("Load a report first", "info"); return; }
      const sqlOut = document.getElementById("reportQuerySqlOutput");
      const sqlEd = document.getElementById("reportQuerySqlEditor");
      const sqlText = (sqlEd && sqlEd.style.display !== "none" ? sqlEd.value : (sqlOut ? sqlOut.textContent : "")).trim();
      if (!sqlText || sqlText.startsWith("-- This report has no SQL")) { showToast("No SQL query to test", "warning"); return; }
      const wrap = document.getElementById("reportQueryTestWrap");
      const statusEl = document.getElementById("reportQueryTestStatus");
      const outEl = document.getElementById("reportQueryTestOutput");
      if (wrap) wrap.style.display = "block";
      if (statusEl) statusEl.textContent = "Running top 25 rows against Oracle…";
      if (outEl) outEl.innerHTML = '<div class="muted" style="padding:8px;">Executing read-only query…</div>';
      try {
        const payload = typeof dbPayload === "function" ? dbPayload() : {};
        payload.sql = sqlText;
        payload.rowLimit = 25;
        const res = await fetch("/api/db/query", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          if (statusEl) statusEl.textContent = "Query failed";
          if (outEl) outEl.innerHTML = `<div class="audit-item fail" style="margin:6px;">${escHtml(data.error || "Database query failed")}</div>`;
          return;
        }
        const cols = data.columns || [];
        const rows = data.rows || [];
        if (statusEl) statusEl.textContent = `${rows.length} row(s) returned · ${cols.length} column(s)`;
        if (!rows.length) {
          if (outEl) outEl.innerHTML = '<div class="muted" style="padding:8px;">Query executed successfully and returned 0 rows.</div>';
          return;
        }
        if (outEl) {
          outEl.innerHTML = `<table class="data-table"><thead><tr>${cols.map(c => `<th>${escHtml(c)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${cols.map(c => `<td>${escHtml(r[c] == null ? "" : String(r[c]))}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
        }
      } catch (e) {
        if (statusEl) statusEl.textContent = "Error";
        if (outEl) outEl.innerHTML = `<div class="audit-item fail" style="margin:6px;">${escHtml(e.message || "Request failed")}</div>`;
      }
    }

    function openCurrentQueryInOracleData() {
      const sqlOut = document.getElementById("reportQuerySqlOutput");
      const sqlEd = document.getElementById("reportQuerySqlEditor");
      const text = (sqlEd && sqlEd.style.display !== "none" ? sqlEd.value : (sqlOut ? sqlOut.textContent : "")).trim();
      const dbSql = document.getElementById("dbSql") || document.getElementById("dbSqlQuery");
      if (dbSql && text && hasActiveReport) dbSql.value = text;
      openUtilityPanel("db");
    }

    let localReportsCatalog = [];
    async function loadLocalReportsList() {
      const countEl = document.getElementById("localReportsCount");
      const listEl = document.getElementById("localReportsList");
      const folderSel = document.getElementById("localReportFolderFilter");
      if (!listEl) return;
      try {
        const res = await fetch("/api/local-reports");
        const data = await res.json();
        localReportsCatalog = Array.isArray(data.reports) ? data.reports : [];
        if (countEl) countEl.textContent = `${localReportsCatalog.length} report(s)`;
        if (folderSel) {
          const folders = Array.from(new Set(localReportsCatalog.map(r => r.folder || "(root)"))).sort();
          folderSel.innerHTML = '<option value="">All folders</option>' + folders.map(f => `<option value="${escHtml(f)}">${escHtml(f)}</option>`).join("");
        }
        renderLocalReportsList();
      } catch (e) {
        if (countEl) countEl.textContent = "Unavailable";
      }
    }

    function renderLocalReportsList() {
      const listEl = document.getElementById("localReportsList");
      if (!listEl) return;
      const q = String(document.getElementById("localReportSearch")?.value || "").trim().toLowerCase();
      const folder = String(document.getElementById("localReportFolderFilter")?.value || "");
      const filtered = localReportsCatalog.filter(r => {
        if (folder && (r.folder || "(root)") !== folder) return false;
        if (q && !(r.name.toLowerCase().includes(q) || r.path.toLowerCase().includes(q))) return false;
        return true;
      });
      if (!filtered.length) {
        listEl.innerHTML = '<div class="muted" style="font-size:11px;padding:4px;">No matching local reports.</div>';
        return;
      }
      listEl.innerHTML = filtered.map(r => `<button type="button" data-local-report="${escHtml(r.path)}" onclick="openLocalReport(this.dataset.localReport)" style="display:flex;justify-content:space-between;align-items:center;gap:6px;text-align:left;padding:4px 7px;background:#fff;border:1px solid var(--line);border-radius:6px;cursor:pointer;"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600;color:var(--ink);">${escHtml(r.name)}</span><span class="muted" style="font-size:10px;flex-shrink:0;">${escHtml(r.folder)}</span></button>`).join("");
    }

    async function openLocalReport(relPath) {
      if (!relPath) return;
      try {
        const res = await fetch("/api/local-reports/load", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ path: relPath }),
        });
        const parsed = await res.json();
        if (!res.ok || parsed.error) { showToast(parsed.error || "Could not load report", "error"); return; }
        const existingIdx = loadedReports.findIndex(r => r.localPath === parsed.localPath);
        if (existingIdx >= 0) {
          selectLoadedReport(existingIdx);
          showToast(`Switched to ${parsed.fileName}`, "info");
          return;
        }
        loadedReports.push({
          fileName: parsed.fileName || relPath.split("/").pop(),
          localPath: parsed.localPath || relPath,
          sourceDir: parsed.sourceDir || "",
          sourceJrxml: parsed.sourceXml || "",
          config: parsed.config || {},
          jrxml: parsed.sourceXml || "",
          audit: null,
          diff: null,
        });
        renderChosenReportsList();
        selectLoadedReport(loadedReports.length - 1);
        showToast(`Loaded ${parsed.fileName}`, "success");
      } catch (e) {
        showToast(e.message || "Failed to load local report", "error");
      }
    }

    function copyXml() {
      if (!latestJrxml) return;
      navigator.clipboard.writeText(latestJrxml);
      showToast("JRXML copied to clipboard!", "success");
    }

    function downloadJrxml() {
      if (!latestJrxml) return;
      const name = (document.getElementById("reportName").value.trim() || "report_j");
      const filename = name.endsWith(".jrxml") ? name : name + ".jrxml";
      const blob = new Blob([latestJrxml], { type: "application/xml;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      a.click();
    }

    async function downloadAllZip() {
      if (!loadedReports.length) return;
      if (activeReportIndex >= 0 && loadedReports[activeReportIndex]) {
        loadedReports[activeReportIndex].jrxml = latestJrxml;
      }
      const files = loadedReports
        .filter(r => r.jrxml)
        .map(r => {
          const base = (r.config.reportName || r.fileName || "report_j").replace(/\.jrxml$/i, "");
          const items = [{ filename: (base.endsWith("_j") ? base : base + "_j") + ".jrxml", content: r.jrxml }];
          if (r.jasperBase64) items.push({ filename: base + ".jasper", contentBase64: r.jasperBase64, binary: true });
          return items;
        }).flat();
      const res = await fetch("/api/bundle-zip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files })
      });
      const data = await res.json();
      if (!data.zipBase64) return;
      const bin = atob(data.zipBase64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const blob = new Blob([bytes], { type: "application/zip" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "hmis_spec_v9_reports.zip";
      a.click();
    }

    async function loadBuiltinCatalog() {
      try {
        schemaExplorerState.useLocalRows = false;
        schemaExplorerState.page = 1;
        await renderSchema();
        renderRagExamples();
      } catch (e) {}
    }

    function routeDroppedFiles(files){
      if(round5ReadOnly){showToast("File import is disabled in read-only mode","warning");return;}
      const groups={jrxml:[],jasper:[],sheets:[]};
      Array.from(files||[]).forEach(file=>{const ext=(file.name.split(".").pop()||"").toLowerCase();if(["jrxml","xml"].includes(ext))groups.jrxml.push(file);else if(ext==="jasper")groups.jasper.push(file);else if(["csv","xlsx"].includes(ext))groups.sheets.push(file);else showToast(`${file.name}: unsupported file type`,"warning");});
      if(groups.jrxml.length)handleFileUpload({target:{files:groups.jrxml}});
      if(groups.jasper.length)handleJasperUpload({target:{files:groups.jasper,value:""}});
      if(groups.sheets.length){pendingAmbiguousDrops=groups.sheets;const banner=document.getElementById("dropChoiceBanner");banner.innerHTML=`<strong>Choose how to import ${groups.sheets.length} spreadsheet file${groups.sheets.length===1?"":"s"}</strong><p style="margin:6px 0 10px;color:var(--muted);">These files could be a parameter sheet or a schema export.</p><button type="button" onclick="chooseDroppedSpreadsheet('params')">Parameter sheet</button> <button type="button" onclick="chooseDroppedSpreadsheet('schema')">Schema export</button> <button type="button" onclick="dismissDroppedSpreadsheet()">Cancel</button>`;banner.hidden=false;}
    }
    function chooseDroppedSpreadsheet(kind){const files=pendingAmbiguousDrops;pendingAmbiguousDrops=[];document.getElementById("dropChoiceBanner").hidden=true;const input=document.getElementById(kind==="params"?"paramsSheet":"schemaSheet");if(kind==="params")applyParamsSheet({target:{files}});else applySchemaSheet({target:{files}});if(input)input.value="";}
    function dismissDroppedSpreadsheet(){pendingAmbiguousDrops=[];document.getElementById("dropChoiceBanner").hidden=true;}
    ["dragenter","dragover"].forEach(type=>window.addEventListener(type,e=>{e.preventDefault();}));
    window.addEventListener("drop",e=>{e.preventDefault();routeDroppedFiles(e.dataTransfer&&e.dataTransfer.files);});

    loadConfigToForm(currentConfig);
    loadBuiltinCatalog();
    loadRuntimeStatus();
    renderEmptyWorkspace();
    workflowDataTags();
    const round5UndoStacks={}; const round5RedoStacks={}; let round5HistoryLimit=100; let round5ExcelJrxml="";
    async function round5Fetch(url, method="GET", payload=null){const r=await fetch(url,{method,headers:payload?{"Content-Type":"application/json"}:{},body:payload?JSON.stringify(payload):undefined});const d=await r.json();if(!r.ok)throw new Error(d.error||"Request failed");return d;}
    let glossaryRows=[], savedGlossaryRows=[], dictionaryRows=[], savedDictionaryRows={}, dictionaryUsedBy={}, glossarySort="en", dictSort="name";
    function renderChartsTable(){const ct=document.getElementById("chartsTable");if(!ct)return;const rows=currentConfig.charts||[];ct.innerHTML=rows.map((c,i)=>`<div class="v-card"><div class="row"><select disabled title="Not available yet" onchange="updateChart(${i},'type',this.value)"><option value="bar" ${c.type!=='pie'?'selected':''}>Bar</option><option value="pie" ${c.type==='pie'?'selected':''}>Pie (unsupported)</option></select><input disabled title="Not available yet" placeholder="Category field" value="${escHtml(c.categoryField||'')}" onchange="updateChart(${i},'categoryField',this.value)"><input disabled title="Not available yet" placeholder="Value field" value="${escHtml(c.valueField||'')}" onchange="updateChart(${i},'valueField',this.value)"><input disabled title="Not available yet" placeholder="Title" value="${escHtml(c.title||'')}" onchange="updateChart(${i},'title',this.value)"><input disabled title="Not available yet" type="number" min="1" max="100" value="${Number(c.maxItems)||8}" onchange="updateChart(${i},'maxItems',Number(this.value)||8)"><button disabled title="Not available yet" onclick="removeChartRow(${i})">Delete</button></div></div>`).join("");const ce=document.getElementById("chartsEditor");if(ce)ce.value=JSON.stringify(rows,null,2);const cn=document.getElementById("chartNotice");if(cn)cn.textContent=rows.length?"Saved chart settings are retained but ignored. Not available yet.":"Chart options are not available yet.";}
    function updateChart(i,k,v){currentConfig.charts[i][k]=v;renderChartsTable();markActiveAndSchedule();}
    function addChartRow(){currentConfig.charts=currentConfig.charts||[];currentConfig.charts.push({type:"bar",categoryField:"",valueField:"",title:"",maxItems:8});renderChartsTable();markActiveAndSchedule();}
    function removeChartRow(i){currentConfig.charts.splice(i,1);renderChartsTable();markActiveAndSchedule();}
    function glossaryIsDirty(){return JSON.stringify(glossaryRows)!==JSON.stringify(savedGlossaryRows);}
    function dictionaryIsDirty(){const savedRows=Object.entries(savedDictionaryRows).map(([name,value])=>({name,...value}));return JSON.stringify(dictionaryRows)!==JSON.stringify(savedRows);}
    function updateDictionarySaveState(){const gd=glossaryIsDirty(),dd=dictionaryIsDirty();document.getElementById("glossaryDirty").textContent=gd?"Unsaved changes":"Saved";document.getElementById("dictDirty").textContent=dd?"Unsaved changes":"Saved";document.getElementById("saveGlossaryBtn").disabled=!gd||round5ReadOnly;document.getElementById("discardGlossaryBtn").disabled=!gd||round5ReadOnly;document.getElementById("saveDictionaryBtn").disabled=!dd||round5ReadOnly;document.getElementById("discardDictionaryBtn").disabled=!dd||round5ReadOnly;}
    function renderGlossaryTable(){const q=(document.getElementById("glossarySearch").value||"").toLowerCase();const rows=glossaryRows.map((r,i)=>({r,i})).filter(x=>(x.r.en+" "+x.r.ar).toLowerCase().includes(q)).sort((a,b)=>String(a.r[glossarySort]||"").localeCompare(String(b.r[glossarySort]||"")));const dup=new Set(),seen=new Set();glossaryRows.forEach(r=>{const k=String(r.en||"").trim().toLowerCase();if(k&&seen.has(k))dup.add(k);seen.add(k);});const box=document.getElementById("glossaryTable");box.innerHTML=rows.length?'<div class="data-table-wrap"><table class="data-table"><thead><tr><th><button type="button" class="table-sort" data-glossary-sort="en">English term</button></th><th dir="rtl"><button type="button" class="table-sort" data-glossary-sort="ar">المصطلح العربي</button></th><th>Source</th><th>Actions</th></tr></thead><tbody>'+rows.map(({r,i})=>`<tr><td><input aria-label="English term" value="${escHtml(r.en||"")}" style="${dup.has(String(r.en||"").toLowerCase())?"background:#FECACA":""}" onchange="editGlossary(${i},'en',this.value)"></td><td dir="rtl"><input aria-label="Arabic term" dir="rtl" value="${escHtml(r.ar||"")}" onchange="editGlossary(${i},'ar',this.value)"></td><td>${escHtml(r.source||"user")}</td><td><button type="button" aria-label="Delete glossary term ${escHtml(r.en||i+1)}" onclick="deleteGlossaryRow(${i})">Delete</button></td></tr>`).join("")+'</tbody></table></div>':'<div class="table-empty">No glossary terms yet. <button type="button" onclick="addGlossaryRow()">Add row</button></div>';box.querySelectorAll("[data-glossary-sort]").forEach(button=>button.addEventListener("click",()=>{glossarySort=button.dataset.glossarySort;renderGlossaryTable();}));updateDictionarySaveState();}
    function editGlossary(i,k,v){glossaryRows[i][k]=v;glossaryRows[i].source="user";renderGlossaryTable();}
    function addGlossaryRow(){glossaryRows.push({en:"",ar:"",source:"user"});renderGlossaryTable();}
    function deleteGlossaryRow(i){glossaryRows.splice(i,1);renderGlossaryTable();}
    function discardGlossary(){glossaryRows=JSON.parse(JSON.stringify(savedGlossaryRows));renderGlossaryTable();}
    function renderDictionaryTable(){const q=(document.getElementById("dictSearch").value||"").toLowerCase();const rows=dictionaryRows.map((r,i)=>({r,i})).filter(x=>JSON.stringify(x.r).toLowerCase().includes(q)).sort((a,b)=>String(a.r[dictSort]||"").localeCompare(String(b.r[dictSort]||"")));const seen=new Set(),dups=new Set();dictionaryRows.forEach(r=>{const k=String(r.name||"").toLowerCase();if(k&&seen.has(k))dups.add(k);seen.add(k);});const classes=["java.lang.String","java.lang.Integer","java.lang.Long","java.lang.Double","java.math.BigDecimal","java.util.Date","java.sql.Date","java.sql.Timestamp","java.lang.Boolean"];const headings={name:"Parameter name",labelEn:"English label",labelAr:"Arabic label",class:"Java type",default:"Default value",description:"Description",usedBy:"Used by"};const box=document.getElementById("dictTable");box.innerHTML=rows.length?'<div class="data-table-wrap"><table class="data-table"><thead><tr>'+["name","labelEn","labelAr","class","default","description","usedBy"].map(k=>`<th ${k==="labelAr"?'dir="rtl"':''}><button class="table-sort" onclick="dictSort='${k}';renderDictionaryTable()">${headings[k]}</button></th>`).join("")+'<th>Actions</th></tr></thead><tbody>'+rows.map(({r,i})=>`<tr>${["name","labelEn","labelAr"].map(k=>`<td ${k==="labelAr"?'dir="rtl"':''}><input aria-label="${headings[k]}" ${k==="labelAr"?'dir="rtl"':''} value="${escHtml(r[k]||"")}" style="${k==='name'&&dups.has(String(r.name||"").toLowerCase())?'background:#FECACA':''}" onchange="editDictionary(${i},'${k}',this.value)"></td>`).join("")}<td><select aria-label="Java type" onchange="editDictionary(${i},'class',this.value)">${classes.map(c=>`<option ${c===(r.class||classes[0])?'selected':''}>${c}</option>`).join("")}</select></td>${["default","description"].map(k=>`<td><input aria-label="${headings[k]}" value="${escHtml(r[k]||"")}" onchange="editDictionary(${i},'${k}',this.value)"></td>`).join("")}<td>${escHtml((dictionaryUsedBy[r.name]||[]).join(", "))}</td><td><button type="button" aria-label="Delete parameter ${escHtml(r.name||i+1)}" onclick="deleteDictionaryRow(${i})">Delete</button></td></tr>`).join("")+'</tbody></table></div>':'<div class="table-empty">No parameters yet. <button type="button" onclick="addDictionaryRow()">Add row</button></div>';updateDictionarySaveState();}
    function editDictionary(i,k,v){dictionaryRows[i][k]=v;if(k==="name")dictionaryRows[i].name=v;renderDictionaryTable();}
    function addDictionaryRow(){dictionaryRows.push({name:"",labelEn:"",labelAr:"",class:"java.lang.String",default:"",description:""});renderDictionaryTable();}
    function deleteDictionaryRow(i){dictionaryRows.splice(i,1);renderDictionaryTable();}
    function discardDictionary(){dictionaryRows=Object.values(JSON.parse(JSON.stringify(savedDictionaryRows))).map((v,i)=>({name:Object.keys(savedDictionaryRows)[i],...v}));renderDictionaryTable();}
    let ragMemoryRows=[];
    function renderRagMemory(){const box=document.getElementById("ragMemoryTable");if(!box)return;box.innerHTML=ragMemoryRows.length?'<table class="data-table"><thead><tr><th>Select</th><th>Terms</th><th>Table</th><th>Column</th><th>Count</th></tr></thead><tbody>'+ragMemoryRows.map((r,i)=>`<tr><td><input type="checkbox" aria-label="Select mapping ${i+1}" data-rag-memory-index="${i}"></td><td>${escHtml((r.terms||[]).join(", "))}</td><td>${escHtml(r.table||"")}</td><td>${escHtml(r.column||"")}</td><td>${Number(r.count)||1}</td></tr>`).join("")+'</tbody></table>':'<div class="table-empty">No learned mappings yet.</div>';}
    async function loadRagMemory(){try{ragMemoryRows=(await round5Fetch("/api/rag-memory")).mappings||[];renderRagMemory();}catch(e){showToast(e.message,"error");}}
    async function deleteSelectedRagMappings(){const indexes=Array.from(document.querySelectorAll("[data-rag-memory-index]:checked")).map(x=>Number(x.dataset.ragMemoryIndex));if(!indexes.length)return;try{const d=await round5Fetch("/api/rag-memory/delete","POST",{indexes});ragMemoryRows=d.mappings||[];renderRagMemory();showToast(`Deleted ${d.removed||0} learned mapping(s)`,"success");}catch(e){showToast(e.message,"error");}}
    let ragEvalLast=null;
    async function loadRagEvalCorpus(){try{const d=await round5Fetch("/api/rag-eval/corpus");document.getElementById("ragEvalCases").value=JSON.stringify(d.cases||[],null,2);showToast(`Loaded ${(d.cases||[]).length} bilingual evaluation case(s)`,"success");}catch(e){showToast(e.message,"error");}}
    function exportRagEval(){if(!ragEvalLast)return;const blob=new Blob([JSON.stringify(ragEvalLast,null,2)],{type:"application/json"});const link=document.createElement("a");link.href=URL.createObjectURL(blob);link.download="rag-evaluation-summary.json";link.click();URL.revokeObjectURL(link.href);}
    let ragEvalHistory=[];
    function renderRagEvalHistory(){const box=document.getElementById("ragEvalHistory");if(!box)return;box.innerHTML=ragEvalHistory.length?'<table class="data-table"><thead><tr><th>Select</th><th>Name</th><th>Cases</th><th>Passed</th><th>Precision</th><th>Recall</th><th>Actions</th></tr></thead><tbody>'+ragEvalHistory.map((r,i)=>`<tr><td><input type="checkbox" aria-label="Select evaluation run ${escHtml(r.name||i+1)}" data-rag-eval-run="${escHtml(r.id)}"></td><td>${escHtml(r.name||"Unnamed run")}</td><td>${Number(r.summary?.cases)||0}</td><td>${Number(r.summary?.passed)||0}</td><td>${escHtml(String(r.summary?.precision??0))}</td><td>${escHtml(String(r.summary?.recall??0))}</td><td><button type="button" data-readonly-safe onclick="deleteRagEvalRun('${escHtml(r.id)}')">Delete</button></td></tr>`).join("")+'</tbody></table>':'<div class="table-empty">No saved evaluation runs.</div>';}
    async function loadRagEvalHistory(){try{ragEvalHistory=(await round5Fetch("/api/rag-eval/history")).runs||[];renderRagEvalHistory();const select=document.getElementById("ragEvalBaseline");if(select){select.innerHTML='<option value="">No baseline</option>'+ragEvalHistory.map(r=>`<option value="${escHtml(r.id)}">${escHtml(r.name||"Unnamed run")}</option>`).join("");}}catch(e){showToast(e.message,"error");}}
    async function loadRagEvalAnalytics(){try{const metric=document.getElementById("ragEvalMetric")?.value||"precision";const d=await round5Fetch("/api/rag-eval/analytics?metric="+encodeURIComponent(metric));const latest=d.latest||{},best=d.best||{},series=d.series||[];const box=document.getElementById("ragEvalAnalytics");const labels={precision:"Precision",recall:"Recall",tableAccuracy:"Table accuracy",passed:"Passed",failed:"Failed",errors:"Errors",cases:"Cases"};const title=labels[d.selectedMetric]||d.selectedMetric||metric;let rows=series.map(p=>`<tr><td>${escHtml(p.name||"Unnamed")}</td><td>${escHtml(String(p.value??0))}</td></tr>`).join("");let points="";if(series.length){const vals=series.map(p=>Number(p.value)||0),max=Math.max(...vals,1),width=320,height=90;points=series.map((p,i)=>{const x=series.length===1?width/2:12+i*(width-24)/(series.length-1),y=height-12-(Number(p.value)||0)/max*(height-24);return `${x.toFixed(1)},${y.toFixed(1)}`}).join(" ");box.innerHTML=`<strong>Trend analytics — ${escHtml(title)}:</strong> ${escHtml(String(d.runs||0))} saved run(s) · latest ${escHtml(latest.name||"none")} · best precision ${escHtml(String(best.precision??0))} (${escHtml(best.name||"none")})<div role="img" aria-label="${escHtml(title)} trend chart" style="margin-top:6px;"><svg viewBox="0 0 320 90" width="100%" height="90" preserveAspectRatio="none" style="max-width:520px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:5px;"><polyline points="${points}" fill="none" stroke="#0F6E7A" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></polyline></svg></div><table class="data-table" style="margin-top:5px;"><thead><tr><th>Run</th><th>${escHtml(title)}</th></tr></thead><tbody>${rows}</tbody></table>`;}else{box.innerHTML=`<strong>Trend analytics — ${escHtml(title)}:</strong> No saved runs.`;}}catch(e){showToast(e.message,"error");}}
    async function saveRagEvalRun(){if(!ragEvalLast)return;const name=window.prompt("Name this evaluation run",`Run ${new Date().toISOString()}`);if(!name)return;try{await round5Fetch("/api/rag-eval/history","POST",{name,evaluation:ragEvalLast.evaluation,mode:"offline"});await loadRagEvalHistory();showToast("Evaluation run saved","success");}catch(e){showToast(e.message,"error");}}
    async function deleteRagEvalRun(id){try{await round5Fetch("/api/rag-eval/history/delete","POST",{ids:[id]});await loadRagEvalHistory();}catch(e){showToast(e.message,"error");}}
    async function compareSelectedRagEvalRuns(){const ids=Array.from(document.querySelectorAll("[data-rag-eval-run]:checked")).map(x=>x.dataset.ragEvalRun);if(ids.length!==2){showToast("Select exactly two evaluation runs.","warning");return;}try{const d=await round5Fetch("/api/rag-eval/compare","POST",{leftId:ids[0],rightId:ids[1]});const delta=d.delta||{},languageText=Object.entries(d.languageDelta||{}).map(([language,value])=>`${language} passed ${value.passed>=0?"+":""}${value.passed}, precision ${value.precision>=0?"+":""}${value.precision}`).join(" · ");document.getElementById("ragEvalCompare").innerHTML=`<strong>Comparison:</strong> precision ${escHtml(String(delta.precision??0))} · recall ${escHtml(String(delta.recall??0))} · table accuracy ${escHtml(String(delta.tableAccuracy??0))} · passed ${escHtml(String(delta.passed??0))} · failed ${escHtml(String(delta.failed??0))}`+(languageText?`<div class="muted">Language deltas: ${escHtml(languageText)}</div>`:"");}catch(e){showToast(e.message,"error");}}
    let ragQualityLast=null;
    async function runRagQualityGates(){const ids=Array.from(document.querySelectorAll("[data-rag-eval-run]:checked")).map(x=>x.dataset.ragEvalRun);const runId=ids[0]||ragEvalHistory[ragEvalHistory.length-1]?.id;const thresholds={precision:Number(document.getElementById("ragGatePrecision")?.value),recall:Number(document.getElementById("ragGateRecall")?.value)};if(!runId){showToast("Save an evaluation run before evaluating quality gates.","warning");return;}try{const baselineId=document.getElementById("ragEvalBaseline")?.value||undefined;const d=await round5Fetch("/api/rag-eval/quality-gates","POST",{runId,baselineId,thresholds});ragQualityLast=d;document.getElementById("ragQualityExportBtn").disabled=false;const text=(d.gates||[]).map(g=>`${g.metric}: ${g.passed&&!g.regression?"PASS":"FAIL"} (${g.observed} / ${g.threshold})${g.regression?" regression":""}`).join(" · ");document.getElementById("ragQualityResult").innerHTML=`<strong>Quality gates: ${d.passed?"PASS":"FAIL"}</strong> ${escHtml(text)}`;}catch(e){showToast(e.message,"error");}}
    function exportRagQualityGates(){if(!ragQualityLast)return;const blob=new Blob([JSON.stringify(ragQualityLast,null,2)],{type:"application/json"});const link=document.createElement("a");link.href=URL.createObjectURL(blob);link.download="rag-quality-gates.json";link.click();URL.revokeObjectURL(link.href);}
    async function runRagEval(){const box=document.getElementById("ragEvalResult");try{const cases=JSON.parse(document.getElementById("ragEvalCases").value||"[]");if(!Array.isArray(cases))throw new Error("Evaluation cases must be a JSON array.");const d=await round5Fetch("/api/rag-eval","POST",{cases});ragEvalLast=d;document.getElementById("ragEvalExportBtn").disabled=false;document.getElementById("ragEvalSaveBtn").disabled=false;const s=(d.evaluation||{}).offline||{};const failures=(s.results||[]).filter(x=>!x.passed);const languageText=Object.entries(s.languageBreakdown||{}).map(([language,value])=>`${language}: ${value.passed}/${value.cases}`).join(" · ");box.innerHTML=`<strong>Offline evaluation:</strong> ${escHtml(String(s.cases||0))} case(s) · passed ${escHtml(String(s.passed||0))} · failed ${escHtml(String(s.failed||0))} · errors ${escHtml(String(s.errors||0))} · precision ${escHtml(String(s.precision??0))} · recall ${escHtml(String(s.recall??0))} · table accuracy ${escHtml(String(s.tableAccuracy??0))}`+(languageText?`<div class="muted">Language pass counts: ${escHtml(languageText)}</div>`:"")+(failures.length?`<div style="margin-top:4px;color:var(--warn,#92400e);"><strong>Cases needing review:</strong> ${failures.map(x=>escHtml(x.request||"Unnamed case")+(x.error?` — ${escHtml(x.error)}`:` (${escHtml(String(x.precision))}/${escHtml(String(x.recall))})`)).join("; ")}</div>`:`<div style="margin-top:4px;color:#065F46;">All evaluated cases matched expected fields.</div>`);}catch(e){box.textContent=e.message||"Evaluation failed.";showToast(box.textContent,"error");}}
    function round5HistoryKey(){return String((activeReportIndex>=0&&loadedReports[activeReportIndex]&&loadedReports[activeReportIndex].config.reportName)||currentConfig.reportName||"active");}
    function round5Snapshot(){if(hasActiveReport){const key=round5HistoryKey();const stack=round5UndoStacks[key]||(round5UndoStacks[key]=[]);stack.push(JSON.parse(JSON.stringify(readConfigFromForm())));if(stack.length>round5HistoryLimit)stack.shift();round5RedoStacks[key]=[];}}
    function round5Undo(){const key=round5HistoryKey(),stack=round5UndoStacks[key]||[],redo=round5RedoStacks[key]||(round5RedoStacks[key]=[]);if(!stack.length)return;redo.push(JSON.parse(JSON.stringify(readConfigFromForm())));currentConfig=stack.pop();loadConfigToForm(currentConfig);generateJrxml();}
    function round5Redo(){const key=round5HistoryKey(),stack=round5RedoStacks[key]||[],undo=round5UndoStacks[key]||(round5UndoStacks[key]=[]);if(!stack.length)return;undo.push(JSON.parse(JSON.stringify(readConfigFromForm())));currentConfig=stack.pop();loadConfigToForm(currentConfig);generateJrxml();}
    async function saveCurrentProject(){try{const project={name:document.getElementById("projectName").value||"project",reports:loadedReports.map(r=>({name:r.fileName,config:r.config,sourceJrxml:r.sourceJrxml||"",generatedJrxml:r.jrxml||"",lastAudit:r.audit||null,status:r.audit&&r.audit.passed?"audited":"generated",updatedAt:new Date().toISOString()})),parameterDictionary:JSON.parse(document.getElementById("paramsDictEditor").value||"{}"),settings:{targetJasperVersion:currentConfig.targetJasperVersion||"auto",languageDefaults:["L","A"]}};await round5Fetch("/api/project/save","POST",{project});showToast("Project saved","success");}catch(e){showToast(e.message,"error");}}
    async function loadProjectList(){try{const d=await round5Fetch("/api/project/list");const projects=d.projects||[];const chooser=document.getElementById("projectChooser");chooser.style.display="block";chooser.innerHTML='<strong>Load a project</strong><input id="projectSearch" type="search" placeholder="Search projects…" aria-label="Search projects" oninput="renderProjectChooser(window.round5Projects||[])"><div id="projectChoices"></div><button type="button" onclick="dismissProjectChooser()">Cancel</button>';window.round5Projects=projects;renderProjectChooser(projects);document.getElementById("projectSearch").focus();}catch(e){showToast(e.message,"error");}}
    function dismissProjectChooser(){document.getElementById("projectChooser").style.display="none";}
    function renderProjectChooser(projects){const q=(document.getElementById("projectSearch")?.value||"").toLowerCase();const box=document.getElementById("projectChoices");if(!box)return;const matches=projects.filter(p=>String(p.name||"").toLowerCase().includes(q));box.innerHTML=matches.map(p=>`<div class="audit-item"><div><strong>${escHtml(p.name||"Unnamed project")}</strong><div class="muted">Updated ${escHtml(p.updatedAt||"time unavailable")} · ${(p.reportCount??(p.reports||[]).length)} reports</div></div><button data-readonly-safe onclick="loadProjectAt(${window.round5Projects.indexOf(p)})">Load</button></div>`).join("")||'<div class="muted">No matching projects.</div>';}
    function loadProjectAt(index){const p=(window.round5Projects||[])[index];if(p)loadNamedProject(p.name);}
    async function loadNamedProject(name){try{const loaded=await round5Fetch("/api/project/load","POST",{name});const project=loaded.project;document.getElementById("projectName").value=project.name||name;loadedReports=(project.reports||[]).map(r=>({fileName:r.name,sourceJrxml:r.sourceJrxml||"",config:r.config||{},jrxml:r.generatedJrxml||"",audit:r.lastAudit||null,diff:null}));activeReportIndex=loadedReports.length?0:-1;if(activeReportIndex>=0)selectLoadedReport(0);document.getElementById("paramsDictEditor").value=JSON.stringify(project.parameterDictionary||{},null,2);document.getElementById("projectChooser").style.display="none";renderChosenReportsList();showToast("Project loaded","success");}catch(e){showToast(e.message,"error");}}
    async function queueCurrentReports(){try{await round5Fetch("/api/queue/add","POST",{deliveryMode:document.getElementById("queueDeliveryMode").value,reports:loadedReports.map(r=>({name:r.fileName,config:r.config,sourceJrxml:r.sourceJrxml||""}))});refreshQueue();}catch(e){showToast(e.message,"error");}}
    async function openQueueItem(id){const row=document.querySelector(`[data-queue-id="${CSS.escape(String(id))}"]`);if(!row)return;const panel=row.querySelector(".queue-details");if(!panel)return;panel.hidden=!panel.hidden;if(panel.hidden){openQueueDetails.delete(String(id));}else{openQueueDetails.add(String(id));panel.textContent="Loading details…";loadQueueItemDetails(id,panel);}try{localStorage.setItem("hmis-studio-open-queue-details",JSON.stringify([...openQueueDetails]));}catch(e){}}
    async function loadQueueItemDetails(id,panel){try{const d=await round5Fetch("/api/queue/item?id="+encodeURIComponent(id));const i=d.item||{};panel.textContent=JSON.stringify({config:i.report&&i.report.config,audit:i.audit,diff:i.diff,jrxml:i.jrxml},null,2);}catch(e){panel.textContent=e.message||"Could not load queue details.";}}
    async function retryQueueItem(id){try{await round5Fetch("/api/queue/retry","POST",{id});await refreshQueue();}catch(e){showToast(e.message,"error");}}
    async function cancelQueueItem(id){try{await round5Fetch("/api/queue/cancel","POST",{id});await refreshQueue();}catch(e){showToast(e.message,"error");}}
    async function refreshQueue(){const badge=document.getElementById("queueBadge"),box=document.getElementById("queueOutput");if(!badge&&!box)return;try{const d=await round5Fetch("/api/queue/status");const items=d.items||[];const activeCount=items.filter(i=>!["delivered","skipped","cancelled"].includes(i.status)).length;if(badge){badge.textContent=String(activeCount);badge.style.display=activeCount?"inline-block":"none";badge.title=`${activeCount} active queue item${activeCount===1?"":"s"}`;}if(!box)return;box.innerHTML=items.length?items.map(i=>{const id=String(i.id);const status=String(i.status||"unknown");const terminal=["delivered","skipped","cancelled"].includes(status);const cls=status==="failed"?"fail":status==="delivered"?"pass":status==="skipped"||status==="cancelled"?"warn":"pass";const actions=[`<button type="button" data-qaction="details" data-qid="${escHtml(id)}">Details</button>`];if(status==="failed")actions.push(`<button type="button" data-qaction="retry" data-qid="${escHtml(id)}" ${round5ReadOnly?'disabled title="Read-only mode"':''}>Retry</button>`);if(!terminal)actions.push(`<button type="button" data-qaction="cancel" data-qid="${escHtml(id)}" ${round5ReadOnly?'disabled title="Read-only mode"':''}>Cancel</button>`);if(["generated","compiled"].includes(status)){actions.push(`<button type="button" data-qaction="delivered" data-qid="${escHtml(id)}" ${round5ReadOnly?'disabled title="Read-only mode"':''}>Mark delivered</button>`);actions.push(`<button type="button" data-qaction="skip" data-qid="${escHtml(id)}" ${round5ReadOnly?'disabled title="Read-only mode"':''}>Skip</button>`);}return `<div class="queue-row" data-queue-id="${escHtml(id)}"><div><strong>${escHtml(i.name||"Unnamed report")}</strong><div class="muted">${escHtml(i.message||"")}</div></div><div class="queue-row-actions"><span class="${cls}">${escHtml(status)}</span>${actions.join("")}</div><pre class="queue-details" ${openQueueDetails.has(id)?"":"hidden"}></pre></div>`;}).join(""):'<div class="muted">Queue is empty.</div>';if(items.some(i=>i.status==="delivered"))box.insertAdjacentHTML("beforeend",'<button data-readonly-safe onclick="downloadQueueZip()">Download delivery ZIP</button>');box.querySelectorAll("[data-qaction]").forEach(button=>button.addEventListener("click",()=>{const id=button.dataset.qid;switch(button.dataset.qaction){case"details":openQueueItem(id);break;case"retry":retryQueueItem(id);break;case"cancel":cancelQueueItem(id);break;case"delivered":markQueueDelivered(id);break;case"skip":skipQueueItem(id);break;}}));for(const id of openQueueDetails){const row=box.querySelector(`[data-queue-id="${CSS.escape(id)}"]`);const panel=row&&row.querySelector(".queue-details");if(panel)loadQueueItemDetails(id,panel);}}catch(e){}}
    async function downloadQueueZip(){try{const d=await round5Fetch("/api/queue/status");const files=[];for(const i of d.items||[]){if(i.status!=="delivered")continue;const detail=await round5Fetch("/api/queue/item?id="+encodeURIComponent(i.id));if(detail.item&&detail.item.jrxml)files.push({filename:(i.name||"report")+".jrxml",content:detail.item.jrxml});}if(!files.length)return;const z=await round5Fetch("/api/bundle-zip","POST",{files});const bytes=Uint8Array.from(atob(z.zipBase64),c=>c.charCodeAt(0));const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([bytes],{type:"application/zip"}));a.download="delivery.zip";a.click();}catch(e){showToast(e.message,"error");}}
    async function markQueueDelivered(id){try{await round5Fetch("/api/queue/mark-delivered","POST",{id});refreshQueue();}catch(e){showToast(e.message,"error");}}
    async function skipQueueItem(id){try{await round5Fetch("/api/queue/skip","POST",{id});refreshQueue();}catch(e){showToast(e.message,"error");}}
    async function importGlossaryCsv(ev){const file=ev.target.files&&ev.target.files[0];if(!file)return;try{const bytes=new Uint8Array(await file.arrayBuffer());let bin="";for(let i=0;i<bytes.length;i+=0x8000)bin+=String.fromCharCode(...bytes.subarray(i,i+0x8000));const d=await round5Fetch("/api/glossary/import","POST",{filename:file.name,content:btoa(bin)});glossaryRows=d.terms||[];savedGlossaryRows=JSON.parse(JSON.stringify(glossaryRows));document.getElementById("glossaryEditor").value=JSON.stringify(glossaryRows);renderGlossaryTable();showToast(`Glossary CSV imported (${d.encoding||"encoding unknown"})`,"success");}catch(e){showToast(e.message,"error");}finally{ev.target.value="";}}
    async function saveGlossary(){try{const terms=glossaryRows;const d=await round5Fetch("/api/glossary","POST",{terms});glossaryRows=d.terms||terms;savedGlossaryRows=JSON.parse(JSON.stringify(glossaryRows));document.getElementById("glossaryEditor").value=JSON.stringify(glossaryRows);renderGlossaryTable();return d;}catch(e){showToast(e.message,"error");throw e;}}
    async function seedGlossary(){try{const d=await round5Fetch("/api/glossary/seed-from-catalog","POST",{});glossaryRows=d.terms||[];savedGlossaryRows=JSON.parse(JSON.stringify(glossaryRows));renderGlossaryTable();}catch(e){showToast(e.message,"error");}}
    async function translateMissingLabels(){try{await saveGlossary();currentConfig.useGlossary=true;generateJrxml();}catch(e){showToast(e.message,"error");}}
    async function saveParamsDictionary(){try{const dictionary={};dictionaryRows.forEach(r=>{if(r.name)dictionary[r.name]={labelEn:r.labelEn,labelAr:r.labelAr,class:r.class,default:r.default,description:r.description};});const d=await round5Fetch("/api/params-dict","POST",{dictionary,config:readConfigFromForm()});savedDictionaryRows=JSON.parse(JSON.stringify(dictionary));dictionaryRows=Object.entries(dictionary).map(([name,v])=>({name,...v}));document.getElementById("paramsDictEditor").value=JSON.stringify(dictionary);dictionaryUsedBy=(await round5Fetch("/api/params-dict/used-by")).usedBy||{};renderDictionaryTable();if(d.config){currentConfig=d.config;loadConfigToForm(currentConfig);if(hasActiveReport)generateJrxml();}showToast("Dictionary saved and applied to the active report","success");}catch(e){showToast(e.message,"error");}}
    async function loadVersionHistory(){try{const reportId=currentConfig.reportName||"active";const d=await round5Fetch("/api/project/history","POST",{reportId});const items=d.versions||[];const panel=document.getElementById("versionHistoryPanel");panel.innerHTML=items.map((x,i)=>`<div>${escHtml(x.timestamp)} — ${escHtml(x.note)} <button onclick="restoreVersion(${i})">Restore</button><button onclick="compareVersion(${i})">Compare</button></div>`).join("")||"No generated versions.";}catch(e){showToast(e.message,"error");}}
    async function restoreVersion(index){try{const reportId=currentConfig.reportName||"active";await round5Fetch("/api/project/push-undo","POST",{reportId,config:readConfigFromForm()});round5Snapshot();const r=await round5Fetch("/api/project/restore-version","POST",{reportId,index});latestJrxml=r.jrxml;document.getElementById("xmlOutput").textContent=latestJrxml;if(r.config){currentConfig=r.config;loadConfigToForm(currentConfig);if(r.audit)renderAudit(r.audit);}showToast(r.legacy?"JRXML restored; this legacy version has no saved config or audit":"Version restored with config and audit","success");}catch(e){showToast(e.message,"error");}}
    async function compareVersion(index){try{const reportId=currentConfig.reportName||"active";const diff=await round5Fetch("/api/project/compare-version","POST",{reportId,index,current:latestJrxml});renderDiff(diff);switchTab("diff");}catch(e){showToast(e.message,"error");}}
    async function logoutStudio(){try{await round5Fetch("/api/logout","POST",{});location.href="/";}catch(e){showToast(e.message,"error");}}
    function exportGlossary(){window.open("/api/glossary/export","_blank","noopener");}
    async function applySelectedArchetype(){try{const id=document.getElementById("archetypeSelect").value;if(!id)return;const d=await round5Fetch("/api/archetype/apply","POST",{id,fields:currentConfig.fields||[],config:readConfigFromForm()});archetypeCandidate=d.config;const panel=document.getElementById("archetypeReview");panel.style.display="block";panel.innerHTML=`<strong>Review archetype matches</strong><div class="muted" style="margin:6px 0;">Matched: ${escHtml(JSON.stringify(d.matched||{}))}<br>Unmatched: ${escHtml((d.unmatched||[]).join(", ")||"None")}</div><button type="button" class="primary-btn" onclick="acceptArchetypeCandidate()">Apply matched configuration</button> <button type="button" onclick="dismissArchetypeCandidate()">Cancel</button>`;}catch(e){showToast(e.message,"error");}}
    function acceptArchetypeCandidate(){if(!archetypeCandidate)return;currentConfig=archetypeCandidate;archetypeCandidate=null;loadConfigToForm(currentConfig);document.getElementById("archetypeReview").style.display="none";generateJrxml();}
    function dismissArchetypeCandidate(){archetypeCandidate=null;document.getElementById("archetypeReview").style.display="none";}
    async function draftSqlFromDescription(){try{const d=await round5Fetch("/api/sql-draft","POST",{request:document.getElementById("ragRequest").value,groups:currentConfig.groups||[],fields:currentConfig.fields||[],parameters:currentConfig.parameters||[],schemaRows});document.getElementById("sqlDraftOutput").value=d.sql||"";document.getElementById("sqlAliases").textContent="Aliases: "+JSON.stringify(d.aliases||{});document.getElementById("sqlStatus").textContent=d.confidence+" "+(d.joinNotes||[]).join("; ")+" "+(d.findings||[]).map(x=>x.message).join(" ");}catch(e){showToast(e.message,"error");}}
    async function openPdfPreviewTab(){const lang=document.getElementById("pdfOpenLang").value;if(!window.__pdfBlobUrls||!window.__pdfBlobUrls[lang]){await generatePdfPreview();}const url=window.__pdfBlobUrls&&window.__pdfBlobUrls[lang];if(url)window.open(url,"_blank","noopener");}
    async function loadRound5Metadata(){try{const rt=await round5Fetch("/api/runtime");round5HistoryLimit=Number(rt.historyLimit)||100;round5ReadOnly=Boolean(rt.readOnly);applyReadOnlyMode();const logoutBtn=document.getElementById("logoutButton");if(logoutBtn)logoutBtn.style.display=rt.authRequired?"inline-block":"none";const rtStatus=document.getElementById("runtimeStatus");if(rtStatus)rtStatus.textContent=`Queue: ${JSON.stringify(rt.queue||{})} · autosave ${rt.autosaveKey?"available":"not available"}`;const banner=document.getElementById("round5Banner");if(banner&&(rt.authRequired||rt.https||rt.readOnly)){banner.textContent=rt.readOnly?"READ-ONLY MODE — writes are disabled.":(rt.https?"HTTPS enabled.":"Authenticated session.");banner.style.display="block";}}catch(e){}}
    document.getElementById("pagePresetSelect")?.addEventListener("change",e=>{if(e.target.value){currentConfig.pagePreset=e.target.value;markActiveAndSchedule();}});
    document.getElementById("excelFriendlyToggle")?.addEventListener("change",e=>{currentConfig.excelFriendly=e.target.checked;markActiveAndSchedule();});
    document.getElementById("kpiLayoutSelect")?.addEventListener("change",e=>{currentConfig.kpiLayout=e.target.value;markActiveAndSchedule();});
    document.getElementById("chartsEditor")?.addEventListener("change",()=>{try{currentConfig.charts=JSON.parse(document.getElementById("chartsEditor").value||"[]");markActiveAndSchedule();}catch(e){showToast("Charts must be valid JSON","error");}});
    document.getElementById("arabicIndicDigitsToggle")?.addEventListener("change",e=>{currentConfig.arabicIndicDigits=e.target.checked;markActiveAndSchedule();});
    document.getElementById("useFragmentsToggle")?.addEventListener("change",e=>{currentConfig.useFragments=e.target.checked;markActiveAndSchedule();});
    document.getElementById("pdfPageSize").addEventListener("change",e=>{currentConfig.previewPageSize=e.target.value;markActiveAndSchedule();});
    setInterval(()=>{if(hasActiveReport&&!round5ReadOnly)round5Fetch("/api/project/autosave","POST",{workspace:{reports:loadedReports.map(r=>({name:r.fileName,config:r.config,sourceJrxml:r.sourceJrxml||"",generatedJrxml:r.jrxml||"",lastAudit:r.audit||null})),activeReportIndex}}).catch(()=>{});},30000);
    loadRound5Metadata();refreshQueue();
    round5Fetch("/api/project/autosave/recover").then(d=>{if(d.autosave){const banner=document.getElementById("recoveryBanner");banner.style.display="block";banner.innerHTML=`Unsaved workspace from ${escHtml(d.autosave.updatedAt||"a previous session")} ${round5ReadOnly?"":"<button type=\"button\" class=\"primary-btn\" onclick=\"recoverAutosave()\">Recover</button>"} <button type="button" onclick="dismissAutosave()">Dismiss</button>`;window.round5Autosave=d.autosave;}}).catch(()=>{});
    function recoverAutosave(){if(round5ReadOnly){showToast("Recovery is disabled in read-only mode","warning");return;}const a=window.round5Autosave;if(!a)return;loadedReports=(a.workspace||{}).reports||[];activeReportIndex=loadedReports.length?0:-1;if(activeReportIndex>=0)selectLoadedReport(0);renderChosenReportsList();dismissAutosave();}
    function dismissAutosave(){document.getElementById("recoveryBanner").style.display="none";window.round5Autosave=null;}
    document.addEventListener("keydown",e=>{if(e.key==="Escape"){if(document.getElementById("utilityPanel")?.classList.contains("open")){closeUtilityPanel();return;}if(document.getElementById("workflowDrawer")?.classList.contains("open")){closeWorkflowDrawer();return;}document.getElementById("runtimePopover").style.display="none";}if((e.ctrlKey||e.metaKey)&&!e.altKey){const target=e.target;const editable=target&&(target.isContentEditable||/^(INPUT|TEXTAREA)$/.test(target.tagName));if(editable)return;const key=e.key.toLowerCase();if(key==="z"){e.preventDefault();e.shiftKey?round5Redo():round5Undo();}else if(key==="y"){e.preventDefault();round5Redo();}}});
    window.addEventListener("resize",()=>{document.getElementById("mobileHeaderToggle").style.display=window.innerWidth<1024?"inline-flex":"none";if(window.innerWidth>=1024){document.body.classList.remove("mobile-menu-open");document.getElementById("mobileHeaderToggle").setAttribute("aria-expanded","false");}});
    document.addEventListener("keydown", e => {
      if(e.key==="Escape"&&document.body.classList.contains("mobile-menu-open")){toggleMobileHeaderMenu();return;}
      if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const target = e.target;
        const editable = target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));
        const schemaTab = document.getElementById("tab-schema");
        if (!editable && schemaTab && schemaTab.classList.contains("active")) {
          e.preventDefault();
          const search = document.getElementById("schemaSearch");
          if (search) { search.focus(); search.select(); }
          return;
        }
      }
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && hasActiveReport) { e.preventDefault(); generateJrxml(); }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && latestJrxml) { e.preventDefault(); downloadJrxml(); }
    });
  </script>
</body>
</html>
"""
