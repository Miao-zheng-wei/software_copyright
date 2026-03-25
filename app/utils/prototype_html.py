import re


HTML2CANVAS_CDN = (
    '<script src="https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js"></script>'
)


BOOTSTRAP_SCRIPT = """
<script id="codex-prototype-bootstrap">
(function () {
  function getSections() {
    return Array.from(document.querySelectorAll('#app-view > main > div[id^="section-"]'));
  }

  function getPreferredSection() {
    return (
      document.getElementById('section-2') ||
      document.getElementById('section-1') ||
      getSections()[0] ||
      null
    );
  }

  function ensureLoginView() {
    var loginView = document.getElementById('login-view');
    var firstSection = document.getElementById('section-1');
    if (!loginView || !firstSection) {
      return;
    }

    var visibleText = (loginView.textContent || '').replace(/\\s+/g, '');
    if (visibleText.length > 0) {
      return;
    }

    loginView.innerHTML = firstSection.innerHTML;
  }

  function ensureSidebarLabels() {
    var links = Array.from(document.querySelectorAll('#sidebar a'));
    links.forEach(function (link, index) {
      if ((link.textContent || '').trim()) {
        return;
      }

      var onclickValue = link.getAttribute('onclick') || '';
      var match = onclickValue.match(/section-(\\d+)/);
      var sectionNumber = match ? match[1] : String(index + 1);
      link.textContent = 'Screen ' + sectionNumber;
      link.href = 'javascript:void(0)';
      link.style.display = 'block';
      link.style.padding = '10px 14px';
      link.style.marginBottom = '8px';
      link.style.borderRadius = '10px';
      link.style.background = '#ffffff';
      link.style.color = '#0f172a';
      link.style.textDecoration = 'none';
      link.style.boxShadow = '0 1px 3px rgba(15, 23, 42, 0.08)';
      link.style.fontSize = '14px';
      link.style.fontWeight = '600';
      link.style.cursor = 'pointer';
    });
  }

  function showSectionImpl(sectionId) {
    var appView = document.getElementById('app-view');
    var loginView = document.getElementById('login-view');
    var sections = getSections();
    var target = document.getElementById(sectionId) || sections[0];

    sections.forEach(function (section) {
      section.style.display = section === target ? '' : 'none';
    });

    if (loginView) {
      loginView.style.display = 'none';
    }
    if (appView) {
      appView.style.display = '';
    }

    if (target && target.id) {
      window.location.hash = target.id;
    }
  }

  async function captureAndSaveImpl(id, filename) {
    var target = document.getElementById(id);
    if (!target) {
      window.alert('Capture target not found: ' + id);
      return;
    }

    if (typeof window.html2canvas !== 'function') {
      window.alert('Screenshot engine is unavailable. Please use browser screenshot for ' + filename + '.');
      return;
    }

    try {
      var canvas = await window.html2canvas(target, {
        backgroundColor: '#ffffff',
        useCORS: true,
        scale: window.devicePixelRatio > 1 ? 2 : 1
      });
      var image = canvas.toDataURL('image/png');

      try {
        var response = await fetch('/api/manual/screenshot', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image: image, filename: filename })
        });

        if (!response.ok) {
          throw new Error('Upload failed');
        }

        var result = await response.json();
        window.alert('Screenshot saved: ' + (result.file_path || filename));
      } catch (uploadError) {
        var link = document.createElement('a');
        link.href = image;
        link.download = filename;
        link.click();
        window.alert('Screenshot downloaded locally: ' + filename);
      }
    } catch (error) {
      window.alert('Screenshot failed: ' + (error && error.message ? error.message : error));
    }
  }

  window.showSection = showSectionImpl;
  window.doLogin = function () {
    var preferred = getPreferredSection();
    if (preferred) {
      showSectionImpl(preferred.id);
    }
  };
  window.captureAndSave = captureAndSaveImpl;

  document.addEventListener('DOMContentLoaded', function () {
    ensureLoginView();
    ensureSidebarLabels();

    var loginView = document.getElementById('login-view');
    var appView = document.getElementById('app-view');
    var loginHasContent = loginView && (loginView.textContent || '').replace(/\\s+/g, '').length > 0;

    if (loginHasContent) {
      loginView.style.display = '';
      if (appView) {
        appView.style.display = 'none';
      }
      return;
    }

    var preferred = getPreferredSection();
    if (preferred) {
      showSectionImpl(preferred.id);
    }
  });
})();
</script>
""".strip()


STUB_SCRIPT_PATTERN = re.compile(
    r"<script>\s*window\.showSection=function\(id\)\{\};window\.doLogin=function\(\)\{\};function captureAndSave\(id,filename\)\{\}\s*</script>",
    re.IGNORECASE | re.DOTALL,
)


def repair_prototype_html(html: str) -> str:
    if not html or 'id="app-view"' not in html:
        return html

    repaired = html

    if 'id="codex-prototype-bootstrap"' in repaired:
        return repaired

    if "html2canvas.min.js" not in repaired:
        if "</head>" in repaired:
            repaired = repaired.replace("</head>", f"{HTML2CANVAS_CDN}</head>", 1)
        else:
            repaired = HTML2CANVAS_CDN + repaired

    if STUB_SCRIPT_PATTERN.search(repaired):
        repaired = STUB_SCRIPT_PATTERN.sub(lambda _: BOOTSTRAP_SCRIPT, repaired, count=1)
    elif "</body>" in repaired:
        repaired = repaired.replace("</body>", f"{BOOTSTRAP_SCRIPT}</body>", 1)
    else:
        repaired += BOOTSTRAP_SCRIPT

    return repaired
