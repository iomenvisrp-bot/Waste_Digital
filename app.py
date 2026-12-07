import base64
import html
import json
import mimetypes
from pathlib import Path

import fitz  # PyMuPDF
import streamlit as st
import streamlit.components.v1 as components

# ---- Settings -------------------------------------------------------------
PDF_PATH = Path("Compendium.pdf") # put your PDF next to app.py
RENDER_ZOOM = 1.6   # higher = sharper but heavier (1.2 - 2.0 is reasonable)
JPEG_QUALITY = 80
VIEW_HEIGHT = 900   # fallback height; the page auto-resizes to the full browser height
SINGLE_PAGE = True  # True = one big page at a time (best for mobile); False = two-page spread on wide screens
# Optional: put your own page-turn sound (mp3/wav/ogg) next to app.py and name it here.
# If the file is missing, a built-in paper-rustle sound is generated automatically.
SOUND_FILE = Path("ElevenLabs_The_gentle_shuffle_of_paper_moving_in_a_serene_space.mp3")
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Flipbook", page_icon="📖", layout="wide")

st.markdown(
    "<style>#MainMenu, footer, header {visibility: hidden;} "
    ".block-container {padding: 0.5rem 0.5rem 0 0.5rem;}</style>",
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner="Preparing your book...")
def pdf_to_images(path: str, zoom: float, quality: int):
    """Render every PDF page to a base64 JPEG. Cached, so it runs once."""
    doc = fitz.open(path)
    pages, links = [], []
    for page in doc:
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        data = pix.tobytes("jpeg", jpg_quality=quality)
        pages.append(base64.b64encode(data).decode())
        # Keep clickable web links (e.g. Google Drive) as position fractions
        pw, ph = page.rect.width, page.rect.height
        page_links = []
        for ln in page.get_links():
            uri = ln.get("uri")
            if ln.get("kind") == fitz.LINK_URI and uri:
                r = ln["from"]
                page_links.append((uri, r.x0 / pw, r.y0 / ph, r.width / pw, r.height / ph))
        links.append(page_links)
    w, h = pix.width, pix.height
    doc.close()
    return pages, links, w, h


