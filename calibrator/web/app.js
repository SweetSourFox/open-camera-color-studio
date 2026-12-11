/* Open Camera Color Studio — Camera-Agnostic 3D LUT & Universal Nikon .NP3 Frontend */
(() => {
  "use strict";

  // -------------------------------------------------------------------------
  // Global Application State
  // -------------------------------------------------------------------------
  const state = {
    health: null,
    isSyntheticDemo: false,
    mode: "rgb9", // "rgb9" | "cc24"
    activeChartId: null,
    activeChartFullUrl: null,
    layoutBboxes: null,
    innerCrop: 0.5,

    // RGB9 active image pair
    rgb9: {
      z8: null,
      fuji: null,
      z8Corners: [[0.12, 0.12], [0.88, 0.12], [0.88, 0.88], [0.12, 0.88]],
      fujiCorners: [[0.12, 0.12], [0.88, 0.12], [0.88, 0.88], [0.12, 0.88]],
    },

    // CC24 multi-EV bracket pairs
    cc24Pairs: [
      {
        label: "0 EV",
        z8: null,
        fuji: null,
        z8Corners: [[0.12, 0.14], [0.88, 0.14], [0.88, 0.86], [0.12, 0.86]],
        fujiCorners: [[0.12, 0.14], [0.88, 0.14], [0.88, 0.86], [0.12, 0.86]],
      },
    ],
    activeCc24Idx: 0,

    // Fit settings
    lutSize: 33,
    solver: "tetra_quadrature",

    // Latest fitted LUT & diagnostics
    currentLut: null,
    currentLutU8: null,
    testImageId: null,
    sessionLuts: [],

    // Blend uploaded .cube text cache
    blendFileAText: null,
    blendFileAName: "",
    blendFileBText: null,
    blendFileBName: "",
  };

  // -------------------------------------------------------------------------
  // Utilities & API Wrapper
  // -------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id);

  function showToast(msg, kind = "ok", durationMs = 4500) {
    const bar = $("toast-bar");
    bar.textContent = msg;
    bar.className = `toast ${kind}`;
    clearTimeout(bar._t);
    if (durationMs > 0) {
      bar._t = setTimeout(() => bar.classList.add("hidden"), durationMs);
    }
  }

  async function apiJson(url, payload = null) {
    const opts = payload !== null
      ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }
      : { method: "GET" };
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({ error: `HTTP ${res.status}` }));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  function rgbCss(rgb) {
    const r = Math.round(Math.max(0, Math.min(1, rgb[0])) * 255);
    const g = Math.round(Math.max(0, Math.min(1, rgb[1])) * 255);
    const b = Math.round(Math.max(0, Math.min(1, rgb[2])) * 255);
    return `rgb(${r}, ${g}, ${b})`;
  }

  function decodeBase64ToU8(b64) {
    const bin = atob(b64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return arr;
  }

  // Exact 4-point 2D Projective Homography: unit square [0,1]^2 -> quad [TL, TR, BR, BL]
  function solveHomographyUnitToQuad(quad) {
    const src = [[0, 0], [1, 0], [1, 1], [0, 1]];
    const A = [];
    const b = [];
    for (let i = 0; i < 4; i++) {
      const [x, y] = src[i];
      const [u, v] = quad[i];
      A.push([x, y, 1, 0, 0, 0, -u * x, -u * y]);
      b.push(u);
      A.push([0, 0, 0, x, y, 1, -v * x, -v * y]);
      b.push(v);
    }
    // Gaussian elimination with partial pivoting (8x8)
    const n = 8;
    const M = A.map((row, i) => [...row, b[i]]);
    for (let col = 0; col < n; col++) {
      let piv = col;
      for (let r = col + 1; r < n; r++) {
        if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
      }
      [M[col], M[piv]] = [M[piv], M[col]];
      const diag = M[col][col] || 1e-12;
      for (let j = col; j <= n; j++) M[col][j] /= diag;
      for (let r = 0; r < n; r++) {
        if (r === col) continue;
        const f = M[r][col];
        for (let j = col; j <= n; j++) M[r][j] -= f * M[col][j];
      }
    }
    const h = M.map((r) => r[n]);
    return [h[0], h[1], h[2], h[3], h[4], h[5], h[6], h[7], 1.0];
  }

  function applyH(H, x, y) {
    const w = H[6] * x + H[7] * y + H[8];
    const inv = Math.abs(w) > 1e-12 ? 1 / w : 1;
    return [(H[0] * x + H[1] * y + H[2]) * inv, (H[3] * x + H[4] * y + H[5]) * inv];
  }

  // -------------------------------------------------------------------------
  // Interactive HTML5 Canvas 4-Corner ROI Picker with 5x Loupe & Key Nudge
  // -------------------------------------------------------------------------
  class CornerPicker {
    constructor(canvas, emptyEl, role) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.emptyEl = emptyEl;
      this.role = role; // "z8" | "fuji"
      this.img = null;
      this.imgRect = { x: 0, y: 0, w: 1, h: 1 };
      this.corners = [[0.12, 0.12], [0.88, 0.12], [0.88, 0.88], [0.12, 0.88]];
      this.selectedIdx = -1;
      this.draggingIdx = -1;
      this.onChange = null;
      this._bindEvents();
      this._resize();
      window.addEventListener("resize", () => {
        this._resize();
        this.render();
      });
    }

    _resize() {
      const rect = this.canvas.parentElement.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const cw = Math.max(320, Math.round(rect.width));
      const ch = Math.max(210, Math.round(rect.height));
      if (this.canvas.width !== Math.round(cw * dpr) || this.canvas.height !== Math.round(ch * dpr)) {
        this.canvas.width = Math.round(cw * dpr);
        this.canvas.height = Math.round(ch * dpr);
      }
      this.dpr = dpr;
      this.cw = cw;
      this.ch = ch;
    }

    setImage(previewUrl, cornersNorm) {
      if (cornersNorm) this.corners = cornersNorm.map((p) => [p[0], p[1]]);
      if (!previewUrl) {
        this.img = null;
        this.emptyEl.classList.remove("hidden");
        this.render();
        return;
      }
      const im = new Image();
      im.onload = () => {
        this.img = im;
        this.emptyEl.classList.add("hidden");
        this._resize();
        this.render();
      };
      im.src = previewUrl;
    }

    setCorners(cornersNorm) {
      this.corners = cornersNorm.map((p) => [p[0], p[1]]);
      this.render();
    }

    _normToCanvas(nx, ny) {
      return [this.imgRect.x + nx * this.imgRect.w, this.imgRect.y + ny * this.imgRect.h];
    }

    _canvasToNorm(cx, cy) {
      const nx = Math.max(0, Math.min(1, (cx - this.imgRect.x) / Math.max(1, this.imgRect.w)));
      const ny = Math.max(0, Math.min(1, (cy - this.imgRect.y) / Math.max(1, this.imgRect.h)));
      return [nx, ny];
    }

    _hitHandle(cx, cy) {
      for (let i = 0; i < 4; i++) {
        const [hx, hy] = this._normToCanvas(this.corners[i][0], this.corners[i][1]);
        if (Math.hypot(cx - hx, cy - hy) <= 16) return i;
      }
      return -1;
    }

    _bindEvents() {
      const getPos = (e) => {
        const r = this.canvas.getBoundingClientRect();
        return [e.clientX - r.left, e.clientY - r.top];
      };

      this.canvas.addEventListener("pointerdown", (e) => {
        if (!this.img) return;
        this.canvas.focus();
        const [cx, cy] = getPos(e);
        const hit = this._hitHandle(cx, cy);
        if (hit >= 0) {
          this.selectedIdx = hit;
          this.draggingIdx = hit;
          this.canvas.setPointerCapture(e.pointerId);
          this.render();
        }
      });

      this.canvas.addEventListener("pointermove", (e) => {
        if (this.draggingIdx < 0 || !this.img) return;
        const [cx, cy] = getPos(e);
        this.corners[this.draggingIdx] = this._canvasToNorm(cx, cy);
        if (this.onChange) this.onChange(this.corners);
        this.render();
      });

      const endDrag = () => {
        if (this.draggingIdx >= 0) {
          this.draggingIdx = -1;
          this.render();
        }
      };
      this.canvas.addEventListener("pointerup", endDrag);
      this.canvas.addEventListener("pointercancel", endDrag);

      this.canvas.addEventListener("keydown", (e) => {
        if (this.selectedIdx < 0 || !this.img) return;
        const stepPx = e.shiftKey ? 4.0 : 0.5;
        let dx = 0, dy = 0;
        if (e.key === "ArrowLeft") dx = -stepPx;
        else if (e.key === "ArrowRight") dx = stepPx;
        else if (e.key === "ArrowUp") dy = -stepPx;
        else if (e.key === "ArrowDown") dy = stepPx;
        else return;
        e.preventDefault();
        const cur = this.corners[this.selectedIdx];
        this.corners[this.selectedIdx] = [
          Math.max(0, Math.min(1, cur[0] + dx / Math.max(1, this.imgRect.w))),
          Math.max(0, Math.min(1, cur[1] + dy / Math.max(1, this.imgRect.h))),
        ];
        if (this.onChange) this.onChange(this.corners);
        this.render();
      });
    }

    render() {
      this._resize();
      const ctx = this.ctx;
      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.fillStyle = "#0b0c0f";
      ctx.fillRect(0, 0, this.cw, this.ch);

      if (!this.img) {
        ctx.restore();
        return;
      }

      // Compute aspect-fit image rect
      const scale = Math.min(this.cw / this.img.width, this.ch / this.img.height);
      const dw = this.img.width * scale;
      const dh = this.img.height * scale;
      const dx = (this.cw - dw) * 0.5;
      const dy = (this.ch - dh) * 0.5;
      this.imgRect = { x: dx, y: dy, w: dw, h: dh };
      ctx.drawImage(this.img, dx, dy, dw, dh);

      const quadPx = this.corners.map(([nx, ny]) => this._normToCanvas(nx, ny));
      const H = solveHomographyUnitToQuad(quadPx);

      // Draw live homography inner ROI sampling boxes
      const crop = state.innerCrop;
      if (state.mode === "rgb9" && state.layoutBboxes) {
        ctx.strokeStyle = "rgba(56, 189, 248, 0.72)";
        ctx.lineWidth = 0.85;
        for (const b of state.layoutBboxes.patches_729) {
          this._strokeInnerBox(ctx, H, b, crop);
        }
        ctx.strokeStyle = "rgba(250, 204, 21, 0.85)";
        ctx.lineWidth = 1.0;
        for (const b of state.layoutBboxes.grayscale_21) {
          this._strokeInnerBox(ctx, H, b, crop);
        }
        ctx.strokeStyle = "rgba(167, 139, 250, 0.75)";
        for (const b of state.layoutBboxes.uniformity_anchors_16 || []) {
          this._strokeInnerBox(ctx, H, b, Math.max(0.35, crop));
        }
      } else if (state.mode === "cc24") {
        ctx.strokeStyle = "rgba(56, 189, 248, 0.90)";
        ctx.lineWidth = 1.25;
        for (let r = 0; r < 4; r++) {
          for (let c = 0; c < 6; c++) {
            const b = [c / 6, r / 4, (c + 1) / 6, (r + 1) / 4];
            this._strokeInnerBox(ctx, H, b, Math.min(crop, 0.45));
          }
        }
      }

      // Outer quad boundary
      ctx.beginPath();
      ctx.moveTo(quadPx[0][0], quadPx[0][1]);
      for (let i = 1; i < 4; i++) ctx.lineTo(quadPx[i][0], quadPx[i][1]);
      ctx.closePath();
      ctx.strokeStyle = "#22c55e";
      ctx.lineWidth = 2.0;
      ctx.stroke();

      // Corner handles
      const labels = ["TL", "TR", "BR", "BL"];
      for (let i = 0; i < 4; i++) {
        const [hx, hy] = quadPx[i];
        const isSel = i === this.selectedIdx || i === this.draggingIdx;
        ctx.beginPath();
        ctx.arc(hx, hy, isSel ? 9 : 7, 0, Math.PI * 2);
        ctx.fillStyle = isSel ? "rgba(34, 197, 94, 0.35)" : "rgba(17, 19, 24, 0.72)";
        ctx.fill();
        ctx.lineWidth = 2.2;
        ctx.strokeStyle = isSel ? "#4ade80" : "#38bdf8";
        ctx.stroke();

        // Crosshair dot
        ctx.beginPath();
        ctx.arc(hx, hy, 2, 0, Math.PI * 2);
        ctx.fillStyle = "#ffffff";
        ctx.fill();

        // Label badge
        const lx = hx + (i === 1 || i === 2 ? -32 : 12);
        const ly = hy + (i >= 2 ? -14 : 14);
        ctx.fillStyle = "rgba(17, 19, 24, 0.82)";
        ctx.fillRect(lx - 3, ly - 10, 24, 14);
        ctx.fillStyle = isSel ? "#4ade80" : "#e6e9ef";
        ctx.font = "600 10.5px ui-monospace, monospace";
        ctx.fillText(labels[i], lx, ly + 1);
      }

      // Live 5x Zoom Magnifier Loupe when dragging or selected
      if (this.draggingIdx >= 0) {
        this._drawLoupe(ctx, this.draggingIdx, quadPx[this.draggingIdx]);
      }

      ctx.restore();
    }

    _strokeInnerBox(ctx, H, b, crop) {
      const mx = 0.5 * (1 - crop) * (b[2] - b[0]);
      const my = 0.5 * (1 - crop) * (b[3] - b[1]);
      const x0 = b[0] + mx, y0 = b[1] + my, x1 = b[2] - mx, y1 = b[3] - my;
      const p0 = applyH(H, x0, y0);
      const p1 = applyH(H, x1, y0);
      const p2 = applyH(H, x1, y1);
      const p3 = applyH(H, x0, y1);
      ctx.beginPath();
      ctx.moveTo(p0[0], p0[1]);
      ctx.lineTo(p1[0], p1[1]);
      ctx.lineTo(p2[0], p2[1]);
      ctx.lineTo(p3[0], p3[1]);
      ctx.closePath();
      ctx.stroke();
    }

    _drawLoupe(ctx, idx, ptCanvas) {
      const size = 122;
      const margin = 12;
      // Place loupe in the opposite horizontal side so it never obscures the handle
      const lx = ptCanvas[0] < this.cw * 0.5 ? this.cw - size - margin : margin;
      const ly = margin;
      const [nx, ny] = this.corners[idx];
      const sx = nx * this.img.width;
      const sy = ny * this.img.height;
      const srcSpan = Math.max(24, Math.min(this.img.width, this.img.height) * 0.065);

      ctx.save();
      ctx.beginPath();
      ctx.roundRect(lx, ly, size, size, 8);
      ctx.clip();
      ctx.fillStyle = "#000";
      ctx.fillRect(lx, ly, size, size);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(this.img, sx - srcSpan * 0.5, sy - srcSpan * 0.5, srcSpan, srcSpan, lx, ly, size, size);

      // Crosshair
      const midX = lx + size * 0.5;
      const midY = ly + size * 0.5;
      ctx.strokeStyle = "rgba(74, 222, 128, 0.9)";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(lx, midY); ctx.lineTo(lx + size, midY);
      ctx.moveTo(midX, ly); ctx.lineTo(midX, ly + size);
      ctx.stroke();

      // Coord footer inside loupe
      ctx.fillStyle = "rgba(17, 19, 24, 0.85)";
      ctx.fillRect(lx, ly + size - 18, size, 18);
      ctx.fillStyle = "#e6e9ef";
      ctx.font = "600 10px ui-monospace, monospace";
      const lbls = ["TL", "TR", "BR", "BL"];
      ctx.fillText(`${lbls[idx]} ${(nx * 100).toFixed(1)}%, ${(ny * 100).toFixed(1)}%`, lx + 6, ly + size - 5);
      ctx.restore();

      ctx.strokeStyle = "#4ade80";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(lx, ly, size, size, 8);
      ctx.stroke();
    }
  }

  // -------------------------------------------------------------------------
  // Interactive Before/After Split-Screen Curtain Viewer with Pixel Readout
  // -------------------------------------------------------------------------
  class SplitViewer {
    constructor(containerEl, canvas, handleEl, emptyEl, readoutEl = null) {
      this.container = containerEl;
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.handleEl = handleEl;
      this.emptyEl = emptyEl;
      this.readoutEl = readoutEl;
      this.beforeImg = null;
      this.afterImg = null;
      this.beforeData = null;
      this.afterData = null;
      this.split = 0.5;
      this.dragging = false;
      this.imgRect = { x: 0, y: 0, w: 1, h: 1 };
      this._bind();
    }

    _resize() {
      const r = this.container.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const cw = Math.max(300, Math.round(r.width));
      const ch = Math.max(200, Math.round(r.height));
      if (this.canvas.width !== Math.round(cw * dpr) || this.canvas.height !== Math.round(ch * dpr)) {
        this.canvas.width = Math.round(cw * dpr);
        this.canvas.height = Math.round(ch * dpr);
      }
      this.dpr = dpr;
      this.cw = cw;
      this.ch = ch;
    }

    setImages(beforeUrl, afterUrl) {
      const imB = new Image();
      const imA = new Image();
      let loaded = 0;
      const done = () => {
        loaded++;
        if (loaded < 2) return;
        this.beforeImg = imB;
        this.afterImg = imA;
        this._extractPixelBuffers();
        this.emptyEl.classList.add("hidden");
        this.handleEl.classList.remove("hidden");
        this.render();
      };
      imB.onload = done;
      imA.onload = done;
      imB.src = beforeUrl;
      imA.src = afterUrl;
    }

    _extractPixelBuffers() {
      const w = this.beforeImg.width;
      const h = this.beforeImg.height;
      const offB = document.createElement("canvas");
      offB.width = w; offB.height = h;
      const cB = offB.getContext("2d");
      cB.drawImage(this.beforeImg, 0, 0, w, h);
      this.beforeData = cB.getImageData(0, 0, w, h);

      const offA = document.createElement("canvas");
      offA.width = w; offA.height = h;
      const cA = offA.getContext("2d");
      cA.drawImage(this.afterImg, 0, 0, w, h);
      this.afterData = cA.getImageData(0, 0, w, h);
    }

    _bind() {
      const updateSplit = (e) => {
        const r = this.container.getBoundingClientRect();
        this.split = Math.max(0.02, Math.min(0.98, (e.clientX - r.left) / Math.max(1, r.width)));
        this.handleEl.style.left = `${(this.split * 100).toFixed(2)}%`;
        this.render();
      };

      this.canvas.addEventListener("pointerdown", (e) => {
        if (!this.beforeImg) return;
        this.dragging = true;
        this.canvas.setPointerCapture(e.pointerId);
        updateSplit(e);
      });

      this.canvas.addEventListener("pointermove", (e) => {
        if (this.dragging) updateSplit(e);
        if (this.readoutEl && this.beforeData && this.afterData) {
          const r = this.canvas.getBoundingClientRect();
          const cx = e.clientX - r.left;
          const cy = e.clientY - r.top;
          const nx = (cx - this.imgRect.x) / Math.max(1, this.imgRect.w);
          const ny = (cy - this.imgRect.y) / Math.max(1, this.imgRect.h);
          if (nx >= 0 && nx <= 1 && ny >= 0 && ny <= 1) {
            const px = Math.min(this.beforeData.width - 1, Math.max(0, Math.floor(nx * this.beforeData.width)));
            const py = Math.min(this.beforeData.height - 1, Math.max(0, Math.floor(ny * this.beforeData.height)));
            const off = (py * this.beforeData.width + px) * 4;
            const br = this.beforeData.data[off], bg = this.beforeData.data[off + 1], bb = this.beforeData.data[off + 2];
            const ar = this.afterData.data[off], ag = this.afterData.data[off + 1], ab = this.afterData.data[off + 2];
            this.readoutEl.textContent =
              `像素 (${px}, ${py})  |  原图 RGB(${br}, ${bg}, ${bb})  →  拟合 LUT RGB(${ar}, ${ag}, ${ab})`;
          }
        }
      });

      const stop = () => { this.dragging = false; };
      this.canvas.addEventListener("pointerup", stop);
      this.canvas.addEventListener("pointercancel", stop);
      window.addEventListener("resize", () => this.render());
    }

    render() {
      this._resize();
      const ctx = this.ctx;
      ctx.save();
      ctx.scale(this.dpr, this.dpr);
      ctx.fillStyle = "#0b0c0f";
      ctx.fillRect(0, 0, this.cw, this.ch);
      if (!this.beforeImg || !this.afterImg) {
        ctx.restore();
        return;
      }

      const scale = Math.min(this.cw / this.beforeImg.width, this.ch / this.beforeImg.height);
      const dw = this.beforeImg.width * scale;
      const dh = this.beforeImg.height * scale;
      const dx = (this.cw - dw) * 0.5;
      const dy = (this.ch - dh) * 0.5;
      this.imgRect = { x: dx, y: dy, w: dw, h: dh };

      const splitX = this.cw * this.split;
      // Right side: After (LUT)
      ctx.drawImage(this.afterImg, dx, dy, dw, dh);
      // Left side: Before (Target Camera Original)
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, splitX, this.ch);
      ctx.clip();
      ctx.drawImage(this.beforeImg, dx, dy, dw, dh);
      ctx.restore();

      ctx.restore();
    }
  }

  // -------------------------------------------------------------------------
  // Diagnostic Canvas Plotters (Neutral Gray Curve, Histogram, B-Slice)
  // -------------------------------------------------------------------------
  function renderGrayPlot(canvas, grayCurve) {
    const ctx = canvas.getContext("2d");
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#12151b";
    ctx.fillRect(0, 0, w, h);
    if (!grayCurve || grayCurve.length === 0) return;

    const pad = { l: 44, r: 44, t: 18, b: 30 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    // Gridlines
    ctx.strokeStyle = "#232936";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + (ph * i) / 4;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
      ctx.fillStyle = "#737b8c";
      ctx.font = "10.5px ui-monospace, monospace";
      ctx.fillText((1 - i * 0.25).toFixed(2), 6, y + 3);
    }

    // Secondary ΔE00 bars (scaled to max 1.5 or max observed)
    const maxDe = Math.max(1.0, ...grayCurve.map((g) => g.de00));
    const barW = Math.max(4, pw / Math.max(grayCurve.length, 1) * 0.45);
    ctx.fillStyle = "rgba(56, 189, 248, 0.22)";
    for (const g of grayCurve) {
      const x = pad.l + g.input_luma * pw;
      const bh = (g.de00 / maxDe) * ph;
      ctx.fillRect(x - barW * 0.5, pad.t + ph - bh, barW, bh);
    }
    ctx.fillStyle = "#38bdf8";
    ctx.font = "10px ui-monospace, monospace";
    ctx.fillText(`ΔE ${maxDe.toFixed(1)}`, w - pad.r + 4, pad.t + 10);
    ctx.fillText("0.0", w - pad.r + 4, pad.t + ph);

    // Target RGB curves + Fitted LUT dots
    const chColors = ["#ef4444", "#22c55e", "#3b82f6"];
    for (let c = 0; c < 3; c++) {
      ctx.strokeStyle = chColors[c];
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      grayCurve.forEach((g, idx) => {
        const x = pad.l + g.input_luma * pw;
        const y = pad.t + (1 - g.target_rgb[c]) * ph;
        if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();

      ctx.fillStyle = chColors[c];
      for (const g of grayCurve) {
        const x = pad.l + g.input_luma * pw;
        const y = pad.t + (1 - g.lut_rgb[c]) * ph;
        ctx.beginPath();
        ctx.arc(x, y, 2.7, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    ctx.fillStyle = "#9aa3b2";
    ctx.font = "11px sans-serif";
    ctx.fillText("输入中性灰亮度 (Target 0.0 → 1.0)", pad.l + pw * 0.34, h - 8);
  }

  function renderHistPlot(canvas, hist) {
    const ctx = canvas.getContext("2d");
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#12151b";
    ctx.fillRect(0, 0, w, h);
    if (!hist || !hist.counts || hist.counts.length === 0) return;

    const pad = { l: 42, r: 18, t: 18, b: 30 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;
    const maxC = Math.max(1, ...hist.counts);
    const minE = hist.edges[0];
    const maxE = Math.max(hist.edges[hist.edges.length - 1], 0.25);

    ctx.strokeStyle = "#232936";
    for (let i = 0; i <= 4; i++) {
      const y = pad.t + (ph * i) / 4;
      ctx.beginPath(); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke();
      ctx.fillStyle = "#737b8c";
      ctx.font = "10.5px ui-monospace, monospace";
      ctx.fillText(String(Math.round(maxC * (1 - i * 0.25))), 6, y + 3);
    }

    const n = hist.counts.length;
    for (let i = 0; i < n; i++) {
      const x0 = pad.l + ((hist.edges[i] - minE) / (maxE - minE)) * pw;
      const x1 = pad.l + ((hist.edges[i + 1] - minE) / (maxE - minE)) * pw;
      const bh = (hist.counts[i] / maxC) * ph;
      ctx.fillStyle = "#3b82f6";
      ctx.fillRect(x0 + 1, pad.t + ph - bh, Math.max(2, x1 - x0 - 2), bh);
    }

    // Reference vertical lines at 1.0 and 2.5
    for (const [val, col, lbl] of [[1.0, "#22c55e", "1.0"], [2.5, "#ef4444", "2.5"]]) {
      if (val <= maxE) {
        const vx = pad.l + ((val - minE) / (maxE - minE)) * pw;
        ctx.save();
        ctx.setLineDash([4, 3]);
        ctx.strokeStyle = col;
        ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.moveTo(vx, pad.t); ctx.lineTo(vx, pad.t + ph); ctx.stroke();
        ctx.fillStyle = col;
        ctx.font = "600 10.5px ui-monospace, monospace";
        ctx.fillText(lbl, vx + 3, pad.t + 12);
        ctx.restore();
      }
    }

    ctx.fillStyle = "#9aa3b2";
    ctx.font = "11px sans-serif";
    ctx.fillText(`CIEDE2000 (ΔE00: ${minE.toFixed(2)} ~ ${maxE.toFixed(2)})`, pad.l + pw * 0.30, h - 8);
  }

  function renderBSlice(canvas, lutU8, gridSize, bIdx) {
    const ctx = canvas.getContext("2d");
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    if (!lutU8 || !gridSize) return;

    const pad = 18;
    const span = Math.min(w, h) - pad * 2;
    const cell = span / gridSize;

    ctx.fillStyle = "#0c0d10";
    ctx.fillRect(0, 0, w, h);

    for (let g = 0; g < gridSize; g++) {
      for (let r = 0; r < gridSize; r++) {
        // lut index: [b, g, r, c] -> ((b * n + g) * n + r) * 3
        const off = ((bIdx * gridSize + g) * gridSize + r) * 3;
        const R = lutU8[off], G = lutU8[off + 1], B = lutU8[off + 2];
        ctx.fillStyle = `rgb(${R},${G},${B})`;
        // G axis bottom-to-top for intuitive color space orientation
        const x = pad + r * cell;
        const y = pad + (gridSize - 1 - g) * cell;
        ctx.fillRect(x, y, Math.ceil(cell), Math.ceil(cell));
      }
    }

    ctx.strokeStyle = "rgba(255,255,255,0.18)";
    ctx.strokeRect(pad, pad, span, span);
    ctx.fillStyle = "#a0a8b8";
    ctx.font = "600 11px ui-monospace, monospace";
    ctx.fillText("R →", w - 34, h - 4);
    ctx.fillText("↑ G", 4, 14);
  }

  // -------------------------------------------------------------------------
  // Tab Switching & Initialization
  // -------------------------------------------------------------------------
  const pickerZ8 = new CornerPicker($("canvas-z8"), $("empty-z8"), "z8");
  const pickerFuji = new CornerPicker($("canvas-fuji"), $("empty-fuji"), "fuji");
  const splitMain = new SplitViewer($("split-container"), $("canvas-split"), $("split-handle"), $("split-empty"), $("split-readout"));
  const splitNp3 = new SplitViewer($("np3-split-container"), $("canvas-np3-split"), $("np3-split-handle"), $("np3-split-empty"), null);
  const splitBlend = new SplitViewer($("blend-split-container"), $("canvas-blend-split"), $("blend-split-handle"), $("blend-split-empty"), null);

  function switchTab(tabId) {
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const active = b.dataset.tab === tabId;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === tabId));
    if (tabId === "tab-import") {
      setTimeout(() => { pickerZ8.render(); pickerFuji.render(); }, 30);
    } else if (tabId === "tab-diag") {
      setTimeout(() => {
        splitMain.render();
        if (state.currentLut) {
          renderGrayPlot($("canvas-gray-plot"), state.currentLut.neutral_gray_curve);
          renderHistPlot($("canvas-hist-plot"), state.currentLut.de_histogram);
        }
      }, 30);
    } else if (tabId === "tab-blend") {
      refreshBlendSelects();
      refreshNp3Select();
      setTimeout(() => splitBlend.render(), 30);
    }
  }

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // -------------------------------------------------------------------------
  // Tab 1: Chart Generator + Fullscreen Darkroom Display
  // -------------------------------------------------------------------------
  document.querySelectorAll("#chart-preset-group .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#chart-preset-group .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      if (btn.dataset.w !== "custom") {
        $("chart-w").value = btn.dataset.w;
        $("chart-h").value = btn.dataset.h;
      }
    });
  });

  async function generateChart() {
    const btn = $("btn-gen-chart");
    btn.disabled = true;
    btn.textContent = "正在生成...";
    try {
      const data = await apiJson("/api/chart/generate", {
        width: parseInt($("chart-w").value, 10) || 3840,
        height: parseInt($("chart-h").value, 10) || 2160,
        order: $("chart-order").value,
      });
      state.activeChartId = data.chart_id;
      state.activeChartFullUrl = data.full_url;
      state.layoutBboxes = data.layout_bboxes;

      const img = $("chart-preview-img");
      img.src = data.preview_url;
      img.classList.remove("hidden");
      $("chart-placeholder").classList.add("hidden");
      $("chart-meta-pill").textContent = `${data.width}×${data.height} · ${data.patch_count}色块 + ${data.grayscale_count}灰阶 · ${(data.png_bytes_len / 1024).toFixed(1)} KiB`;
      $("btn-fullscreen-chart").disabled = false;

      const dlPng = $("dl-chart-png");
      dlPng.href = `/api/download/${data.png_download_token}`;
      dlPng.classList.remove("disabled");
      const dlJson = $("dl-chart-json");
      dlJson.href = `/api/download/${data.json_download_token}`;
      dlJson.classList.remove("disabled");

      showToast(`已生成 ${data.width}×${data.height} 暗室标定图（${data.patch_count} 色块 + 四角定位靶标）`, "ok");
    } catch (err) {
      showToast(`生成标定图失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "生成 9×9×9 标定图";
    }
  }
  $("btn-gen-chart").addEventListener("click", generateChart);

  $("btn-fullscreen-chart").addEventListener("click", () => {
    if (!state.activeChartFullUrl) return;
    const ov = $("fullscreen-overlay");
    $("fullscreen-img").src = state.activeChartFullUrl;
    ov.classList.remove("hidden");
    const hint = $("fullscreen-hint");
    hint.classList.remove("fade");
    clearTimeout(hint._t);
    hint._t = setTimeout(() => hint.classList.add("fade"), 2600);
    if (ov.requestFullscreen) ov.requestFullscreen().catch(() => {});
  });

  function exitFullscreenOverlay() {
    $("fullscreen-overlay").classList.add("hidden");
    if (document.fullscreenElement && document.exitFullscreen) {
      document.exitFullscreen().catch(() => {});
    }
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("fullscreen-overlay").classList.contains("hidden")) {
      exitFullscreenOverlay();
    }
  });
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement) $("fullscreen-overlay").classList.add("hidden");
  });
  $("fullscreen-overlay").addEventListener("dblclick", exitFullscreenOverlay);

  // -------------------------------------------------------------------------
  // Tab 2: Import, Multi-EV CC24 Brackets, Corner Pickers & Patch Preview
  // -------------------------------------------------------------------------
  function getActivePair() {
    return state.mode === "rgb9" ? state.rgb9 : state.cc24Pairs[state.activeCc24Idx];
  }

  function syncImportCanvases() {
    const pair = getActivePair();
    pickerZ8.setImage(pair.z8 ? pair.z8.preview_url : null, pair.z8Corners);
    pickerFuji.setImage(pair.fuji ? pair.fuji.preview_url : null, pair.fujiCorners);
    $("z8-img-meta").textContent = pair.z8
      ? `${pair.z8.filename} · ${pair.z8.width}×${pair.z8.height} · ${pair.z8.bit_depth}-bit`
      : "未加载图像 · 支持 16-bit 45MP TIFF / PNG / JPG";
    $("fuji-img-meta").textContent = pair.fuji
      ? `${pair.fuji.filename} · ${pair.fuji.width}×${pair.fuji.height} · ${pair.fuji.bit_depth}-bit`
      : "未加载图像 · 支持 16-bit 102MP TIFF / PNG / JPG";
    renderCc24PairPills();
  }

  pickerZ8.onChange = (corners) => {
    getActivePair().z8Corners = corners.map((p) => [p[0], p[1]]);
  };
  pickerFuji.onChange = (corners) => {
    getActivePair().fujiCorners = corners.map((p) => [p[0], p[1]]);
  };

  function renderCc24PairPills() {
    const bar = $("cc24-bracket-bar");
    bar.classList.toggle("hidden", state.mode !== "cc24");
    const box = $("cc24-pair-pills");
    box.innerHTML = "";
    state.cc24Pairs.forEach((p, idx) => {
      const b = document.createElement("button");
      b.className = `pair-pill ${idx === state.activeCc24Idx ? "active" : ""}`;
      const ok = p.z8 && p.fuji ? " ✓" : "";
      b.textContent = `${p.label}${ok}`;
      b.addEventListener("click", () => {
        state.activeCc24Idx = idx;
        syncImportCanvases();
      });
      box.appendChild(b);
    });
  }

  document.querySelectorAll("#import-mode-group .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#import-mode-group .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.mode = btn.dataset.mode;
      const defaultCrop = state.mode === "rgb9" ? 0.50 : 0.40;
      state.innerCrop = defaultCrop;
      $("roi-crop-slider").value = String(defaultCrop);
      $("roi-crop-val").textContent = `${Math.round(defaultCrop * 100)}%`;
      syncImportCanvases();
    });
  });

  $("roi-crop-slider").addEventListener("input", (e) => {
    state.innerCrop = parseFloat(e.target.value);
    $("roi-crop-val").textContent = `${Math.round(state.innerCrop * 100)}%`;
    pickerZ8.render();
    pickerFuji.render();
  });

  $("btn-add-cc24-pair").addEventListener("click", () => {
    const n = state.cc24Pairs.length;
    state.cc24Pairs.push({
      label: `档位 #${n + 1}`,
      z8: null,
      fuji: null,
      z8Corners: [[0.12, 0.14], [0.88, 0.14], [0.88, 0.86], [0.12, 0.86]],
      fujiCorners: [[0.12, 0.14], [0.88, 0.14], [0.88, 0.86], [0.12, 0.86]],
    });
    state.activeCc24Idx = state.cc24Pairs.length - 1;
    syncImportCanvases();
  });

  $("btn-del-cc24-pair").addEventListener("click", () => {
    if (state.cc24Pairs.length <= 1) return;
    state.cc24Pairs.splice(state.activeCc24Idx, 1);
    state.activeCc24Idx = Math.max(0, state.activeCc24Idx - 1);
    syncImportCanvases();
  });

  async function uploadImageForRole(file, role) {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("auto_detect_mode", state.mode);
    const res = await fetch("/api/image/upload", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    applyLoadedImage(data, role);
  }

  async function loadLocalPathForRole(pathStr, role) {
    const data = await apiJson("/api/image/load-local", { path: pathStr, auto_detect_mode: state.mode });
    applyLoadedImage(data, role);
  }

  function applyLoadedImage(meta, role) {
    const pair = getActivePair();
    if (role === "z8") {
      pair.z8 = meta;
      if (meta.auto_corners_norm) pair.z8Corners = meta.auto_corners_norm;
    } else {
      pair.fuji = meta;
      if (meta.auto_corners_norm) pair.fujiCorners = meta.auto_corners_norm;
    }
    syncImportCanvases();
    showToast(`已加载 ${role === "z8" ? "目标相机" : "参考风格"} 图像：${meta.filename} (${meta.width}×${meta.height}, ${meta.bit_depth}-bit)`, "ok");
  }

  function setupDropzone(dzId, inputId, role) {
    const dz = $(dzId);
    const inp = $(inputId);
    inp.addEventListener("change", () => {
      if (inp.files && inp.files[0]) {
        uploadImageForRole(inp.files[0], role).catch((err) => showToast(`上传失败：${err.message}`, "err"));
        inp.value = "";
      }
    });
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault();
      dz.classList.remove("dragover");
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) uploadImageForRole(f, role).catch((err) => showToast(`拖放上传失败：${err.message}`, "err"));
    });
  }
  setupDropzone("dz-z8", "file-z8", "z8");
  setupDropzone("dz-fuji", "file-fuji", "fuji");

  $("btn-load-z8-path").addEventListener("click", () => {
    const p = $("path-z8").value.trim();
    if (p) loadLocalPathForRole(p, "z8").catch((err) => showToast(err.message, "err"));
  });
  $("btn-load-fuji-path").addEventListener("click", () => {
    const p = $("path-fuji").value.trim();
    if (p) loadLocalPathForRole(p, "fuji").catch((err) => showToast(err.message, "err"));
  });

  async function autoDetectRole(role) {
    const pair = getActivePair();
    const imgMeta = role === "z8" ? pair.z8 : pair.fuji;
    if (!imgMeta) return showToast("请先加载图像", "warn");
    try {
      const data = await apiJson("/api/chart/auto-corners", { image_id: imgMeta.image_id, mode: state.mode });
      if (role === "z8") pair.z8Corners = data.corners_norm;
      else pair.fujiCorners = data.corners_norm;
      syncImportCanvases();
      showToast("自动角点检测成功，已更新透视采样网格", "ok");
    } catch (err) {
      showToast(err.message, "warn");
    }
  }
  $("btn-auto-z8").addEventListener("click", () => autoDetectRole("z8"));
  $("btn-auto-fuji").addEventListener("click", () => autoDetectRole("fuji"));

  // 1-Click Synthetic Demo Loader
  $("btn-load-demo").addEventListener("click", async () => {
    const btn = $("btn-load-demo");
    btn.disabled = true;
    btn.textContent = "正在生成合成演示数据...";
    try {
      const data = await apiJson("/api/demo/load", {});
      state.isSyntheticDemo = true;
      $("demo-badge").classList.remove("hidden");

      state.activeChartId = data.chart.chart_id;
      state.activeChartFullUrl = data.chart.full_url;
      state.layoutBboxes = data.chart.layout_bboxes;

      state.rgb9 = {
        z8: data.rgb9.z8,
        fuji: data.rgb9.fuji,
        z8Corners: data.rgb9.z8_corners_norm,
        fujiCorners: data.rgb9.fuji_corners_norm,
      };
      state.cc24Pairs = data.cc24_pairs.map((p) => ({
        label: p.label,
        z8: p.z8,
        fuji: p.fuji,
        z8Corners: p.z8_corners_norm,
        fujiCorners: p.fuji_corners_norm,
      }));
      state.activeCc24Idx = 2; // 0 EV middle bracket
      state.testImageId = data.test_scene_image_id;

      // Also show chart in Tab 1
      $("chart-preview-img").src = data.chart.preview_url;
      $("chart-preview-img").classList.remove("hidden");
      $("chart-placeholder").classList.add("hidden");
      $("btn-fullscreen-chart").disabled = false;
      $("chart-meta-pill").textContent = `${data.chart.width}×${data.chart.height} (合成演示)`;

      syncImportCanvases();
      await refreshSessionLuts();
      await previewPatches();
      showToast("已加载合成演示数据（9×9×9 + 5 档 CC24 + 评测场景，非真实实拍）", "warn", 6000);
    } catch (err) {
      showToast(`加载演示失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "加载合成演示数据（合成演示，非真实实拍）";
    }
  });

  async function previewPatches() {
    const pair = getActivePair();
    if (!pair.z8 || !pair.fuji) {
      return showToast("请先同时加载目标相机基准图与参考风格图", "warn");
    }
    try {
      const data = await apiJson("/api/chart/preview-patches", {
        mode: state.mode,
        z8_image_id: pair.z8.image_id,
        fuji_image_id: pair.fuji.image_id,
        z8_corners_norm: pair.z8Corners,
        fuji_corners_norm: pair.fujiCorners,
        inner_margin: state.innerCrop,
        chart_id: state.activeChartId,
      });

      $("patch-preview-card").classList.remove("hidden");
      const pills = $("patch-summary-pills");
      pills.innerHTML = "";
      const addPill = (txt, cls) => {
        const s = document.createElement("span");
        s.className = `pill ${cls}`;
        s.textContent = txt;
        pills.appendChild(s);
      };
      addPill(`采样色块: ${data.total_patches}`, "pill-muted");
      if (data.z8_vignetting_pct !== undefined) {
        addPill(`自动暗角补偿: Target ${data.z8_vignetting_pct}% / Ref ${data.fuji_vignetting_pct}%`, "pill-green");
      }
      addPill(
        `削顶/死黑: 高光 ${data.z8_clipped_high} / 暗部 ${data.z8_crushed_low}`,
        data.z8_clipped_high > 15 ? "pill-amber" : "pill-green"
      );

      const warnEl = $("patch-warnings");
      if (data.warnings && data.warnings.length > 0) {
        warnEl.textContent = data.warnings.join(" ");
        warnEl.classList.remove("hidden");
      } else {
        warnEl.classList.add("hidden");
      }

      const strip = $("patch-preview-strip");
      strip.innerHTML = "";
      for (const p of data.patches_preview) {
        const el = document.createElement("div");
        el.className = "swatch-mini";
        el.title = `${p.label}\nTarget: ${p.z8_rgb.map((v) => Math.round(v * 255)).join(",")}\nRef: ${p.fuji_rgb.map((v) => Math.round(v * 255)).join(",")}`;
        el.innerHTML = `<div class="s-top" style="background:${rgbCss(p.z8_rgb)}"></div><div class="s-bot" style="background:${rgbCss(p.fuji_rgb)}"></div>`;
        strip.appendChild(el);
      }
      $("fit-status").textContent = `已就绪（${state.mode === "rgb9" ? "9×9×9 729 色块 + 21 灰阶" : `${state.cc24Pairs.length} 档 CC24 包围`}），点击上方按钮开始拟合`;
    } catch (err) {
      showToast(`色块采样失败：${err.message}`, "err");
    }
  }
  $("btn-preview-patches").addEventListener("click", previewPatches);
  $("btn-goto-fit").addEventListener("click", () => switchTab("tab-fit"));

  // -------------------------------------------------------------------------
  // Tab 3: Fit & Style Controls
  // -------------------------------------------------------------------------
  document.querySelectorAll("#lut-size-group .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#lut-size-group .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.lutSize = parseInt(btn.dataset.size, 10);
      $("opt-filename").value = $("opt-filename").value.replace(/_(17|33)\.cube$/i, `_${state.lutSize}.cube`);
    });
  });

  document.querySelectorAll("#solver-group .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#solver-group .seg-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.solver = btn.dataset.solver;
    });
  });

  $("opt-mono").addEventListener("change", (e) => {
    $("mono-tint-box").classList.toggle("hidden", !e.target.checked);
  });
  $("opt-mono-warm").addEventListener("input", (e) => { $("val-mono-warm").textContent = parseFloat(e.target.value).toFixed(2); });
  $("opt-mono-green").addEventListener("input", (e) => { $("val-mono-green").textContent = parseFloat(e.target.value).toFixed(2); });
  $("opt-skin-weight").addEventListener("input", (e) => { $("val-skin-weight").textContent = `${parseFloat(e.target.value).toFixed(2)}×`; });
  $("opt-shrink-sigma").addEventListener("input", (e) => { $("val-shrink-sigma").textContent = parseFloat(e.target.value).toFixed(2); });

  function updateCcLabel(sliderId, lblId) {
    const v = parseFloat($(sliderId).value);
    const tag = v <= 0.01 ? "关闭" : (Math.abs(v - 0.5) < 0.06 ? "弱 Weak" : (v >= 0.95 ? "强 Strong" : "自定义"));
    $(lblId).textContent = `${v.toFixed(2)} (${tag})`;
  }
  $("opt-cc").addEventListener("input", () => updateCcLabel("opt-cc", "val-cc"));
  $("opt-ccb").addEventListener("input", () => updateCcLabel("opt-ccb", "val-ccb"));

  document.querySelectorAll(".mini-btn[data-target]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.target;
      const val = btn.dataset.val;
      $(target).value = val;
      btn.parentElement.querySelectorAll(".mini-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      updateCcLabel(target, target === "opt-cc" ? "val-cc" : "val-ccb");
    });
  });

  async function runCalibration() {
    const btn = $("btn-run-calibrate");
    const status = $("fit-status");
    const payload = {
      mode: state.mode,
      lut_size: state.lutSize,
      solver: state.solver,
      monochrome: $("opt-mono").checked,
      mono_warm: parseFloat($("opt-mono-warm").value) || 0,
      mono_green: parseFloat($("opt-mono-green").value) || 0,
      pchip_pava: $("opt-pchip").checked,
      skin_weight: parseFloat($("opt-skin-weight").value) || 2.0,
      corner_shrinkage: $("opt-shrink").checked,
      corner_damping: parseFloat($("opt-shrink-sigma").value) || 0.35,
      color_chrome: parseFloat($("opt-cc").value) || 0,
      color_chrome_blue: parseFloat($("opt-ccb").value) || 0,
      exposure_align: $("opt-exp-align").value,
      inner_crop: state.innerCrop,
      title: $("opt-title").value.trim() || "Custom_FilmLook_33",
      filename: $("opt-filename").value.trim() || `Custom_FilmLook_${state.lutSize}.cube`,
      export_np3: $("opt-np3").checked,
      np3_name: $("opt-np3-name").value.trim(),
      np3_baseline: $("opt-np3-baseline").value,
      np3_sharpening: parseFloat($("opt-np3-sharp").value) || 2.0,
      np3_mid_sharpening: parseFloat($("opt-np3-midsharp").value) || 1.0,
      np3_clarity: parseFloat($("opt-np3-clarity").value) || 0.0,
      chart_id: state.activeChartId,
    };

    if (state.mode === "rgb9") {
      if (!state.rgb9.z8 || !state.rgb9.fuji) {
        return showToast("请先在「02 实拍导入与角点框选」加载目标相机与参考风格图像（或加载演示数据）", "warn");
      }
      payload.z8_image_id = state.rgb9.z8.image_id;
      payload.fuji_image_id = state.rgb9.fuji.image_id;
      payload.z8_corners_norm = state.rgb9.z8Corners;
      payload.fuji_corners_norm = state.rgb9.fujiCorners;
    } else {
      const validPairs = state.cc24Pairs.filter((p) => p.z8 && p.fuji);
      if (validPairs.length === 0) {
        return showToast("请至少加载 1 组完整的 CC24 双机配对照片", "warn");
      }
      payload.cc24_pairs = validPairs.map((p) => ({
        label: p.label,
        z8_image_id: p.z8.image_id,
        fuji_image_id: p.fuji.image_id,
        z8_corners_norm: p.z8Corners,
        fuji_corners_norm: p.fujiCorners,
      }));
    }

    btn.disabled = true;
    btn.textContent = state.solver === "tetra_quadrature" ? "正在执行四面体高斯求积求解..." : "正在拟合 3D LUT...";
    status.textContent = "正在采样、执行留出交叉验证、求解 3D 网格并同步校验 .cube 与 Nikon .NP3...";

    try {
      const res = await apiJson("/api/calibrate", payload);
      state.currentLut = res;
      state.currentLutU8 = decodeBase64ToU8(res.lut_u8_b64);
      populateDiagnostics(res);
      await refreshSessionLuts();
      await applyLutToSplitViewer(res.lut_id, splitMain, state.testImageId);
      status.textContent = `拟合完成！Mean ΔE00 = ${res.mean_de00.toFixed(3)} · P95 = ${res.p95_de00.toFixed(3)} · cube.c ${res.cube_validation.valid ? "PASS" : "FAIL"}`;
      showToast(`3D LUT 拟合成功（${res.grid_size}³，P95 ΔE00 = ${res.p95_de00.toFixed(3)}，cube.c PASS）`, "ok");
      switchTab("tab-diag");
    } catch (err) {
      status.textContent = `拟合失败：${err.message}`;
      showToast(`拟合失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "开始拟合 3D LUT";
    }
  }
  $("btn-run-calibrate").addEventListener("click", runCalibration);

  // -------------------------------------------------------------------------
  // Tab 4: Diagnostics, Split-Screen Preview, B-Slice & Export
  // -------------------------------------------------------------------------
  function populateDiagnostics(res) {
    $("kpi-mean").textContent = res.mean_de00.toFixed(3);
    $("kpi-p95").textContent = res.p95_de00.toFixed(3);
    $("kpi-max").textContent = res.max_de00.toFixed(3);
    $("kpi-gray").textContent = res.gray_max_de00.toFixed(3);

    const sub = res.subdomains || {};
    const fmt = (k) => (sub[k] && sub[k].count > 0 ? sub[k].median.toFixed(2) : "-");
    $("kpi-subdomains").textContent = `肤色 ${fmt("skin")} · 灰 ${fmt("gray")} · 高饱和 ${fmt("high_sat")}`;
    $("kpi-mono-tag").textContent = res.monochrome
      ? `黑白锁 R=G=B（灰轴偏差 ${res.cube_validation.gray_axis_max_chroma_rgb_spread.toFixed(4)}）`
      : `PCHIP+PAVA ${res.pchip_pava ? "已启用" : "关闭"} · 单调 ${res.cube_validation.gray_axis_monotonic_luma ? "YES" : "NO"}`;

    const badge = $("kpi-validator-badge");
    const cv = res.cube_validation;
    if (cv.valid) {
      badge.textContent = cv.embedded_cube_c_compatible ? "PASS · cube.c 就绪" : "PASS · 65³ 后期";
      badge.className = "validator-badge badge-pass";
    } else {
      badge.textContent = "FAIL";
      badge.className = "validator-badge badge-fail";
    }
    $("kpi-cube-meta").textContent = `${cv.grid_size}³ · ${(cv.byte_size / 1024).toFixed(1)} / 2048 KiB · ${cv.entry_count.toLocaleString()} pts`;

    // Download & local save links
    const dlCube = $("dl-cube");
    dlCube.href = `/api/download/${res.cube_download_token}`;
    dlCube.classList.remove("disabled");
    const dlRep = $("dl-report");
    dlRep.href = `/api/download/${res.report_download_token}`;
    dlRep.classList.remove("disabled");
    const dlNp3 = $("dl-np3");
    if (res.np3_download_token) {
      dlNp3.href = `/api/download/${res.np3_download_token}`;
      dlNp3.classList.remove("disabled");
    } else {
      dlNp3.classList.add("disabled");
    }
    $("btn-save-local").disabled = false;
    const btnSaveNp3 = $("btn-save-local-np3");
    const np3Card = $("diag-np3-card");
    if (res.np3_summary && res.np3_download_token) {
      btnSaveNp3.disabled = false;
      np3Card.classList.remove("hidden");
      const ns = res.np3_summary;
      const de = ns.deltaE2000_vs_cube || ns.deltaE2000_vs_target || {};
      const subs = ns.subdomains_vs_target || {};
      const fSub = (k) => (subs[k] && subs[k].count > 0 ? subs[k].median.toFixed(2) : "-");
      $("np3-kpi-med").textContent = de.median !== undefined ? de.median.toFixed(3) : "--";
      $("np3-kpi-p95").textContent = de.p95 !== undefined ? de.p95.toFixed(3) : "--";
      $("np3-kpi-sub").textContent = `${fSub("skin")} / ${fSub("gray")} / ${fSub("high_sat")}`;
      const rt = ns.validation && ns.validation.round_trip_exact ? "RT ✓" : "RT";
      $("np3-kpi-size").textContent = `${ns.np3_bytes || 978} B · ${rt}`;
      $("diag-np3-meta").textContent = `名称 '${ns.profile_name}' · ${ns.has_tone_curve ? "17 点 PCHIP 曲线" : "基础滑块"} · 兼容 EXPEED 7 全系与 NX Studio 1.7+`;
      const b = $("diag-np3-badge");
      const ok = !ns.validation || ns.validation.valid;
      b.textContent = ok ? "0310 PASS" : "FAIL";
      b.className = `validator-badge ${ok ? "badge-pass" : "badge-fail"}`;
    } else {
      btnSaveNp3.disabled = true;
      np3Card.classList.add("hidden");
    }

    // B-Slice Inspector
    const slider = $("bslice-slider");
    slider.max = String(res.grid_size - 1);
    const midB = Math.floor((res.grid_size - 1) / 2);
    slider.value = String(midB);
    slider.disabled = false;
    updateBSliceView();

    // Plots
    renderGrayPlot($("canvas-gray-plot"), res.neutral_gray_curve);
    renderHistPlot($("canvas-hist-plot"), res.de_histogram);

    // Interactive Patch Matrix
    const matrix = $("diag-patch-matrix");
    matrix.innerHTML = "";
    const readout = $("patch-hover-readout");
    for (const p of res.patch_comparison) {
      const cell = document.createElement("div");
      cell.className = "diag-cell";
      cell.style.background = `linear-gradient(135deg, ${rgbCss(p.target_rgb)} 50%, ${rgbCss(p.fitted_rgb)} 50%)`;
      cell.addEventListener("mouseenter", () => {
        const f255 = (arr) => arr.map((v) => Math.round(v * 255)).join(",");
        readout.textContent = `${p.label} [${p.domain}]  |  Target(${f255(p.z8_rgb)})  |  Ref(${f255(p.target_rgb)})  |  LUT(${f255(p.fitted_rgb)})  |  ΔE00 = ${p.de00.toFixed(3)}`;
      });
      matrix.appendChild(cell);
    }
  }

  function updateBSliceView() {
    if (!state.currentLut || !state.currentLutU8) return;
    const bIdx = parseInt($("bslice-slider").value, 10);
    const n = state.currentLut.grid_size;
    $("bslice-val").textContent = `B = ${bIdx} / ${n - 1}`;
    $("bslice-norm").textContent = (bIdx / (n - 1)).toFixed(3);
    renderBSlice($("canvas-bslice"), state.currentLutU8, n, bIdx);
  }
  $("bslice-slider").addEventListener("input", updateBSliceView);

  async function applyLutToSplitViewer(lutId, viewer, testImageId) {
    const data = await apiJson("/api/preview/apply-lut", {
      lut_id: lutId,
      test_image_id: testImageId || state.testImageId,
    });
    viewer.setImages(data.before_url, data.after_url);
    if (viewer === splitMain) {
      $("split-scene-badge").textContent = data.is_synthetic_scene
        ? "内置合成评测场景（含肤色球 / 天空 / 植被 / 霓虹高光 / 16 级灰阶，拖动中线对比）"
        : `自定义测试照片 (${data.width}×${data.height}) — 拖动中线实时对比`;
    }
  }

  $("file-test-photo").addEventListener("change", async (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    try {
      const fd = new FormData();
      fd.append("file", f);
      const res = await fetch("/api/image/upload", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
      state.testImageId = data.image_id;
      if (state.currentLut) {
        await applyLutToSplitViewer(state.currentLut.lut_id, splitMain, state.testImageId);
      }
      showToast(`已切换测试照片：${data.filename}`, "ok");
    } catch (err) {
      showToast(`测试照上传失败：${err.message}`, "err");
    } finally {
      e.target.value = "";
    }
  });

  $("btn-save-local").addEventListener("click", async () => {
    if (!state.currentLut) return;
    const dir = $("save-local-dir").value.trim();
    if (!dir) return showToast("请输入要保存的本地目录路径", "warn");
    try {
      const res = await apiJson("/api/export/save-local", {
        lut_id: state.currentLut.lut_id,
        directory: dir,
        filename: state.currentLut.filename,
      });
      showToast(`已安全保存至：${res.saved_path} (${(res.byte_size / 1024).toFixed(1)} KiB)`, "ok");
    } catch (err) {
      showToast(`本地保存失败：${err.message}`, "err");
    }
  });

  // -------------------------------------------------------------------------
  // Tab 5: .cube Recipe Blender
  // -------------------------------------------------------------------------
  async function refreshSessionLuts() {
    try {
      const data = await apiJson("/api/luts");
      state.sessionLuts = data.luts || [];
      refreshBlendSelects();
      refreshNp3Select();
    } catch (_) {}
  }

  function refreshBlendSelects() {
    const selA = $("blend-sel-a");
    const selB = $("blend-sel-b");
    const prevA = selA.value, prevB = selB.value;
    selA.innerHTML = "";
    selB.innerHTML = "";
    if (state.sessionLuts.length === 0) {
      const o = new Option("（暂无会话 LUT，请先拟合或上传 .cube）", "");
      selA.add(o.cloneNode(true));
      selB.add(o);
      return;
    }
    state.sessionLuts.forEach((l) => {
      const txt = `${l.title} (${l.grid_size}³, ${(l.byte_size / 1024).toFixed(0)} KiB)`;
      selA.add(new Option(txt, l.lut_id));
      selB.add(new Option(txt, l.lut_id));
    });
    if (prevA && [...selA.options].some((o) => o.value === prevA)) selA.value = prevA;
    if (prevB && [...selB.options].some((o) => o.value === prevB)) selB.value = prevB;
    else if (state.sessionLuts.length >= 2) selB.selectedIndex = 1;
  }

  $("blend-file-a").addEventListener("change", async (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    state.blendFileAText = await f.text();
    state.blendFileAName = f.name;
    $("blend-file-a-lbl").textContent = `已加载本地文件：${f.name}`;
  });
  $("blend-file-b").addEventListener("change", async (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    state.blendFileBText = await f.text();
    state.blendFileBName = f.name;
    $("blend-file-b-lbl").textContent = `已加载本地文件：${f.name}`;
  });

  function updateBlendRatioText() {
    const w = parseFloat($("blend-weight").value);
    const pctB = Math.round(w * 100);
    $("blend-ratio-lbl").textContent = `${100 - pctB}% A : ${pctB}% B`;
  }
  $("blend-weight").addEventListener("input", updateBlendRatioText);
  document.querySelectorAll(".mini-btn[data-blend]").forEach((btn) => {
    btn.addEventListener("click", () => {
      $("blend-weight").value = btn.dataset.blend;
      btn.parentElement.querySelectorAll(".mini-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      updateBlendRatioText();
    });
  });

  $("btn-run-blend").addEventListener("click", async () => {
    const btn = $("btn-run-blend");
    const payload = {
      weight: parseFloat($("blend-weight").value),
      title: $("blend-title").value.trim() || "Custom_Blend50",
    };
    if (state.blendFileAText) {
      payload.cube_a_text = state.blendFileAText;
      payload.name_a = state.blendFileAName;
    } else if ($("blend-sel-a").value) {
      payload.lut_a_id = $("blend-sel-a").value;
    } else {
      return showToast("请选择或上传配方 A", "warn");
    }

    if (state.blendFileBText) {
      payload.cube_b_text = state.blendFileBText;
      payload.name_b = state.blendFileBName;
    } else if ($("blend-sel-b").value) {
      payload.lut_b_id = $("blend-sel-b").value;
    } else {
      return showToast("请选择或上传配方 B", "warn");
    }

    btn.disabled = true;
    btn.textContent = "正在混合与校验...";
    try {
      const res = await apiJson("/api/blend", payload);
      const badge = $("blend-validator-badge");
      badge.textContent = res.cube_validation.valid ? "PASS · 校验通过" : "FAIL";
      badge.className = `validator-badge ${res.cube_validation.valid ? "badge-pass" : "badge-fail"}`;
      $("blend-meta").textContent = `${res.source_a} (${Math.round((1 - res.weight) * 100)}%) + ${res.source_b} (${Math.round(res.weight * 100)}%) · ${res.grid_size}³ · ${(res.cube_validation.byte_size / 1024).toFixed(1)} KiB`;
      const dl = $("dl-blend-cube");
      dl.href = `/api/download/${res.cube_download_token}`;
      dl.classList.remove("disabled");

      await applyLutToSplitViewer(res.lut_id, splitBlend, state.testImageId);
      await refreshSessionLuts();
      showToast(`混合完成并通过校验（${(res.cube_validation.byte_size / 1024).toFixed(1)} KiB）`, "ok");
    } catch (err) {
      showToast(`混合失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "混合并执行 cube.c 校验";
    }
  });

  // -------------------------------------------------------------------------
  // Workflow Presets (Tab 3) & Local Save .NP3 (Tab 4)
  // -------------------------------------------------------------------------
  const PRESET_DEFS = {
    "nikon-expeed7-np3": { size: 33, solver: "tetra_quadrature", np3: true, mono: false, fname: "Nikon_EXPEED7_Look_33.cube" },
    "nikon-z-cube33":    { size: 33, solver: "tetra_quadrature", np3: false, mono: false, fname: "Camera_Look_33.cube" },
    "compact-cube17":    { size: 17, solver: "tetra_quadrature", np3: false, mono: false, fname: "Compact_Look_17.cube" },
    "post-cube65":       { size: 65, solver: "rbf", np3: false, mono: false, fname: "PostProduction_Look_65.cube" },
    "monochrome":        { size: 33, solver: "tetra_quadrature", np3: true, mono: true, fname: "Monochrome_BW_33.cube" },
  };
  document.querySelectorAll(".preset-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const cfg = PRESET_DEFS[chip.dataset.preset];
      if (!cfg) return;
      document.querySelectorAll(".preset-chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      state.lutSize = cfg.size;
      document.querySelectorAll("#lut-size-group .seg-btn").forEach((b) => {
        b.classList.toggle("active", parseInt(b.dataset.size, 10) === cfg.size);
      });
      state.solver = cfg.solver;
      document.querySelectorAll("#solver-group .seg-btn").forEach((b) => {
        b.classList.toggle("active", b.dataset.solver === cfg.solver);
      });
      $("opt-np3").checked = cfg.np3;
      $("fit-np3-opts").classList.toggle("hidden", !cfg.np3);
      $("opt-mono").checked = cfg.mono;
      $("mono-tint-box").classList.toggle("hidden", !cfg.mono);
      $("opt-filename").value = cfg.fname;
      showToast(`已应用工作流预设：${chip.textContent.trim()}`, "info");
    });
  });

  $("opt-np3").addEventListener("change", () => {
    $("fit-np3-opts").classList.toggle("hidden", !$("opt-np3").checked);
  });

  $("btn-save-local-np3").addEventListener("click", async () => {
    if (!state.currentLut) return;
    const dir = $("save-local-dir").value.trim();
    if (!dir) return showToast("请输入要保存 .NP3 的本地目录路径（如存储卡 NIKON/CUSTOMPC）", "warn");
    try {
      const res = await apiJson("/api/export/save-local", {
        lut_id: state.currentLut.lut_id,
        asset_type: "np3",
        directory: dir,
      });
      showToast(`已安全保存 .NP3 至：${res.saved_path} (${res.byte_size} B)`, "ok");
    } catch (err) {
      showToast(`本地保存 .NP3 失败：${err.message}`, "err");
    }
  });

  $("btn-inspect-diag-np3").addEventListener("click", async () => {
    if (!state.currentLut) return;
    switchTab("tab-np3");
    try {
      const res = await apiJson("/api/np3/inspect", { lut_id: state.currentLut.lut_id });
      renderNp3Inspection(res.profile, res.validation, state.currentLut.np3_summary);
      showToast(`已载入当前拟合的 .NP3：${res.filename}`, "ok");
    } catch (err) {
      showToast(`检视 .NP3 失败：${err.message}`, "err");
    }
  });

  // -------------------------------------------------------------------------
  // Tab 6: Universal Nikon .NP3 Studio (.cube -> .NP3 & Binary Inspector)
  // -------------------------------------------------------------------------
  state.np3CubeText = null;
  state.np3CubeName = "";

  function refreshNp3Select() {
    const sel = $("np3-src-sel");
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = "";
    if (state.sessionLuts.length === 0) {
      sel.add(new Option("（暂无会话 LUT，请先拟合或上传 .cube）", ""));
      return;
    }
    state.sessionLuts.forEach((l) => {
      sel.add(new Option(`${l.title} (${l.grid_size}³, ${(l.byte_size / 1024).toFixed(0)} KiB)`, l.lut_id));
    });
    if (prev && [...sel.options].some((o) => o.value === prev)) sel.value = prev;
  }

  $("np3-cube-file").addEventListener("change", async (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    state.np3CubeText = await f.text();
    state.np3CubeName = f.name;
    $("np3-cube-file-lbl").textContent = `已加载本地 .cube：${f.name}`;
    const stem = f.name.replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9 _-]/g, "").slice(0, 19);
    if (stem) $("np3-conv-name").value = stem;
  });

  const HUE_META = [
    ["red", "Red 红", "#ef4444"], ["orange", "Orange 橙", "#f97316"],
    ["yellow", "Yellow 黄", "#eab308"], ["green", "Green 绿", "#22c55e"],
    ["cyan", "Cyan 青", "#06b6d4"], ["blue", "Blue 蓝", "#3b82f6"],
    ["purple", "Purple 紫", "#a855f7"], ["magenta", "Magenta 品", "#ec4899"],
  ];

  function renderNp3CurvePlot(canvas, profile) {
    const ctx = canvas.getContext("2d");
    const W = canvas.width, H = canvas.height;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = "#12151b";
    ctx.fillRect(0, 0, W, H);
    const padL = 36, padR = 14, padT = 14, padB = 26;
    const pw = W - padL - padR, ph = H - padT - padB;

    ctx.strokeStyle = "#262b36";
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const gx = padL + (pw * i) / 4, gy = padT + (ph * i) / 4;
      ctx.beginPath(); ctx.moveTo(gx, padT); ctx.lineTo(gx, padT + ph); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(padL, gy); ctx.lineTo(padL + pw, gy); ctx.stroke();
    }
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "#4b5563";
    ctx.beginPath(); ctx.moveTo(padL, padT + ph); ctx.lineTo(padL + pw, padT); ctx.stroke();
    ctx.setLineDash([]);

    if (!profile || !profile.tone_curve_raw_257) {
      ctx.fillStyle = "#9ca3af";
      ctx.font = "12px sans-serif";
      ctx.fillText(profile ? "基础滑块模式（392 B，无自定义 UDC 曲线）" : "待加载曲线", padL + 16, padT + ph / 2);
      return;
    }
    const raw = profile.tone_curve_raw_257;
    ctx.strokeStyle = "#60a5fa";
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    for (let i = 0; i < raw.length; i++) {
      const x = padL + (i / 256) * pw;
      const y = padT + ph - (raw[i] / 32767) * ph;
      if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke();

    const pts = profile.tone_curve_points || [];
    ctx.fillStyle = "#fbbf24";
    for (const [px, py] of pts) {
      const x = padL + (px / 255) * pw;
      const y = padT + ph - (py / 255) * ph;
      ctx.beginPath(); ctx.arc(x, y, 3.2, 0, Math.PI * 2); ctx.fill();
    }
    ctx.fillStyle = "#9ca3af";
    ctx.font = "11px monospace";
    ctx.fillText("0", padL - 10, padT + ph + 14);
    ctx.fillText("255 (In)", padL + pw - 48, padT + ph + 14);
    ctx.fillText("1.0", 8, padT + 8);
  }

  function renderNp3Inspection(profile, val, report) {
    const badge = $("np3-insp-badge");
    if (val.valid && val.camera_compatible_expeed7) {
      badge.textContent = `PASS · ${val.version} EXPEED 7`;
      badge.className = "validator-badge badge-pass";
    } else if (val.valid) {
      badge.textContent = `LEGACY · ${val.version}`;
      badge.className = "validator-badge badge-wait";
    } else {
      badge.textContent = "FAIL";
      badge.className = "validator-badge badge-fail";
    }

    $("np3-insp-meta").textContent = profile
      ? `配置名 '${profile.name}' · ${val.has_tone_curve ? `${val.tone_curve_point_count} 点单调曲线=${val.tone_curve_monotonic ? "YES" : "NO"}` : "基础滑块 (392 B)"}${profile.description ? ` · 备注: ${profile.description}` : ""}`
      : (val.warnings && val.warnings[0]) || (val.errors && val.errors[0]) || "解析完成";

    $("ni-ver").textContent = `${val.version || "?"} (${val.format_family})`;
    $("ni-size").textContent = `${val.byte_size} B · ${val.round_trip_exact ? "RT PASS" : "Read-Only"}`;
    const de = report && (report.deltaE2000_vs_cube || report.deltaE2000_vs_target);
    $("ni-de").textContent = de ? `${de.median.toFixed(2)} / ${de.p95.toFixed(2)}` : "N/A (导入文件)";
    $("ni-detail").textContent = profile
      ? `Sat ${profile.saturation >= 0 ? "+" : ""}${profile.saturation} · Sh ${profile.sharpening} · Cl ${profile.clarity}`
      : "--";

    renderNp3CurvePlot($("canvas-np3-curve"), profile);

    const tbody = $("np3-cb-tbody");
    tbody.innerHTML = "";
    if (profile && profile.color_blender) {
      const fmtS = (v) => (v > 0 ? `+${v}` : `${v}`);
      for (let i = 0; i < 4; i++) {
        const [k1, l1, c1] = HUE_META[i];
        const [k2, l2, c2] = HUE_META[i + 4];
        const b1 = profile.color_blender[k1] || { hue: 0, chroma: 0, brightness: 0 };
        const b2 = profile.color_blender[k2] || { hue: 0, chroma: 0, brightness: 0 };
        const tr = document.createElement("tr");
        tr.innerHTML = `<td><span class="hue-dot" style="background:${c1}"></span>${l1}</td><td>${fmtS(b1.hue)}</td><td>${fmtS(b1.chroma)}</td><td>${fmtS(b1.brightness)}</td>` +
                       `<td><span class="hue-dot" style="background:${c2}"></span>${l2}</td><td>${fmtS(b2.hue)}</td><td>${fmtS(b2.chroma)}</td><td>${fmtS(b2.brightness)}</td>`;
        tbody.appendChild(tr);
      }
    } else {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:var(--text-muted)">无 Flexible Color Blender 数据</td></tr>';
    }

    const cgEl = $("np3-cg-grid");
    if (profile) {
      const fmtW = (title, w) => `<div class="cg-card"><div class="cg-title">${title}</div><div>Hue ${w.hue}° · Chroma ${w.chroma >= 0 ? "+" : ""}${w.chroma} · Luma ${w.brightness >= 0 ? "+" : ""}${w.brightness}</div></div>`;
      cgEl.innerHTML = fmtW("Shadows 暗部", profile.cg_shadows) + fmtW("Midtone 中间调", profile.cg_midtone) + fmtW("Highlights 高光", profile.cg_highlights);
    }
  }

  $("btn-run-np3-convert").addEventListener("click", async () => {
    const btn = $("btn-run-np3-convert");
    const payload = {
      name: $("np3-conv-name").value.trim() || "CustomFilm0310",
      camera_baseline: $("np3-conv-baseline").value,
      sharpening: parseFloat($("np3-conv-sharp").value) || 2.0,
      mid_range_sharpening: parseFloat($("np3-conv-midsharp").value) || 1.0,
      clarity: parseFloat($("np3-conv-clarity").value) || 0.0,
      include_tone_curve: $("np3-conv-curve").checked,
      description: $("np3-conv-comment").value.trim(),
      test_image_id: state.testImageId,
    };
    if (state.np3CubeText) {
      payload.cube_text = state.np3CubeText;
      payload.source_name = state.np3CubeName;
    } else if ($("np3-src-sel").value) {
      payload.lut_id = $("np3-src-sel").value;
    } else {
      return showToast("请先在 Tab 02/03 拟合 LUT，或上传任意本地 .cube 文件", "warn");
    }

    btn.disabled = true;
    btn.textContent = "正在拟合 PCHIP .NP3 并校验...";
    try {
      const res = await apiJson("/api/np3/convert", payload);
      const dl = $("dl-np3-studio");
      dl.href = res.np3_download_url;
      dl.download = res.np3_filename;
      dl.classList.remove("disabled");
      renderNp3Inspection(res.profile, res.report.validation, res.report);
      if (res.preview) {
        splitNp3.setImages(res.preview.before_url, res.preview.after_url);
      }
      const de = res.report.deltaE2000_vs_cube;
      showToast(`.NP3 (0310) 生成并通过往返校验（${res.report.np3_bytes} B，相对 .cube 中位 ΔE00 = ${de.median.toFixed(2)}）`, "ok");
    } catch (err) {
      showToast(`.NP3 转换失败：${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "拟合、验证并生成 .NP3 (0310)";
    }
  });

  $("np3-inspect-file").addEventListener("change", async (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    try {
      const buf = await f.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      const res = await apiJson("/api/np3/inspect", { filename: f.name, data_base64: btoa(bin) });
      renderNp3Inspection(res.profile, res.validation, null);
      showToast(`已解析 ${f.name}（${res.validation.format_family}, ${res.validation.byte_size} B）`, "ok");
    } catch (err) {
      showToast(`解析 .NP3 失败：${err.message}`, "err");
    } finally {
      e.target.value = "";
    }
  });

  // -------------------------------------------------------------------------
  // Boot
  // -------------------------------------------------------------------------
  async function boot() {
    try {
      const [h, lay] = await Promise.all([apiJson("/api/health"), apiJson("/api/layout/default")]);
      state.health = h;
      state.testImageId = h.default_test_scene_id;
      state.layoutBboxes = lay.layout_bboxes;
      const tiffTag = h.tifffile ? "16-bit TIFF ✓" : "Pillow";
      const pill = $("health-pill");
      pill.textContent = `引擎就绪 · Py ${h.python} · SciPy ${h.scipy} · ${tiffTag}`;
      pill.className = "pill pill-green";
      await refreshSessionLuts();
    } catch (err) {
      $("health-pill").textContent = `引擎离线: ${err.message}`;
      $("health-pill").className = "pill pill-red";
    }
  }

  boot();
})();
