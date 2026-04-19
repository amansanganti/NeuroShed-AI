import re

with open("Frontend/dashboard_dev.html", "r") as f:
    dash = f.read()

with open("Frontend/neurosched_live_tab_detection.html", "r") as f:
    tab = f.read()

# Extract CSS
css_start_1 = dash.find(".loading-overlay{")
css_end_1 = dash.find("/* TAB BAR */", css_start_1)
if css_end_1 == -1: css_end_1 = dash.find(".mono{", css_start_1)
css_1 = dash[css_start_1:css_end_1-1].strip()

css_start_2 = dash.find(".fade-pane{")
css_end_2 = dash.find("/* AP STRIP */", css_start_2)
css_2 = dash[css_start_2:css_end_2-1].strip()

# Extract HTML
html_start = dash.find('<div id="loading-screen"')
html_end = dash.find('<div id="main-app" class="hidden fade-pane">')
html_str = dash[html_start:html_end].strip()

# Extract JS
with open("Frontend/temp_script.js", "r") as f:
    tjs = f.read()

js_start = tjs.find("function showScreen(el)")
js_end = tjs.find("const premiumPlans = [")
js_str = tjs[js_start:js_end].strip()

# Add bypassLogin and startExperience if not there
if "bypassLogin" not in js_str:
    js_str += "\nfunction bypassLogin() {\n  startExperience();\n}\n"

# Inject into neurosched_live_tab_detection.html
# 1. CSS
tab = tab.replace("</style>", f"\n{css_1}\n{css_2}\n</style>")

# 2. HTML
# wrap topbar up to maingrid
tab_html_start = tab.find('<div id="topbar">')
tab_html_end = tab.find("</div>", tab.rfind('<div id="maingrid">')) + 6
# Need to be smart about maingrid closing. maingrid has nested divs. We can just wrap until <script>
script_idx = tab.find("<script>")
content_to_wrap = tab[tab_html_start:script_idx].strip()
wrapper = f'<div id="main-app" class="hidden fade-pane">\n{content_to_wrap}\n</div>\n\n'
new_body = f"{html_str}\n{wrapper}"
tab = tab.replace(content_to_wrap, new_body)

# 3. JS
script_replace = f"<script>\n{js_str}\n\n// Trigger loading\nwindow.addEventListener('DOMContentLoaded', () => {{\n  showLoading();\n}});\n"
tab = tab.replace("<script>", script_replace)

with open("Frontend/neurosched_live_tab_detection.html", "w") as f:
    f.write(tab)

print("Injected successfully.")
