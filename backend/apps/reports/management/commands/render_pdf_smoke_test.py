import subprocess
from pathlib import Path

from django.contrib.staticfiles import finders
from django.core.management.base import BaseCommand
from weasyprint import CSS, HTML

BASE_CSS_PATH = Path(__file__).resolve().parents[2] / "pdf" / "base.css"

HTML_CONTENT = """
<html lang="bn">
<body>
  <h1>ক্ষতিগ্রস্ত পণ্যের তালিকা — ৳ ৮,৪৫,০০০</h1>

  <h2>Conjunct / hasanta-virama sequences</h2>
  <p class="line">ট্র, ক্ষ, ঞ্জ, র‍্য</p>

  <h2>Mixed script, one line</h2>
  <p class="line">Warehouse-A / ওয়্যারহাউস-এ</p>

  <h2>Currency, both numeral systems</h2>
  <p class="line">৳ 8,45,000 and ৳ ৮,৪৫,০০০</p>

  <h2>Table — Bengali header, Latin numerals</h2>
  <table>
    <thead>
      <tr><th>পণ্যের নাম</th><th>পরিমাণ</th><th>একক মূল্য</th></tr>
    </thead>
    <tbody>
      <tr><td>ম্যাটাডোর কলম</td><td>150</td><td>৳ 10.00</td></tr>
      <tr><td>ক্ষতিগ্রস্ত তার</td><td>42</td><td>৳ 125.50</td></tr>
    </tbody>
  </table>
</body>
</html>
"""


def _font_file_uri(static_relative_path):
    absolute_path = finders.find(static_relative_path)
    if not absolute_path:
        raise FileNotFoundError(f"Static font not found: {static_relative_path}")
    return Path(absolute_path).as_uri()


class Command(BaseCommand):
    help = (
        "Renders a Bengali PDF (and PNG) smoke test to /tmp, proving conjunct "
        "shaping works before it blocks every report and challan in the project."
    )

    def handle(self, *args, **options):
        css = BASE_CSS_PATH.read_text(encoding="utf-8")
        css = css.replace(
            "__BENGALI_FONT_URL__",
            _font_file_uri("fonts/noto-sans-bengali-400-normal-bengali.woff2"),
        )
        css = css.replace(
            "__LATIN_FONT_URL__",
            _font_file_uri("fonts/noto-sans-bengali-400-normal-latin.woff2"),
        )

        pdf_path = Path("/tmp/pdf_smoke_test.pdf")
        png_path = Path("/tmp/pdf_smoke_test.png")

        HTML(string=HTML_CONTENT).write_pdf(str(pdf_path), stylesheets=[CSS(string=css)])
        self.stdout.write(self.style.SUCCESS(f"Wrote {pdf_path}"))

        subprocess.run(
            [
                "pdftoppm",
                "-png",
                "-r",
                "150",
                "-singlefile",
                str(pdf_path),
                str(png_path.with_suffix("")),
            ],
            check=True,
        )
        self.stdout.write(self.style.SUCCESS(f"Wrote {png_path}"))