def build_html(pages, links, w, h):
    def page_html(img, page_links):
        anchors = "".join(
            f'<a class="lnk" href="{html.escape(u, quote=True)}" target="_blank" '
            f'rel="noopener" style="left:{x*100:.3f}%;top:{y*100:.3f}%;'
            f'width:{lw*100:.3f}%;height:{lh*100:.3f}%"></a>'
            for u, x, y, lw, lh in page_links
        )
        return (f'<div class="page"><img src="data:image/jpeg;base64,{img}">'
                f'{anchors}</div>')

    imgs = "\n".join(page_html(p, l) for p, l in zip(pages, links))

    sound_src = ""
    if SOUND_FILE.exists():
        mime = mimetypes.guess_type(SOUND_FILE.name)[0] or "audio/mpeg"
        sound_src = f"data:{mime};base64," + base64.b64encode(SOUND_FILE.read_bytes()).decode()
    return f"""
<!doctype html><html><head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  html, body {{ margin:0; height:100%; background:#2b2b2b; overflow:hidden;
               font-family:sans-serif; }}
  #wrap {{ height:calc(100% - 44px); display:flex; align-items:center;
          justify-content:center; }}
  #book {{ margin:0 auto; }}
  .page {{ background:#fff; overflow:hidden; position:relative; }}
  .lnk {{ position:absolute; display:block; border-radius:3px; }}
  .lnk:hover {{ background:rgba(30,120,255,0.18); }}
  .page img {{ width:100%; height:100%; object-fit:contain; display:block;
              -webkit-user-drag:none; user-select:none; }}
  #bar {{ height:44px; display:flex; align-items:center; justify-content:center;
         gap:16px; color:#ddd; }}
  button {{ background:#444; color:#fff; border:0; border-radius:6px;
           padding:8px 16px; font-size:16px; cursor:pointer; }}
  button:active {{ background:#666; }}
</style>
<script src="https://unpkg.com/page-flip@2.0.7/dist/js/page-flip.browser.js"></script>
</head>
<body tabindex="0">
  <div id="wrap"><div id="book">{imgs}</div></div>
  <div id="bar">
    <button id="prev">&#9664; Prev</button>
    <span id="info">1</span>
    <button id="next">Next &#9654;</button>
    <button id="mute" title="Sound on/off">&#128266;</button>
  </div>
<script>
  const total = {len(pages)};
  // Fill the whole browser window: grow the iframe, then fit pages to it
  const single = {str(SINGLE_PAGE).lower()};
  const ratio = {h} / {w};
  let H = window.innerHeight;
  try {{
    H = window.parent.innerHeight - 4;
    window.frameElement.style.height = H + 'px';
  }} catch (e) {{}}
  const availH = H - 44;                                  // minus the button bar
  const fw = Math.min(availH / ratio, window.innerWidth); // page width when fit to screen
  const bookEl = document.getElementById('book');
  bookEl.style.width = (single ? fw : Math.min(2 * fw, window.innerWidth)) + 'px';
  bookEl.style.height = (fw * ratio) + 'px';
  window.addEventListener('orientationchange', () => setTimeout(() => location.reload(), 300));

  const pf = new St.PageFlip(bookEl, {{
    width: {w}, height: {h}, size: 'stretch',
    minWidth: Math.round(fw * 0.75), maxWidth: 4000, minHeight: 200, maxHeight: 4000,
    maxShadowOpacity: 0.5, showCover: true,
    mobileScrollSupport: false, usePortrait: true, autoSize: true
  }});
  pf.loadFromHTML(document.querySelectorAll('.page'));

  const info = document.getElementById('info');
  const update = () => info.textContent = (pf.getCurrentPageIndex() + 1) + ' / ' + total;
  pf.on('flip', update); update();

  // ---- Page-turn sound ----
  const customSrc = {json.dumps(sound_src)};
  let muted = false, actx = null;
  function playFlip() {{
    if (muted) return;
    if (customSrc) {{ new Audio(customSrc).play().catch(() => {{}}); return; }}
    try {{
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      if (actx.state === 'suspended') actx.resume();
      const t = actx.currentTime, dur = 0.3;
      const buf = actx.createBuffer(1, Math.floor(actx.sampleRate * dur), actx.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 1.5);
      const src = actx.createBufferSource(); src.buffer = buf;
      const bp = actx.createBiquadFilter(); bp.type = 'bandpass'; bp.Q.value = 0.8;
      bp.frequency.setValueAtTime(1200, t);
      bp.frequency.exponentialRampToValueAtTime(5000, t + dur);
      const g = actx.createGain();
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(0.6, t + 0.05);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      src.connect(bp); bp.connect(g); g.connect(actx.destination);
      src.start(t);
    }} catch (e) {{}}
  }}
  pf.on('changeState', e => {{ if (e.data === 'flipping') playFlip(); }});
  document.getElementById('mute').onclick = (ev) => {{
    muted = !muted;
    ev.target.innerHTML = muted ? '&#128263;' : '&#128266;';
  }};

  document.getElementById('prev').onclick = () => pf.flipPrev();
  document.getElementById('next').onclick = () => pf.flipNext();

  function onKey(e) {{
    if (['ArrowRight', 'PageDown', ' '].includes(e.key)) {{ e.preventDefault(); pf.flipNext(); }}
    if (['ArrowLeft', 'PageUp'].includes(e.key)) {{ e.preventDefault(); pf.flipPrev(); }}
    if (e.key === 'Home') pf.flip(0);
    if (e.key === 'End') pf.flip(total - 1);
  }}
  window.addEventListener('keydown', onKey);
  try {{ window.parent.document.addEventListener('keydown', onKey); }} catch (e) {{}}
  document.body.focus();
</script>
</body></html>
"""


if not PDF_PATH.exists():
    st.error(f"Put your PDF in the project folder and name it **{PDF_PATH.name}**.")
    st.stop()

pages, links, w, h = pdf_to_images(str(PDF_PATH), RENDER_ZOOM, JPEG_QUALITY)
components.html(build_html(pages, links, w, h), height=VIEW_HEIGHT, scrolling=False)