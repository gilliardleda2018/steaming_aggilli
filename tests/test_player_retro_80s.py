import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "player" / "index.html").read_text(encoding="utf-8")
RETRO = HTML.split("/* AGGILLI_RETRO_80S_V1", 1)[1].split("</style>", 1)[0]


class Retro80sTests(unittest.TestCase):
    def test_retro_styles_load_last_so_they_win(self):
        self.assertGreater(HTML.index("AGGILLI_RETRO_80S_V1"), HTML.index("AGGILLI_RETRO_LOWER_DECK_V1"))
        self.assertLess(HTML.index("AGGILLI_RETRO_80S_V1"), HTML.index("</head>"))

    def test_rack_parts_are_styled(self):
        for token in ("--wood", "--vfd", "--key", "#seek::-webkit-slider-thumb", ".player::after", "#library .winamp-row"):
            with self.subTest(token=token):
                self.assertIn(token, RETRO)

    def test_theme_is_visual_only(self):
        # Só CSS: nenhum id novo, nenhum script dentro do bloco do tema.
        self.assertNotIn("<script", RETRO)
        self.assertNotIn("id=", RETRO)

    def test_controls_still_present(self):
        for marker in ('id="clipToggle"', 'id="aggilliVolume"', 'id="aggilliEq16000"', 'id="library"',
                       'id="radioBtn"', 'id="mainPlay"', 'id="seek"', 'id="aggilliSpectrum"'):
            with self.subTest(marker=marker):
                self.assertIn(marker, HTML)

    def test_spectrum_uses_segmented_vfd_bars(self):
        self.assertIn("AGGILLI_RETRO_80S_V1: barras segmentadas", HTML)
        self.assertIn("'#5dffb0'", HTML)


if __name__ == "__main__":
    unittest.main()
