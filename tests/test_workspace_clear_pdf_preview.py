import unittest

from hmis_jrxml_studio.web_ui import WEB_UI_HTML


class WorkspaceClearPdfPreviewTests(unittest.TestCase):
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
