#!/usr/bin/env bash
# Rebuild every output from scratch: data -> cleaning -> SQL -> Excel -> report -> dashboard screenshot.
# Requires python3 (stdlib + openpyxl) and Google Chrome (headless, for the PDF and screenshot).
set -euo pipefail
cd "$(dirname "$0")"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

echo "== cleaning previous outputs"
rm -rf build data/raw data/clean data/cleaning_log.md data/cleaning_log.csv data/data_dictionary.md \
       sql/results docs/data.js excel/*.xlsx report/findings_and_recommendations.* images/dashboard.png
mkdir -p build data/raw data/clean sql/results excel report images

echo "== 1/6 generate synthetic raw data";  python3 scripts/01_generate_data.py
echo "== 2/6 clean";                         python3 scripts/02_clean_data.py
echo "== 3/6 SQL analysis + dashboard data"; python3 scripts/03_run_analysis.py
echo "== 4/6 Excel workbook";                python3 scripts/04_build_excel.py
echo "== 5/6 report + README findings";     python3 scripts/05_build_report.py
echo "== 6/6 dashboard screenshot"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --window-size=1280,3000 \
  --screenshot="$PWD/images/dashboard.png" "file://$PWD/docs/index.html" >/dev/null 2>&1
echo "done"
