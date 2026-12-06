KLineChart 10.1.1 -- the drawing engine of the full technical chart (/chart).

Source:   npm package "klinecharts" 10.1.1 (2026-11-17),
          https://cdn.jsdelivr.net/npm/klinecharts@10.1.1/dist/umd/klinecharts.min.js
Project:  https://github.com/klinecharts/KLineChart
Licence:  Apache License 2.0 (LICENSE beside this file). Copyright lihu.
SHA-256:  18fc369aa3ba17a9e190559e12c2c8b60270087817d3b06df78fd7dc77977ad3

Unmodified. Checked before it was added (2026-12-06): no eval, no new
Function, no document.write, no network request, no dependency -- so it runs
under the panel's script-src 'self' policy and offline.

Why this library: the Iranian sites (TSETMC, Rahavard, Sahamyab, BourseView,
Easytrader) all embed TradingView's Advanced Charts, which TradingView licenses
only to companies for public websites. KLineChart is open, 61 KB gzipped, and
ships 27 indicators and 16 drawing tools; the rest of the tools and indicators
are written in static/js/tchart_tools.js and static/js/tchart_ind.js.

To upgrade: replace klinecharts.min.js with the new dist/umd/klinecharts.min.js,
update the version and hash above, and run the tests
(tests/test_chart_page.py checks the hash against this file).
