(() => {
  const $ = (id) => document.getElementById(id);

  const MODE_META = {
    portrait: {
      title: "人像微动实况（开源 MediaPipe 478点驱动）",
      desc: "纯本地 CPU 识别面部五官关键点，自然驱动眨眼、微笑、轻歪头、微风拂面与呼吸微动，封装标准 Apple Live Photo（.JPG + .MOV）。",
      cta: "开始生成人像实况图",
    },
    compare: {
      title: "双图前后对比实况（术前术后 · 修图对比）",
      desc: "成对上传变化前与变化后照片，本地合成手持呼吸微动 + 柔光过渡 Apple Live Photo，支持多组批量打包导出。",
      cta: "开始合成对比实况图",
    },
    beauty: {
      title: "美颜渐变实况（OpenCV 本地美颜前后对比）",
      desc: "上传单张人像原图，由本地 OpenCV 保边美颜滤镜生成效果图并自动合成前后过渡实况图，零外部 API 依赖。",
      cta: "开始生成美颜对比实况图",
    },
  };

  const state = {
    mode: "portrait",
    config: null,
    singleFiles: [],
    beforeFiles: [],
    afterFiles: [],
    selectedPortraitStyle: "tilt_smile",
    selectedBeautyPreset: "hydrafacial",
    selectedMotionStyle: "handheld_glow",
    isGenerating: false,
    results: [],
    activeResultIdx: 0,
    batchZipUrl: null,
    timerId: null,
    startTs: 0,
  };

  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 2800);
  }

  function formatIntensity(val) {
    const n = Number(val);
    if (n <= 0.7) return `${n.toFixed(1)}x（轻柔）`;
    if (n >= 1.3) return `${n.toFixed(1)}x（明显）`;
    return `${n.toFixed(1)}x（自然）`;
  }

  function renderThumbStrip(stripEl, files, onRemove) {
    stripEl.innerHTML = "";
    if (!files.length) {
      stripEl.classList.add("hidden");
      return;
    }
    stripEl.classList.remove("hidden");
    files.forEach((file, idx) => {
      const wrap = document.createElement("div");
      wrap.className = "thumb-item";
      const img = document.createElement("img");
      img.src = URL.createObjectURL(file);
      img.onload = () => URL.revokeObjectURL(img.src);
      const rm = document.createElement("button");
      rm.type = "button";
      rm.className = "thumb-remove";
      rm.textContent = "×";
      rm.title = "移除";
      rm.addEventListener("click", (e) => {
        e.stopPropagation();
        onRemove(idx);
      });
      wrap.appendChild(img);
      wrap.appendChild(rm);
      stripEl.appendChild(wrap);
    });
  }

  function syncUploadUI() {
    renderThumbStrip($("singleThumbStrip"), state.singleFiles, (idx) => {
      state.singleFiles.splice(idx, 1);
      syncUploadUI();
    });
    $("clearSingleBtn").classList.toggle("hidden", state.singleFiles.length === 0);

    renderThumbStrip($("beforeThumbStrip"), state.beforeFiles, (idx) => {
      state.beforeFiles.splice(idx, 1);
      syncUploadUI();
    });
    renderThumbStrip($("afterThumbStrip"), state.afterFiles, (idx) => {
      state.afterFiles.splice(idx, 1);
      syncUploadUI();
    });
    $("beforeCount").textContent = String(state.beforeFiles.length);
    $("afterCount").textContent = String(state.afterFiles.length);
    $("clearDualBtn").classList.toggle(
      "hidden",
      state.beforeFiles.length === 0 && state.afterFiles.length === 0
    );
  }

  function addFilesTo(targetArr, fileList) {
    const maxBatch = state.config?.max_batch_size || 10;
    const incoming = Array.from(fileList || []).filter((f) => f.type.startsWith("image/"));
    if (!incoming.length) {
      showToast("请选择 JPG / PNG / WebP 格式图片");
      return;
    }
    const space = maxBatch - targetArr.length;
    if (space <= 0) {
      showToast(`最多支持批量添加 ${maxBatch} 张图片`);
      return;
    }
    targetArr.push(...incoming.slice(0, space));
    if (incoming.length > space) {
      showToast(`已截取前 ${maxBatch} 张（单次上限）`);
    }
    syncUploadUI();
  }

  function renderOptionCards(container, items, selectedId, onSelect, badgeKey, descKey) {
    container.innerHTML = "";
    items.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `option-card${item.id === selectedId ? " active" : ""}`;
      btn.innerHTML = `
        <div class="opt-top">
          <span class="opt-name">${item.name}</span>
          ${item[badgeKey] ? `<span class="opt-badge">${item[badgeKey]}</span>` : ""}
        </div>
        <div class="opt-desc">${item[descKey] || ""}</div>
      `;
      btn.addEventListener("click", () => {
        onSelect(item.id);
        renderOptionCards(container, items, item.id, onSelect, badgeKey, descKey);
      });
      container.appendChild(btn);
    });
  }

  function populateResolutions() {
    const sel = $("resolutionSelect");
    const list = state.config?.resolutions || [];
    const allowOriginal = state.mode === "portrait";
    const filtered = allowOriginal ? list : list.filter((r) => r.id !== "original");
    const prev = sel.value;
    sel.innerHTML = "";
    filtered.forEach((r) => {
      const opt = document.createElement("option");
      opt.value = r.id;
      opt.textContent = r.label;
      sel.appendChild(opt);
    });
    if (filtered.some((r) => r.id === prev)) {
      sel.value = prev;
    } else {
      sel.value = allowOriginal ? "original" : "1080x1440";
    }
  }

  function switchMode(mode) {
    state.mode = mode;
    document.querySelectorAll(".mode-tab").forEach((tab) => {
      const active = tab.dataset.mode === mode;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
    });

    const meta = MODE_META[mode];
    $("modeBannerTitle").textContent = meta.title;
    $("modeBannerDesc").textContent = meta.desc;
    if (!state.isGenerating) {
      $("generateBtnText").textContent = meta.cta;
    }

    $("singleUploadBlock").classList.toggle("hidden", mode === "compare");
    $("dualUploadBlock").classList.toggle("hidden", mode !== "compare");
    $("portraitStyleBlock").classList.toggle("hidden", mode !== "portrait");
    $("beautyPresetBlock").classList.toggle("hidden", mode !== "beauty");
    $("transitionStyleBlock").classList.toggle("hidden", mode === "portrait");
    $("transitionStepTitle").textContent = mode === "beauty" ? "3. 选择过渡动效" : "2. 选择过渡动效";

    $("portraitDurationWrap").classList.toggle("hidden", mode !== "portrait");
    $("compareTimingRow").classList.toggle("hidden", mode === "portrait");

    populateResolutions();
  }

  async function loadSampleImages(forDual) {
    const samples = state.config?.samples || [];
    if (!samples.length) {
      showToast("未找到内置示例图");
      return;
    }
    try {
      const fetched = [];
      for (const s of samples.slice(0, 2)) {
        const res = await fetch(s.url);
        const blob = await res.blob();
        fetched.push(new File([blob], `${s.id}.jpg`, { type: "image/jpeg" }));
      }
      if (forDual) {
        state.beforeFiles = [fetched[0]];
        state.afterFiles = [fetched[1] || fetched[0]];
      } else {
        state.singleFiles = [fetched[0]];
      }
      syncUploadUI();
      showToast("已加载内置示例人像，可直接点击生成体验");
    } catch (err) {
      showToast("加载示例图失败：" + err.message);
    }
  }

  function showActiveResult(index) {
    const item = state.results[index];
    if (!item) return;
    state.activeResultIdx = index;

    $("emptyStage").classList.add("hidden");
    $("loadingStage").classList.add("hidden");
    $("resultStage").classList.remove("hidden");

    const video = $("previewVideo");
    video.src = item.mp4_url || item.mov_url;
    video.poster = item.jpg_url;
    video.play().catch(() => {});

    $("activeItemTitle").textContent = item.label;

    const metaChips = [
      { text: `${item.width} × ${item.height}`, ok: false },
      { text: `${item.duration_sec}s · 30fps`, ok: false },
      { text: "Apple Live Photo UUID 已注入", ok: true },
    ];
    if (item.mode === "portrait") {
      metaChips.push({
        text: item.face_detected ? "人脸关键点已精准对齐" : "通用微动模式（未检测到正面人脸）",
        ok: item.face_detected,
      });
    }
    $("activeItemMeta").innerHTML = metaChips
      .map((c) => `<span class="meta-chip${c.ok ? " ok" : ""}">${c.text}</span>`)
      .join("");

    if (item.before_url && item.after_url) {
      $("baPreviewBox").classList.remove("hidden");
      $("baBeforeImg").src = item.before_url;
      $("baAfterImg").src = item.after_url;
    } else {
      $("baPreviewBox").classList.add("hidden");
    }

    $("dlZipBtn").href = `${item.zip_url}?download=1`;
    $("dlJpgBtn").href = `${item.jpg_url}?download=1`;
    $("dlMovBtn").href = `${item.mov_url}?download=1`;
    $("dlMp4Btn").href = `${item.mp4_url}?download=1`;

    // Render batch switcher if > 1
    const gallery = $("batchGallery");
    const list = $("galleryList");
    if (state.results.length > 1) {
      gallery.classList.remove("hidden");
      list.innerHTML = "";
      state.results.forEach((it, idx) => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = `gallery-card${idx === index ? " active" : ""}`;
        card.innerHTML = `<img src="${it.jpg_url}" alt="" /><span>${it.label}</span>`;
        card.addEventListener("click", () => showActiveResult(idx));
        list.appendChild(card);
      });
    } else {
      gallery.classList.add("hidden");
    }
  }

  function setGenerating(busy) {
    state.isGenerating = busy;
    $("generateBtn").disabled = busy;
    $("generateSpinner").classList.toggle("hidden", !busy);
    if (busy) {
      $("generateBtnText").textContent = "正在本地渲染实况图…";
      $("emptyStage").classList.add("hidden");
      $("resultStage").classList.add("hidden");
      $("loadingStage").classList.remove("hidden");
      state.startTs = performance.now();
      clearInterval(state.timerId);
      state.timerId = setInterval(() => {
        const sec = ((performance.now() - state.startTs) / 1000).toFixed(1);
        $("elapsedTag").textContent = `已耗时 ${sec}s`;
      }, 100);
    } else {
      clearInterval(state.timerId);
      $("generateBtnText").textContent = MODE_META[state.mode].cta;
    }
  }

  async function onGenerate() {
    if (state.isGenerating) return;

    const fd = new FormData();
    let endpoint = "api/generate/portrait";

    if (state.mode === "portrait") {
      if (!state.singleFiles.length) {
        showToast("请先上传人像照片，或点击「一键加载示例图」");
        return;
      }
      state.singleFiles.forEach((f) => fd.append("images", f));
      fd.append("style_id", state.selectedPortraitStyle);
      fd.append("custom_prompt", ($("customPromptInput").value || "").trim());
      fd.append("duration_sec", $("portraitDurationRange").value);
    } else if (state.mode === "compare") {
      endpoint = "api/generate/compare";
      if (!state.beforeFiles.length || !state.afterFiles.length) {
        showToast("请同时上传「变化前」和「变化后」照片");
        return;
      }
      if (state.beforeFiles.length !== state.afterFiles.length) {
        showToast("前后照片数量不一致，请保持一一对应");
        return;
      }
      state.beforeFiles.forEach((f) => fd.append("before_images", f));
      state.afterFiles.forEach((f) => fd.append("after_images", f));
      fd.append("transition", state.selectedMotionStyle);
      fd.append("before_dur", $("beforeDurInput").value);
      fd.append("transition_dur", $("transDurInput").value);
      fd.append("after_dur", $("afterDurInput").value);
    } else if (state.mode === "beauty") {
      endpoint = "api/generate/beauty";
      if (!state.singleFiles.length) {
        showToast("请先上传人像照片，或点击「一键加载示例图」");
        return;
      }
      state.singleFiles.forEach((f) => fd.append("images", f));
      fd.append("preset_id", state.selectedBeautyPreset);
      fd.append("transition", state.selectedMotionStyle);
      fd.append("before_dur", $("beforeDurInput").value);
      fd.append("transition_dur", $("transDurInput").value);
      fd.append("after_dur", $("afterDurInput").value);
    }

    fd.append("resolution", $("resolutionSelect").value);
    fd.append("motion_intensity", $("intensityRange").value);
    fd.append("watermark", $("watermarkCheckbox").checked ? "true" : "false");

    setGenerating(true);

    try {
      const res = await fetch(endpoint, { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `生成失败 (${res.status})`);
      }

      state.results = data.items || [];
      state.batchZipUrl = data.batch_zip_url || null;

      if (state.batchZipUrl && state.results.length > 0) {
        $("batchZipBtn").href = `${state.batchZipUrl}?download=1`;
        $("batchZipBtn").classList.remove("hidden");
      } else {
        $("batchZipBtn").classList.add("hidden");
      }

      if (state.results.length > 0) {
        showActiveResult(0);
        showToast(`生成完成！共 ${state.results.length} 组 Apple Live Photo`);
      }
    } catch (err) {
      $("loadingStage").classList.add("hidden");
      $("emptyStage").classList.remove("hidden");
      showToast(err.message || "生成失败，请检查日志");
    } finally {
      setGenerating(false);
    }
  }

  function bindDropzone(zoneEl, inputEl, targetArr) {
    zoneEl.addEventListener("click", () => inputEl.click());
    inputEl.addEventListener("change", () => {
      if (inputEl.files?.length) {
        addFilesTo(targetArr, inputEl.files);
        inputEl.value = "";
      }
    });
    zoneEl.addEventListener("dragover", (e) => {
      e.preventDefault();
      zoneEl.classList.add("dragover");
    });
    zoneEl.addEventListener("dragleave", () => zoneEl.classList.remove("dragover"));
    zoneEl.addEventListener("drop", (e) => {
      e.preventDefault();
      zoneEl.classList.remove("dragover");
      if (e.dataTransfer.files?.length) {
        addFilesTo(targetArr, e.dataTransfer.files);
      }
    });
  }

  function bindEvents() {
    document.querySelectorAll(".mode-tab").forEach((tab) => {
      tab.addEventListener("click", () => switchMode(tab.dataset.mode));
    });

    bindDropzone($("singleDropzone"), $("singleFileInput"), state.singleFiles);
    bindDropzone($("beforeDropzone"), $("beforeFileInput"), state.beforeFiles);
    bindDropzone($("afterDropzone"), $("afterFileInput"), state.afterFiles);

    $("loadSampleBtn").addEventListener("click", () => loadSampleImages(false));
    $("loadDualSampleBtn").addEventListener("click", () => loadSampleImages(true));

    $("clearSingleBtn").addEventListener("click", () => {
      state.singleFiles = [];
      syncUploadUI();
    });
    $("clearDualBtn").addEventListener("click", () => {
      state.beforeFiles = [];
      state.afterFiles = [];
      syncUploadUI();
    });

    $("portraitDurationRange").addEventListener("input", (e) => {
      $("portraitDurationVal").textContent = `${Number(e.target.value).toFixed(1)}s`;
    });
    $("intensityRange").addEventListener("input", (e) => {
      $("intensityVal").textContent = formatIntensity(e.target.value);
    });

    const promptInput = $("customPromptInput");
    const clearPromptBtn = $("clearPromptBtn");
    const portraitGrid = $("portraitStyleGrid");
    const syncPromptClear = () => {
      const hasPrompt = Boolean(promptInput.value.trim());
      clearPromptBtn.classList.toggle("hidden", !hasPrompt);
      portraitGrid.style.opacity = hasPrompt ? "0.48" : "1";
    };
    promptInput.addEventListener("input", syncPromptClear);
    clearPromptBtn.addEventListener("click", () => {
      promptInput.value = "";
      syncPromptClear();
      promptInput.focus();
    });
    document.querySelectorAll(".prompt-tag").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tag = btn.dataset.tag || "";
        if (!tag) return;
        const cur = promptInput.value.trim();
        if (cur.includes(tag)) return;
        promptInput.value = cur ? `${cur}，${tag}` : tag;
        syncPromptClear();
        promptInput.focus();
      });
    });

    $("generateBtn").addEventListener("click", onGenerate);
  }

  async function init() {
    bindEvents();
    try {
      const res = await fetch("api/config");
      const cfg = await res.json();
      state.config = cfg;

      if (cfg.app_name) $("appName").textContent = cfg.app_name;
      $("batchLimitHint").textContent = `（支持批量，最多 ${cfg.max_batch_size} 张）`;
      $("watermarkCheckbox").checked = Boolean(cfg.enable_watermark);

      // Engine status badge
      const bins = cfg.binaries || {};
      const okBins = !String(bins.ffmpeg || "").startsWith("missing") && !String(bins.exiftool || "").startsWith("missing");
      const pill = $("engineStatusPill");
      if (okBins) {
        pill.classList.remove("warn");
        $("engineStatusText").textContent = `${cfg.engine?.engine_name || "本地引擎"} · 就绪`;
      } else {
        pill.classList.add("warn");
        $("engineStatusText").textContent = "缺少 FFmpeg 或 ExifTool";
      }

      renderOptionCards(
        $("portraitStyleGrid"),
        cfg.portrait_styles || [],
        state.selectedPortraitStyle,
        (id) => (state.selectedPortraitStyle = id),
        "badge",
        "tagline"
      );

      renderOptionCards(
        $("beautyPresetGrid"),
        cfg.beauty_presets || [],
        state.selectedBeautyPreset,
        (id) => (state.selectedBeautyPreset = id),
        "subtitle",
        "description"
      );

      renderOptionCards(
        $("motionStyleGrid"),
        cfg.motion_styles || [],
        state.selectedMotionStyle,
        (id) => (state.selectedMotionStyle = id),
        "tag",
        "desc"
      );

      switchMode("portrait");
    } catch (err) {
      showToast("无法连接到后端服务，请检查服务是否启动");
    }
  }

  init();
})();
