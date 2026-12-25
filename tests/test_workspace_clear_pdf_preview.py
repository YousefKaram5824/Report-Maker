import unittest

from hmis_jrxml_studio.web_ui import WEB_UI_HTML


class WorkspaceClearPdfPreviewTests(unittest.TestCase):
    def test_auxiliary_preview_and_database_tools_are_in_the_side_panel(self):
        html = WEB_UI_HTML
        panel_start = html.index('<aside id="utilityPanel"')
        panel_end = html.index('</aside>', panel_start)
        panel = html[panel_start:panel_end]
        self.assertIn('id="utilityPdfSection"', panel)
        self.assertIn('id="utilityDbSection"', panel)
        self.assertIn('id="dbTools"', panel)
        self.assertIn('id="pdfPreviewFrames"', panel)
        preview_tab_start = html.index('<div id="tab-preview"')
        preview_tab_end = html.index('<div id="tab-query"', preview_tab_start)
        self.assertNotIn('id="dbTools"', html[preview_tab_start:preview_tab_end])
        self.assertIn('onclick="openUtilityPanel(\'pdf\')"', html)
        self.assertIn('onclick="switchUtilityView(\'db\')"', html)
        self.assertIn('transition:transform .18s', html)
        self.assertIn('#utilityPanel.is-animating { will-change:transform; }', html)
        self.assertIn('prefers-reduced-motion: reduce', html)

    def test_empty_workspace_clears_real_jasper_pdf_preview_state(self):
        html = WEB_UI_HTML
        self.assertIn('id="clearBtn" class="header-btn" onclick="resetToEmpty()"', html)
        self.assertIn("function clearPdfPreview()", html)
        self.assertIn("function renderEmptyWorkspace() {\n      clearPdfPreview();", html)
        self.assertIn('frame.removeAttribute("src")', html)
        self.assertIn('frame.style.display = "none"', html)
        self.assertIn('status.textContent = ""', html)
        self.assertIn('warning.textContent = ""', html)
        self.assertIn("warningDetails.open = false", html)

    def test_clear_invalidates_in_flight_pdf_preview_responses(self):
        html = WEB_UI_HTML
        self.assertIn("pdfPreviewGenerationId += 1", html)
        self.assertIn("const requestId = ++pdfPreviewGenerationId", html)
        self.assertGreaterEqual(html.count("if (requestId !== pdfPreviewGenerationId) return;"), 2)
        self.assertIn("requestId === pdfPreviewGenerationId && status", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
